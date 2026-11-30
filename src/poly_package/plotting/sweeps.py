"""Sweep plots: values for each material against a material property (x value).

``plot_sweep`` uses the rows of one figure in the ``figure_sets`` sheet
(``proj.figure_set(name)``) and a table of values with one row for each material.
The table can come from any source: material properties, fit parameters (Phase 2), or a
table that you make in the notebook.
"""

from __future__ import annotations

from typing import Optional, Sequence

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .save import add_sources
from .style import figsize

SWEEP_COLOR = "#1f4e79"


def plot_sweep(figure_rows: pd.DataFrame, values: pd.DataFrame, y: Sequence[str], *,
               yerr: Optional[Sequence[Optional[str]]] = None,
               ylabels: Optional[Sequence[str]] = None,
               logy: bool | Sequence[bool] = False,
               xlabel: Optional[str] = None, xscale: Optional[str] = None,
               ncols: int = 3, size: str | float = "double", panel_aspect: float = 0.85,
               annotate: bool = False):
    """Plot one panel for each column in ``y`` against the x values of the figure rows.

    Parameters
    ----------
    figure_rows
        The output of ``proj.figure_set(name)``: columns ``material``, ``x_value``,
        ``legend_label`` and, optionally, ``x_label`` and ``x_scale``.
    values
        A table with one row for each material (the index is the material id).
    y
        The columns of ``values`` to plot.
    yerr
        For each column in ``y``, the column with its standard deviation (or ``None``).
    xlabel, xscale
        The x label and scale. The defaults come from the columns ``x_label`` and ``x_scale``.
    annotate
        If True, write the legend label next to each point.

    ``values.attrs["poly_sources"]`` (a list of records), if present, goes into the figure record.
    """
    rows = figure_rows.copy()
    missing = [m for m in rows["material"] if m not in values.index]
    if missing:
        raise KeyError(f"values has no row for: {', '.join(missing)}")
    if xlabel is None and "x_label" in rows and rows["x_label"].notna().any():
        xlabel = str(rows["x_label"].dropna().iloc[0])
    if xscale is None and "x_scale" in rows and rows["x_scale"].notna().any():
        xscale = str(rows["x_scale"].dropna().iloc[0])
    xscale = xscale or "linear"
    y = list(y)
    yerr = list(yerr) if yerr is not None else [None] * len(y)
    logys = [logy] * len(y) if isinstance(logy, bool) else list(logy)
    ylabels = list(ylabels) if ylabels is not None else y

    n = len(y)
    ncols = min(ncols, n)
    nrows = int(np.ceil(n / ncols))
    w, _ = figsize(size)
    fig, axes = plt.subplots(nrows, ncols, figsize=(w, w / ncols * panel_aspect * nrows),
                             squeeze=False)
    xs = rows["x_value"].astype(float).to_numpy()
    for k, col in enumerate(y):
        ax = axes[k // ncols][k % ncols]
        vals = values.loc[rows["material"], col].astype(float).to_numpy()
        err = (values.loc[rows["material"], yerr[k]].astype(float).to_numpy()
               if yerr[k] else None)
        ax.errorbar(xs, vals, yerr=err, fmt="o", color=SWEEP_COLOR, capsize=3, zorder=3)
        ax.set_xscale(xscale)
        if logys[k]:
            ax.set_yscale("log")
        ax.set_xlabel(xlabel or "")
        ax.set_ylabel(ylabels[k])
        if annotate:
            for x, v, lab in zip(xs, vals, rows["legend_label"]):
                ax.annotate(str(lab), (x, v), textcoords="offset points", xytext=(4, 4),
                            fontsize="x-small")
    for k in range(n, nrows * ncols):
        axes[k // ncols][k % ncols].set_visible(False)
    add_sources(fig, values.attrs.get("poly_sources", []))
    return fig
