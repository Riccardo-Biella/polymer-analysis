"""The average step: one result for each material.

The average step exists for each technique: ``<technique>.average``. The package registers it
when it registers the first step of a technique. A plugin does not register it.
Use it with ``proj.average(step)``. The calculation is ``result_types.average``.

Parameters of the step:

- ``of``: the step to average (for example ``"rheology.crs"``). It must have one result per measurement.
- ``of_version``: the version of the results to average.
- ``log``: if True, average log10 of the values (geometric mean, deviation in decades).
- ``n_points``: the number of points of the common grid.
- ``allow_mixed``: if True, accept members with different parameter values.
  (Values from the sheet and from ``overrides`` can always be different.)

Members are the active measurements of the material with an ``ok`` result.
The record lists the excluded measurements and the reason for each.
The record also contains ``history``: the parameters of all upstream steps.

The results go into ``analysis/<technique>/average/<action of 'of'>/``.
"""

from __future__ import annotations

from typing import Any

from .analysis_steps import REGISTRY, AnalysisStep, get, register_analysis_step
from .errors import InputMissing, StepError
from .result_types import Result
from .result_types import average as average_results

#: Parameter sources that can be different between members without an error.
MEMBER_SPECIFIC_SOURCES = ("sheet", "override")


def average_members(members: list[Result], *, of: str, of_version: str = "main",
                    log: bool = False, n_points: int = 100, allow_mixed: bool = False) -> Result:
    """Average the results of one step over the measurements of a material.

    The x grid covers only the range that all members have (the overlap).
    The standard deviation uses ddof=1.
    """
    return average_results(members, log=log, n_points=n_points)


def _comparable(record) -> dict[str, Any]:
    """Return the parameter values that must be equal for all members.

    Values from the sheet and from ``overrides`` can be different.
    Older records can also contain values estimated from the data of each member
    (source ``estimated (...)``). These can also be different.
    """
    return {k: v.get("value") for k, v in record.params.items()
            if v.get("from") not in MEMBER_SPECIFIC_SOURCES
            and not str(v.get("from", "")).startswith("estimated")}


def _history(project, record, out: dict[str, Any], files: dict[str, list[str]]) -> None:
    """Add the parameters of ``record`` and of all its upstream records to ``out``."""
    out.setdefault(record.step, {k: v.get("value") for k, v in record.params.items()})
    for entry in (record.raw_files or {}).values():
        files.setdefault(record.step, []).append(entry["path"])
    for entry in (record.inputs or {}).values():
        up = project.store.read(entry["step"], entry.get("id", record.id), entry["version"])
        if up is not None:
            _history(project, up, out, files)


def gather_members(project, spec: AnalysisStep, material, values: dict[str, Any], on):
    """Gather the member results of a material. Return the inputs for the runner.

    The runner calls this function in place of ``gather_inputs`` (``extra["gather_inputs"]``).
    """
    of, of_version = values["of"], values["of_version"]
    of_spec = get(of)
    if of_spec.one_result_per != "measurement":
        raise StepError(f"'{of}' has no results per measurement", id=material.id)
    if of_spec.technique != spec.technique:
        raise StepError(f"{spec.name} cannot average '{of}' (other technique)", id=material.id,
                        hint=f"Use {of_spec.technique}.average")

    members, records, excluded = [], [], {}
    for m in project.sheets.measurements_of(material.id, spec.technique, active_only=False):
        if not m.active:
            excluded[m.id] = m.notes or "active = FALSE"
            continue
        rec = project.store.read(of, m.id, of_version)
        if rec is None:
            excluded[m.id] = f"no {of} result (version '{of_version}')"
        elif not rec.ok:
            excluded[m.id] = f"{of} failed: {rec.error}"
        else:
            members.append(m.id)
            records.append(rec)
    if not records:
        raise InputMissing(f"no {of} results (version '{of_version}') for the active "
                           "measurements of this material", id=material.id,
                           hint=f"Run proj.run('{of}') first")

    ref = _comparable(records[0])
    # a parameter with a member-specific value in one member is not compared in any member
    free = {k for rec in records for k in rec.params if k not in _comparable(rec)}
    mixed: dict[str, dict[str, Any]] = {}
    for mid, rec in zip(members[1:], records[1:]):
        cur = _comparable(rec)
        for k in sorted((set(ref) | set(cur)) - free):
            if ref.get(k) != cur.get(k):
                mixed.setdefault(k, {members[0]: ref.get(k)})[mid] = cur.get(k)
    if mixed and not values["allow_mixed"]:
        diff = "; ".join(f"{k}: " + ", ".join(f"{i}={v!r}" for i, v in d.items())
                         for k, d in mixed.items())
        raise StepError(f"the members were made with different parameters ({diff})",
                        id=material.id, hint="Make the parameters equal, or use allow_mixed=True")

    history: dict[str, Any] = {}
    files: dict[str, list[str]] = {}
    for rec in records:
        _history(project, rec, history, files)
    for step, paths in files.items():
        history.setdefault(step, {})["files"] = paths

    inputs = {"members": records}             # the runner loads them (load_inputs)
    fps = {mid: r.fingerprint for mid, r in zip(members, records)}
    entries = {mid: {"step": of, "version": of_version, "id": mid, "fingerprint": r.fingerprint}
               for mid, r in zip(members, records)}
    extras = {"members": members, "excluded": excluded or None, "history": history,
              "mixed": mixed or None}
    return inputs, fps, entries, {}, extras


def make_average_step(technique: str) -> AnalysisStep:
    """Register ``<technique>.average`` and return it. ``@analysis_step`` calls it."""
    name = f"{technique}.average"
    if name in REGISTRY:
        return REGISTRY[name]
    from .analysis_steps import REQUIRED
    spec = AnalysisStep(
        name=name, technique=technique, action="average", func=average_members, code_version=1,
        inputs={}, output=Result, one_result_per="material",
        params={"of": REQUIRED, "of_version": "main", "log": False, "n_points": 100,
                "allow_mixed": False},
        doc=__doc__.strip(), wants_ctx=False, writes_files=False, subdir_param="of",
        extra={"gather_inputs": gather_members})
    return register_analysis_step(spec)
