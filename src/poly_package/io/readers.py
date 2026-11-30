"""File readers: the registry and the generic reader for text tables.

A reader is a function ``func(path) -> CurveSet`` (or a list of curve sets).
A plugin registers its readers by format and kind::

    register_reader("reptate", "mc", loadtxt_reader(encoding="utf-8", usecols=(0, 1, 2),
                    skiprows=4, delimiter="\\t", make=lambda d: MasterCurve(...)))

An import step then calls ``read(path, fmt, kind)``. The format comes from a parameter of the
step, for example ``mc_format``. Format names are not case sensitive.
The readers do not write files. They clean the text in memory if necessary (``clean=``).
"""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from ..core.errors import UserError
from ..core.registry import register

READERS: dict[tuple[str, str], Callable[[Path], Any]] = {}


def register_reader(fmt: str, kind: str, func: Callable[[Path], Any]) -> Callable[[Path], Any]:
    """Register ``func`` as the reader of files of format ``fmt`` that give ``kind``."""
    return register(READERS, (str(fmt).strip().lower(), kind), func, "Reader")


def loadtxt_reader(*, encoding: str, usecols, skiprows: int, delimiter: Optional[str],
                   make: Callable[[np.ndarray], Any],
                   clean: Optional[Callable[[str], str]] = None) -> Callable[[Path], Any]:
    """Return a reader for a text table.

    The reader reads the text with ``encoding``, applies ``clean`` (optional), reads the
    columns ``usecols`` after ``skiprows`` lines with ``numpy.loadtxt``, and gives the 2-D
    array to ``make``. ``make`` returns the curve set.
    """
    def read_file(path: Path):
        text = Path(path).read_text(encoding=encoding, errors="strict")
        if clean is not None:
            text = clean(text)
        data = np.loadtxt(io.StringIO(text), dtype=float, ndmin=2, usecols=usecols,
                          skiprows=skiprows, delimiter=delimiter)
        return make(data)

    # The registry rule compares modules: give the reader the module of the caller.
    read_file.__module__ = sys._getframe(1).f_globals.get("__name__", __name__)
    read_file.__qualname__ = "loadtxt_reader"
    return read_file


def formats() -> dict[str, list[str]]:
    """Return the known formats and, for each format, the known kinds."""
    from ..core.analysis_steps import _load_plugins
    _load_plugins()
    out: dict[str, list[str]] = {}
    for fmt, kind in sorted(READERS):
        out.setdefault(fmt, []).append(kind)
    return out


def _lookup(fmt: str, kind: str) -> Callable[[Path], Any]:
    known = formats()
    f = str(fmt).strip().lower()
    if f not in known:
        raise UserError(f"Unknown file format '{fmt}'", hint=f"Known formats: {', '.join(known)}")
    if kind not in known[f]:
        raise UserError(f"Format '{fmt}' cannot give '{kind}'",
                        hint=f"It can give: {', '.join(known[f])}")
    return READERS[(f, kind)]


def read(path: str | Path, fmt: str, kind: str):
    """Read one file with the reader of (``fmt``, ``kind``). Return what the reader gives."""
    func = _lookup(fmt, kind)
    path = Path(path)
    try:
        return func(path)
    except ValueError as e:
        raise UserError(f"Cannot read {path} as {fmt} '{kind}': {e}",
                        hint="Check the file format in project.yaml")
