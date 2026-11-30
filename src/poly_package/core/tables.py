"""Tables for inspection: status, results, versions and run history.

All functions read the records directly. They do not use ``_index.csv``.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Optional

import pandas as pd

from .analysis_steps import REGISTRY, _load_plugins, get
from .errors import UserError
from .fingerprint import canonical_json
from .record import Record
from .runner import Call, Plan, plan_target
from .result_types import Result, result_type
from .store import record_row

if TYPE_CHECKING:
    from .project import Project


#: The parameter sources that are files. ``status()`` reads them again. The record keeps the
#: values of all other sources (``notebook``, ``override``, sources of old records).
FILE_SOURCES = ("default", "project.yaml", "sheet")


def record_call(spec, record: Record) -> Call:
    """Return the ``proj.run`` call that made ``record`` (see ``runner.Call``)."""
    set_name = record.param_set
    notebook, override = {}, {}
    for name, p in (record.params or {}).items():
        src = str(p.get("from", ""))
        if src.startswith("set:"):
            set_name = set_name or src[4:]
        elif name not in spec.params or src in FILE_SOURCES:
            continue
        elif src == "notebook":
            notebook[name] = p.get("value")
        else:  # override, or a source of an old record: keep the value
            override[name] = p.get("value")
    on = ({k: e["version"] for k, e in (record.inputs or {}).items()}
          if record.kind == "measurement" else {})
    return Call(set_name=set_name, notebook=notebook, override=override, on=on)


def _target(project: "Project", record: Record):
    """Return the sheet row of the target of ``record`` (``None`` if it is not in the sheets)."""
    if record.kind == "measurement":
        return project.sheets.measurements.get(record.id)
    return project.sheets.materials.get(record.id)


def _same(a, b) -> bool:
    """True if two values give the same fingerprint (for example, 3 and 3.0 are different)."""
    return canonical_json(a) == canonical_json(b)


def _differences(spec, record: Record, plan: Plan) -> list[str]:
    """Return the differences between a record and the plan of its target now."""
    out = []
    if record.code.get("code_version") != spec.code_version:
        out.append(f"code version {record.code.get('code_version')} -> {spec.code_version}")
    old, new = record.params or {}, plan.params
    for name in list(old) + [n for n in new if n not in old]:
        if name not in new:
            out.append(f"parameter {name} is not a parameter of {spec.name} any more")
        elif name not in old:
            out.append(f"new parameter {name} = {new[name].value!r} ({new[name].source})")
        elif not _same(old[name].get("value"), new[name].value):
            out.append(f"parameter {name}: {old[name].get('value')!r} ({old[name].get('from')}) "
                       f"-> {new[name].value!r} ({new[name].source})")
    if record.members is not None and sorted(record.members) != sorted(plan.extras.get("members", [])):
        out.append(f"members changed ({record.members} -> {plan.extras.get('members')})")
    for name in sorted(set(record.inputs or {}) | set(plan.entries)):
        a, b = (record.inputs or {}).get(name), plan.entries.get(name)
        if a and b and a.get("fingerprint") != b["fingerprint"]:
            out.append(f"input {name} ({b['step']}@{b['version']}) changed")
        elif a and not b and record.members is None:
            out.append(f"input {name} ({a['step']}@{a['version']}) is missing")
        elif b and not a and record.members is None:
            out.append(f"new input {name} ({b['step']}@{b['version']})")
    for name in sorted(set(record.raw_files or {}) | set(plan.raw)):
        a, b = (record.raw_files or {}).get(name), plan.raw.get(name)
        if a and b and a.get("sha1") != b["sha1"]:
            out.append(f"file {b['key']} changed ({b['path']})")
        elif a and not b:
            out.append(f"file {a['key']} is missing")
        elif b and not a:
            out.append(f"new file {b['key']} ({b['path']})")
    for name in sorted(set(record.properties or {}) | set(plan.props)):
        a, b = (record.properties or {}).get(name, {}), plan.props.get(name, {})
        if not _same(a.get("value"), b.get("value")):
            prop = a.get("property") or b.get("property")
            out.append(f"property {prop} changed ({a.get('value')!r} -> {b.get('value')!r})")
    return out


def explain(project: "Project", record: Record, memo: Optional[dict] = None) -> list[str]:
    """Return the reasons why a record is out of date. An empty list means up to date.

    The function makes the call of the record again (``record_call``, ``plan_target``) and
    compares the fingerprints. Thus it agrees with the next run. It also reports an upstream
    record that is out of date. A record that a converter made (``code.legacy_dump``) has no
    call: the function checks only its code version and its inputs.
    ``memo`` keeps the reasons of records that the function already examined.
    """
    memo = {} if memo is None else memo
    key = (record.step, record.id, record.version, record.subdir)
    if key in memo:
        return memo[key]
    memo[key] = reasons = []
    spec = REGISTRY.get(record.step)
    if spec is None:
        reasons.append(f"step {record.step} is not registered")
        return reasons
    if "legacy_dump" in (record.code or {}):
        if record.code.get("code_version") != spec.code_version:
            reasons.append(f"code version {record.code.get('code_version')} -> {spec.code_version}")
    else:
        target = _target(project, record)
        if target is None:
            reasons.append(f"{record.id} is not in the {record.kind}s sheet")
            return reasons
        try:
            plan = plan_target(project, spec, target, record_call(spec, record))
        except UserError as e:
            reasons.append(e.short())
            return reasons
        except Exception as e:  # noqa: BLE001 - report it as a reason, as the runner does
            reasons.append(f"{type(e).__name__}: {e}")
            return reasons
        if plan.fingerprint != record.fingerprint:
            reasons += _differences(spec, record, plan) or ["fingerprint changed"]
    for name, entry in (record.inputs or {}).items():
        up = project.store.read(entry["step"], entry.get("id", record.id), entry["version"])
        if up is None:
            if "legacy_dump" in (record.code or {}):
                reasons.append(f"input {name} ({entry['step']}@{entry['version']}) is missing")
        elif up.fingerprint != entry.get("fingerprint"):
            if "legacy_dump" in (record.code or {}):
                reasons.append(f"input {name} ({entry['step']}@{entry['version']}) changed")
        elif explain(project, up, memo):
            reasons.append(f"input {name} ({entry['step']}@{entry['version']}) is out of date")
    return reasons


def state(project: "Project", record: Optional[Record], memo: Optional[dict] = None) -> str:
    """Return ``missing``, ``failed``, ``out of date`` or ``ok``."""
    if record is None:
        return "missing"
    if not record.ok:
        return "failed"
    return "out of date" if explain(project, record, memo) else "ok"


def status(project: "Project", step: Optional[str] = None, version: str = "main") -> pd.DataFrame:
    """Return a table: one row for each target, one column for each step."""
    _load_plugins()
    sheets = project.sheets
    if step:
        specs = [get(step)]
    else:  # only the steps that have at least one record
        names = {p.relative_to(project.analysis_root).parts[:2]
                 for p, _ in project.store.iter_records()}
        specs = sorted((s for s in REGISTRY.values() if (s.technique, s.action) in names),
                       key=lambda s: s.name)
    cells: dict[tuple[str, str], str] = {}
    memo: dict = {}
    for spec in specs:
        if spec.one_result_per == "measurement":
            for m in sheets.measurements.values():
                if m.technique != spec.technique or not m.active:
                    continue
                rec = project.store.read(spec.name, m.id, version)
                cells[(m.id, spec.name)] = state(project, rec, memo)
        else:
            for _, rec in project.store.iter_records(spec.name):
                if rec.version == version:
                    cells[(rec.id, f"{spec.name}/{rec.subdir}")] = state(project, rec, memo)
    if not cells:
        return pd.DataFrame()
    s = pd.Series(cells)
    table = s.unstack()
    table.index.name = "id"
    return table.fillna("")


def results(project: "Project", step: str, material: Optional[str] = None,
            version: Optional[str] = None) -> pd.DataFrame:
    """Return one row for each record of ``step``. Parameters and outputs are columns."""
    rows = []
    for _, rec in project.store.iter_records(step):
        if version is not None and rec.version != version:
            continue
        if material is not None and rec.material != material:
            continue
        row = record_row(rec)
        if rec.subdir:
            row["of"] = rec.subdir
        rows.append(row)
    return pd.DataFrame(rows)


def versions(project: "Project") -> pd.DataFrame:
    """Return one row for each (step, version): counts, last date and downstream use."""
    stats: dict[tuple[str, str], dict] = {}
    used: dict[tuple[str, str], int] = {}
    for _, rec in project.store.iter_records():
        key = (rec.step + (f"/{rec.subdir}" if rec.subdir else ""), rec.version)
        st = stats.setdefault(key, {"ok": 0, "failed": 0, "last": ""})
        st["ok" if rec.ok else "failed"] += 1
        st["last"] = max(st["last"], rec.created or "")
        for entry in (rec.inputs or {}).values():
            k = (entry["step"], entry["version"])
            used[k] = used.get(k, 0) + 1
    rows = [{"step": k[0], "version": k[1], **v, "used_by": used.get(k, 0)}
            for k, v in sorted(stats.items())]
    return pd.DataFrame(rows)


def history(project: "Project") -> pd.DataFrame:
    """Return ``analysis/runs.jsonl`` as a table."""
    path = project.analysis_root / "runs.jsonl"
    if not path.is_file():
        return pd.DataFrame()
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            c = d.pop("counts", {})
            d.update({f"n_{k}": v for k, v in c.items()})
            rows.append(d)
    return pd.DataFrame(rows)


def _numbers(rec) -> dict:
    """Return the named numbers of a record (``Result.numbers`` of its result type)."""
    o = rec.outputs or {}
    try:
        cls = result_type(o.get("type", ""))
    except KeyError:
        cls = Result
    return cls.numbers(o)


def table(project: "Project", step: str, version: str = "main", per: str = "measurement",
          materials: Optional[list[str]] = None) -> pd.DataFrame:
    """Return the numbers of the results of a step (fit parameters, plateau values, WLF, …).

    - ``per="measurement"``: one row for each measurement with an ``ok`` record.
    - ``per="material"``: one row for each material, from its active measurements:
      ``<name>_mean``, ``<name>_std`` (ddof=1) and ``n``.

    ``attrs["poly_sources"]`` lists the records. ``plot_sweep`` and ``save_fig`` use it.
    """
    if per not in ("measurement", "material"):
        raise ValueError("per must be 'measurement' or 'material'")
    project.refresh()
    sheets = project.sheets
    rows, sources = [], []
    for _, rec in project.store.iter_records(step):
        if rec.version != version or not rec.ok or rec.kind != "measurement":
            continue
        meas = sheets.measurements.get(rec.id)
        if meas is None or (materials is not None and rec.material not in materials):
            continue
        rows.append({"id": rec.id, "material": rec.material, "active": meas.active,
                     **_numbers(rec)})
        if meas.active:
            sources.append({"step": rec.step, "id": rec.id, "version": rec.version,
                            "fingerprint": rec.fingerprint})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    if per == "measurement":
        df = df.set_index("id")
    else:
        act = df[df["active"]].drop(columns=["id", "active"])
        num = act.select_dtypes("number").columns
        g = act.groupby("material", sort=False)[list(num)]
        mean, std, n = g.mean(), g.std(ddof=1), g.size()
        df = pd.concat([mean.add_suffix("_mean"), std.add_suffix("_std")], axis=1)
        df = df[[c for k in num for c in (f"{k}_mean", f"{k}_std")]]
        df["n"] = n
        order = [m for m in sheets.materials if m in df.index]
        df = df.loc[order]
    df.attrs["poly_sources"] = sources
    return df
