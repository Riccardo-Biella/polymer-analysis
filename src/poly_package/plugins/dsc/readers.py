"""File readers of DSC: TA Instruments (TRIOS) text export.

The file contains one block for each step of the method (for example: heat, cool, heat).
Each block starts at a ``[step]`` line. Then come the step text (for example
``Ramp 10,00 °C/min to 120,00 °C``), the column names, the units and the data.
The reader returns one ``DSCData`` for each block.

The reader finds the columns by name: ``Time`` (min), ``Temperature`` (°C) and
``Heat Flow (Normalized)`` (mW/g). An empty cell becomes NaN. At the end of a method, the
instrument records the time without temperature and heat flow. ``dsc.import`` removes these rows.
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np

from poly_package.api import UserError, register_reader

from .data import DSCData

STEP_MARKER = "[step]"

#: field of DSCData -> (column name, unit) in the TA Instruments export
TA_COLUMNS = {"t": ("Time", "min"), "T": ("Temperature", "°C"),
              "H": ("Heat Flow (Normalized)", "mW/g")}


def split_steps(text: str, marker: str = STEP_MARKER) -> list[str]:
    """Divide a TA Instruments text into blocks. Each block starts at a ``marker`` line."""
    blocks, cur, started = [], [], False
    for line in text.splitlines():
        line = line.replace(",", ".")
        if line.startswith(marker):
            if started:
                blocks.append("\n".join(cur))
                cur = []
            started = True
        if started:
            cur.append(line)
    if started:
        blocks.append("\n".join(cur))
    return blocks


def read_text(path: Path) -> str:
    """Return the text of a file. Try UTF-8 first (TRIOS export), then cp1252."""
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _number(s: str) -> float:
    s = s.strip()
    return float(s) if s else np.nan


def read_block(block: str, path: Path, index: int) -> DSCData:
    """Read one ``[step]`` block: line 2 has the column names, line 3 the units."""
    lines = block.split("\n")
    if len(lines) < 4:
        raise UserError(f"{Path(path).name}: step {index} has no column names and units",
                        hint="Export the file from TRIOS with the column names and the units")
    names = [s.strip() for s in lines[2].split("\t")]
    units = [s.strip() for s in lines[3].split("\t")]
    cols = {}
    for field_name, (col, unit) in TA_COLUMNS.items():
        if col not in names:
            raise UserError(f"{Path(path).name}: step {index} has no column '{col}' "
                            f"(columns: {', '.join(n for n in names if n)})",
                            hint="Export Time, Temperature and Heat Flow (Normalized)")
        k = names.index(col)
        if k >= len(units) or units[k] != unit:
            found = units[k] if k < len(units) else "none"
            raise UserError(f"{Path(path).name}: column '{col}' has the unit '{found}', not '{unit}'",
                            hint=f"Export '{col}' in {unit}")
        cols[field_name] = k
    order = sorted(cols, key=cols.get)
    d = np.loadtxt(io.StringIO("\n".join(lines[4:])), dtype=float, ndmin=2, delimiter="\t",
                   usecols=[cols[f] for f in order], converters=_number)
    arrays = {f: d[:, i] for i, f in enumerate(order)}
    return DSCData(T=arrays["T"], H=arrays["H"], t=arrays["t"])


def read_tainstruments(path: Path) -> list[DSCData]:
    """Read a TA Instruments DSC file. Return one ``DSCData`` for each ``[step]`` block."""
    blocks = split_steps(read_text(path))
    if not blocks:
        raise UserError(f"{Path(path).name}: no '{STEP_MARKER}' line in the file",
                        hint="Export the file from TRIOS as text, with the step blocks")
    return [read_block(b, path, i) for i, b in enumerate(blocks)]


register_reader("tainstruments", "dsc", read_tainstruments)
