"""Rheology plots: master curves, CRS, van Gurp-Palmen, shift factors, fits and WLF.

Most functions receive a list of ``PlotItem`` objects (see ``proj.collect``) and return a
``Figure``. ``plot_fit`` receives one fit result. They do not calculate a CRS or a fit. They only change units for the axes
(for example δ = arctan(G''/G') for the van Gurp-Palmen plot).

Colors: each material has one palette color. Its runs use darker shades of that color.
Averages use a thick line and a band of ± one standard deviation.
"""

from __future__ import annotations

from typing import Optional, Sequence

import matplotlib.pyplot as plt
import numpy as np

from poly_package.api import UserError
from poly_package.plotting import (MARKERS, PlotItem, add_sources, color, component_labels,
                                   draw_band, draw_model_fit, figsize, finish_figure, iter_series,
                                   log_axes, make_axes, shades, ylim_to_data)

from .result_types import CRSResult, MCResult, RawResult

LABEL_OMEGA = r"$a_T\omega$ (rad/s)"
LABEL_GP = r"$G'$ (Pa)"
LABEL_GPP = r"$G''$ (Pa)"
LABEL_LAMBDA = r"$\lambda$ (s)"
LABEL_H = r"$H$ (Pa)"


# ---------------------------------------------------------------------------
# Master curve and CRS
# ---------------------------------------------------------------------------

def _draw_mc(ax_p, ax_pp, items, *, members, average, band):
    for i, kind, label, c, res in iter_series(items, lambda r: getattr(r, "mc", None),
                                          members=members, average=average):
        mc = res.mc
        if kind == "member":
            ax_p.plot(mc.omega, mc.G_prime, color=c, alpha=0.5, lw=0.8, label=label)
            ax_pp.plot(mc.omega, mc.G_double_prime, color=c, alpha=0.5, lw=0.8, ls="--",
                       label=label)
        else:
            ax_p.plot(mc.omega, mc.G_prime, color=c, lw=2, label=label)
            ax_pp.plot(mc.omega, mc.G_double_prime, color=c, lw=2, ls="--", label=label)
            if band:
                draw_band(ax_p, mc.omega, mc.G_prime, mc.dG_prime, res.err_scale, c)
                draw_band(ax_pp, mc.omega, mc.G_double_prime, mc.dG_double_prime, res.err_scale, c)
    for ax, ylab in ((ax_p, LABEL_GP), (ax_pp, LABEL_GPP)):
        log_axes(ax)
        ax.set_xlabel(LABEL_OMEGA)
        ax.set_ylabel(ylab)


def _draw_crs(ax, items, *, members, average, band):
    for i, kind, label, c, res in iter_series(items, lambda r: getattr(r, "crs", None),
                                          members=members, average=average):
        crs = res.crs
        if kind == "member":
            ax.plot(crs.lambda_, crs.H, color=c, alpha=0.5, lw=0.8, label=label)
        else:
            ax.plot(crs.lambda_, crs.H, color=c, lw=2, label=label)
            if band:
                draw_band(ax, crs.lambda_, crs.H, crs.dH, res.err_scale, c)
    log_axes(ax)
    ax.set_xlabel(LABEL_LAMBDA)
    ax.set_ylabel(LABEL_H)


def plot_mc(items: Sequence[PlotItem], *, members: bool = True, average: bool = True,
            band: bool = True, axes=None, size: str | float = "double", aspect: float = 0.45,
            xlim=None, ylim=None, legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot master curves: G' (left) and G'' (right).

    Use the items of ``proj.collect("rheology.import_mc", ...)``.
    ``axes``: two existing axes (optional).
    """
    fig, (ax_p, ax_pp) = make_axes(2, axes, size, aspect)
    _draw_mc(ax_p, ax_pp, items, members=members, average=average, band=band)
    for ax in (ax_p, ax_pp):
        if xlim:
            ax.set_xlim(xlim)
        if ylim:
            ax.set_ylim(ylim)
    finish_figure(fig, items, (ax_p, ax_pp), legend_title, legend_loc)
    return fig


def plot_crs(items: Sequence[PlotItem], *, members: bool = True, average: bool = True,
             band: bool = True, ax=None, size: str | float = "single", aspect: float = 0.8,
             xlim=None, ylim=None, legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot relaxation spectra H(λ).

    Use the items of ``proj.collect("rheology.crs", ...)``.
    """
    fig, (ax,) = make_axes(1, ax, size, aspect)
    _draw_crs(ax, items, members=members, average=average, band=band)
    if xlim:
        ax.set_xlim(xlim)
    if ylim:
        ax.set_ylim(ylim)
    finish_figure(fig, items, (ax,), legend_title, legend_loc)
    return fig


def plot_mc_crs(mc_items: Sequence[PlotItem], crs_items: Sequence[PlotItem], *,
                members: bool = True, average: bool = True, band: bool = True,
                size: str | float = "double", aspect: float = 0.38,
                mc_xlim=None, mc_ylim=None, crs_xlim=None, crs_ylim=None,
                legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot G', G'' and H(λ) side by side (the legacy "average curves overlap" figure).

    ``mc_items`` and ``crs_items`` must contain the same materials in the same order.
    """
    if [i.material for i in mc_items] != [i.material for i in crs_items]:
        raise ValueError("mc_items and crs_items must have the same materials in the same order")
    fig, (a1, a2, a3) = make_axes(3, None, size, aspect)
    _draw_mc(a1, a2, mc_items, members=members, average=average, band=band)
    _draw_crs(a3, crs_items, members=members, average=average, band=band)
    for ax, xl, yl in ((a1, mc_xlim, mc_ylim), (a2, mc_xlim, mc_ylim), (a3, crs_xlim, crs_ylim)):
        if xl:
            ax.set_xlim(xl)
        if yl:
            ax.set_ylim(yl)
    finish_figure(fig, list(mc_items) + list(crs_items), (a3, a1, a2), legend_title, legend_loc)
    return fig


# ---------------------------------------------------------------------------
# van Gurp-Palmen and shift factors
# ---------------------------------------------------------------------------

def plot_vgp(items: Sequence[PlotItem], *, members: bool = True, average: bool = True,
             ax=None, size: str | float = "single", aspect: float = 0.8,
             legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot the van Gurp-Palmen diagram: phase angle δ (°) against |G*| (Pa).

    The items can contain master curves (``rheology.import_mc``) or raw sweeps
    (``rheology.import_raw``). Raw sweeps use one marker for each run.
    """
    fig, (ax,) = make_axes(1, ax, size, aspect)

    def get(r):
        if isinstance(r, MCResult):
            return r.mc
        if isinstance(r, RawResult):
            return r.raw
        return None

    n = 0
    for i, kind, label, c, res in iter_series(items, get, members=members, average=average):
        s = get(res)
        gp, gpp = np.asarray(s.G_prime, float), np.asarray(s.G_double_prime, float)
        delta = np.degrees(np.arctan2(gpp, gp))
        mod = np.hypot(gp, gpp)
        if isinstance(res, RawResult):
            ax.plot(mod, delta, ls="none", marker=MARKERS[n % len(MARKERS)], ms=3,
                    mfc="none", color=c, alpha=0.7, label=label)
            n += 1
        elif kind == "member":
            ax.plot(mod, delta, color=c, alpha=0.5, lw=0.8, label=label)
        else:
            ax.plot(mod, delta, color=c, lw=2, label=label)
    ax.set_xscale("log")
    ax.set_xlabel(r"$|G^*|$ (Pa)")
    ax.set_ylabel(r"$\delta$ (°)")
    finish_figure(fig, items, (ax,), legend_title, legend_loc)
    return fig


def plot_shift_factors(items: Sequence[PlotItem], *, ax=None, size: str | float = "single",
                       aspect: float = 0.8, legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot the TTS shift factors aT against T for each run.

    Use the items of ``proj.collect("rheology.import_mc", ...)``. Runs without a
    ``ttsf_file`` have no shift factors. The plot does not show them.
    """
    fig, (ax,) = make_axes(1, ax, size, aspect)
    for i, item in enumerate(items):
        tones = shades(color(i), max(len(item.members), 1))
        first = True
        for j, (mid, res) in enumerate(item.members):
            if not isinstance(res, MCResult) or res.shift is None:
                continue
            sh = res.shift
            ax.plot(sh.T, sh.aT, marker=MARKERS[j % len(MARKERS)], ms=4, mfc="none",
                    color=tones[j], lw=0.8, label=item.label if first else None)
            first = False
    ax.set_yscale("log")
    ax.set_xlabel(r"$T$ (°C)")
    ax.set_ylabel(r"$a_T$")
    finish_figure(fig, items, (ax,), legend_title, legend_loc)
    return fig


# ---------------------------------------------------------------------------
# Fits, WLF and an interactive omega range
# ---------------------------------------------------------------------------

def plot_fit(fit, *, components: bool = True, init: bool = False, title: Optional[str] = None,
             source: Optional[dict] = None, size: str | float = "double", aspect: float = 0.35):
    """Plot one ``FitResult``: data (points), model (line) and components (thin lines).

    Panels: G', G'' and, if the result has a CRS, H(λ). The drawing is ``draw_model_fit``
    of ``poly_package.plotting``, for the curves of each domain.
    ``source``: the record of the fit (for example ``proj.record(...)``) for the figure record.
    """
    mcc, crsc = fit.mc_curves, fit.crs_curves
    has_crs = crsc is not None and (crsc.data is not None or crsc.fit is not None)
    fig, axes = plt.subplots(1, 3 if has_crs else 2, figsize=figsize(size, aspect))
    ax_p, ax_pp = axes[0], axes[1]
    if mcc is not None:
        draw_model_fit([ax_p, ax_pp], mcc, labels=component_labels(fit.models),
                       components=components, init=init)
    for ax, ylab, y in ((ax_p, LABEL_GP, "G_prime"), (ax_pp, LABEL_GPP, "G_double_prime")):
        log_axes(ax)
        ax.set_xlabel(LABEL_OMEGA)
        ax.set_ylabel(ylab)
        ref = None if mcc is None else (mcc.data if mcc.data is not None else mcc.fit)
        if ref is not None:
            ylim_to_data(ax, getattr(ref, y))

    if has_crs:
        ax = axes[2]
        draw_model_fit([ax], crsc, components=components, legend=False)
        log_axes(ax)
        ax.set_xlabel(LABEL_LAMBDA)
        ax.set_ylabel(LABEL_H)
        ref = crsc.data if crsc.data is not None else crsc.fit
        ylim_to_data(ax, ref.H)

    r2 = fit.info.get("r2_G")
    text = f"r²(G) = {r2:.3f}" if isinstance(r2, float) else ""
    if isinstance(fit.info.get("r2_H"), float):
        text += f", r²(H) = {fit.info['r2_H']:.3f}"
    if title or text:
        fig.suptitle(" — ".join(t for t in (title, text) if t))
    ax_p.legend()
    if source is not None:
        add_sources(fig, [{k: source[k] for k in ("step", "id", "version", "fingerprint")}]
                    if isinstance(source, dict) else
                    [{"step": source.step, "id": source.id, "version": source.version,
                      "fingerprint": source.fingerprint}])
    return fig


def plot_wlf(items: Sequence[PlotItem], *, ax=None, size: str | float = "single",
             aspect: float = 0.8, legend_title: Optional[str] = None,
             legend_loc: Optional[str] = "best"):
    """Plot ln aT against T (points) and the WLF fit (line) for each run.

    Use the items of ``proj.collect("rheology.wlf", ...)``.
    """
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize(size, aspect))
    else:
        fig = ax.figure
    for i, item in enumerate(items):
        tones = shades(color(i), max(len(item.members), 1))
        for j, (mid, res) in enumerate(item.members):
            a = getattr(res, "arrays", {})
            if "T" not in a:
                continue
            ax.plot(a["T"], a["ln_aT"], MARKERS[j % len(MARKERS)], ms=4, mfc="none",
                    color=tones[j], label=item.label if j == 0 else None)
            order = np.argsort(a["T"])
            ax.plot(np.asarray(a["T"])[order], np.asarray(a["ln_aT_fit"])[order], "-", lw=0.9,
                    color=tones[j])
    ax.set_xlabel(r"$T$ (°C)")
    ax.set_ylabel(r"$\ln a_T$")
    finish_figure(fig, items, (ax,), legend_title, legend_loc)
    return fig


def pick_range(mc_result, *, n: int = 2) -> tuple[float, float]:
    """Show a master curve and return the ω range of two clicks (interactive backends only).

    Use the result in ``overrides=`` or as ``omega_range`` of ``rheology.terminal_slopes``.
    In Jupyter, use ``%matplotlib widget`` (ipympl) or ``%matplotlib qt`` first.
    """
    m = mc_result.mc if hasattr(mc_result, "mc") else mc_result
    fig, ax = plt.subplots(figsize=figsize("single", 0.8))
    ax.plot(m.omega, m.G_prime, "o", ms=3, mfc="none", label="G'")
    ax.plot(m.omega, m.G_double_prime, "^", ms=3, mfc="none", label="G''")
    log_axes(ax)
    ax.set_xlabel(LABEL_OMEGA)
    ax.legend()
    ax.set_title("Click two points")
    try:
        pts = fig.ginput(n, timeout=0)
    except Exception as e:
        raise UserError(f"pick_range needs an interactive matplotlib backend ({e})",
                        hint="Use %matplotlib widget or %matplotlib qt, or type the range")
    finally:
        plt.close(fig)
    if len(pts) < 2:
        raise UserError("pick_range: fewer than two clicks")
    lo, hi = sorted((pts[0][0], pts[1][0]))
    return float(lo), float(hi)
