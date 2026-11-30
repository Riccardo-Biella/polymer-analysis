"""The rheology fit: master curves (MC) and relaxation spectra (CRS) on the generic fit engine.

``fit_rheology`` does only what is special to rheology. The fit itself is ``fit_models``:

1. Crop the master curve (``crop_MC``) and the CRS (``crop_CRS``).
2. Select the target data (MC or CRS). Wrap each model that gives the other domain in a
   converter (``converters.py``).
3. Fit with ``fit_models``.
4. Calculate the curves in the other domain: the CRS of the MC curves (ReSpect, ``crs_fn``,
   only if ``compute_crs``), or the MC of the CRS curves (``crs_to_mc``). Calculate r2_G and r2_H.

The crop logic, the conversions and r² are the legacy ``MCCRSFitting`` without change.
"""

from __future__ import annotations

from typing import Callable, Optional, Sequence

import numpy as np

from poly_package.api import FitCurves, Model, UserError, fit_models, r2

from ..crs import crs_to_mc
from ..data import CRSData, MasterCurve
from ..result_types import FitResult
from .converters import CRSOnMC, MCOnCRS


def crop_mc(mc: MasterCurve, crop) -> MasterCurve:
    """Keep only the MC points with ``crop[0] <= ω <= crop[1]``. ``False`` keeps all points."""
    omega = np.asarray(mc.omega, float)
    gp, gpp = np.asarray(mc.G_prime, float), np.asarray(mc.G_double_prime, float)
    if crop is False or crop is None:
        return MasterCurve(omega=omega, G_prime=gp, G_double_prime=gpp)
    if not (isinstance(crop, (list, tuple)) and len(crop) == 2 and crop[0] < crop[1]):
        raise UserError(f"crop_MC must be False or [omega_min, omega_max], not {crop!r}")
    mask = (omega >= crop[0]) & (omega <= crop[1])
    if mask.sum() < 3:
        raise UserError(f"crop_MC={crop} keeps fewer than 3 points of the master curve")
    return MasterCurve(omega=omega[mask], G_prime=gp[mask], G_double_prime=gpp[mask])


def crop_crs(crs: CRSData, crop, omega) -> tuple[CRSData, Optional[np.ndarray]]:
    """Keep only the CRS points in the reliable λ window. Return (CRS, mask or None).

    - ``"strict"``: e^(π/2)/ω_max ≤ λ ≤ e^(−π/2)/ω_min;
    - ``"medium"``: 1/ω_max ≤ λ ≤ 1/ω_min;
    - ``[λ_min, λ_max]``: a window that you give;
    - ``False``: keep all points.

    ``omega`` is the ω of the full master curve.
    """
    lam, H = np.asarray(crs.lambda_, float), np.asarray(crs.H, float)
    if crop is False or crop is None:
        return CRSData(lambda_=lam, H=H), None
    w = np.asarray(omega, float)
    if crop == "strict":
        tmin, tmax = np.exp(np.pi / 2) / w.max(), np.exp(-np.pi / 2) / w.min()
    elif crop == "medium":
        tmin, tmax = 1 / w.max(), 1 / w.min()
    elif isinstance(crop, (list, tuple)) and len(crop) == 2 and crop[0] < crop[1]:
        tmin, tmax = crop
    else:
        raise UserError(f"crop_CRS must be 'strict', 'medium', [min, max] or False, not {crop!r}")
    mask = (lam >= tmin) & (lam <= tmax)
    return CRSData(lambda_=lam[mask], H=H[mask]), mask


def fit_rheology(mc: MasterCurve, crs: Optional[CRSData], models: Sequence[Model], *,
                 target: str = "MC", p0, fixed=None, bounds=None, weights: Optional[str] = "y",
                 crop_MC=False, crop_CRS=False,
                 crs_fn: Optional[Callable[[MasterCurve], CRSData]] = None,
                 compute_crs: bool = True, **optimizer) -> FitResult:
    """Fit a sum of models to the master curve (``target="MC"``) or to the CRS (``"CRS"``).

    See the module docstring. ``optimizer``: the arguments of ``least_squares``.
    """
    mc_exp = crop_mc(mc, crop_MC)
    crs_exp, mask_crs = (crop_crs(crs, crop_CRS, mc.omega) if crs is not None else (None, None))
    if target == "MC":
        data = mc_exp
    elif target == "CRS":
        if crs_exp is None:
            raise UserError("target='CRS' needs a CRS input")
        data = crs_exp
    else:
        raise UserError(f"target must be 'MC' or 'CRS', not {target!r}")

    wrapped = []
    for m in models:
        if issubclass(m.output, type(data)):
            wrapped.append(m)
        elif target == "CRS":
            if crs_fn is None:
                raise UserError("A model that gives MC needs crs_fn for target='CRS'")
            wrapped.append(MCOnCRS(m, mc_exp.omega, crs_fn, mask_crs))
        else:
            if crs_exp is None:
                raise UserError(f"Model {m.name} gives a CRS: the fit needs a CRS input")
            wrapped.append(CRSOnMC(m, crs_exp.lambda_))

    mf = fit_models(wrapped, data, p0=p0, fixed=fixed, bounds=bounds, weights=weights, **optimizer)
    fc = mf.fit_curves
    if target == "MC":
        r2_G, r2_H = mf.info["r2"], None
        if compute_crs and crs_fn is not None:
            other = FitCurves(data=crs_exp, init=crs_fn(fc.init), fit=crs_fn(fc.fit),
                              components=[crs_fn(c) for c in fc.components])
        else:
            other = FitCurves(data=crs_exp) if crs_exp is not None else None
        if other is not None and other.fit is not None and crs_exp is not None:
            h = np.asarray(other.fit.H, float)
            if len(h) != len(crs_exp.H):
                lam, pos = np.asarray(other.fit.lambda_, float), h > 0
                h = np.exp(np.interp(np.log(crs_exp.lambda_), np.log(lam[pos]), np.log(h[pos])))
            r2_H = r2(crs_exp.H, h)
    else:
        w = mc_exp.omega
        other = FitCurves(data=mc_exp, init=crs_to_mc(w, fc.init), fit=crs_to_mc(w, fc.fit),
                          components=[crs_to_mc(w, c) for c in fc.components])
        gstar = np.concatenate((mc_exp.G_prime, mc_exp.G_double_prime))
        r2_G = r2(gstar, np.concatenate((other.fit.G_prime, other.fit.G_double_prime)))
        r2_H = mf.info["r2"]

    info = {"target": target, **mf.info, "r2_G": r2_G, "r2_H": r2_H}
    return FitResult(models=mf.models, fit_values=mf.fit_values, fit_curves=fc, info=info,
                     other=other)
