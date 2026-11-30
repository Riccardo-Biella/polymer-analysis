"""Start values and bounds from the data (no values tuned on one material).

Start values (``p0_from_crs``):

1. Use the CRS in the reliable window e^(π/2)/ω_max ≤ λ ≤ e^(−π/2)/ω_min.
2. Find the features of ln H against ln λ: first the peaks (most prominent first), then, if
   necessary, shoulders (maxima of the negative curvature −d²(ln H)/d(ln λ)²).
3. Divide the λ axis at the mid points (in ln λ) between the features.
   The area ∫ H d ln λ of each part is the modulus of that component.
4. Components get the features in order of λ: component 1 is the fastest.

Each model gives its start values from one feature (``Model.estimate(feature)``):

- ``KWW``: A = area, tau = λ of the feature, beta = 0.5.
- ``MaxwellElement``: A = H at the feature, tau = λ of the feature,
  sigma = (width of the part in ln λ) / 4.

A model without ``estimate`` needs ``p0``.

Bounds (``bounds_from_window``), for the free fit variables only, by the ``kind`` of each variable:

- ``modulus``: from 1e-6 · max(G') to 10 · max(G');
- ``time``: from 1/(ω_max · margin) to margin/ω_min;
- ``width``: 0.05 to 5;
- no kind: the limits of the variable (KWW beta: 0.15 to 1, because pyKWW cannot integrate
  for beta < 0.15).

If a start value is outside its bounds, the bounds become wider to include it (factor 2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence

import numpy as np
from scipy.signal import find_peaks

from poly_package.api import Model, StepError, as_model, get_model

from ..data import CRSData, MasterCurve


@dataclass(frozen=True)
class CRSFeature:
    """One peak or shoulder of a CRS: λ (s), H (Pa), the area of its part (Pa), the width (ln λ)."""

    tau: float
    H: float
    area: float
    width: float


def reliable_window(omega: np.ndarray) -> tuple[float, float]:
    """Return (λ_min, λ_max) = (e^(π/2)/ω_max, e^(−π/2)/ω_min)."""
    w = np.asarray(omega, float)
    w = w[w > 0]
    return float(np.exp(np.pi / 2) / w.max()), float(np.exp(-np.pi / 2) / w.min())


def crs_features(crs: CRSData, n: int, window: Optional[tuple[float, float]] = None,
                 smooth: int = 5, edge: int = 2, min_sep: float = 1.0) -> list[CRSFeature]:
    """Find ``n`` peaks or shoulders in the CRS. Return them in order of λ.

    1. Peaks of ln H (most prominent first).
    2. If there are fewer than ``n`` peaks: shoulders, that is maxima of the negative
       curvature −d²(ln H)/d(ln λ)², at least ``min_sep`` (in ln λ) from the features found.

    ``edge`` points at each end of the window are not used.
    Each item is a ``CRSFeature``: ``tau`` (s), ``H`` (Pa), ``area`` (Pa), ``width`` (in ln λ).
    """
    lam = np.asarray(crs.lambda_, float)
    H = np.asarray(crs.H, float)
    ok = (lam > 0) & (H > 0) & np.isfinite(H)
    lam, H = lam[ok], H[ok]
    order = np.argsort(lam)
    lam, H = lam[order], H[order]
    x, y = np.log(lam), np.log(H)
    if smooth > 1 and len(y) > smooth:
        y = np.convolve(np.pad(y, smooth // 2, mode="edge"), np.ones(smooth) / smooth, mode="valid")
    inside = np.ones_like(lam, bool) if window is None else (lam >= window[0]) & (lam <= window[1])
    pos = np.flatnonzero(inside)
    if len(pos) > 2 * edge:
        inside[pos[:edge]] = False
        inside[pos[-edge:]] = False

    chosen: list[int] = []
    peaks, props = find_peaks(np.where(inside, y, -np.inf), prominence=0.05)
    for i in peaks[np.argsort(props["prominences"])[::-1]]:
        if len(chosen) < n:
            chosen.append(int(i))
    if len(chosen) < n:
        curv = -np.gradient(np.gradient(y, x), x)
        cand, _ = find_peaks(np.where(inside, curv, -np.inf))
        for i in cand[np.argsort(curv[cand])[::-1]]:
            if len(chosen) >= n:
                break
            if all(abs(x[i] - x[j]) >= min_sep for j in chosen):
                chosen.append(int(i))
    if len(chosen) < n:
        raise StepError(
            f"the CRS has {len(chosen)} clear peaks or shoulders in the reliable window, "
            f"but the fit has {n} components",
            hint="Give p0, use fewer components, or use a CRS with more detail")
    best = np.sort(np.array(chosen))
    edges = np.concatenate(([x[0]], (x[best[:-1]] + x[best[1:]]) / 2, [x[-1]]))
    out = []
    for k, i in enumerate(best):
        seg = (x >= edges[k]) & (x <= edges[k + 1])
        area = float(np.trapezoid(H[seg], x[seg])) if seg.sum() > 1 else float(H[i])
        out.append(CRSFeature(tau=float(lam[i]), H=float(H[i]), area=area,
                              width=float(edges[k + 1] - edges[k])))
    return out


def p0_from_crs(models: Sequence[Any], crs: CRSData, mc: MasterCurve) -> list[float]:
    """Return start values for ``models`` from the features of the CRS (see the module docstring).

    ``models``: model names, classes or instances.
    """
    classes = [_model_class(m) for m in models]
    bad = [c.name for c in classes if not c.has_estimate()]
    if bad:
        raise StepError(f"no estimate of start values for model(s) {', '.join(sorted(set(bad)))}",
                        hint="Give p0")
    feats = crs_features(crs, len(models), reliable_window(mc.omega))
    p0: list[float] = []
    for m, f in zip(models, feats):
        p0 += [float(v) for v in as_model(m).estimate(f)]
    return p0


def _model_class(m: Any) -> type[Model]:
    """Return the model class of a name, a class or an instance (without a new instance)."""
    if isinstance(m, Model):
        return type(m)
    return m if isinstance(m, type) else get_model(str(m))


def bounds_from_window(models: Sequence[Any], mc: MasterCurve, fixed=None, p0=None,
                       margin: float = 10.0) -> list[list[float]]:
    """Return bounds for the free fit variables (see the module docstring)."""
    w = np.asarray(mc.omega, float)
    w = w[w > 0]
    gmax = float(np.nanmax(mc.G_prime))
    by_kind = {"modulus": [1e-6 * gmax, 10 * gmax], "time": [1 / (w.max() * margin), margin / w.min()],
               "width": [0.05, 5.0]}
    full: list[list[float]] = []
    for m in models:
        for v in (m.variables if isinstance(m, Model) else _model_class(m).variables):
            if v.kind in by_kind:
                full.append(list(by_kind[v.kind]))
            else:
                full.append([float(v.limits[0]), float(v.limits[1])])
    fixed = np.zeros(len(full), bool) if fixed is None else np.asarray(fixed, bool)
    if p0 is not None:
        for k, v in enumerate(p0):
            lo, hi = full[k]
            if v < lo:
                full[k][0] = v / 2 if v > 0 else v * 2
            if v > hi:
                full[k][1] = v * 2 if v > 0 else v / 2
    return [b for b, f in zip(full, fixed) if not f]
