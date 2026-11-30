"""Result types: the template class and the types that all techniques can use.

An analysis step returns one ``Result``. The store writes it as two parts:

- arrays, into the ``.npz`` file;
- scalars, into ``outputs:`` of the record (YAML).

``pack`` makes the two parts. ``unpack`` makes the result again. These methods do not write files.

A result type is a dataclass. ``pack`` and ``unpack`` come from the field types, so most
result types need no code (see ``Result``). A result type overrides them only for a special
record layout. The result types of one technique are in its plugin.
"""

from __future__ import annotations

import dataclasses
import functools
import types
import typing
from dataclasses import dataclass, field
from typing import Any, ClassVar, Union

import numpy as np

from .data import CurveSet, average_curves, curve_type
from .registry import register

RESULT_TYPES: dict[str, type["Result"]] = {}

__all__ = ["Result", "ScalarResult", "RESULT_TYPES", "result_type", "average", "average_curves"]


class Result:
    """Template for all results.

    A subclass is a dataclass. The default ``pack`` and ``unpack`` use the type of each field:

    - a ``CurveSet`` (or ``Optional``): arrays ``<field>.<name>``. A field with the type
      ``CurveSet`` itself also keeps the class name in the scalar ``<field>_type``;
    - ``list[<CurveSet>]``: arrays ``<field>.<i>.<name>``;
    - a ``Result``: its arrays with the prefix ``<field>.`` and its scalars under ``<field>``;
    - ``np.ndarray``: the array ``<field>``;
    - any other type: a scalar (plain Python types, written into the YAML record).

    The default ``average`` works field by field (see ``Result.average``).
    ``not_averaged`` names fields that an average does not calculate (they get their default).
    ``numbers`` gives the named numbers of a record for ``proj.table``.
    """

    #: Name of the result type in the record. The default is the class name.
    type_name: ClassVar[str] = ''
    #: Fields that the default average does not calculate. They get their default value.
    not_averaged: ClassVar[tuple[str, ...]] = ()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.type_name = cls.__name__
        register(RESULT_TYPES, cls.__name__, cls, "Result type")

    def pack(self) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
        """Return (arrays, scalars). See the class docstring."""
        from .params import normalize
        if not dataclasses.is_dataclass(self):
            raise NotImplementedError(f"{type(self).__name__} is not a dataclass. Write pack().")
        arrays: dict[str, np.ndarray] = {}
        scalars: dict[str, Any] = {}
        kinds = _field_kinds(type(self))
        for f in dataclasses.fields(self):
            name, value = f.name, getattr(self, f.name)
            kind, ftype = kinds[name]
            if kind == "curve":
                if value is not None:
                    arrays.update(value.to_arrays(f"{name}."))
                    if ftype is CurveSet:
                        scalars[f"{name}_type"] = type(value).__name__
            elif kind == "curves":
                for i, c in enumerate(value or []):
                    arrays.update(c.to_arrays(f"{name}.{i}."))
                if ftype is CurveSet and value:
                    scalars[f"{name}_type"] = [type(c).__name__ for c in value]
            elif kind == "result":
                if value is not None:
                    a, s = value.pack()
                    arrays.update({f"{name}.{k}": v for k, v in a.items()})
                    scalars[name] = s
            elif kind == "array":
                if value is not None:
                    arrays[name] = np.asarray(value)
            else:
                scalars[name] = normalize(value)
        return arrays, scalars

    @classmethod
    def unpack(cls, arrays: dict[str, np.ndarray], scalars: dict[str, Any]) -> "Result":
        """Make the result from (arrays, scalars). Unknown scalars are ignored."""
        if not dataclasses.is_dataclass(cls):
            raise NotImplementedError(f"{cls.__name__} is not a dataclass. Write unpack().")
        kwargs: dict[str, Any] = {}
        kinds = _field_kinds(cls)
        for f in dataclasses.fields(cls):
            name = f.name
            kind, ftype = kinds[name]
            if kind == "curve":
                ctype = ftype
                if ftype is CurveSet and f"{name}_type" in scalars:
                    ctype = curve_type(scalars[f"{name}_type"])
                if ctype is not CurveSet and ctype.has_arrays(arrays, f"{name}."):
                    kwargs[name] = ctype.from_arrays(arrays, f"{name}.")
                elif not _has_default(f):
                    kwargs[name] = None
            elif kind == "curves":
                names = scalars.get(f"{name}_type") or []
                items = []
                while True:
                    i = len(items)
                    ctype = ftype
                    if ftype is CurveSet and i < len(names):
                        ctype = curve_type(names[i])
                    if ctype is CurveSet or not ctype.has_arrays(arrays, f"{name}.{i}."):
                        break
                    items.append(ctype.from_arrays(arrays, f"{name}.{i}."))
                kwargs[name] = items
            elif kind == "result":
                prefix = f"{name}."
                sub = {k[len(prefix):]: v for k, v in arrays.items() if k.startswith(prefix)}
                if sub or name in scalars:
                    kwargs[name] = ftype.unpack(sub, scalars.get(name) or {})
                elif not _has_default(f):
                    kwargs[name] = None
            elif kind == "array":
                if name in arrays:
                    kwargs[name] = np.asarray(arrays[name])
                elif not _has_default(f):
                    kwargs[name] = None
            elif name in scalars:
                kwargs[name] = scalars[name]
        return cls(**kwargs)

    def __repr__(self) -> str:
        arrays, scalars = self.pack()
        parts = [f"{k}[{len(v)}]" for k, v in arrays.items()]
        parts += [f"{k}={v!r}" for k, v in scalars.items()]
        return f"{type(self).__name__}({', '.join(parts)})"

    @classmethod
    def average(cls, members: list["Result"], *, log: bool = False,
                n_points: int = 100) -> "Result":
        """Return the average of ``members``, field by field.

        - a curve set: ``CurveSet.average`` (common grid, mean, standard deviation);
        - a list of curve sets: item by item (all members must have the same length);
        - a result: the average of that result type;
        - an ``Optional`` field that is ``None`` in one member: ``None``;
        - the field ``err_scale``: ``"log10"`` if ``log``, else ``"linear"``;
        - other fields: the value if all members have the same value, else the default.

        A result type overrides this method when the rule is not correct for it.
        """
        if not dataclasses.is_dataclass(cls):
            raise NotImplementedError(f"{cls.__name__} has no average.")
        kinds = _field_kinds(cls)
        kwargs: dict[str, Any] = {}
        for f in dataclasses.fields(cls):
            name = f.name
            kind = kinds[name][0]
            values = [getattr(m, name) for m in members]
            if name in cls.not_averaged:
                if not _has_default(f):
                    raise TypeError(f"{cls.__name__}.{name} is in not_averaged, but it has no default")
                continue
            if name == "err_scale":
                kwargs[name] = "log10" if log else "linear"
            elif kind in ("curve", "result"):
                if any(v is None for v in values):
                    kwargs[name] = None
                    continue
                if len({type(v) for v in values}) != 1:
                    raise TypeError(f"{cls.__name__}.{name}: the members have different types")
                kwargs[name] = type(values[0]).average(values, log=log, n_points=n_points)
            elif kind == "curves":
                if len({len(v) for v in values}) != 1:
                    raise ValueError(f"{cls.__name__}.{name}: the members have different numbers "
                                     f"of curves ({[len(v) for v in values]})")
                kwargs[name] = [type(items[0]).average(list(items), log=log, n_points=n_points)
                                for items in zip(*values)]
            elif all(_same(values[0], v) for v in values[1:]):
                kwargs[name] = values[0]
            elif not _has_default(f):
                raise TypeError(f"{cls.__name__}.{name}: the members have different values and "
                                f"the field has no default. Write {cls.__name__}.average")
        return cls(**kwargs)

    @classmethod
    def numbers(cls, outputs: dict[str, Any]) -> dict[str, float]:
        """Return the named numbers of a record (its ``outputs``) for ``proj.table``.

        The default gives the numbers in ``outputs["params"]`` and ``outputs["values"]``.
        """
        out = {}
        for key in ("params", "values"):
            for k, v in (outputs.get(key) or {}).items():
                if _is_number(v):
                    out[k] = float(v)
        return out


def average(results: list[Result], *, log: bool = False, n_points: int = 100) -> Result:
    """Return the average of results of one type.

    It calls the ``average`` method of the result type (see ``Result.average``).
    ``log``: average log10 of the curves (geometric mean, standard deviation in decades).
    ``n_points``: the number of points of the common grid of the curves.

    Example::

        fits = [proj.load("rheology.fit", i) for i in ids]
        average(fits)                              # the full fit
        average([f.fit_values for f in fits])      # only the fitted values
    """
    results = list(results)
    if not results:
        raise ValueError("average needs at least one result")
    cls = type(results[0])
    if any(type(r) is not cls for r in results):
        raise TypeError(f"The results have different types: {sorted({type(r).__name__ for r in results})}")
    return cls.average(results, log=log, n_points=n_points)


def _same(a: Any, b: Any) -> bool:
    """Return True if two field values are equal (also for numpy arrays)."""
    if isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        return isinstance(a, np.ndarray) and isinstance(b, np.ndarray) and np.array_equal(a, b)
    try:
        return bool(a == b)
    except Exception:
        return False


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _has_default(f: dataclasses.Field) -> bool:
    return f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING


@functools.lru_cache(maxsize=None)
def _field_kinds(cls: type) -> dict[str, tuple[str, Any]]:
    """Return, for each dataclass field of ``cls``, (kind, class). See ``Result``."""
    try:
        hints = typing.get_type_hints(cls)
    except Exception as e:
        raise TypeError(f"Cannot read the field types of {cls.__name__} ({e}). "
                        "Write pack() and unpack(), or correct the annotations.")
    return {f.name: _kind(hints.get(f.name, Any)) for f in dataclasses.fields(cls)}


def _kind(tp: Any) -> tuple[str, Any]:
    origin = typing.get_origin(tp)
    if origin in (Union, types.UnionType):
        args = [a for a in typing.get_args(tp) if a is not type(None)]
        return _kind(args[0]) if len(args) == 1 else ("scalar", None)
    if origin is list:
        args = typing.get_args(tp)
        if args and isinstance(args[0], type) and issubclass(args[0], CurveSet):
            return "curves", args[0]
        return "scalar", None
    if isinstance(tp, type):
        if issubclass(tp, CurveSet):
            return "curve", tp
        if issubclass(tp, Result):
            return "result", tp
        if issubclass(tp, np.ndarray):
            return "array", None
    return "scalar", None


def result_type(name: str) -> type[Result]:
    """Return the result class with the name ``name``."""
    if name not in RESULT_TYPES:
        from .analysis_steps import _load_plugins  # the plugins register more result types
        _load_plugins()
    try:
        return RESULT_TYPES[name]
    except KeyError:
        raise KeyError(f"Unknown result type '{name}'. Known types: {sorted(RESULT_TYPES)}")


# ---------------------------------------------------------------------------
# Result types for all techniques
# ---------------------------------------------------------------------------

@dataclass(repr=False)
class ScalarResult(Result):
    """Named numbers, and optional arrays (for plots).

    ``average`` gives the mean and the standard deviation (ddof=1) of each number.
    It uses only the finite values. If a number is not finite in some members,
    ``<name>_n`` gives the number of members with a finite value.
    """

    values: dict[str, Any]
    arrays: dict[str, np.ndarray] = field(default_factory=dict)

    def pack(self):
        return dict(self.arrays), {"values": dict(self.values)}

    @classmethod
    def unpack(cls, arrays, scalars):
        return cls(values=dict(scalars.get("values", {})), arrays=dict(arrays))

    @classmethod
    def average(cls, members, *, log=False, n_points=100):
        keys = [k for k, v in members[0].values.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)]
        out = {}
        for k in keys:
            vals = np.array([m.values.get(k, np.nan) for m in members], dtype=float)
            vals = vals[np.isfinite(vals)]
            out[k] = float(vals.mean()) if len(vals) else float("nan")
            out[f"{k}_std"] = float(vals.std(ddof=1)) if len(vals) > 1 else 0.0
            if len(vals) < len(members):
                out[f"{k}_n"] = len(vals)
        out["n"] = len(members)
        return cls(values=out)
