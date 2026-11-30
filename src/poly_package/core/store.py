"""The result store in the folder ``analysis/``.

Layout::

    analysis/<technique>/<action>[/<subdir>]/<id>__<version>.yaml    the record
    analysis/<technique>/<action>[/<subdir>]/<id>__<version>.npz     the arrays
    analysis/<technique>/<action>[/<subdir>]/<id>__<version>.files/  extra files (some steps only)
    analysis/<technique>/<action>[/<subdir>]/_index.csv              table of the records (generated)
    analysis/<technique>/<action>/AA_README.md                       help text of the step (generated)
    analysis/_trash/<date>/...                                       replaced results

Write procedure:

1. Write the new files with the suffix ``.tmp``.
2. Move the old files (if any) to the trash.
3. Rename the ``.npz`` file and the extra files. Rename the record last.

If the procedure stops before step 3 ends, the old result is in the trash and no record is
present. The next run calculates the result again.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
from pathlib import Path
from typing import Iterator, Optional

import numpy as np
import pandas as pd

from .errors import UserError
from .params import normalize
from .record import Record
from .result_types import Result, result_type

TRASH = "_trash"
SEP = "__"


def _ext(base: Path, ext: str) -> Path:
    """Add ``ext`` to ``base``. (``Path.with_suffix`` is not safe: ids can contain dots.)"""
    return base.with_name(base.name + ext)


class Store:
    """Read and write records and arrays in ``analysis_root``.
    Moves data between memory and disk.
    """

    def __init__(self, analysis_root: Path):
        self.root = Path(analysis_root)

    # -- paths ---------------------------------------------------------------

    def step_dir(self, step: str, subdir: Optional[str] = None) -> Path:
        technique, action = step.split(".")
        d = self.root / technique / action
        return d / subdir if subdir else d

    def base(self, step: str, id: str, version: str, subdir: Optional[str] = None) -> Path:
        return self.step_dir(step, subdir) / f"{id}{SEP}{version}"

    def record_path(self, step, id, version, subdir=None) -> Path:
        return _ext(self.base(step, id, version, subdir), ".yaml")

    def files_dir(self, step, id, version, subdir=None) -> Path:
        return _ext(self.base(step, id, version, subdir), ".files")

    # -- read ----------------------------------------------------------------

    def read(self, step: str, id: str, version: str,
             subdir: Optional[str] = None) -> Optional[Record]:
        """Return the record, or ``None`` if it does not exist."""
        p = self.record_path(step, id, version, subdir)
        return Record.read(p) if p.is_file() else None

    def load(self, record: Record, subdir: Optional[str] = None) -> Result:
        """Return the result of a record."""
        if not record.ok:
            raise UserError(f"The result of {record.step} (version {record.version}) failed: "
                            f"{record.error}", id=record.id)
        cls = result_type(record.outputs["type"])
        arrays = {}
        if record.outputs.get("arrays"):
            npz = self.step_dir(record.step, subdir or record.subdir) / record.outputs["arrays"]
            with np.load(npz, allow_pickle=False) as data:
                arrays = {k: data[k] for k in data.files}
        scalars = {k: v for k, v in record.outputs.items() if k not in ("type", "arrays")}
        return cls.unpack(arrays, scalars)

    def iter_records(self, step: Optional[str] = None) -> Iterator[tuple[Path, Record]]:
        """Give (path, record) for all records, or for all records of one step."""
        start = self.step_dir(step) if step else self.root
        if not start.is_dir():
            return
        for p in sorted(start.rglob(f"*{SEP}*.yaml")):
            rel = p.relative_to(self.root).parts
            if rel[0] == TRASH or any(part.endswith(".files") for part in rel[:-1]):
                continue
            try:
                yield p, Record.read(p)
            except Exception:  # a damaged file must not stop the listing
                continue

    # -- write ---------------------------------------------------------------

    def new_files_dir(self, step, id, version, subdir=None) -> Path:
        """Make and return an empty temporary folder for extra files of a step."""
        d = _ext(self.base(step, id, version, subdir), ".files.tmp")
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        return d

    def save(self, record: Record, result: Optional[Result],
             files_tmp: Optional[Path] = None) -> Path:
        """Write a record and its result. Move an older result with the same name to the trash."""
        base = self.base(record.step, record.id, record.version, record.subdir)
        base.parent.mkdir(parents=True, exist_ok=True)
        yaml_p, npz_p, files_p = (_ext(base, ".yaml"), _ext(base, ".npz"),
                                  _ext(base, ".files"))
        npz_tmp = _ext(base, ".npz.tmp")
        yaml_tmp = _ext(base, ".yaml.tmp")

        if result is not None:
            arrays, scalars = result.pack()
            with open(npz_tmp, "wb") as f:
                np.savez_compressed(f, **arrays)
            record.outputs = {"type": type(result).type_name, "arrays": npz_p.name,
                              **normalize(scalars)}
        yaml_tmp.write_text(record.to_yaml(), encoding="utf-8")

        old = [p for p in (yaml_p, npz_p, files_p) if p.exists()]
        if old:
            self.trash(old)
        if result is not None:
            os.replace(npz_tmp, npz_p)
        if files_tmp is not None and files_tmp.exists():
            os.replace(files_tmp, files_p)
        os.replace(yaml_tmp, yaml_p)
        return yaml_p

    # -- trash ---------------------------------------------------------------

    def trash(self, paths: list[Path]) -> None:
        """Move files or folders into ``_trash/<date>/`` (same relative path)."""
        day = _dt.date.today().isoformat()
        for p in paths:
            rel = p.relative_to(self.root)
            dest = self.root / TRASH / day / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            n = 1
            while dest.exists():
                dest = dest.with_name(f"{rel.stem}-{n}{rel.suffix}")
                n += 1
            shutil.move(str(p), str(dest))

    def remove_record(self, record_path: Path) -> None:
        """Move a record and its files to the trash."""
        base = record_path.with_name(record_path.name[:-len(".yaml")])
        self.trash([p for p in (record_path, _ext(base, ".npz"),
                                _ext(base, ".files")) if p.exists()])

    def empty_trash(self, older_than_days: int) -> list[Path]:
        """Delete the trash folders that are older than ``older_than_days``. Return them."""
        tdir = self.root / TRASH
        if not tdir.is_dir():
            return []
        limit = _dt.date.today() - _dt.timedelta(days=int(older_than_days))
        removed = []
        for d in sorted(tdir.iterdir()):
            try:
                day = _dt.date.fromisoformat(d.name)
            except ValueError:
                continue
            if day < limit:
                shutil.rmtree(d)
                removed.append(d)
        return removed

    # -- generated files ----------------------------------------------------

    def rebuild_index(self, step: str, subdir: Optional[str] = None) -> Optional[Path]:
        """Write ``_index.csv`` with one row for each record in the folder."""
        d = self.step_dir(step, subdir)
        if not d.is_dir():
            return None
        rows = []
        for p in sorted(d.glob(f"*{SEP}*.yaml")):
            try:
                r = Record.read(p)
            except Exception:
                continue
            rows.append(record_row(r))
        out = d / "_index.csv"
        if rows:
            pd.DataFrame(rows).to_csv(out, index=False)
        elif out.exists():
            out.unlink()
        return out

    def write_readme(self, spec) -> Path:
        """Write ``AA_README.md`` for a step, from its docstring."""
        from .analysis_steps import describe
        d = self.step_dir(spec.name)
        d.mkdir(parents=True, exist_ok=True)
        text = (f"# {spec.name}\n\n"
                "The package writes this file. Do not edit it.\n\n"
                "## Files\n\n"
                "- `<id>__<version>.yaml`: the record of one result.\n"
                "- `<id>__<version>.npz`: the arrays of the result.\n"
                "- `_index.csv`: a table of all records in this folder.\n\n"
                "## Step\n\n```\n" + describe(spec.name) + "\n```\n")
        p = d / "AA_README.md"
        p.write_text(text, encoding="utf-8")
        return p


def _cell(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    return v


def record_row(r: Record) -> dict:
    """Return one table row for a record. Parameters and outputs become columns."""
    row = {"id": r.id, "material": r.material, "version": r.version, "status": r.status,
           "created": r.created, "runtime_s": r.runtime_s, "fingerprint": r.fingerprint,
           "inputs": "; ".join(f"{k}={v.get('step')}@{v.get('version')}"
                               for k, v in (r.inputs or {}).items()),
           "error": r.error}
    for k, v in (r.params or {}).items():
        row[f"param.{k}"] = _cell(v.get("value"))
    for k, v in (r.outputs or {}).items():
        if k not in ("type", "arrays"):
            row[f"out.{k}"] = _cell(v)
    return row
