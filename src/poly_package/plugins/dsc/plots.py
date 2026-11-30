"""DSC plots: heat flow and dH/dT of one cycle, the Tg construction and the peak enthalpy.

- ``plot_dsc``: the curves of one cycle for each material (the legacy
  ``plot_averaged_raw_data_for_different_samples``), with optional Tg markers.
- ``plot_tg``: one ``dsc.tg`` result: the tangent, the baselines, onset, inflection and end.
- ``plot_enthalpy``: one ``dsc.enthalpy`` result: the baseline and the integrated area.

The functions do not calculate. They read the results. They only draw the straight lines
that the results give (tangent and baselines).

Colors: each material has one palette color. Its runs use darker shades of that color.
Averages use a thick line and a band of ± one standard deviation.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import matplotlib.pyplot as plt
import numpy as np

from poly_package.api import UserError
from poly_package.plotting import (PlotItem, add_sources, color, draw_band, figsize,
                                   finish_figure, iter_series, shades)

LABEL_T = "T (°C)"
LABEL_H = "Heat flow (mW/g)"
LABEL_DHDT = "dH/dT (mW/(g·°C))"


def _vertical_axes(n: int, axes, size, aspect):
    if axes is not None:
        axes = list(np.atleast_1d(axes))
        if len(axes) != n:
            raise ValueError(f"This plot needs {n} axes, not {len(axes)}")
        return axes[0].figure, axes
    fig, axs = plt.subplots(n, 1, sharex=True, figsize=figsize(size, aspect))
    return fig, list(np.atleast_1d(axs))


def _cycle(res, cycle: int, material: str):
    cycles = getattr(res, "cycles", None)
    if cycles is None:
        raise UserError(f"{material}: the result has no cycles",
                        hint="Use the items of proj.collect('dsc.import', ...)")
    if not 0 <= cycle < len(cycles):
        raise UserError(f"{material}: cycle {cycle} does not exist "
                        f"(the run has {len(cycles)} cycles)", hint="Change cycle")
    return cycles[cycle]


def _add_source(fig, source: Any) -> None:
    if source is None:
        return
    if isinstance(source, dict):
        add_sources(fig, [{k: source[k] for k in ("step", "id", "version", "fingerprint")}])
    else:
        add_sources(fig, [{"step": source.step, "id": source.id, "version": source.version,
                           "fingerprint": source.fingerprint}])


def _arrays(result, names: Sequence[str], plot: str) -> dict[str, np.ndarray]:
    arrays = getattr(result, "arrays", None) or {}
    missing = [n for n in names if n not in arrays]
    if missing:
        raise UserError(f"{plot} needs the result of one measurement "
                        f"(the arrays {', '.join(missing)} are missing)",
                        hint="An average has no arrays. Use proj.load(step, measurement_id)")
    return {n: np.asarray(arrays[n], dtype=float) for n in names}


# ---------------------------------------------------------------------------
# Curves of one cycle
# ---------------------------------------------------------------------------

def _draw_tg_markers(axes, items: Sequence[PlotItem], tg: Sequence[PlotItem], *,
                     members: bool, average: bool) -> None:
    """Mark Tg (inflection): a point on each run, a vertical line for each average."""
    by_material = {it.material: it for it in tg}
    for i, item in enumerate(items):
        t = by_material.get(item.material)
        if t is None:
            continue
        base = color(i)
        tones = shades(base, max(len(item.members), 1))
        tone_of = {mid: tones[j] for j, (mid, _) in enumerate(item.members)}
        if members:
            for mid, res in t.members:
                point = (getattr(res, "arrays", None) or {}).get("inflection_point")
                if point is not None:
                    axes[0].plot(point[0], point[1], "o", ms=4, mfc="none", zorder=5,
                                 color=tone_of.get(mid, base))
        if average and t.average is not None:
            x = t.average.values.get("Tg_inflection")
            if x is not None and np.isfinite(x):
                for ax in axes:
                    ax.axvline(x, color=base, ls=":", lw=1)


def plot_dsc(items: Sequence[PlotItem], cycle: int, *, derivative: bool = True,
             tg: Optional[Sequence[PlotItem]] = None, members: bool = True, average: bool = True,
             band: bool = True, axes=None, size: str | float = "double", aspect: float = 0.6,
             xlim=None, title: Optional[str] = None, legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot the heat flow (top) and dH/dT (bottom) of one cycle for each material.

    - ``items``: the items of ``proj.collect("dsc.import", ...)``.
    - ``cycle``: the cycle to plot (0 is the first step of the method).
    - ``derivative``: draw the dH/dT panel.
    - ``tg``: the items of ``proj.collect("dsc.tg", ...)`` for the same cycle (optional).
      A point marks Tg (inflection) on each run. A dotted line marks the mean Tg.
    - ``axes``: one or two existing axes (optional).
    """
    n = 2 if derivative else 1
    fig, axs = _vertical_axes(n, axes, size, aspect)
    channels = [("H", "H_std", LABEL_H), ("dHdt", "dHdt_std", LABEL_DHDT)][:n]
    get = (lambda r: r)
    for i, kind, label, c, res in iter_series(items, get, members=members, average=average):
        cs = _cycle(res, cycle, items[i].material)
        for ax, (ch, std, _) in zip(axs, channels):
            y = getattr(cs, ch, None)
            if y is None:
                continue
            if kind == "member":
                ax.plot(cs.T, y, color=c, alpha=0.5, lw=0.8, label=label)
            else:
                ax.plot(cs.T, y, color=c, lw=2, label=label)
                if band:
                    draw_band(ax, cs.T, y, getattr(cs, std, None),
                              getattr(res, "err_scale", "linear"), c, positive_only=False)
    if tg:
        _draw_tg_markers(axs, items, tg, members=members, average=average)
    for ax, (_, _, ylab) in zip(axs, channels):
        ax.set_ylabel(ylab)
        if xlim:
            ax.set_xlim(xlim)
    axs[-1].set_xlabel(LABEL_T)
    axs[0].set_title(title if title is not None else f"Cycle {cycle}")
    finish_figure(fig, list(items) + list(tg or []), axs, legend_title, legend_loc)
    return fig


# ---------------------------------------------------------------------------
# Tg construction and peak enthalpy of one measurement
# ---------------------------------------------------------------------------

def _limit_to(ax, y, margin: float = 0.1) -> None:
    y = np.asarray(y, float)
    y = y[np.isfinite(y)]
    if len(y) and np.ptp(y) > 0:
        pad = margin * np.ptp(y)
        ax.set_ylim(y.min() - pad, y.max() + pad)


def plot_tg(result, *, derivative: bool = True, title: Optional[str] = None, source: Any = None,
            axes=None, size: str | float = "double", aspect: float = 0.6):
    """Plot one ``dsc.tg`` result: the data in ``T_window``, the inflection tangent, the two
    baselines and the onset, inflection and end temperatures. Use it to examine the windows.

    ``result``: ``proj.load("dsc.tg", measurement_id)``.
    ``derivative``: also draw the smoothed dH/dT with the inflection.
    ``source``: the record (``proj.record("dsc.tg", measurement_id)``) for the figure record.
    """
    a = _arrays(result, ("T", "H", "dHdT", "tangent", "base_before", "base_after",
                         "inflection_point"), "plot_tg")
    v = result.values
    fig, axs = _vertical_axes(2 if derivative else 1, axes, size, aspect)
    ax = axs[0]
    T, xs = a["T"], np.array([a["T"][0], a["T"][-1]])
    ax.plot(T, a["H"], color=color(0), label="H(T)")
    ax.plot(xs, a["tangent"][0] * xs + a["tangent"][1], "k--", lw=1, label="inflection tangent")
    for name, k in (("base_before", 2), ("base_after", 3)):
        bl = a[name]
        if np.all(np.isfinite(bl)):
            ax.plot(xs, bl[0] * xs + bl[1], color=color(k), lw=1, ls=":", label=name)
    for key, c in (("Tg_onset", color(2)), ("Tg_inflection", "k"), ("Tg_end", color(3))):
        x = v.get(key)
        if x is not None and np.isfinite(x):
            for axis in axs:
                axis.axvline(x, color=c, lw=1, alpha=0.6)
    ax.plot(*a["inflection_point"], "o", color="k", ms=4)
    _limit_to(ax, a["H"])
    ax.set_ylabel(LABEL_H)
    ax.legend()
    if derivative:
        axs[1].plot(T, a["dHdT"], color=color(0))
        axs[1].set_ylabel(LABEL_DHDT)
    axs[-1].set_xlabel(LABEL_T)
    text = (f"onset {v.get('Tg_onset', np.nan):.1f}, inflection {v.get('Tg_inflection', np.nan):.1f}, "
            f"end {v.get('Tg_end', np.nan):.1f} °C")
    ax.set_title(f"{title}\n{text}" if title else text)
    _add_source(fig, source)
    return fig


def plot_enthalpy(result, *, title: Optional[str] = None, source: Any = None, ax=None,
                  size: str | float = "double", aspect: float = 0.45):
    """Plot one ``dsc.enthalpy`` result: the data in ``T_range``, the baseline and the area.

    ``result``: ``proj.load("dsc.enthalpy", measurement_id)``.
    ``source``: the record (``proj.record("dsc.enthalpy", measurement_id)``) for the figure record.
    """
    a = _arrays(result, ("T", "H", "base"), "plot_enthalpy")
    v = result.values
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize(size, aspect))
    else:
        fig = ax.figure
    ax.plot(a["T"], a["H"], color=color(0), label="H(T)")
    ax.plot(a["T"], a["base"], "k--", lw=1, label="baseline")
    detected = bool(v.get("detected"))
    if detected:
        ax.fill_between(a["T"], a["H"], a["base"], color=color(0), alpha=0.2, linewidth=0)
    if v.get("T_peak") is not None:
        ax.axvline(v["T_peak"], color="k", ls=":", lw=1)
    ax.set_xlabel(LABEL_T)
    ax.set_ylabel(LABEL_H)
    ax.legend()
    prom = f"prominence {v.get('prominence', np.nan):.2f} mW/g"
    text = (f"|ΔH| = {v['abs_dH']:.2f} J/g, {prom}" if detected else f"not detected, {prom}")
    ax.set_title(f"{title}\n{text}" if title else text)
    _add_source(fig, source)
    return fig
