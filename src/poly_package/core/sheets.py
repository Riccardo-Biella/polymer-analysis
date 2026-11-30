"""The project sheets: materials, measurements and figure sets.

The sheets come from ``project.xlsx`` or from the CSV files in the folder ``project/``
(``materials.csv``, ``measurements.csv``, ``figure_sets.csv``).
If the two sources are present, an error occurs.

The package only reads the sheets. It never writes them.
Excel rows start at 2 (row 1 is the header). The CSV line numbers are the same.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from .errors import InputMissing, SheetError

XLSX_FILE = "project.xlsx"
CSV_DIR = "project"
SHEET_NAMES = ("materials", "measurements", "figure_sets")

MATERIAL_REQUIRED = ("id", "label")
MEASUREMENT_REQUIRED = ("id", "material", "technique", "file", "active")
MEASUREMENT_OPTIONAL = ("source_name", "notes")
FIGURE_REQUIRED = ("figure", "material")

SAFE_ID = re.compile(r"^[A-Za-z0-9._-]+$")
_HEADER_UNIT = re.compile(r"^\s*(?P<name>[^\[]+?)\s*\[(?P<unit>[^\]]*)\]\s*$")
_TRUE = {"true", "1", "yes", "y"}
_FALSE = {"false", "0", "no", "n"}


@dataclass
class Issue:
    """One problem in the project. ``level`` is ``"error"`` or ``"warning"``."""

    level: str
    message: str
    sheet: str | None = None
    row: int | None = None
    id: str | None = None


@dataclass
class Material:
    """One row of the ``materials`` sheet."""

    id: str
    label: str
    aliases: list[str]
    properties: dict[str, Any]
    row: int


@dataclass
class Measurement:
    """One row of the ``measurements`` sheet.

    - ``files``: file columns of this row (for example ``mc_file``). They replace the templates.
    - ``params``: parameter columns, by action (``{"crs": {"FreqEnd": 2}}``).
    """

    id: str
    material: str
    technique: str
    file: str
    active: bool
    source_name: str
    notes: str
    files: dict[str, str]
    params: dict[str, dict[str, Any]]
    extra: dict[str, str]
    row: int

    def template_fields(self) -> dict[str, str]:
        """Return the fields that a file template can use."""
        return {"id": self.id, "source_name": self.source_name or self.id,
                "material": self.material}


@dataclass
class FigureRow:
    """One row of the ``figure_sets`` sheet."""

    figure: str
    material: str
    x_value: Any
    legend_label: str
    order: float | None
    row: int
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Sheets:
    """The contents of all sheets."""

    source: Path
    materials: dict[str, Material] = field(default_factory=dict)
    measurements: dict[str, Measurement] = field(default_factory=dict)
    figure_sets: list[FigureRow] = field(default_factory=list)
    units: dict[str, str] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    def measurements_of(self, material: str, technique: str | None = None,
                        active_only: bool = True) -> list[Measurement]:
        """Return the measurements of a material, in sheet order."""
        return [m for m in self.measurements.values()
                if m.material == material
                and (technique is None or m.technique == technique)
                and (m.active or not active_only)]


# ---------------------------------------------------------------------------
# Value parsing
# ---------------------------------------------------------------------------

def parse_value(text: str) -> Any:
    """Change the text of a cell into a Python value.

    The order is: empty -> None, bool, int, float, list (``[a, b]``), text.
    """
    s = str(text).strip()
    if s == "":
        return None
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [parse_value(p) for p in _split_top_level(inner)]
    return s


def _split_top_level(s: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in s:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


def parse_bool(text: str) -> bool | None:
    """Return True, False, or None if the text is not a valid boolean."""
    s = str(text).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return None


def split_header(header: str) -> tuple[str, str | None]:
    """Divide a header such as ``Mw [g/mol]`` into (``Mw``, ``g/mol``)."""
    m = _HEADER_UNIT.match(header)
    if m:
        return m.group("name").strip(), m.group("unit").strip()
    return header.strip(), None


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def _read_frames(root: Path) -> tuple[Path, dict[str, pd.DataFrame]]:
    xlsx = root / XLSX_FILE
    csv_dir = root / CSV_DIR
    has_csv = csv_dir.is_dir() and any((csv_dir / f"{n}.csv").is_file() for n in SHEET_NAMES)
    if xlsx.is_file() and has_csv:
        raise SheetError(f"Both {XLSX_FILE} and {CSV_DIR}/*.csv are in {root}",
                         hint="Keep only one of the two")
    opts = dict(dtype=str, keep_default_na=False)
    frames: dict[str, pd.DataFrame] = {}
    if xlsx.is_file():
        try:
            raw = pd.read_excel(xlsx, sheet_name=None, **opts)
        except PermissionError:
            raise SheetError(f"Cannot read {xlsx}", hint="Close the file in Excel and try again")
        for name, df in raw.items():
            frames[name.strip().lower()] = df
        source = xlsx
    elif has_csv:
        for name in SHEET_NAMES:
            f = csv_dir / f"{name}.csv"
            if f.is_file():
                frames[name] = pd.read_csv(f, encoding="utf-8-sig", **opts)
        source = csv_dir
    else:
        raise InputMissing(f"No {XLSX_FILE} and no {CSV_DIR}/*.csv in {root}",
                           hint="Copy templates/project.xlsx into the project folder")
    for name, df in frames.items():
        df.columns = [str(c).strip() for c in df.columns]
        frames[name] = df
    return source, frames


def _rows(df: pd.DataFrame):
    """Give (excel_row, row) for each row that is not empty."""
    for i, (_, r) in enumerate(df.iterrows()):
        values = {k: str(v).strip() for k, v in r.items()}
        if all(v == "" for v in values.values()):
            continue
        yield i + 2, values


def _require(df: pd.DataFrame, cols, sheet: str):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise SheetError(f"Column(s) {', '.join(missing)} missing", sheet=sheet,
                         hint=f"Necessary columns: {', '.join(cols)}")


def read_sheets(root: Path) -> Sheets:
    """Read the sheets of the project in folder ``root``."""
    source, frames = _read_frames(Path(root))
    sheets = Sheets(source=source)

    if "materials" not in frames:
        raise SheetError("Sheet 'materials' missing", hint=f"Add it to {source.name}")
    if "measurements" not in frames:
        raise SheetError("Sheet 'measurements' missing", hint=f"Add it to {source.name}")

    _read_materials(frames["materials"], sheets)
    _read_measurements(frames["measurements"], sheets)
    if "figure_sets" in frames:
        _read_figure_sets(frames["figure_sets"], sheets)
    return sheets


def _read_materials(df: pd.DataFrame, sheets: Sheets):
    _require(df, MATERIAL_REQUIRED, "materials")
    prop_cols = []
    for col in df.columns:
        if col in MATERIAL_REQUIRED or col == "aliases":
            continue
        name, unit = split_header(col)
        prop_cols.append((col, name))
        if unit:
            sheets.units[name] = unit
    for row, r in _rows(df):
        mid = r["id"]
        if not mid:
            sheets.issues.append(Issue("error", "Material without id. Fill in the id, or "
                                       "remove the row", "materials", row))
            continue
        if mid in sheets.materials:
            sheets.issues.append(Issue(
                "error", f"Material id '{mid}' occurs more than once "
                f"(first at row {sheets.materials[mid].row}). Give each material a different id",
                "materials", row, mid))
            continue
        aliases = [a.strip() for a in r.get("aliases", "").split(",") if a.strip()]
        props = {name: parse_value(r[col]) for col, name in prop_cols}
        sheets.materials[mid] = Material(id=mid, label=r["label"] or mid, aliases=aliases,
                                         properties=props, row=row)


def _read_measurements(df: pd.DataFrame, sheets: Sheets):
    _require(df, MEASUREMENT_REQUIRED, "measurements")
    for row, r in _rows(df):
        mid = r["id"]
        if not mid:
            sheets.issues.append(Issue("error", "Measurement without id. Fill in the id, or "
                                       "remove the row", "measurements", row))
            continue
        if mid in sheets.measurements:
            sheets.issues.append(Issue(
                "error", f"Measurement id '{mid}' occurs more than once "
                f"(first at row {sheets.measurements[mid].row}). Give each measurement a "
                "different id", "measurements", row, mid))
            continue
        active = parse_bool(r["active"])
        if active is None:
            sheets.issues.append(Issue(
                "error", f"'active' must be TRUE or FALSE, not '{r['active']}'. "
                "The measurement is not active", "measurements", row, mid))
            active = False
        files, params, extra = {}, {}, {}
        for col, val in r.items():
            if col in MEASUREMENT_REQUIRED or col in MEASUREMENT_OPTIONAL:
                continue
            if col.endswith("_file"):
                if val:
                    files[col] = val
            elif "." in col:
                action, pname = col.split(".", 1)
                value = parse_value(val)
                if value is not None:
                    params.setdefault(action, {})[pname] = value
            else:
                extra[col] = val
        sheets.measurements[mid] = Measurement(
            id=mid, material=r["material"], technique=r["technique"].strip().lower(),
            file=r["file"], active=active, source_name=r.get("source_name", ""),
            notes=r.get("notes", ""), files=files, params=params, extra=extra, row=row)


def _read_figure_sets(df: pd.DataFrame, sheets: Sheets):
    _require(df, FIGURE_REQUIRED, "figure_sets")
    for row, r in _rows(df):
        order = parse_value(r.get("order", ""))
        known = {"figure", "material", "x_value", "legend_label", "order"}
        extra = {k: parse_value(v) for k, v in r.items() if k not in known}
        sheets.figure_sets.append(FigureRow(
            figure=r["figure"], material=r["material"], x_value=parse_value(r.get("x_value", "")),
            legend_label=r.get("legend_label", ""),
            order=float(order) if isinstance(order, (int, float)) else None, row=row,
            extra=extra))
