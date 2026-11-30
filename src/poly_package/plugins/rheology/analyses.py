"""Small rheology analyses: van Gurp-Palmen plateau, terminal slopes and WLF fit.

The calculations come from the legacy code (``RheologyFitter.fit_vGP_plateau``,
``fit_terminal_exponents`` and ``TTSShiftFactorsFitting``) without change.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from scipy.optimize import curve_fit

from poly_package.api import REQUIRED, MaterialProperty, ScalarResult, StepError, analysis_step

from .result_types import MCResult

R_GAS = 8.314


@analysis_step("rheology.vgp_plateau", code_version=1, output=ScalarResult,
               inputs={"mc": "rheology.import_mc",
                       "Mw": MaterialProperty("Mw", required=False)})
def vgp_plateau(mc: MCResult, Mw: Optional[float], *, omega_range: Optional[list] = None,
                modGstar_min: float = 0.0, modGstar_max: float = 1.0e6, edge_guard: int = 1,
                rho: float = 1050.0, T0: float = 313.15) -> ScalarResult:
    """Apparent plateau modulus from the minimum of the van Gurp-Palmen diagram.

    δ = arctan(G''/G'). G_N0 is |G*| at the minimum of δ. The search uses only the points with
    ``modGstar_min ≤ |G*| ≤ modGstar_max`` (this removes the glassy region, where δ also goes
    to zero) and, if given, ``omega_range = [ω_min, ω_max]``.
    ``edge_guard`` points at each end are not used for the minimum.

    Results: ``G_N0`` (Pa), ``Me_app = ρ R T0 / G_N0`` (kg/mol), ``Ne = Mw / Me_app``
    (Mw from the materials sheet, in g/mol), ``delta_min_deg``, ``omega_at_min``, ``at_edge``.
    """
    m = mc.mc
    omega = np.asarray(m.omega, float)
    Gp, Gpp = np.asarray(m.G_prime, float), np.asarray(m.G_double_prime, float)
    modG = np.sqrt(Gp ** 2 + Gpp ** 2)
    ok = (omega > 0) & (Gp > 0) & (Gpp > 0) & np.isfinite(Gp) & np.isfinite(Gpp)
    ok &= (modG >= modGstar_min) & (modG <= modGstar_max)
    if omega_range is not None:
        lo, hi = sorted(float(v) for v in omega_range)
        ok &= (omega >= lo) & (omega <= hi)
    if ok.sum() < 3:
        raise StepError("fewer than 3 points in the search range",
                        hint="Change modGstar_min, modGstar_max or omega_range")
    order = np.argsort(omega[ok])
    w = omega[ok][order]
    delta = np.arctan(Gpp[ok][order] / Gp[ok][order])
    modg = modG[ok][order]
    g = edge_guard if (2 * edge_guard < len(delta)) else 0
    i = int(np.argmin(delta[g:len(delta) - g])) + g
    gn0 = float(modg[i])
    me = rho * R_GAS * T0 / gn0
    ne = float(Mw / 1000.0 / me) if Mw else float("nan")
    return ScalarResult(values={
        "G_N0": gn0, "Me_app": me, "Ne": ne, "delta_min_deg": float(np.degrees(delta[i])),
        "omega_at_min": float(w[i]), "at_edge": bool(i <= g or i >= len(delta) - g - 1)})


@analysis_step("rheology.terminal_slopes", code_version=1, output=ScalarResult,
               inputs={"mc": "rheology.import_mc"})
def terminal_slopes(mc: MCResult, *, omega_range: list = REQUIRED) -> ScalarResult:
    """Slopes of log G' and log G'' against log ω in the terminal zone.

    ``omega_range = [ω_min, ω_max]`` is necessary. To find a range on a plot, use
    ``poly_package.plotting.pick_range`` in a notebook.

    Ideal terminal behavior gives n' = 2 and n'' = 1. Rouse behavior gives n' = n'' = 1/2.
    Results: ``n_prime``, ``n_double_prime`` and their intercepts (log10 Pa).
    """
    lo, hi = sorted(float(v) for v in omega_range)
    m = mc.mc
    out = {"omega_min": lo, "omega_max": hi}
    for name, G in (("n_prime", m.G_prime), ("n_double_prime", m.G_double_prime)):
        omega, G = np.asarray(m.omega, float), np.asarray(G, float)
        sel = (omega >= lo) & (omega <= hi) & (omega > 0) & (G > 0)
        if sel.sum() < 2:
            raise StepError(f"fewer than 2 points in omega_range {omega_range}",
                            hint="Use a wider omega_range")
        slope, intercept = np.polyfit(np.log10(omega[sel]), np.log10(G[sel]), 1)
        out[name] = float(slope)
        out[f"{name}_intercept"] = float(intercept)
    return ScalarResult(values=out)


def wlf(T, C1, C2, T_ref):
    """WLF equation in the form of the legacy code: ln aT = −C1 (T − T_ref) / (C2 + T − T_ref)."""
    return -C1 * (T - T_ref) / (C2 + (T - T_ref))


@analysis_step("rheology.wlf", code_version=1, output=ScalarResult,
               inputs={"mc": "rheology.import_mc"})
def wlf_fit(mc: MCResult, *, T_ref: Optional[float] = None,
            p0: list = (5.6, 150.0)) -> ScalarResult:
    """Fit the WLF equation to the TTS shift factors of the master curve.

    The fit uses ln aT (natural logarithm), as in the legacy code. Thus C1 is in units of ln.
    (C1 for log10 aT is C1 / ln 10.) T is in K (the file gives °C).

    ``T_ref``: the reference temperature (°C). If not given: the temperature with aT nearest to 1.
    Results: ``C1``, ``C2`` (K), ``dC1``, ``dC2`` (standard errors), ``T_ref`` (°C).
    """
    if mc.shift is None:
        raise StepError("the master curve has no shift factors",
                        hint="Add the ttsf_file template or column")
    s = mc.shift
    T = np.asarray(s.T, float) + 273.0
    aT = np.asarray(s.aT, float)
    ref = (float(T_ref) + 273.0) if T_ref is not None else float(T[np.argmin(np.abs(aT - 1))])
    popt, pcov = curve_fit(lambda t, c1, c2: wlf(t, c1, c2, ref), T, np.log(aT), list(p0))
    err = np.sqrt(np.diag(pcov))
    return ScalarResult(
        values={"C1": float(popt[0]), "C2": float(popt[1]), "dC1": float(err[0]),
                "dC2": float(err[1]), "T_ref": ref - 273.0},
        arrays={"T": T - 273.0, "ln_aT": np.log(aT),
                "ln_aT_fit": wlf(T, popt[0], popt[1], ref)})
