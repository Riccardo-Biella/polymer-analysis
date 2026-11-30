"""Generic plots for the curve sets and the fits of any technique.

- ``plot_curves``: the curves of one field of the results (members and averages), one panel
  for each y channel. The axes come from the curve set: ``x_scale`` and ``units``.
- ``plot_model_fit``: one ``ModelFit``: data (points), model (line) and components.
- ``draw_model_fit``: the drawing part of ``plot_model_fit``, for the plots of a plugin.

The functions do not calculate. They read the results.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Sequence

import numpy as np

from .draw import draw_band, finish_figure, iter_series, make_axes, ylim_to_data
from .save import add_sources
from .select import PlotItem
from .style import color

DATA_COLOR = "#444444"
FIT_COLOR_INDEX = 3                                  # red
COMPONENT_COLOR_INDEXES = (0, 1, 2, 4, 5, 6, 8, 9)   # not red: red is the fit


def axis_label(curve_type, name: str) -> str:
    """Return ``name (unit)`` with the unit of the curve set, or ``name``."""
    unit = (getattr(curve_type, "units", None) or {}).get(name)
    return f"{name} ({unit})" if unit else name


def _scales(ax, curve_type, values, yscale: Optional[str]) -> str:
    """Set the axis scales. Return the y scale."""
    xs = getattr(curve_type, "x_scale", "log")
    ax.set_xscale(xs)
    if yscale is None:
        v = np.concatenate([np.ravel(np.asarray(y, float)) for y in values]) if values else np.array([])
        v = v[np.isfinite(v)]
        yscale = "log" if xs == "log" and len(v) and np.all(v > 0) else "linear"
    ax.set_yscale(yscale)
    return yscale


def plot_curves(items: Sequence[PlotItem], field: str | Callable[[Any], Any],
                channels: Optional[Sequence[str]] = None, *, members: bool = True,
                average: bool = True, band: bool = True, yscale: Optional[str] = None,
                axes=None, size: str | float = "double", aspect: float = 0.45,
                xlim=None, ylim=None, legend_title: Optional[str] = None,
                legend_loc: Optional[str] = "best"):
    """Plot one curve set of each result: one panel for each y channel.

    - ``items``: the items of ``proj.collect(step, ...)``.
    - ``field``: the field of the result that holds the curve set (for example ``"curve"``),
      or a function result → curve set (for example ``lambda r: r.cycles[1]``).
    - ``channels``: the y fields to plot. Default: all y fields of the curve set.
    - ``yscale``: ``"log"`` or ``"linear"``. Default: ``"log"`` if the curve set has a log
      x scale and all values are positive.

    Each material has one color. The averages have a thick line and a band of ± one standard
    deviation (from ``std_fields`` of the curve set).
    """
    get = field if callable(field) else (lambda r: getattr(r, field, None))
    series = list(iter_series(items, get, members=members, average=average))
    if not series:
        raise ValueError(f"No curve set to plot (field {field!r})")
    cls = type(get(series[0][4]))
    channels = list(channels or cls.y_fields)
    fig, axs = make_axes(len(channels), axes, size, aspect)
    for ax, ch in zip(axs, channels):
        ys = _scales(ax, cls, [getattr(get(r), ch) for *_, r in series], yscale)
        for _i, kind, label, c, res in series:
            cs = get(res)
            x, y = cs.x(), getattr(cs, ch)
            if kind == "member":
                ax.plot(x, y, color=c, alpha=0.5, lw=0.8, label=label)
            else:
                ax.plot(x, y, color=c, lw=2, label=label)
                std = cls.std_fields.get(ch)
                if band and std:
                    draw_band(ax, x, y, getattr(cs, std, None), getattr(res, "err_scale", "linear"),
                              c, positive_only=(ys == "log"))
        ax.set_xlabel(axis_label(cls, cls.x_field))
        ax.set_ylabel(axis_label(cls, ch))
        if xlim:
            ax.set_xlim(xlim)
        if ylim:
            ax.set_ylim(ylim)
    finish_figure(fig, items, axs, legend_title, legend_loc)
    return fig


def component_labels(models: Sequence[str]) -> list[str]:
    """Return one label for each component: ``KWW1``, ``KWW2``, ``HN``."""
    seen: dict[str, int] = {}
    out = []
    for n in models:
        seen[n] = seen.get(n, 0) + 1
        out.append(f"{n}{seen[n]}" if list(models).count(n) > 1 else n)
    return out


def draw_model_fit(axes, curves, *, channels: Optional[Sequence[str]] = None,
                   labels: Optional[Sequence[str]] = None, components: bool = True,
                   init: bool = False, legend: bool = True) -> None:
    """Draw ``FitCurves`` on ``axes`` (one axes for each channel).

    Data: points; start: dotted line (if ``init``); components: thin dashed lines (if more than
    one); fit: thick line. ``labels``: the component labels. ``legend``: give labels to the lines.
    """
    ref = curves.data if curves.data is not None else curves.fit
    if ref is None:
        return
    channels = list(channels or type(ref).y_fields)
    comp_c = [color(k) for k in COMPONENT_COLOR_INDEXES]
    fit_c = color(FIT_COLOR_INDEX)
    names = list(labels) if labels is not None else [None] * len(curves.components)
    for ax, ch in zip(axes, channels):
        if curves.data is not None:
            ax.plot(curves.data.x(), getattr(curves.data, ch), "o", ms=3, mfc="none",
                    color=DATA_COLOR, label="data" if legend else None)
        if init and curves.init is not None:
            ax.plot(curves.init.x(), getattr(curves.init, ch), ":", color=fit_c,
                    label="start" if legend else None)
        if components and len(curves.components) > 1:
            for k, c in enumerate(curves.components):
                ax.plot(c.x(), getattr(c, ch), "--", lw=0.9, color=comp_c[k % len(comp_c)],
                        label=names[k] if legend and k < len(names) else None)
        if curves.fit is not None:
            ax.plot(curves.fit.x(), getattr(curves.fit, ch), "-", lw=1.8, color=fit_c,
                    label="fit" if legend else None)


def plot_model_fit(fit, *, components: bool = True, init: bool = False,
                   title: Optional[str] = None, source: Any = None, yscale: Optional[str] = None,
                   axes=None, size: str | float = "double", aspect: float = 0.35):
    """Plot one ``ModelFit``: one panel for each y channel of the data.

    ``source``: the record of the fit (for example ``proj.record(...)``) for the figure record.
    """
    fc = fit.fit_curves
    ref = fc.data if fc.data is not None else fc.fit
    cls = type(ref)
    channels = list(cls.y_fields)
    fig, axs = make_axes(len(channels), axes, size, aspect)
    draw_model_fit(axs, fc, labels=component_labels(fit.models), components=components, init=init)
    for ax, ch in zip(axs, channels):
        ys = _scales(ax, cls, [getattr(c, ch) for c in (fc.data, fc.fit) if c is not None], yscale)
        if ys == "log":                       # components can go many decades lower
            ylim_to_data(ax, getattr(ref, ch))
        ax.set_xlabel(axis_label(cls, cls.x_field))
        ax.set_ylabel(axis_label(cls, ch))
    r2 = fit.info.get("r2")
    text = f"r² = {r2:.3f}" if isinstance(r2, float) else ""
    if title or text:
        fig.suptitle(" — ".join(t for t in (title, text) if t))
    axs[0].legend()
    if source is not None:
        add_sources(fig, [{k: source[k] for k in ("step", "id", "version", "fingerprint")}]
                    if isinstance(source, dict) else
                    [{"step": source.step, "id": source.id, "version": source.version,
                      "fingerprint": source.fingerprint}])
    return fig
