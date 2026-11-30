"""Checks of the project: sheets, files and settings.

``Project.check()`` returns a ``CheckReport``. Each issue has a level
(``error`` or ``warning``), the sheet, the Excel row, the id and a message.
"""

from __future__ import annotations

import difflib
from typing import TYPE_CHECKING

import pandas as pd

from .analysis_steps import REGISTRY, DataFile, _load_plugins, check_inputs
from .params import is_number_param
from .errors import UserError
from .plugins import errors as plugin_errors
from .sheets import SAFE_ID, Issue

if TYPE_CHECKING:
    from .project import Project


class CheckReport(list):
    """A list of ``Issue`` objects."""

    @property
    def ok(self) -> bool:
        """True if there is no error. Warnings are permitted."""
        return not any(i.level == "error" for i in self)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self if i.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self if i.level == "warning"]

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([i.__dict__ for i in self],
                            columns=["level", "sheet", "row", "id", "message"])

    def __repr__(self) -> str:
        if not self:
            return "Check: no problems."
        head = f"Check: {len(self.errors)} error(s), {len(self.warnings)} warning(s)."
        lines = [head]
        for i in sorted(self, key=lambda i: (i.level != "error", i.sheet or "", i.row or 0)):
            where = f"{i.sheet} row {i.row}" if i.sheet and i.row else (i.sheet or "project")
            who = f" {i.id}:" if i.id else ""
            lines.append(f"  {i.level:7s} [{where}]{who} {i.message}")
        return "\n".join(lines)


def _steps_of(technique: str):
    return [s for s in REGISTRY.values() if s.technique == technique]


def _near(word: str, options) -> str:
    """Return " Did you mean 'x'?" for a close option, or an empty text."""
    near = difflib.get_close_matches(word, list(options), n=1, cutoff=0.75)
    return f" Did you mean '{near[0]}'?" if near else ""


def run_checks(project: "Project") -> CheckReport:
    """Run all checks. See the list in ``code_changes_plan.md``, section 1.6."""
    _load_plugins()
    report = CheckReport()
    settings = project.settings
    sheets = project.sheets
    report.extend(sheets.issues)
    known_tech = {s.technique for s in REGISTRY.values()}
    for name, err in plugin_errors().items():
        report.append(Issue("error", f"plugin '{name}' did not load: {err}", "plugins"))
    for spec in list(REGISTRY.values()):
        try:
            check_inputs(spec)
        except UserError as e:
            report.append(Issue("error", e.short(), "plugins"))

    # project.yaml
    if not settings.data_root.is_dir():
        report.append(Issue("error", f"data_root {settings.data_root} does not exist",
                            "project.yaml"))
    for tech, block in settings.techniques.items():
        if tech not in known_tech:
            report.append(Issue("warning", f"block '{tech}': no step uses this technique",
                                "project.yaml"))
            continue
        names = {p for s in _steps_of(tech) for p in s.params}
        for key in block:
            if not key.endswith("_file") and key not in names:
                report.append(Issue("error", f"block '{tech}': unknown key '{key}'. It is not "
                                    "a file template (…_file) or a parameter of a "
                                    f"{tech} step", "project.yaml"))
    for step_name, sets in settings.params.items():
        spec = REGISTRY.get(step_name)
        if spec is None:
            report.append(Issue("error", f"params: unknown step '{step_name}'", "project.yaml"))
            continue
        for set_name, vals in sets.items():
            for k in (vals or {}):
                if k not in spec.params:
                    report.append(Issue("error", f"params.{step_name}.{set_name}: unknown "
                                        f"parameter '{k}'", "project.yaml"))

    # materials
    for mat in sheets.materials.values():
        if not SAFE_ID.match(mat.id) or "__" in mat.id:
            report.append(Issue("error", "id is not safe for a file name (use letters, digits, "
                                ". - _ and not '__')", "materials", mat.row, mat.id))
        if not sheets.measurements_of(mat.id):
            report.append(Issue("warning", "material has no active measurements",
                                "materials", mat.row, mat.id))

    # material properties that a step needs as a number
    for spec in REGISTRY.values():
        for arg, src in spec.material_properties().items():
            if not spec.wants_number(arg):
                continue
            for mat in sheets.materials.values():
                value = mat.properties.get(src.name)
                if isinstance(value, str) and sheets.measurements_of(mat.id, spec.technique):
                    report.append(Issue("error", f"property '{src.name}' must be a number, not "
                                        f"'{value}' (step {spec.name} needs it)",
                                        "materials", mat.row, mat.id))

    # measurements
    other_tech: dict[str, list[int]] = {}
    for m in sheets.measurements.values():
        if not SAFE_ID.match(m.id) or "__" in m.id:
            report.append(Issue("error", "id is not safe for a file name (use letters, digits, "
                                ". - _ and not '__')", "measurements", m.row, m.id))
        if not m.material:
            report.append(Issue("error", "the column 'material' is empty. Give a material id "
                                "of the materials sheet", "measurements", m.row, m.id))
        elif m.material not in sheets.materials:
            report.append(Issue("error", f"unknown material '{m.material}'. Add it to the "
                                "materials sheet, or correct the material id."
                                + _near(m.material, sheets.materials), "measurements", m.row, m.id))
        if not m.technique:
            report.append(Issue("error", "the column 'technique' is empty. Known techniques: "
                                + ", ".join(sorted(known_tech)), "measurements", m.row, m.id))
            continue
        if m.technique not in known_tech:
            other_tech.setdefault(m.technique, []).append(m.row)
            continue
        specs = _steps_of(m.technique)
        actions = {s.action: s for s in specs}
        for action, vals in m.params.items():
            spec = actions.get(action)
            if spec is None:
                cols = ", ".join(f"'{action}.{p}'" for p in vals)
                report.append(Issue("error", f"column {cols}: no step {m.technique}.{action}."
                                    + (_near(action, actions) or " Steps of "
                                       f"{m.technique}: {', '.join(sorted(actions))}"),
                                    "measurements", m.row, m.id))
                continue
            for pname, value in vals.items():
                if pname not in spec.params:
                    report.append(Issue("error", f"column '{action}.{pname}': unknown "
                                        f"parameter of {spec.name}."
                                        + (_near(pname, spec.params) or " Parameters: "
                                           + ", ".join(spec.params)),
                                        "measurements", m.row, m.id))
                elif isinstance(value, str) and is_number_param(spec, pname):
                    report.append(Issue("error", f"column '{action}.{pname}': the value must "
                                        f"be a number, not '{value}'", "measurements", m.row, m.id))
        file_keys: dict[str, bool] = {"raw_file": False}
        for s in specs:
            for rf in s.data_files().values():
                file_keys[rf.key] = file_keys.get(rf.key, False) or rf.required
        for key in m.files:
            if key not in file_keys:
                report.append(Issue("warning", f"column '{key}': no {m.technique} step uses "
                                    "this file key", "measurements", m.row, m.id))
        if not m.active:
            continue
        templates = settings.file_templates(m.technique)
        for key, required in file_keys.items():
            has_path = key in m.files or key in templates or (key == "raw_file" and m.file)
            if not has_path:
                continue
            try:
                path = project.file_path(m, key, required=False)
            except UserError as e:
                report.append(Issue("error", e.message, "measurements", m.row, m.id))
                continue
            if path is None:
                if not required and key not in m.files:
                    continue  # optional file from a template: absence is normal
                level = "error" if required else "warning"
                report.append(Issue(level, f"file for '{key}' not found: "
                                    f"{project.file_path_text(m, key)}. Correct the path "
                                    "(column or template), or set 'active' to FALSE",
                                    "measurements", m.row, m.id))

    for tech, rows in other_tech.items():
        near = _near(tech, known_tech)
        where = f"row {rows[0]}" if len(rows) == 1 else f"rows {', '.join(map(str, rows))}"
        if near:   # probably a typing error
            report.append(Issue("error", f"unknown technique '{tech}'"
                                + ("" if len(rows) == 1 else f" ({where})") + f".{near}",
                                "measurements", rows[0] if len(rows) == 1 else None))
        else:
            report.append(Issue("warning", f"technique '{tech}' ({where}): no step uses it yet. "
                                "The package ignores these rows", "measurements"))

    # orphan records
    for path, rec in project.store.iter_records():
        if rec.kind == "measurement" and rec.id not in sheets.measurements:
            report.append(Issue("warning", f"orphan record {path.relative_to(project.root)} "
                                "(the measurement is not in the sheet)", None, None, rec.id))
        elif rec.kind == "material" and rec.id not in sheets.materials:
            report.append(Issue("warning", f"orphan record {path.relative_to(project.root)} "
                                "(the material is not in the sheet)", None, None, rec.id))
    return report
