"""Rheological models and the compiled extensions pyKWW and pyLP2R.

The models subclass ``poly_package.api.Model``. ``get_model`` and ``param_labels`` come from
the fit engine; this module gives them again for convenience.
"""

from poly_package.api import get_model, param_labels

from .rheo_models import HN, KWW, LP2R, MaxwellElement

__all__ = ["get_model", "param_labels", "MaxwellElement", "KWW", "HN", "LP2R"]
