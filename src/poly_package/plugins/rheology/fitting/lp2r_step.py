"""The step ``rheology.lp2r``: LP2R fit with the glass block from an earlier KWW fit.

This is the staged protocol of the legacy code (``start_LP2R_fit.py``):

1. Fit one KWW to the glassy part of the master curve. Example::

       proj.run("rheology.fit", model=["KWW"], crop_MC=[0.9, 1e5],
                weights="logarithmic", fix_lamC=True, version="glass")

2. Fit LP2R. The glass block (G_glass, tau_glass, beta_glass) comes from step 1 and stays fixed.
   M_e, GN0 and tau_e are free.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from poly_package.api import (REQUIRED, AnalysisContext, MaterialProperty, ScalarResult, StepError,
                              Upstream, analysis_step, widen_to_include)

from ..models import LP2R
from ..result_types import CRSResult, FitResult, MCResult
from .engine import fit_rheology
from .fit_step import as_bounds, make_crs_fn

R_GAS = 8.314


@analysis_step("rheology.lp2r", code_version=2, output=FitResult,
               inputs={"mc": "rheology.import_mc", "crs": "rheology.crs",
                       "Mw": MaterialProperty("Mw"), "PDI": MaterialProperty("PDI"),
                       "glass": Upstream("rheology.fit", "glass"),
                       "plateau": Upstream("rheology.vgp_plateau", required=False)})
def lp2r(mc: MCResult, crs: CRSResult, Mw: float, PDI: float, glass: FitResult,
         plateau: Optional[ScalarResult], *, M_kuhn: float = REQUIRED,
         M_e: Optional[float] = None, GN0: Optional[float] = None, tau_e: float = REQUIRED,
         n_poly: int = 150, fit_M_kuhn: bool = False, fixed_glass: bool = True,
         bounds: Optional[list] = None, bounds_factor: float = 10.0,
         weights: Optional[str] = "y", crop_MC=False, crop_CRS=False, fix_lamC: bool = False,
         method: str = "Nelder-Mead", use_basinhopping: bool = False, niter: int = 5,
         max_iterations: float = 1e5, tol: float = 1e-8, seed: Optional[int] = 0,
         compute_crs: bool = True, rho: float = 1050.0, T0: float = 313.15,
         freq_ratio: float = 1.2, ctx: AnalysisContext) -> FitResult:
    """Fit the LP2R tube model. The glass block comes from a KWW fit (input ``glass``).

    Inputs:

    - ``Mw`` (g/mol), ``PDI``: material properties (columns of the materials sheet).
    - ``glass``: a ``rheology.fit`` result with one KWW (default version ``"glass"``).
    - ``plateau`` (optional): a ``rheology.vgp_plateau`` result. It gives the start value of GN0.

    Parameters:

    - ``M_kuhn`` (g/mol): the Kuhn molar mass. It is necessary. ``fit_M_kuhn`` sets if it is free.
    - ``M_e``, ``GN0``: start values. If you do not give them, GN0 comes from the plateau and
      M_e = ρ R T0 / GN0 (``rho`` in kg/m³, ``T0`` in K). ``GN0_from`` and ``M_e_from`` in
      ``info`` tell the origin: ``given`` or ``estimated (...)``.
    - ``tau_e``: start value (s). It is necessary: no estimate from the data is reliable.
    - ``fit_M_kuhn``: if False (default), M_kuhn stays fixed.
    - ``fixed_glass``: if True (default), the glass block stays fixed.
    - ``bounds``: one ``[low, high]`` for each free parameter. If you do not give them, each
      bound is the start value divided and multiplied by ``bounds_factor``
      (tau_e: by ``bounds_factor``²; beta_glass: 0.1 to 1).
    - ``n_poly``: the number of chains in the LP2R ensemble.
    - ``freq_ratio``: the ratio of two adjacent frequencies of the LP2R grid. The grid covers
      the frequencies of the master curve.
    - The other parameters are the same as in ``rheology.fit``.
    """
    if len(glass.models) != 1 or glass.models[0] != "KWW":
        raise StepError(f"the glass input must be a fit with one KWW, not {glass.models}",
                        hint="Run rheology.fit with model=['KWW'] and version='glass'")
    origin = {"GN0_from": "given" if GN0 is not None else "none",
              "M_e_from": "given" if M_e is not None else "none"}
    if GN0 is None and plateau is not None:
        g = plateau.values.get("G_N0")
        if g is not None and np.isfinite(g):
            GN0 = float(g)
            origin["GN0_from"] = "estimated (van Gurp-Palmen plateau)"
    if M_e is None and GN0 is not None and np.isfinite(GN0):
        M_e = float(rho * R_GAS * T0 / GN0 * 1000.0)
        origin["M_e_from"] = "estimated (rho R T0 / GN0)"
    if GN0 is None or M_e is None:
        raise StepError("no start value for GN0 or M_e",
                        hint="Run rheology.vgp_plateau first, or give GN0 and M_e")
    g_glass, tau_glass, beta_glass = (float(v) for v in glass.fit_values.p_fit)
    p0 = [float(M_kuhn), float(M_e), float(GN0), float(tau_e), g_glass, tau_glass, beta_glass]
    fixed = [not fit_M_kuhn, False, False, False] + [bool(fixed_glass)] * 3
    if bounds is None:
        f = float(bounds_factor)
        full = [[M_kuhn / f, M_kuhn * f], [M_e / f, M_e * f], [GN0 / f, GN0 * f],
                [tau_e / f ** 2, tau_e * f ** 2], [g_glass / f, g_glass * f],
                [tau_glass / f ** 2, tau_glass * f ** 2], [0.1, 1.0]]
        bounds = [b for b, fx in zip(full, fixed) if not fx]
    free = [v for v, fx in zip(p0, fixed) if not fx]
    b = [tuple(x) for x in widen_to_include([list(x) for x in as_bounds(bounds)], free)]

    lamC = float(crs.lamC) if (fix_lamC and crs.lamC is not None) else 0.0
    model = LP2R({"M_w": [float(Mw)], "PDI": [float(PDI)], "n_comp": 1, "w_comp": [1.0],
                  "p_type": [0], "n_poly": [int(n_poly)]}, freq_ratio=freq_ratio)
    res = fit_rheology(mc.mc, crs.crs, [model], target="MC", p0=p0, fixed=fixed, bounds=b,
                       weights=weights, crop_MC=crop_MC, crop_CRS=crop_CRS,
                       crs_fn=make_crs_fn(ctx.input_params.get("crs"), lamC),
                       compute_crs=compute_crs, method=method, use_basinhopping=use_basinhopping,
                       niter=niter, max_iterations=max_iterations, tol=tol, seed=seed)
    res.info.update(origin)
    return res
