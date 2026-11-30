"""The step ``rheology.fit``: fit a sum of models to the master curve or to the CRS."""

from __future__ import annotations

from typing import Any, Optional

import numpy as np

from poly_package.api import REQUIRED, AnalysisContext, analysis_step, get_model, widen_to_include

from ..crs import crs as crs_step
from ..crs import mc_to_crs, respect_par
from ..result_types import CRSResult, FitResult, MCResult
from .engine import fit_rheology
from .estimate import bounds_from_window, p0_from_crs


def make_crs_fn(crs_params: Optional[dict[str, Any]], lamC: float):
    """Return a function MC -> CRS with the ReSpect parameters of the input CRS and a fixed lamC.

    A parameter that is missing or ``None`` in ``crs_params`` (for example in a converted legacy
    record) gets the default of ``rheology.crs``.
    """
    defaults = crs_step.analysis_step.params
    vals = {k: (crs_params or {}).get(k) for k in defaults}
    vals = {k: (defaults[k] if v is None else v) for k, v in vals.items()}
    vals["lamC"] = float(lamC)
    par = respect_par(**vals)
    return lambda mc: mc_to_crs(mc, par)[0]


def as_bounds(bounds) -> Optional[list[tuple]]:
    """Change bounds from YAML lists into tuples."""
    if bounds is None:
        return None
    return [tuple(b) for b in bounds]


def sort_components(res: FitResult, key: str) -> FitResult:
    """Put the components in order of the fit variable ``key`` (only if all models are the same)."""
    if len(set(res.models)) != 1 or len(res.models) < 2:
        return res
    names = [v.name for v in get_model(res.models[0]).variables]
    if key not in names:
        return res
    n, k = len(names), names.index(key)
    fv = res.fit_values
    order = np.argsort([fv.p_fit[i * n + k] for i in range(len(res.models))])
    if np.all(order == np.arange(len(order))):
        return res
    idx = np.concatenate([np.arange(i * n, (i + 1) * n) for i in order])
    fv.p0, fv.p_fit, fv.fixed = fv.p0[idx], fv.p_fit[idx], fv.fixed[idx]
    fv.bounds_lo, fv.bounds_hi = fv.bounds_lo[idx], fv.bounds_hi[idx]
    for curves in (res.fit_curves, res.other):
        if curves is not None and curves.components:
            curves.components = [curves.components[i] for i in order]
    return res


@analysis_step("rheology.fit", code_version=1, output=FitResult,
               inputs={"mc": "rheology.import_mc", "crs": "rheology.crs"})
def fit(mc: MCResult, crs: CRSResult, *, model: list = REQUIRED, target: str = "MC",
        p0: Optional[list] = None, fixed: Optional[list] = None, bounds: Optional[list] = None,
        weights: Optional[str] = "y", crop_MC=False, crop_CRS="strict", fix_lamC: bool = False,
        method: str = "Nelder-Mead", use_basinhopping: bool = False, niter: int = 5,
        max_iterations: float = 1e5, tol: float = 1e-8, seed: Optional[int] = 0,
        compute_crs: bool = True, sort_by: Optional[str] = "tau",
        ctx: AnalysisContext) -> FitResult:
    """Fit a sum of models to the master curve (target "MC") or to the CRS (target "CRS").

    Parameters:

    - ``model``: the model names, for example ``["KWW", "KWW", "KWW"]``.
      Models: ``KWW``, ``MaxwellElement``, ``HN``, and the models of other plugins
      (``poly_package.fitting.models()``). Use ``rheology.lp2r`` for LP2R.
    - ``p0``: the start values (all fit variables, in model order). If you do not give it, the
      step estimates it from the CRS (only for models with an estimate: ``KWW``, ``MaxwellElement``).
    - ``fixed``: one True/False for each fit variable. True keeps the start value.
    - ``bounds``: one ``[low, high]`` for each free fit variable. If you do not give them, the
      step estimates them from the measured window (only if all models have an estimate).
    - ``weights``: ``None``, ``"y"``, ``"sqrt(y)"`` or ``"logarithmic"``.
    - ``crop_MC``: ``False`` or ``[ω_min, ω_max]``. The fit uses only this ω range.
    - ``crop_CRS``: ``"strict"``, ``"medium"``, ``[λ_min, λ_max]`` or ``False``.
    - ``fix_lamC``: if True, the CRS of the model curves uses the lamC of the input CRS.
      If False, ReSpect finds a new lamC (L-curve) for each curve.
    - ``method``, ``use_basinhopping``, ``niter``, ``max_iterations``, ``tol``, ``seed``: optimizer.
      ``max_iterations`` is the maximum number of evaluations (default 1e5, as in the legacy
      workloads; with 1e7 a fit that does not converge can take hours).
    - ``compute_crs``: if False, the step does not calculate the CRS of the model curves
      (faster; then r2_H is not available for target "MC").
    - ``sort_by``: if all models are the same, put the components in order of this fit variable.

    The record contains the fitted values with labels (for example ``KWW1.tau``) in
    ``fit_values``, the curves in ``fit_curves`` and ``other``, and r2_G, r2_H in ``info``.
    ``p0_from`` and ``bounds_from`` in ``info`` tell the origin of the start values and of the
    bounds: ``given``, ``estimated (...)`` or ``none``.
    """
    names = list(model)
    origin = {"p0_from": "given", "bounds_from": "given" if bounds is not None else "none"}
    if p0 is None:
        p0 = p0_from_crs(names, crs.crs, mc.mc)     # StepError for a model without an estimate
        origin["p0_from"] = "estimated (CRS features)"
    models = [get_model(n)() for n in names]
    if bounds is None and all(m.has_estimate() for m in models):
        bounds = bounds_from_window(models, mc.mc, fixed, p0)
        origin["bounds_from"] = "estimated (measured window)"
    lamC = float(crs.lamC) if (fix_lamC and crs.lamC is not None) else 0.0
    crs_fn = make_crs_fn(ctx.input_params.get("crs"), lamC)
    b = as_bounds(bounds)
    if b is not None:
        free = np.asarray(p0, float)[~np.asarray(fixed if fixed is not None
                                                  else [False] * len(p0), bool)]
        b = [tuple(x) for x in widen_to_include([list(x) for x in b], list(free))]
    res = fit_rheology(mc.mc, crs.crs, models, target=target, p0=p0, fixed=fixed, bounds=b,
                       weights=weights, crop_MC=crop_MC, crop_CRS=crop_CRS, crs_fn=crs_fn,
                       compute_crs=compute_crs, method=method, use_basinhopping=use_basinhopping,
                       niter=niter, max_iterations=max_iterations, tol=tol, seed=seed)
    res.info.update(origin)
    return sort_components(res, sort_by) if sort_by else res
