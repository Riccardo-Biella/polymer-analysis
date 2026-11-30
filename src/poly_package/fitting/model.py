"""Fit models: the template class ``Model``, the fit variables and the registry of models.

A model is a pure function of x and of its fit variables. Example::

    class MooneyRivlin(Model):
        \"\"\"Mooney-Rivlin stress in uniaxial tension.\"\"\"
        name = "MooneyRivlin"
        output = StressStrain                  # the curve set of the values
        variables = (FitVariable("C10", "MPa", (0, np.inf)),
                     FitVariable("C01", "MPa"))

        def evaluate(self, x, C10, C01):
            lam = 1 + x
            return 2 * (lam - lam ** -2) * (C10 + C01 / lam)

- ``evaluate(x, *values)`` returns the y channels of ``output``, in the order of its
  ``y_fields``, as one flat array (for example G' and G'' together: 2n values).
- ``estimate(data)`` (optional) returns start values from the data. The technique decides
  what ``data`` is: ``fit_models`` gives the data curve set, the rheology fit gives one
  CRS feature for each component.
- Constructor arguments are fixed settings of the model, not fit variables
  (for example the molar mass distribution of LP2R).

The fit variables are not parameters: a parameter is a setting of an analysis step.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Optional, Sequence

import numpy as np
import pandas as pd

from ..core.data import CurveSet
from ..core.errors import UserError
from ..core.registry import register

MODELS: dict[str, type["Model"]] = {}


@dataclass(frozen=True)
class FitVariable:
    """One quantity of a model that a fit can change.

    - ``unit``: the unit, for tables and labels;
    - ``limits``: the physical limits (low, high). They are the bounds when no bounds are given.
      Do not put values tuned on one material here;
    - ``kind``: a free tag. A technique can use it to estimate bounds from the data
      (rheology: ``"modulus"``, ``"time"``, ``"width"``).
    """

    name: str
    unit: str = "-"
    limits: tuple[float, float] = (-np.inf, np.inf)
    kind: Optional[str] = None
    description: str = ""


class Model:
    """Template for a fit model. See the module docstring."""

    #: The name in ``model=[...]`` and in the labels (for example ``KWW1.tau``).
    name: ClassVar[str] = ""
    #: The curve set of the values of ``evaluate``.
    output: ClassVar[Optional[type[CurveSet]]] = None
    #: The fit variables, in the order of the arguments of ``evaluate``.
    variables: ClassVar[tuple[FitVariable, ...]] = ()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if cls.__dict__.get("name"):            # only classes that give their own name
            register(MODELS, cls.name, cls, "Model")

    @property
    def n_variables(self) -> int:
        return len(self.variables)

    @property
    def variable_names(self) -> list[str]:
        return [v.name for v in self.variables]

    @property
    def units(self) -> list[str]:
        return [v.unit for v in self.variables]

    @property
    def limits(self) -> list[tuple[float, float]]:
        return [tuple(v.limits) for v in self.variables]

    def evaluate(self, x: np.ndarray, *values) -> np.ndarray:
        """Return the model values on ``x``. See the module docstring."""
        raise NotImplementedError(f"Model {self.name} has no evaluate()")

    def estimate(self, data: Any) -> list[float]:
        """Return start values from ``data``. A model without an estimate does not change this."""
        raise NotImplementedError(f"Model {self.name} has no estimate of start values")

    @classmethod
    def has_estimate(cls) -> bool:
        """Return True if the model gives start values (it overrides ``estimate``)."""
        return cls.estimate is not Model.estimate

    def __repr__(self) -> str:
        return f"{type(self).__name__}({', '.join(self.variable_names)})"


def get_model(name: str) -> type[Model]:
    """Return the model class with the name ``name``."""
    if name not in MODELS:
        from ..core.analysis_steps import _load_plugins  # the plugins register the models
        _load_plugins()
    if name not in MODELS:
        raise UserError(f"Unknown model '{name}'", hint=f"Known models: {', '.join(sorted(MODELS))}")
    return MODELS[name]


def as_model(model: Any) -> Model:
    """Return a model instance from a name, a model class or a model instance."""
    if isinstance(model, Model):
        return model
    if isinstance(model, type) and issubclass(model, Model):
        return model()
    return get_model(str(model))()


def models() -> pd.DataFrame:
    """Return a table of all registered models."""
    from ..core.analysis_steps import _load_plugins
    _load_plugins()
    rows = []
    for name, cls in sorted(MODELS.items()):
        rows.append({"model": name,
                     "output": cls.output.__name__ if cls.output else "",
                     "variables": ", ".join(f"{v.name} [{v.unit}]" for v in cls.variables),
                     "estimate": cls.has_estimate(),
                     "summary": (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""})
    return pd.DataFrame(rows)


def param_labels(model_list: Sequence[Any]) -> list[str]:
    """Return one label for each fit variable, for example ``KWW1.tau``, ``KWW2.tau``, ``pyLP2R.GN0``.

    ``model_list`` contains model names, classes or instances.
    A model that occurs more than once gets a number (from 1).
    """
    items = [(m, get_model(m)) if isinstance(m, str) else (m.name, m) for m in model_list]
    names = [n for n, _ in items]
    counts = {n: names.count(n) for n in names}
    seen: dict[str, int] = {}
    labels = []
    for n, m in items:
        seen[n] = seen.get(n, 0) + 1
        prefix = f"{n}{seen[n]}" if counts[n] > 1 else n
        labels += [f"{prefix}.{v.name}" for v in m.variables]
    return labels
