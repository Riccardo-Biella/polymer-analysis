"""Suggested rows for the measurements sheet.

``Project.suggest_measurements()`` finds the data files in ``data_root`` that no measurement uses.
It makes one suggested row for each new run and writes the rows to ``suggested_measurements.xlsx``.
The package does not change the sheets: copy the rows that you want into the measurements sheet.

Procedure:

1. Find all files in ``data_root``. Ignore hidden files, Excel lock files and folders that start
   with ``_`` or ``.`` (for example ``_archive``).
2. Ignore the files that a measurement of the sheet uses (column or template).
3. Compare each file with the file templates of ``project.yaml`` (for example
   ``rheology/mc/{source_name}.tts``). The files of one run (``.tts`` and ``.ttsf``) give one row.
4. A file that agrees with no template gives a row with the ``file`` column. The technique is the
   name of a folder in the path (for example ``dsc/``), if a technique has that name.
5. Find the material: the material id or alias that is the longest start of the run name.
   The comparison ignores upper and lower case and all characters that are not letters or digits.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import pandas as pd

from .errors import SheetError, UserError
from .sheets import SAFE_ID

if TYPE_CHECKING:
    from .project import Project

SUGGEST_FILE = "suggested_measurements.xlsx"
COLUMNS = ["id", "material", "technique", "source_name", "file", "active", "notes"]
_FIELD = re.compile(r"\{(id|source_name|material)\}")


@dataclass
class _Run:
    technique: str
    fields: dict[str, str]
    files: list[str] = field(default_factory=list)
    file_column: str = ""


def _template_regex(template: str) -> re.Pattern:
    """Return a regular expression for a file template. ``{x}`` matches one path part."""
    out, seen, pos = [], set(), 0
    for m in _FIELD.finditer(template):
        out.append(re.escape(template[pos:m.start()]))
        name = m.group(1)
        out.append(f"(?P={name})" if name in seen else f"(?P<{name}>[^/]+?)")
        seen.add(name)
        pos = m.end()
    out.append(re.escape(template[pos:]))
    return re.compile("".join(out))


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _safe_id(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    s = re.sub(r"_{2,}", "_", s)
    return s or "run"


def _data_files(root: Path) -> list[str]:
    """Return the paths of the data files, relative to ``root``, with forward slashes."""
    out = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part.startswith((".", "_")) for part in rel.parts[:-1]):
            continue
        if rel.name.startswith((".", "~$")):
            continue
        out.append(rel.as_posix())
    return out


def _used_files(project: "Project") -> set[Path]:
    """Return the resolved paths of all files that the measurements of the sheet use."""
    used: set[Path] = set()
    settings = project.settings
    for m in project.sheets.measurements.values():
        keys = set(settings.file_templates(m.technique)) | set(m.files)
        if m.file:
            keys.add("raw_file")
        for key in keys:
            try:
                rel = project._relative_path(m, key)
            except UserError:
                continue
            if rel:
                p = Path(rel)
                used.add((p if p.is_absolute() else settings.data_root / p).resolve())
    return used


def _material_for(name: str, candidates: list[tuple[str, str]]) -> tuple[str, str]:
    """Return (material id, note) for a run name. ``candidates`` is a list of (key, material id)."""
    target = _norm(name)
    if not target:
        return "", "no material found"
    for test, how in ((str.startswith, "start"), (str.__contains__, "part")):
        hits = [(len(_norm(k)), k, mat) for k, mat in candidates if _norm(k) and test(target, _norm(k))]
        if not hits:
            continue
        best = max(h[0] for h in hits)
        top = {(k, mat) for n, k, mat in hits if n == best}
        mats = sorted({mat for _, mat in top})
        if len(mats) > 1:
            return "", f"more than one material agrees ({', '.join(mats)})"
        key = sorted(k for k, _ in top)[0]
        note = f"material from '{key}'" + ("" if how == "start" else " (part of the name)")
        return mats[0], note
    return "", "no material found"


def suggest(project: "Project", *, write: bool = True,
            path: Optional[str | Path] = None) -> pd.DataFrame:
    """Return the suggested rows. If ``write`` is True and there are rows, write the file.

    The default file is ``suggested_measurements.xlsx`` in the project folder.
    """
    from .analysis_steps import REGISTRY, _load_plugins
    _load_plugins()
    settings, sheets = project.settings, project.sheets
    root = settings.data_root
    if not root.is_dir():
        raise UserError(f"data_root {root} does not exist", sheet="project.yaml",
                        hint="Set data_root in project.yaml to the folder with the instrument files")

    used = _used_files(project)
    own = [project.root / d for d in ("project", "analysis", "figures", "notebooks", "plugins")]
    own_files = {project.root / f for f in ("project.yaml", "project.xlsx", SUGGEST_FILE)}

    def is_own(p: Path) -> bool:
        return p in own_files or any(p.is_relative_to(d) for d in own)

    files = [f for f in _data_files(root)
             if (root / f).resolve() not in used and not is_own((root / f).resolve())]

    # 1. Files that agree with a template: one run for each (technique, fields).
    runs: dict[tuple, _Run] = {}
    matched: set[str] = set()
    for tech, block in settings.techniques.items():
        for key, tmpl in settings.file_templates(tech).items():
            rx = _template_regex(str(tmpl).replace("\\", "/"))
            for f in files:
                m = rx.fullmatch(f)
                if m is None:
                    continue
                fields = m.groupdict()
                k = (tech, tuple(sorted(fields.items())))
                runs.setdefault(k, _Run(tech, fields)).files.append(f)
                matched.add(f)

    # 2. The other files: one run for each file.
    techniques = sorted({s.technique for s in REGISTRY.values()} | set(settings.techniques))
    for f in files:
        if f in matched:
            continue
        parts = [p.lower() for p in Path(f).parts[:-1]]
        tech = next((t for t in techniques if t.lower() in parts), "")
        runs[("", f)] = _Run(tech, {}, [f], file_column=f)

    # 3. Rows.
    candidates = [(mat.id, mat.id) for mat in sheets.materials.values()]
    candidates += [(a, mat.id) for mat in sheets.materials.values() for a in mat.aliases]
    # The name of a run in the templates: source_name, or the id without a source_name.
    known_names = {(m.technique, m.source_name or m.id) for m in sheets.measurements.values()}
    taken = set(sheets.measurements)
    rows = []
    for run in runs.values():
        name = (run.fields.get("id") or run.fields.get("source_name")
                or Path(run.file_column).stem)
        if not name or (run.technique, name) in known_names:
            continue  # the sheet has this run, but its files are not at the template path
        notes = []
        material = run.fields.get("material", "")
        if material and material not in sheets.materials:
            notes.append(f"unknown material '{material}'")
        elif not material:
            material, note = _material_for(name, candidates)
            notes.append(note)
        if not run.technique:
            notes.append("no technique found: fill in the technique")
        if run.file_column and run.technique in settings.techniques \
                and settings.file_templates(run.technique):
            notes.append("the file agrees with no template of project.yaml")
        rid = run.fields.get("id") or _safe_id(name)
        if not SAFE_ID.match(rid) or "__" in rid:
            rid = _safe_id(rid)
            notes.append("id changed: the name is not safe for a file name")
        if rid in taken and run.technique:
            rid = f"{rid}-{run.technique.upper()}"   # the same name for two techniques
        base, n = rid, 2
        while rid in taken:
            rid, n = f"{base}-{n}", n + 1
        taken.add(rid)
        source = run.fields.get("source_name", "")
        notes.append("files: " + ", ".join(sorted(run.files)))
        rows.append({"id": rid, "material": material, "technique": run.technique,
                     "source_name": source, "file": run.file_column, "active": "TRUE",
                     "notes": "; ".join(notes)})

    table = pd.DataFrame(rows, columns=COLUMNS)
    if not table.empty:
        table = table.sort_values(["technique", "material", "id"]).reset_index(drop=True)
    if write and not table.empty:
        out = Path(path) if path is not None else project.root / SUGGEST_FILE
        try:
            with pd.ExcelWriter(out, engine="openpyxl") as xw:
                table.to_excel(xw, sheet_name="measurements", index=False)
        except PermissionError:
            raise SheetError(f"Cannot write {out}", hint="Close the file in Excel and try again")
    return table
