"""Drawing helpers for the plot functions of all techniques.

A plot function of a plugin can use these helpers, so its figures look like the other figures:

- ``iter_series``: the curves to draw (members and averages), with one color for each material;
- ``draw_band``: the band of plus or minus one standard deviation;
- ``make_axes``: new axes, or a check of the axes that the user gives;
- ``log_axes``: log scales on both axes;
- ``ylim_to_data``: limits of a log y axis from the data;
- ``finish_figure``: one legend, and the record sources of the figure.
"""

from __future__ import annotations

from typing import Optional, Sequence

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import LogLocator

from .save import add_sources
from .select import PlotItem
from .style import color, figsize, shades


def draw_band(ax, x, y, sd, err_scale: str, c: str, positive_only: bool = True) -> None:
    """Draw the ± one standard deviation band.

    ``err_scale="log10"``: ``sd`` is in decades. ``positive_only``: hide the band below zero
    (for a log y axis).
    """
    if sd is None:
        return
    y, sd = np.asarray(y, float), np.asarray(sd, float)
    if err_scale == "log10":
        lo, hi = y / 10 ** sd, y * 10 ** sd
    else:
        lo, hi = y - sd, y + sd
        if positive_only:
            lo = np.where(lo > 0, lo, np.nan)
    ax.fill_between(x, lo, hi, color=c, alpha=0.25, linewidth=0)


def log_axes(ax) -> None:
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.xaxis.set_minor_locator(LogLocator(base=10.0, subs=(2, 3, 4, 5, 6, 7, 8, 9), numticks=200))


def make_axes(n: int, axes, size, aspect):
    if axes is not None:
        axes = list(np.atleast_1d(axes))
        if len(axes) != n:
            raise ValueError(f"This plot needs {n} axes, not {len(axes)}")
        return axes[0].figure, axes
    fig, axs = plt.subplots(1, n, figsize=figsize(size, aspect))
    return fig, list(np.atleast_1d(axs))


def iter_series(items: Sequence[PlotItem], get, *, members: bool, average: bool):
    """Give (ax-independent) drawing data: (item index, kind, label, color, result)."""
    for i, item in enumerate(items):
        base = color(i)
        tones = shades(base, max(len(item.members), 1))
        has_avg = average and item.average is not None
        if members:
            for j, (mid, res) in enumerate(item.members):
                if get(res) is None:
                    continue
                label = item.label if (not has_avg and j == 0) else None
                yield i, "member", label, tones[j], res
        if has_avg and get(item.average) is not None:
            yield i, "average", item.label, base, item.average


def finish_figure(fig, items: Sequence[PlotItem], axes, legend_title: Optional[str],
            legend_loc: Optional[str] = "best") -> None:
    """Draw one legend (on the first axes with labels) and attach the record sources.

    ``legend_loc=None`` draws no legend. ``"outside"`` puts the legend below the figure.
    """
    for ax in axes:
        handles, labels = ax.get_legend_handles_labels()
        if not handles or legend_loc is None:
            continue
        if legend_loc == "outside":
            fig.legend(handles, labels, title=legend_title, loc="outside lower center",
                       ncols=min(len(handles), 4))
        else:
            ax.legend(title=legend_title, loc=legend_loc)
        break
    for item in items:
        add_sources(fig, item.sources)


def ylim_to_data(ax, y, below: float = 30.0, above: float = 3.0) -> None:
    """Limit a log y axis to the data range (components can go many decades lower)."""
    y = np.asarray(y, float)
    y = y[np.isfinite(y) & (y > 0)]
    if len(y):
        ax.set_ylim(y.min() / below, y.max() * above)
