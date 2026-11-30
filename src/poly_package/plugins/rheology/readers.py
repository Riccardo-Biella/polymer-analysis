"""File readers of rheology: RheoWin, TA Instruments and RepTate.

Each reader is registered by (format, kind). The import steps use the kinds ``mc``,
``tts_shift_factors`` and ``rawdata``. The readers clean the text in memory:
for RheoWin, decimal commas become points, and a ";" at the end of a line is removed.
"""

from __future__ import annotations

import re
from pathlib import Path

from poly_package.api import loadtxt_reader, register_reader

from .data import CRSData, MasterCurve, RawData, TRamp, TTSShiftFactors


def _clean_rheowin(text: str) -> str:
    lines = []
    for line in text.splitlines():
        line = line.replace(",", ".")
        if line.rstrip().endswith(";"):
            line = line.rstrip()[:-1]
        lines.append(line)
    return "\n".join(lines)


# RheoWin
register_reader("rheowin", "t_ramp", loadtxt_reader(
    encoding="utf-16-le", usecols=(1, 2, 3, 4), skiprows=6, delimiter=";", clean=_clean_rheowin,
    make=lambda d: TRamp(T=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2], delta=d[:, 3])))
register_reader("rheowin", "rawdata", loadtxt_reader(
    encoding="utf-16-le", usecols=(3, 4, 5, 9), skiprows=6, delimiter=";", clean=_clean_rheowin,
    make=lambda d: RawData(omega=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2], T=d[:, 3])))
register_reader("rheowin", "mc", loadtxt_reader(
    encoding="utf-16-le", usecols=(1, 2, 3), skiprows=5, delimiter=";", clean=_clean_rheowin,
    make=lambda d: MasterCurve(omega=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2])))
register_reader("rheowin", "crs", loadtxt_reader(
    encoding="utf-16-le", usecols=(1, 2), skiprows=6, delimiter=";", clean=_clean_rheowin,
    make=lambda d: CRSData(lambda_=d[:, 0], H=d[:, 1])))

# TA Instruments
register_reader("tainstruments", "rawdata", loadtxt_reader(
    encoding="utf-8", usecols=(0, 1, 3, 6), skiprows=3, delimiter=";",
    make=lambda d: RawData(omega=d[:, 2], G_prime=d[:, 0], G_double_prime=d[:, 1], T=d[:, 3])))

# RepTate
register_reader("reptate", "rawdata_sanitized", loadtxt_reader(
    encoding="utf-8", usecols=(0, 1, 2, 3), skiprows=1, delimiter="\t",
    make=lambda d: RawData(omega=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2], T=d[:, 3])))
register_reader("reptate", "mc", loadtxt_reader(
    encoding="utf-8", usecols=(0, 1, 2), skiprows=4, delimiter="\t",
    make=lambda d: MasterCurve(omega=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2])))
register_reader("reptate", "tts_shift_factors", loadtxt_reader(
    encoding="cp1252", usecols=(0, 1, 2), skiprows=3, delimiter=None,
    make=lambda d: TTSShiftFactors(T=d[:, 0], aT=d[:, 1], bT=d[:, 2])))


def temperature_from_name(path: str | Path) -> float | None:
    """Find a temperature in a file name (``…_T145``) or in the first line (``T=145``)."""
    m = re.search(r"[tT](\d+\.?\d*)", Path(path).name)
    if m:
        return float(m.group(1))
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            m = re.search(r"[tT]=(\d+\.?\d*)", f.readline())
            if m:
                return float(m.group(1))
    except OSError:
        pass
    return None
