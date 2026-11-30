"""The runner: runs one analysis step on all its targets.

For each target (an active measurement, or a material for ``one_result_per="material"``):

1. Make the plan of the target (``plan_target``): resolve the parameters (see ``params.py``),
   find the inputs (upstream records, data files, material properties) and calculate the
   fingerprint.
2. If a record with the same fingerprint and ``status: ok`` exists, skip the target.
3. Load the inputs and run the step function. Write the result and the record.
   If the function fails, write a record with ``status: failed`` and the error.

After the loop, the runner writes ``_index.csv`` and adds one line to ``analysis/runs.jsonl``.

The runner does not run upstream steps. If an input is missing, the target gets the
status ``error`` and no record.

``status()`` uses the same ``plan_target`` with the call that the record keeps (``Call``).
Thus ``status()`` says "out of date" when the next run calculates the target again.
"""

from __future__ import annotations

import datetime as _dt
import inspect
import json
import shutil
import subprocess
import time
import traceback as _tb
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable, Optional

import pandas as pd

from .. import __version__
from . import params as P
from .analysis_steps import (AnalysisContext, AnalysisStep, DataFile, MaterialProperty,
                             check_inputs, get)
from .errors import InputMissing, StepError, UserError
from .fingerprint import fingerprint, sha1_file
from .params import Param
from .record import Record
from .sheets import SAFE_ID

if TYPE_CHECKING:
    from .project import Project

RUNS_FILE = "runs.jsonl"


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

@dataclass
class TargetOutcome:
    """The results of the analysis for one target.
    A target is a row of a sheet (a measurement or an average)

    ``status`` is ``computed``, ``skipped``, ``failed`` (the step function failed and a
    failed record exists) or ``error`` (the step did not start, no record).
    """

    target: str # The row
    status: str 
    message: str = ""
    runtime_s: Optional[float] = None
    fingerprint: Optional[str] = None # The hash of the result
    subdir: Optional[str] = None # The subdir where average lives (only for averages)


@dataclass
class RunReport:
    """The result of one ``proj.run`` call."""

    step: str
    version: str
    outcomes: list[TargetOutcome] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        """ How many results are computed, skipped, failed or errors"""
        c = {"computed": 0, "skipped": 0, "failed": 0, "error": 0}
        for o in self.outcomes:
            c[o.status] = c.get(o.status, 0) + 1
        return c

    @property
    def ok(self) -> bool:
        "False if there is an error on something fails"
        c = self.counts
        return c["failed"] == 0 and c["error"] == 0

    @property
    def table(self) -> pd.DataFrame:
        """One row per outcome, one column per field"""
        return pd.DataFrame([o.__dict__ for o in self.outcomes])

    # Show a summmarize version of the dataclass when called in python (eg. end of jupyter notebook)
    def __repr__(self) -> str:
        c = self.counts
        head = (f"{self.step} (version '{self.version}'): {c['computed']} computed, "
                f"{c['skipped']} skipped, {c['failed']} failed, {c['error']} not started")
        bad = [o for o in self.outcomes if o.status in ("failed", "error")]
        lines = [head] + [f"  {o.status:7s} {o.target}: {o.message}" for o in bad]
        return "\n".join(lines)


def print_progress(event: dict[str, Any]) -> None:
    """The default progress callback. It prints one line for each target."""
    kind = event["event"]
    if kind == "start":
        print(f"[{event['step']}] {event['n_targets']} target(s), version '{event['version']}'")
    elif kind in ("computed", "failed", "error"): #skip
        t = f" ({event['runtime_s']:.1f} s)" if event.get("runtime_s") is not None else ""
        msg = f": {event['message']}" if event.get("message") else ""
        print(f"  {kind:8s} {event['target']}{t}{msg}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def check_name(value: str, what: str) -> None:
    """Make sure that a version name or an id is safe for a file name."""
    if not value or not SAFE_ID.match(value) or "__" in value:
        raise StepError(f"{what} '{value}' is not valid",
                        hint="Use only letters, digits, '.', '-' and '_', and not '__'")


_GIT_CACHE: dict[str, Any] = {}


def code_info() -> dict[str, Any]:
    """
    Return the package version and, if available, the git commit of the package source.
    Track which version of the code produced certain results. 
    """
    if "info" in _GIT_CACHE:
        return dict(_GIT_CACHE["info"])
    info: dict[str, Any] = {"package": __version__}
    src = Path(__file__).resolve().parents[1]
    try:
        commit = subprocess.run(["git", "-C", str(src), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, timeout=10)
        if commit.returncode == 0:
            info["git"] = commit.stdout.strip()
            st = subprocess.run(["git", "-C", str(src), "status", "--porcelain", "--", str(src)],
                                capture_output=True, text=True, timeout=10)
            info["dirty"] = bool(st.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    _GIT_CACHE["info"] = info
    return dict(info)


def plugin_info(spec: AnalysisStep) -> dict[str, Any]:
    """Return the file and the SHA-1 of the plugin of a step. Return {} for a step of the core.

    A step that a notebook defines gets ``plugin: <notebook>``. The record keeps these values,
    so a result stays traceable when its plugin is outside the package or outside git.
    """
    module = getattr(spec.func, "__module__", "") or ""
    if module.startswith("poly_package.") and not module.startswith("poly_package.plugins."):
        return {}
    if module == "__main__":
        return {"plugin": "<notebook>"}
    try:
        path = Path(inspect.getfile(spec.func)).resolve()
    except (TypeError, OSError):
        return {"plugin": "<notebook>"}
    if not path.is_file():
        return {"plugin": "<notebook>"}
    package_root = Path(__file__).resolve().parents[1]
    shown = path.relative_to(package_root).as_posix() if path.is_relative_to(package_root) else str(path)
    return {"plugin": shown, "plugin_sha1": sha1_file(path)}


def _now() -> str:
    #Nicely formatted date-time text
    return _dt.datetime.now().replace(microsecond=0).isoformat()


# ---------------------------------------------------------------------------
# The plan of one target
# ---------------------------------------------------------------------------

@dataclass
class Call:
    """The arguments of one ``proj.run`` call that apply to one target.

    - ``set_name``: the saved parameter set (``params=``);
    - ``notebook``: the keyword arguments;
    - ``override``: the values of ``overrides`` for this target;
    - ``on``: the versions of the upstream inputs.

    The record keeps these values, so ``status()`` can make the same call again.
    """

    set_name: Optional[str] = None
    notebook: dict[str, Any] = field(default_factory=dict)
    override: dict[str, Any] = field(default_factory=dict)
    on: dict[str, str] = field(default_factory=dict)


@dataclass
class Plan:
    """What the runner does for one target now.

    ``inputs`` contains a ``Path`` for a data file, a value for a material property and a
    ``Record`` (or a list of records) for an upstream result. ``load_inputs`` loads the records.
    """

    params: dict[str, Param]
    fingerprint: str
    inputs: dict[str, Any]
    entries: dict[str, dict[str, Any]]
    raw: dict[str, dict[str, Any]]
    props: dict[str, dict[str, Any]]
    in_params: dict[str, dict[str, Any]]
    extras: dict[str, Any]
    subdir: Optional[str]


def plan_target(project: "Project", spec: AnalysisStep, target, call: Call) -> Plan:
    """Return the plan of one target: parameters, inputs and fingerprint.

    The parameter sources, from low to high priority: ``default``, ``project.yaml``,
    ``set:<name>``, ``notebook``, ``sheet`` (not for averages), ``override``.
    Raise ``UserError`` if a parameter or an input is missing.
    """
    is_material = spec.one_result_per == "material"
    layers = [("project.yaml", project.settings.step_values(spec.technique))]
    if call.set_name:
        layers.append((f"set:{call.set_name}",
                       project.settings.saved_set(spec.name, call.set_name)))
    layers.append(("notebook", call.notebook))
    if not is_material:
        layers.append(("sheet", target.params.get(spec.action, {})))
    layers.append(("override", call.override))
    resolved = P.resolve(spec, layers, id=target.id)
    values = P.values(resolved)

    gather_other = spec.extra.get("gather_inputs")  # the average: gather_members
    props: dict[str, dict[str, Any]] = {}
    in_params: dict[str, dict[str, Any]] = {}
    extras: dict[str, Any] = {}
    if gather_other is not None:
        inputs, fps, entries, raw, extras = gather_other(project, spec, target, values, call.on)
    else:
        inputs, fps, entries, raw, props, in_params = gather_inputs(project, spec, target, call.on)
    subdir = _subdir_value(values[spec.subdir_param]) if spec.subdir_param else None
    return Plan(params=resolved, fingerprint=fingerprint(spec.name, spec.code_version, values, fps),
                inputs=inputs, entries=entries, raw=raw, props=props, in_params=in_params,
                extras=extras, subdir=subdir)


def load_inputs(project: "Project", inputs: dict[str, Any]) -> dict[str, Any]:
    """Load the upstream records of a plan. Other inputs stay as they are."""
    out = {}
    for name, value in inputs.items():
        if isinstance(value, Record):
            value = project.store.load(value)
        elif isinstance(value, list) and value and all(isinstance(v, Record) for v in value):
            value = [project.store.load(v) for v in value]
        out[name] = value
    return out


def gather_inputs(project: "Project", spec: AnalysisStep, target, on: dict[str, str]):
    """Gather the inputs of one target.

    Each input source of the step becomes a Python object: a ``Path`` for a ``DataFile``,
    a value for a ``MaterialProperty``, a ``Record`` for an ``Upstream`` step
    (``load_inputs`` loads it).
    Return (inputs, fingerprints, input entries, data-file entries, property entries,
    input params).
    """
    inputs, fingerprints, entries, raw, props, in_params = {}, {}, {}, {}, {}, {}
    for name, src in spec.inputs.items():

        # The measurement input is a measurement raw file
        if isinstance(src, DataFile):
            path = project.file_path(target, src.key, required=src.required)
            if path is None:
                inputs[name] = None
                fingerprints[name] = None
                continue
            hash_digest = project.hash_cache.hash(path)
            inputs[name] = path
            fingerprints[name] = hash_digest
            raw[name] = {"key": src.key, "path": str(path), "sha1": hash_digest}

        # The input is a property of the material (a column of the materials sheet)
        elif isinstance(src, MaterialProperty):
            material = project.sheets.materials.get(target.material)
            value = material.properties.get(src.name) if material else None
            if value is None and src.required:
                raise InputMissing(
                    f"material '{target.material}' has no value for property '{src.name}'",
                    sheet="materials", row=material.row if material else None,
                    id=target.material,
                    hint=f"Step {spec.name} needs it. Add a column '{src.name}' and a value")
            if isinstance(value, str) and spec.wants_number(name):
                raise InputMissing(
                    f"material '{target.material}': property '{src.name}' must be a number, "
                    f"not '{value}'", sheet="materials", row=material.row, id=target.material,
                    hint=f"Correct the column '{src.name}' of the materials sheet")
            inputs[name] = value
            fingerprints[name] = P.normalize(value)
            props[name] = {"property": src.name, "value": P.normalize(value)}

        # The input
        else:
            version = on.get(name, src.version)
            rec = project.store.read(src.step, target.id, version)
            if rec is None or not rec.ok:
                if not src.required:
                    inputs[name] = None
                    fingerprints[name] = None
                    continue
                if rec is None:
                    raise InputMissing(
                        f"no {src.step} result (version '{version}')",
                        id=target.id, hint=f"Run proj.run('{src.step}'"
                        + (f", version='{version}'" if version != "main" else "") + ") first")
                raise InputMissing(f"the {src.step} result (version '{version}') failed: {rec.error}",
                                id=target.id, hint=f"Correct the problem and run {src.step} again")
            inputs[name] = rec
            fingerprints[name] = rec.fingerprint
            entries[name] = {"step": src.step, "version": version, "id": target.id,
                            "fingerprint": rec.fingerprint}
            in_params[name] = rec.param_values()
    return inputs, fingerprints, entries, raw, props, in_params


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def _as_list(only) -> Optional[list[str]]:
    if only is None:
        return None
    if isinstance(only, str):
        return [only]
    return list(only)


def run(project: "Project", step: str, *, version: str = "main", params: Optional[str] = None,
        overrides: Optional[dict[str, dict[str, Any]]] = None,
        on: Optional[dict[str, str]] = None, only: Optional[Iterable[str] | str] = None,
        force: bool = False, progress: Optional[Callable[[dict], None]] = print_progress,
        **kwargs) -> RunReport:
    """Run ``step`` on all its targets. See the module docstring and ``Project.run``."""
    spec = get(step)
    check_name(version, "Version name")
    on = dict(on or {})
    overrides = {str(k): dict(v) for k, v in (overrides or {}).items()}
    only_list = _as_list(only)
    progress = progress or (lambda e: None)
    settings = project.settings

    # Checks that apply to all targets: stop at once.
    check_inputs(spec)
    for name in on:
        if name not in spec.upstream_steps():
            raise StepError(f"on= names '{name}', but step {spec.name} has no such input",
                            hint=f"Inputs: {', '.join(spec.upstream_steps()) or 'none'}")
    for name, v in on.items():
        check_name(v, "Version name")
    P.check_names(spec, kwargs, "notebook")
    saved = settings.saved_set(spec.name, params) if params else {}
    P.check_names(spec, saved, f"set:{params}")
    for tid, vals in overrides.items():
        P.check_names(spec, vals, "override", id=tid)

    targets, report = _targets(project, spec, only_list)
    known = {t.id for t in targets}
    for tid in overrides:
        if tid not in known:
            raise StepError(f"overrides names '{tid}', but it is not a target of {spec.name}",
                            hint="Use the id of an active measurement (or of a material for averages)")

    report_obj = RunReport(step=spec.name, version=version, outcomes=report)
    progress({"event": "start", "step": spec.name, "version": version,
              "n_targets": len(targets)})
    code = {**code_info(), **plugin_info(spec)}
    subdirs: set[Optional[str]] = set()

    for target in targets:
        call = Call(set_name=params, notebook=kwargs, override=overrides.get(target.id, {}), on=on)
        out = _run_target(project, spec, target, version=version, call=call, force=force,
                          code=code)
        report_obj.outcomes.append(out)
        if out.status != "error":
            subdirs.add(out.subdir)
        progress({"event": out.status, "step": spec.name, "target": out.target,
                  "runtime_s": out.runtime_s, "message": out.message})

    for sd in subdirs or {None}:
        project.store.rebuild_index(spec.name, sd)
    project.store.write_readme(spec)
    project.hash_cache.save()
    _log_run(project, spec, version, params, kwargs, on, only_list, overrides, force,
             report_obj, code)
    progress({"event": "finish", "step": spec.name, "report": report_obj})
    return report_obj


def _targets(project: "Project", spec: AnalysisStep, only: Optional[list[str]]):
    """Return (targets, outcomes for names in ``only`` that are not targets)."""
    sheets = project.sheets
    outcomes: list[TargetOutcome] = []
    if spec.one_result_per == "measurement":
        pool = [m for m in sheets.measurements.values() if m.technique == spec.technique]
        if only is None:
            return [m for m in pool if m.active], outcomes
        chosen = []
        for name in only:
            hits = [m for m in pool if m.id == name or m.material == name]
            if not hits:
                outcomes.append(TargetOutcome(name, "error",
                                              f"no {spec.technique} measurement or material with this id"))
            for m in hits:
                if not m.active:
                    if m.id == name:
                        outcomes.append(TargetOutcome(m.id, "error", "measurement is not active"))
                    continue
                if m not in chosen:
                    chosen.append(m)
        return chosen, outcomes

    # per == "material": materials with at least one measurement of the technique
    with_meas = {m.material for m in sheets.measurements.values()
                 if m.technique == spec.technique}
    pool = [mat for mat in sheets.materials.values() if mat.id in with_meas]
    if only is None:
        return pool, outcomes
    chosen = []
    for name in only:
        hits = [mat for mat in pool if mat.id == name]
        if not hits:
            outcomes.append(TargetOutcome(name, "error",
                                          f"no material with {spec.technique} measurements"))
        chosen += [h for h in hits if h not in chosen]
    return chosen, outcomes


def _run_target(project, spec: AnalysisStep, target, *, version, call: Call, force,
                code) -> TargetOutcome:
    is_material = spec.one_result_per == "material"
    material_id = target.id if is_material else target.material
    try:
        plan = plan_target(project, spec, target, call)
    except UserError as e:
        return TargetOutcome(target.id, "error", e.short())
    except Exception as e:  # an error while gathering the inputs stops this target only
        return TargetOutcome(target.id, "error", f"{type(e).__name__}: {e}")

    fp, subdir = plan.fingerprint, plan.subdir
    existing = project.store.read(spec.name, target.id, version, subdir)
    if existing is not None and existing.ok and existing.fingerprint == fp and not force:
        return TargetOutcome(target.id, "skipped", "", None, fp, subdir)

    try:
        inputs = load_inputs(project, plan.inputs)
    except UserError as e:
        return TargetOutcome(target.id, "error", e.short())
    except Exception as e:  # a damaged result file stops this target only
        return TargetOutcome(target.id, "error", f"{type(e).__name__}: {e}")

    record = Record(step=spec.name, version=version, id=target.id,
                    kind=spec.one_result_per, material=material_id, status="ok", fingerprint=fp,
                    params=P.to_record(plan.params), param_set=call.set_name,
                    inputs=plan.entries, raw_files=plan.raw, properties=plan.props,
                    subdir=subdir, created=_now(),
                    code={"code_version": spec.code_version, **code}, **plan.extras)

    files_tmp = None
    call_kwargs = dict(inputs)
    call_kwargs.update(P.values(plan.params))
    if spec.wants_ctx:
        if spec.writes_files:
            files_tmp = project.store.new_files_dir(spec.name, target.id, version, subdir)
        call_kwargs["ctx"] = AnalysisContext(
            target=target.id, material=material_id, version=version,
            files_dir=files_tmp, input_params=plan.in_params)
    t0 = time.perf_counter()
    result = None
    try:
        result = spec.func(**call_kwargs)
        if not isinstance(result, spec.output):
            raise TypeError(f"step {spec.name} returned {type(result).__name__}, "
                            f"expected {spec.output.__name__}")
    except Exception as e:  # one failed target must not stop the batch
        record.status = "failed"
        record.error = e.short() if isinstance(e, UserError) else f"{type(e).__name__}: {e}"
        record.traceback = _tb.format_exc()
        result = None
        if files_tmp is not None and files_tmp.exists():
            shutil.rmtree(files_tmp, ignore_errors=True)
            files_tmp = None
    record.runtime_s = round(time.perf_counter() - t0, 3)
    project.store.save(record, result, files_tmp)
    status = "computed" if record.ok else "failed"
    return TargetOutcome(target.id, status, record.error or "", record.runtime_s, fp, subdir)


def _subdir_value(value: Any) -> str:
    """Return the sub-folder name for a step with ``subdir_param`` (the action of a step name)."""
    return str(value).split(".", 1)[-1]


def _log_run(project, spec, version, set_name, notebook, on, only, overrides, force,
             report: RunReport, code):
    line = {"time": _now(), "step": spec.name, "version": version, "set": set_name,
            "params": P.normalize(notebook), "on": on, "only": only,
            "overrides": P.normalize(overrides), "force": force,
            "counts": report.counts, "code": code}
    path = project.analysis_root / RUNS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(line, default=str) + "\n")
