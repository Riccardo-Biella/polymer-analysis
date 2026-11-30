"""Save a figure and the list of records that it shows.

``save_fig(fig, "fig3_Mw_sweep", project)`` writes:

- ``figures/fig3_Mw_sweep.pdf`` and ``figures/fig3_Mw_sweep.png``;
- ``figures/fig3_Mw_sweep.yaml``: the records (step, id, version, fingerprint) of the figure.
"""

from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Optional

import yaml

from .. import __version__

if TYPE_CHECKING:
    from matplotlib.figure import Figure

    from ..core.project import Project

FIGURES_DIR = "figures"
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(name: str) -> str:
    """Return a file name with only letters, digits, '.', '-' and '_'."""
    s = re.sub(r"_{2,}", "_", _UNSAFE.sub("_", str(name))).strip("._")
    if not s:
        raise ValueError(f"'{name}' does not give a valid file name")
    return s


def add_sources(fig: "Figure", sources: Iterable[dict[str, Any]]) -> None:
    """Attach record sources to a figure. ``save_fig`` writes them."""
    current = getattr(fig, "_poly_sources", [])
    for s in sources:
        if s not in current:
            current.append(s)
    fig._poly_sources = current


def sources_of(fig: "Figure") -> list[dict[str, Any]]:
    """Return the record sources of a figure."""
    return list(getattr(fig, "_poly_sources", []))


def save_fig(fig: "Figure", name: str, project: Optional["Project"] = None, *,
             folder: Optional[str | Path] = None, formats: Iterable[str] = ("pdf", "png"),
             dpi: int = 300) -> list[Path]:
    """Save ``fig`` into ``<project>/figures/`` (or ``folder``) and write the YAML record.

    Return the paths of the written files.
    """
    if folder is None:
        if project is None:
            raise ValueError("Give a project or a folder")
        folder = project.root / FIGURES_DIR
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    base = safe_name(name)
    paths = []
    for ext in formats:
        p = folder / f"{base}.{ext.lstrip('.')}"
        fig.savefig(p, dpi=dpi, bbox_inches="tight")
        paths.append(p)
    meta = {"figure": base,
            "created": _dt.datetime.now().replace(microsecond=0).isoformat(),
            "files": [p.name for p in paths],
            "package": __version__,
            "sources": sources_of(fig)}
    side = folder / f"{base}.yaml"
    side.write_text(yaml.safe_dump(meta, sort_keys=False, default_flow_style=None,
                                   allow_unicode=True, width=100), encoding="utf-8")
    paths.append(side)
    return paths
