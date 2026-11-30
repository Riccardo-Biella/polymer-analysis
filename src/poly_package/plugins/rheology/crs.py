"""Continuous relaxation spectrum (CRS) with ReSpect, and the inverse calculation."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import integrate

from poly_package.api import analysis_step

from .data import CRSData, MasterCurve
from .respect.ReSpect import getContSpec
from .result_types import CRSResult, MCResult


def respect_par(*, ns, FreqEnd, lamC, SmFacLam, lam_min, lam_max, lamDensity, rho_cutoff,
                plateau) -> dict[str, Any]:
    """Return the parameter dictionary that ``getContSpec`` needs."""
    return {"ns": int(ns), "FreqEnd": int(FreqEnd), "lamC": float(lamC),
            "SmFacLam": float(SmFacLam), "lam_min": float(lam_min), "lam_max": float(lam_max),
            "lamDensity": int(lamDensity), "rho_cutoff": float(rho_cutoff),
            "plateau": bool(plateau), "verbose": False, "plotting": False, "GexpFile": ""}


def mc_to_crs(mc: MasterCurve, par: dict[str, Any]) -> tuple[CRSData, float]:
    """Calculate the CRS of a master curve with ReSpect. Return (CRS, lamC)."""
    s, Hc, _G0, lamC = getContSpec(par, np.asarray(mc.omega), np.asarray(mc.G_prime),
                                   np.asarray(mc.G_double_prime))
    return CRSData(lambda_=s, H=np.exp(Hc)), float(lamC)


def crs_to_mc(omega: np.ndarray, crs: CRSData) -> MasterCurve:
    """Calculate G'(ω) and G''(ω) from a relaxation spectrum H(λ).

    G'(ω)  = ∫ H(λ) ω²λ² / (1 + ω²λ²) d ln λ
    G''(ω) = ∫ H(λ) ωλ / (1 + ω²λ²) d ln λ
    """
    w = np.asarray(omega, dtype=float)
    t = np.asarray(crs.lambda_, dtype=float)
    H = np.asarray(crs.H, dtype=float)
    wt = np.outer(w, t)
    gp = H * wt ** 2 / (1 + wt ** 2) / t
    gpp = H * wt / (1 + wt ** 2) / t
    Gp = integrate.simpson(gp, x=t, axis=1)
    Gpp = integrate.simpson(gpp, x=t, axis=1)
    return MasterCurve(omega=w, G_prime=Gp, G_double_prime=Gpp)


@analysis_step("rheology.crs", code_version=1, output=CRSResult,
               inputs={"mc": "rheology.import_mc"})
def crs(mc: MCResult, *, ns: int = 110, FreqEnd: int = 3, lamC: float = 0.0,
        SmFacLam: float = 0.0, lam_min: float = 1e-10, lam_max: float = 1e3,
        lamDensity: int = 3, rho_cutoff: float = 0.0, plateau: bool = False) -> CRSResult:
    """Calculate the continuous relaxation spectrum with ReSpect (Takeh and Shanbhag).

    Parameters:

    - ``ns``: the number of λ points of the spectrum (typical: 50 to 100).
    - ``FreqEnd``: the λ window. 1: lenient (wider), 2: λ = 1/ω, 3: strict (narrower).
    - ``lamC``: the regularisation parameter. 0: ReSpect finds it with the L-curve.
    - ``SmFacLam``: a factor on lamC, from -1 (lowest) to 1 (highest). 0: no change.
    - ``lam_min``, ``lam_max``, ``lamDensity``: the range and density of the L-curve search.
    - ``rho_cutoff``: the maximum mean error per point for the L-curve corner.
    - ``plateau``: if True, also fit a plateau modulus G0.

    The defaults are the values of ``analysis_parameters.dat`` in the legacy code.
    The record keeps the selected lamC in ``outputs.lamC``.
    """
    par = respect_par(ns=ns, FreqEnd=FreqEnd, lamC=lamC, SmFacLam=SmFacLam, lam_min=lam_min,
                      lam_max=lam_max, lamDensity=lamDensity, rho_cutoff=rho_cutoff,
                      plateau=plateau)
    data, lam = mc_to_crs(mc.mc, par)
    return CRSResult(crs=data, lamC=lam)
