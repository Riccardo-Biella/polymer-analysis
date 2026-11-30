"""Curve sets: typed groups of curves.

A curve set is a group of curves with one common x array. Each curve is one y array.
For example, a ``MasterCurve`` has the x array ω and the curves G' and G''.

``CurveSet`` is the template for all curve sets. A subclass is a dataclass that declares:

- ``x_field``: the name of the x field;
- ``y_fields``: the names of the y fields (necessary);
- ``optional_fields``: the names of the optional fields (default ``None``);
- ``std_fields``: for a y field, the optional field that holds its standard deviation
  (an average writes it);
- ``x_scale``: ``"log"`` (default) or ``"linear"``. The average and the plots use it;
- ``units``: the unit of each field, for axis labels.

The base class makes all fields into numpy arrays and makes sure that the lengths agree.
``to_arrays`` and ``from_arrays`` change a curve set into a dictionary of arrays and back.
The store uses them to write ``.npz`` files without pickle.

Example::

    @dataclass
    class StressStrain(CurveSet):
        strain: np.ndarray
        stress: np.ndarray
        dstress: Optional[np.ndarray] = None

        x_field = "strain"
        y_fields = ("stress",)
        optional_fields = ("dstress",)
        std_fields = {"stress": "dstress"}
        x_scale = "linear"
        units = {"strain": "-", "stress": "MPa"}
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Optional

import numpy as np

from .registry import register

CURVE_TYPES: dict[str, type["CurveSet"]] = {}


@dataclass
class CurveSet:
    """Template for curve sets: one x array, one or more y arrays, optional arrays.

    See the module docstring for the class attributes of a subclass.
    """

    x_field: ClassVar[str] = ''
    y_fields: ClassVar[tuple[str, ...]] = ()
    optional_fields: ClassVar[tuple[str, ...]] = ()
    std_fields: ClassVar[dict[str, str]] = {}
    x_scale: ClassVar[str] = "log"
    units: ClassVar[dict[str, str]] = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        register(CURVE_TYPES, cls.__name__, cls, "Curve set")

    def __post_init__(self):
        x = np.asarray(getattr(self, self.x_field))
        setattr(self, self.x_field, x)
        n = len(x)
        for name in self.y_fields + self.optional_fields:
            val = getattr(self, name, None)
            if val is None:
                continue
            arr = np.asarray(val)
            setattr(self, name, arr)
            if len(arr) != n:
                raise ValueError(
                    f"[{type(self).__name__}] '{name}' has length {len(arr)}, "
                    f"but '{self.x_field}' has length {n}")

    def x(self) -> np.ndarray:
        """Return the x array."""
        return getattr(self, self.x_field)

    def channels(self) -> dict[str, np.ndarray]:
        """Return the y arrays by name."""
        return {name: getattr(self, name) for name in self.y_fields}

    def errors(self) -> dict[str, Optional[np.ndarray]]:
        """Return the optional arrays by name. A missing array is ``None``."""
        return {name: getattr(self, name, None) for name in self.optional_fields}

    def to_arrays(self, prefix: str = '') -> dict[str, np.ndarray]:
        """Return all arrays that are not ``None``. Each key starts with ``prefix``."""
        out = {}
        for name in (self.x_field,) + self.y_fields + self.optional_fields:
            val = getattr(self, name, None)
            if val is not None:
                out[prefix + name] = np.asarray(val)
        return out

    @classmethod
    def from_arrays(cls, arrays: dict[str, np.ndarray], prefix: str = ''):
        """Make a curve set from the output of ``to_arrays``."""
        kwargs = {}
        for name in (cls.x_field,) + cls.y_fields + cls.optional_fields:
            key = prefix + name
            if key in arrays:
                kwargs[name] = np.asarray(arrays[key])
        return cls(**kwargs)

    @classmethod
    def has_arrays(cls, arrays: dict[str, np.ndarray], prefix: str = '') -> bool:
        """Return True if ``arrays`` contains the x field with this prefix."""
        return (prefix + cls.x_field) in arrays

    def crop(self, lo: Optional[float] = None, hi: Optional[float] = None):
        """Return a new curve set with only the points with ``lo <= x <= hi``.

        ``None`` means no limit on that side.
        """
        x = self.x()
        mask = np.ones(len(x), bool)
        if lo is not None:
            mask &= x >= lo
        if hi is not None:
            mask &= x <= hi
        return type(self).from_arrays({k: v[mask] for k, v in self.to_arrays().items()})

    @classmethod
    def average(cls, members: list["CurveSet"], *, log: bool = False,
                n_points: int = 100) -> "CurveSet":
        """Return the mean of ``members`` on a common grid (see ``average_curves``).

        Each y field gets the mean. Its standard deviation goes into the field that
        ``std_fields`` gives. An optional field with an entry in ``std_fields`` also gets
        the mean, if all members have it. The grid uses ``x_scale``.
        """
        names = list(cls.y_fields) + [
            f for f in cls.optional_fields
            if f in cls.std_fields and all(getattr(m, f, None) is not None for m in members)]
        grid, means, sds = average_curves(
            [m.x() for m in members],
            {y: [getattr(m, y) for m in members] for y in names},
            log=log, n_points=n_points, x_scale=cls.x_scale)
        kwargs = {cls.x_field: grid, **means}
        for y, std in cls.std_fields.items():
            if y in sds:
                kwargs[std] = sds[y]
        return cls(**kwargs)


def average_curves(xs: list[np.ndarray], ys: dict[str, list[np.ndarray]], *,
                   log: bool = False, n_points: int = 100, x_scale: str = "log"):
    """Average curves on a common grid.

    The grid has ``n_points`` points. It covers only the x range that all members have
    (the overlap). This prevents values that come from extrapolation.

    - ``x_scale="log"``: the grid has log spacing and all x values must be positive.
      Interpolation is linear in log10(x). For a y channel with only positive values,
      interpolation is also in log10(y).
    - ``x_scale="linear"``: the grid has linear spacing. Interpolation is linear in x and y.

    Parameters
    ----------
    xs
        The x arrays of the members.
    ys
        For each channel name, the y arrays of the members (same order as ``xs``).
    log
        If True, the mean and the standard deviation are of log10(y).
        Then the result is the geometric mean, and the deviation is in log10 units.

    Returns
    -------
    grid, means, sds
        ``means`` and ``sds`` are dictionaries by channel name. The standard
        deviation uses ddof=1. With one member, the deviation is zero.
    """
    if x_scale not in ("log", "linear"):
        raise ValueError(f"x_scale must be 'log' or 'linear', not {x_scale!r}")
    lo = max(float(np.min(x)) for x in xs)
    hi = min(float(np.max(x)) for x in xs)
    if not (hi > lo and (lo > 0 or x_scale == "linear")):
        raise ValueError(
            f"The x ranges of the members do not overlap (overlap {lo:g} to {hi:g}).")
    if x_scale == "log":
        grid = np.logspace(np.log10(lo), np.log10(hi), int(n_points))
        gx = np.log10(grid)
    else:
        grid = np.linspace(lo, hi, int(n_points))
        gx = grid

    means, sds = {}, {}
    for name, arrays in ys.items():
        rows = []
        for x, y in zip(xs, arrays):
            x = np.asarray(x, dtype=float)
            y = np.asarray(y, dtype=float)
            order = np.argsort(x)
            x, y = x[order], y[order]
            if x_scale == "linear":
                rows.append(np.interp(gx, x, y))
            elif np.all(y > 0):
                rows.append(10 ** np.interp(gx, np.log10(x), np.log10(y)))
            else:
                rows.append(np.interp(gx, np.log10(x), y))
        stack = np.vstack(rows)
        ddof = 1 if len(rows) > 1 else 0
        if log:
            if np.any(stack <= 0):
                raise ValueError(f"Channel '{name}' has values <= 0. A log average is not possible.")
            lstack = np.log10(stack)
            means[name] = 10 ** lstack.mean(axis=0)
            sds[name] = lstack.std(axis=0, ddof=ddof)
        else:
            means[name] = stack.mean(axis=0)
            sds[name] = stack.std(axis=0, ddof=ddof)
    return grid, means, sds


def curve_type(name: str) -> type[CurveSet]:
    """Return the curve set class with the name ``name``."""
    if name not in CURVE_TYPES:
        from .analysis_steps import _load_plugins  # the plugins register more curve sets
        _load_plugins()
    try:
        return CURVE_TYPES[name]
    except KeyError:
        raise KeyError(f"Unknown curve set '{name}'. Known curve sets: {sorted(CURVE_TYPES)}")
