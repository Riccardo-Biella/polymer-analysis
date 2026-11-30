"""The public API for plugins.

A plugin adds analysis steps, result types, curve sets, fit models and file readers.
Import all of them from this module::

    from poly_package.api import analysis_step, CurveSet, Result, DataFile

The plugins ``rheology`` and ``dsc`` use only this module, ``poly_package.plotting`` and
their own modules. Use them as examples. ``docs/extending.md`` gives the procedures.

Contents:

- Analysis steps: ``analysis_step``, ``DataFile``, ``MaterialProperty``, ``Upstream``,
  ``REQUIRED``, ``AnalysisContext``.
- Data: ``CurveSet``, ``Result``, ``ScalarResult``.
- Averages: ``average`` (results of one type), ``average_curves`` (arrays).
- File readers: ``register_reader``, ``loadtxt_reader``, ``read``.
- Fits: ``Model``, ``FitVariable``, ``get_model``, ``as_model``, ``param_labels``, ``fit_models``,
  ``least_squares``, ``FitOutcome``, ``ModelFit``, ``FitValues``, ``FitCurves``, ``r2``,
  ``widen_to_include``.
- Errors: ``UserError``, ``StepError``, ``InputMissing``.
"""

from .core.analysis_steps import (REQUIRED, AnalysisContext, DataFile, MaterialProperty,
                                  Upstream, analysis_step)
from .core.data import CurveSet
from .core.errors import InputMissing, StepError, UserError
from .core.result_types import Result, ScalarResult, average, average_curves
from .fitting import (FitCurves, FitOutcome, FitValues, FitVariable, Model, ModelFit,
                      as_model, fit_models, get_model, least_squares, param_labels, r2,
                      widen_to_include)
from .io.readers import loadtxt_reader, read, register_reader

__all__ = [
    "analysis_step", "DataFile", "MaterialProperty", "Upstream", "REQUIRED", "AnalysisContext",
    "CurveSet", "Result", "ScalarResult", "average", "average_curves",
    "register_reader", "loadtxt_reader", "read",
    "Model", "FitVariable", "get_model", "as_model", "param_labels", "fit_models", "least_squares",
    "FitOutcome", "ModelFit", "FitValues", "FitCurves", "r2", "widen_to_include",
    "UserError", "StepError", "InputMissing",
]
