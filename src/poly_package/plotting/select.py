"""Selection of results for plots.

``collect`` finds the records that a plot needs. It does not calculate anything.
If an average does not exist, the item has no average. Run ``proj.average`` first.

Each ``PlotItem`` is one material: its label, its member results and its average.
Each item also keeps the list of records that it uses. ``save_fig`` writes this list
next to the figure.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Iterable, Optional

import pandas as pd

from ..core.analysis_steps import get
from ..core.errors import UserError
from ..core.result_types import Result

if TYPE_CHECKING:
    from ..core.project import Project


@dataclass
class PlotItem:
    """The results of one material for a plot."""

    material: str
    label: str
    members: list[tuple[str, Result]] = field(default_factory=list)
    average: Optional[Result] = None
    x_value: Any = None
    sources: list[dict[str, Any]] = field(default_factory=list)


def _source(rec) -> dict[str, Any]:
    d = {"step": rec.step, "id": rec.id, "version": rec.version, "fingerprint": rec.fingerprint}
    if rec.subdir:
        d["of"] = rec.subdir
    return d


def figure_set(project: "Project", name: str) -> pd.DataFrame:
    """Return the rows of one figure in the ``figure_sets`` sheet, sorted by ``order``."""
    rows = [r for r in project.sheets.figure_sets if r.figure == name]
    if not rows:
        known = sorted({r.figure for r in project.sheets.figure_sets})
        raise UserError(f"No figure '{name}' in the sheet 'figure_sets'",
                        hint=f"Known figures: {', '.join(known) or 'none'}")
    df = pd.DataFrame([{"material": r.material, "x_value": r.x_value,
                        "legend_label": r.legend_label, "order": r.order, **r.extra}
                       for r in rows])
    return df.sort_values("order", kind="stable", na_position="last").reset_index(drop=True)


def collect(project: "Project", step: str, *, materials: Optional[Iterable[str]] = None,
            figure: Optional[str] = None, version: str = "main",
            average_version: Optional[str] = None, members: bool = True,
            average: bool = True) -> list[PlotItem]:
    """Find the results of ``step`` for each material.

    Parameters
    ----------
    step
        A step with one result per measurement, for example ``"rheology.crs"``.
    materials
        The materials, in plot order. If not given, use ``figure``, else all materials
        that have a result.
    figure
        The name of a figure in the ``figure_sets`` sheet. It gives the materials, the
        order, the legend labels and the x values.
    version
        The version of the member results.
    average_version
        The version of the average records. The default is ``version``.
    members, average
        Include the member results, the average, or the two.
    """
    project.refresh()
    spec = get(step)
    if spec.one_result_per != "measurement":
        raise UserError(f"collect needs a step with one result per measurement, not {step}")
    sheets = project.sheets
    avg_step = f"{spec.technique}.average"
    avg_version = average_version or version

    rows: list[dict[str, Any]]
    if figure is not None:
        rows = figure_set(project, figure).to_dict("records")
    elif materials is not None:
        rows = [{"material": m} for m in materials]
    else:
        found = []
        for _, rec in project.store.iter_records(step):
            if rec.version == version and rec.ok and rec.material not in found:
                found.append(rec.material)
        rows = [{"material": m} for m in sheets.materials if m in found]

    items = []
    for row in rows:
        mid = row["material"]
        mat = sheets.materials.get(mid)
        if mat is None:
            raise UserError(f"Unknown material '{mid}'", hint="Use an id of the materials sheet")
        item = PlotItem(material=mid, label=row.get("legend_label") or mat.label or mid,
                        x_value=row.get("x_value"))
        if members:
            for m in sheets.measurements_of(mid, spec.technique):
                rec = project.store.read(step, m.id, version)
                if rec is not None and rec.ok:
                    item.members.append((m.id, project.store.load(rec)))
                    item.sources.append(_source(rec))
        if average:
            rec = project.store.read(avg_step, mid, avg_version, spec.action)
            if rec is not None and rec.ok:
                item.average = project.store.load(rec)
                item.sources.append(_source(rec))
        if not item.members and item.average is None:
            warnings.warn(f"{mid}: no {step} results (version '{version}'). "
                          "The plot does not show this material.", stacklevel=2)
            continue
        items.append(item)
    return items
