"""The fit engine for any curve set: models, least squares and the fit results.

- ``model``: ``Model`` (template), ``FitVariable``, the registry ``MODELS``, ``get_model``.
- ``engine``: ``fit_models`` (a sum of models on one curve set), ``least_squares`` (the optimizer).
- ``results``: ``ModelFit``, ``FitValues``, ``FitCurves``.

A technique adds its models and its estimates in its plugin. The engine knows no technique.
"""

from .engine import (FitOutcome, curve_like, evaluate_parts, fit_models, least_squares, r2,
                     widen_to_include)
from .model import MODELS, FitVariable, Model, as_model, get_model, models, param_labels
from .results import FitCurves, FitValues, ModelFit

__all__ = ["Model", "FitVariable", "MODELS", "get_model", "as_model", "models", "param_labels",
           "fit_models", "least_squares", "FitOutcome", "evaluate_parts", "curve_like", "r2",
           "widen_to_include", "ModelFit", "FitValues", "FitCurves"]
