"""Result types of a fit: the fitted values, the fitted curves, and the full fit.

``ModelFit`` has three fields:

- ``fit_values`` (``FitValues``): one value for each fit variable, with its label and unit;
- ``fit_curves`` (``FitCurves``): the data, the start curve, the fit curve and the components,
  all of the curve type of the data;
- ``info``: r², sse, success, message, number of evaluations, weights, and the origin of the
  start values and of the bounds.

``average`` accepts a list of each of the three types::

    average(fits)                              # a ModelFit: both parts averaged
    average([f.fit_values for f in fits])      # mean and standard deviation of each value
    average([f.fit_curves for f in fits])      # mean curves, with standard deviation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

from ..core.data import CurveSet
from ..core.result_types import Result, _is_number, _same


@dataclass(repr=False)
class FitValues(Result):
    """The fitted values: one value for each fit variable.

    ``fixed`` is True for a value that kept its start value. A fixed value has no bounds (NaN).
    An average has the mean in ``p_fit``, the standard deviation (ddof=1) in ``p_fit_std``,
    and the number of members in ``n``.
    """

    labels: list[str]
    units: list[str]
    p0: np.ndarray
    p_fit: np.ndarray
    fixed: np.ndarray
    bounds_lo: np.ndarray
    bounds_hi: np.ndarray
    p_fit_std: Optional[np.ndarray] = None
    n: int = 1

    @property
    def params(self) -> dict[str, float]:
        """Return the fitted values by label."""
        return {k: float(v) for k, v in zip(self.labels, self.p_fit)}

    def pack(self):
        arrays, scalars = super().pack()
        scalars["params"] = self.params          # readable in the YAML record
        if self.p_fit_std is not None:
            scalars["params_std"] = {k: float(v) for k, v in zip(self.labels, self.p_fit_std)}
        return arrays, scalars

    @classmethod
    def average(cls, members, *, log=False, n_points=100):
        labels = list(members[0].labels)
        if any(list(m.labels) != labels for m in members):
            raise ValueError("The members have different models or fit variables")

        def stack(name):
            return np.vstack([np.asarray(getattr(m, name), float) for m in members])

        def same_or_nan(name):
            s = stack(name)
            equal = np.all((s == s[0]) | (np.isnan(s) & np.isnan(s[0])), axis=0)
            return np.where(equal, s[0], np.nan)

        p = stack("p_fit")
        ddof = 1 if len(members) > 1 else 0
        fixed = np.all(np.vstack([np.asarray(m.fixed, bool) for m in members]), axis=0)
        return cls(labels=labels, units=list(members[0].units), p0=stack("p0").mean(axis=0),
                   p_fit=p.mean(axis=0), fixed=fixed, bounds_lo=same_or_nan("bounds_lo"),
                   bounds_hi=same_or_nan("bounds_hi"), p_fit_std=p.std(axis=0, ddof=ddof),
                   n=sum(int(m.n) for m in members))


@dataclass(repr=False)
class FitCurves(Result):
    """The curves of a fit, all of the curve type of ``data``.

    ``data`` is the fitted data (after a crop). ``init`` is the model with the start values,
    ``fit`` the model with the fitted values, ``components`` each model of the sum.
    ``data`` is ``None`` only in records converted from legacy dumps.
    """

    data: Optional[CurveSet] = None
    init: Optional[CurveSet] = None
    fit: Optional[CurveSet] = None
    components: list[CurveSet] = field(default_factory=list)


@dataclass(repr=False)
class ModelFit(Result):
    """A fit of a sum of models to one curve set. See the module docstring."""

    models: list[str]
    fit_values: FitValues
    fit_curves: FitCurves
    info: dict[str, Any] = field(default_factory=dict)

    @property
    def params(self) -> dict[str, float]:
        """Return the fitted values by label."""
        return self.fit_values.params

    @classmethod
    def average(cls, members, *, log=False, n_points=100):
        """Average field by field (see ``Result.average``).

        ``info`` keeps the entries that have the same value in all members, for example
        ``target`` and ``weights``. The other entries (r², sse, …) are different, so they go.
        """
        avg = super().average(members, log=log, n_points=n_points)
        first = members[0].info
        avg.info = {k: v for k, v in first.items()
                    if all(k in m.info and _same(m.info[k], v) for m in members[1:])}
        return avg

    @classmethod
    def numbers(cls, outputs):
        out = {}
        for k, v in ((outputs.get("fit_values") or {}).get("params") or {}).items():
            if _is_number(v):
                out[k] = float(v)
        for k, v in (outputs.get("info") or {}).items():
            if k.startswith("r2") and _is_number(v):
                out[k] = float(v)
        return out
