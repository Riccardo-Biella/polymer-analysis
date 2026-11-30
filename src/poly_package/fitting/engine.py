"""The fit engine: least squares for a sum of models on any curve set.

Two levels:

- ``fit_models(models, data, ...)``: fit a sum of models to one curve set (a master curve,
  a CRS, a DSC cycle, a stress-strain curve, ...). It returns a ``ModelFit`` with the fitted
  values (``fit_values``), the curves (``fit_curves``) and ``info``.
- ``least_squares(predict, y, p0, ...)``: the optimizer for any function
  ``predict(values) -> y_model``. ``fit_models`` uses it.

The objective is the sum of the squared, weighted residuals:

- ``weights=None``: (y_model - y)²;
- ``weights="y"``: ((y_model - y) / y)²;
- ``weights="sqrt(y)"``: ((y_model - y) / √y)²;
- ``weights="logarithmic"``: (ln y_model - ln y)².

The optimizer is scipy ``minimize`` (default Nelder-Mead), optionally inside ``basinhopping``.
A fixed value keeps its start value. The bounds apply to the free values only.
This is the objective and the optimizer of the legacy ``MCCRSFitting``, without change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

import numpy as np
from scipy.optimize import basinhopping, minimize

from ..core.data import CurveSet
from ..core.errors import StepError, UserError
from .model import Model, as_model, param_labels
from .results import FitCurves, FitValues, ModelFit


@dataclass
class FitOutcome:
    """The result of ``least_squares``. ``bounds_lo`` and ``bounds_hi`` are NaN for fixed values."""

    p0: np.ndarray
    p_fit: np.ndarray
    fixed: np.ndarray
    bounds_lo: np.ndarray
    bounds_hi: np.ndarray
    success: bool
    sse: float
    message: str
    nfev: int


def least_squares(predict: Callable[[np.ndarray], np.ndarray], y, p0, *,
                  fixed=None, bounds=None, limits: Optional[Sequence[tuple]] = None,
                  weights: Optional[str] = "y", method: str = "Nelder-Mead",
                  use_basinhopping: bool = False, niter: int = 5,
                  max_iterations: float = 1e5, tol: float = 1e-8,
                  seed: Optional[int] = 0) -> FitOutcome:
    """Minimize the weighted squared residuals of ``predict(values)`` against ``y``.

    - ``predict``: a function of all values (fixed and free) that returns the model on the
      grid of ``y``. If it raises an exception, the objective is infinite.
    - ``fixed``: one True/False for each value. True keeps the start value.
    - ``bounds``: one ``(low, high)`` for each free value. ``None``: ``limits`` (one pair for
      each value) of the free values, or no bounds.
    - ``weights``, ``method``, ``use_basinhopping``, ``niter``, ``max_iterations``, ``tol``,
      ``seed``: see the module docstring. ``max_iterations`` is the maximum number of evaluations.
    """
    y = np.asarray(y, dtype=float)
    p0 = np.array(p0, dtype=float)
    n = len(p0)
    fixed = np.zeros(n, bool) if fixed is None else np.array(fixed, dtype=bool)
    if len(fixed) != n:
        raise UserError(f"fixed has {len(fixed)} values, but the models need {n}")
    p0_free = p0[~fixed]

    if bounds is None:
        lims = limits if limits is not None else [(None, None)] * n
        bounds = [tuple(b) for b, f in zip(lims, fixed) if not f]
    bounds = [tuple(float(v) if v is not None else None for v in b) for b in bounds]
    if len(bounds) != len(p0_free):
        raise UserError(f"bounds has {len(bounds)} pairs, but there are {len(p0_free)} "
                        "free parameters (give bounds only for the parameters that are not fixed)")
    for i, (lo, hi) in enumerate(bounds):
        if lo is not None and hi is not None and lo >= hi:
            raise UserError(f"bounds[{i}] = ({lo}, {hi}): the low value must be less than the high value")

    use_log = False
    if weights in (None, "none", "None"):
        w = np.ones_like(y)
    elif weights == "y":
        w = y
    elif weights == "sqrt(y)":
        w = np.sqrt(y)
    elif weights == "logarithmic":
        w = np.ones_like(y)
        use_log = True
    else:
        raise UserError(f"weights must be None, 'y', 'sqrt(y)' or 'logarithmic', not {weights!r}")

    def objective(p_free) -> float:
        try:
            values = p0.copy()
            values[~fixed] = p_free
            y_model = predict(values)
            if use_log:
                r = (np.log(y_model) - np.log(y)) / w
            else:
                r = (y_model - y) / w
            return float(np.sum(r ** 2))
        except Exception:
            return np.inf

    maxit = int(max_iterations)
    minimizer_kwargs = {"method": method, "bounds": bounds, "tol": tol,
                        "options": {"maxiter": maxit, "disp": False}}
    if method == "Nelder-Mead":
        minimizer_kwargs["options"]["maxfev"] = maxit
    elif method == "L-BFGS-B":
        minimizer_kwargs["options"]["maxfun"] = maxit

    if use_basinhopping:
        res = basinhopping(objective, x0=p0_free, minimizer_kwargs=minimizer_kwargs,
                           niter=int(niter), disp=False, rng=seed)
        success = bool(getattr(res, "lowest_optimization_result", res).success)
    else:
        res = minimize(objective, x0=p0_free, **minimizer_kwargs)
        success = bool(res.success)

    p_fit = p0.copy()
    p_fit[~fixed] = res.x
    lo = np.full(n, np.nan)
    hi = np.full(n, np.nan)
    for k, (b_lo, b_hi) in zip(np.flatnonzero(~fixed), bounds):
        lo[k] = np.nan if b_lo is None else b_lo
        hi[k] = np.nan if b_hi is None else b_hi
    return FitOutcome(p0=p0.copy(), p_fit=p_fit, fixed=fixed.copy(), bounds_lo=lo, bounds_hi=hi,
                      success=success, sse=float(res.fun),
                      message=str(getattr(res, "message", "")), nfev=int(getattr(res, "nfev", 0)))


def evaluate_parts(models: Sequence[Model], x: np.ndarray, values) -> tuple[list[np.ndarray], np.ndarray]:
    """Return (the values of each model, their sum) on ``x`` for all fit values ``values``."""
    parts = []
    total = None
    start = 0
    for m in models:
        y = m.evaluate(x, *values[start:start + m.n_variables])
        parts.append(y)
        total = (np.zeros_like(np.asarray(y), dtype=float) if total is None else total) + y
        start += m.n_variables
    return parts, total


def fit_models(models: Sequence[Any], data: CurveSet, *, p0=None, fixed=None, bounds=None,
               weights: Optional[str] = "y", **optimizer) -> ModelFit:
    """Fit a sum of models to the curve set ``data``. Return a ``ModelFit``.

    - ``models``: model names, classes or instances. Each model gives the y channels of the
      type of ``data``, on ``data.x()``.
    - ``p0``: the start values (all fit variables, in model order). If you do not give it and
      there is one model with an estimate, the estimate gives them.
    - ``fixed``, ``bounds``, ``weights`` and the optimizer arguments: see ``least_squares``.
      ``bounds=None`` uses the limits of the fit variables.
    """
    models = [as_model(m) for m in models]
    x = np.asarray(data.x(), dtype=float)
    y = np.concatenate([np.asarray(getattr(data, f), dtype=float) for f in type(data).y_fields])
    n_par = sum(m.n_variables for m in models)

    p0_from = "given"
    if p0 is None:
        if len(models) == 1 and models[0].has_estimate():
            try:
                p0 = models[0].estimate(data)
            except (AttributeError, TypeError, ValueError) as e:
                raise StepError(f"{models[0].name}: no estimate from a {type(data).__name__} ({e})",
                                hint="Give p0")
            p0_from = f"estimated ({models[0].name})"
        else:
            raise StepError("no start values for " + ", ".join(m.name for m in models),
                            hint="Give p0")
    p0 = np.array(p0, dtype=float)
    if len(p0) != n_par:
        raise UserError(f"p0 has {len(p0)} values, but the models need {n_par} "
                        f"({', '.join(f'{m.name}: {m.n_variables}' for m in models)})")

    limits = [lim for m in models for lim in m.limits]
    out = least_squares(lambda v: evaluate_parts(models, x, v)[1], y, p0, fixed=fixed,
                        bounds=bounds, limits=limits, weights=weights, **optimizer)
    _, init_sum = evaluate_parts(models, x, out.p0.copy())
    fit_parts, fit_sum = evaluate_parts(models, x, out.p_fit.copy())

    curves = FitCurves(data=data, init=curve_like(data, init_sum), fit=curve_like(data, fit_sum),
                       components=[curve_like(data, p) for p in fit_parts])
    values = FitValues(labels=param_labels(models), units=[u for m in models for u in m.units],
                       p0=out.p0, p_fit=out.p_fit, fixed=out.fixed, bounds_lo=out.bounds_lo,
                       bounds_hi=out.bounds_hi)
    info = {"weights": weights, "r2": r2(y, np.asarray(fit_sum, float)), "sse": out.sse,
            "success": out.success, "message": out.message, "nfev": out.nfev,
            "p0_from": p0_from, "bounds_from": "given" if bounds is not None else "limits"}
    return ModelFit(models=[m.name for m in models], fit_values=values, fit_curves=curves, info=info)


def curve_like(data: CurveSet, y) -> CurveSet:
    """Return a curve set of the type of ``data``, on its x, with the flat model values ``y``."""
    cls = type(data)
    x = data.x()
    y = np.asarray(y)
    n = len(x)
    kwargs = {cls.x_field: x}
    for i, name in enumerate(cls.y_fields):
        kwargs[name] = y[i * n:(i + 1) * n]
    return cls(**kwargs)


def r2(y_true, y_pred) -> float:
    """r² with the weights y (as the legacy code: sklearn ``r2_score`` with ``sample_weight=y``)."""
    from sklearn.metrics import r2_score
    return float(r2_score(y_true, y_pred, sample_weight=y_true))


def widen_to_include(bounds: list[list[float]], values: list[float]) -> list[list[float]]:
    """Make each (low, high) pair wider (factor 2) when it does not include its value."""
    out = []
    for (lo, hi), v in zip(bounds, values):
        lo2 = min(lo, v / 2 if v > 0 else v * 2) if v < lo else lo
        hi2 = max(hi, v * 2 if v > 0 else v / 2) if v > hi else hi
        out.append([lo2, hi2])
    return out
