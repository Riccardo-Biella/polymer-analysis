"""Rheology fits on the generic fit engine: converters, estimates and the fit steps.

- ``engine.fit_rheology``: crop, target domain (MC or CRS), converters, ``fit_models``, and the
  curves in the other domain.
- ``estimate``: start values from CRS features, bounds from the measured window.
- ``fit_step`` (``rheology.fit``) and ``lp2r_step`` (``rheology.lp2r``).
"""

from . import fit_step, lp2r_step  # noqa: F401  (registers the steps)
from .engine import crop_crs, crop_mc, fit_rheology
from .estimate import CRSFeature, bounds_from_window, crs_features, p0_from_crs, reliable_window

__all__ = ["fit_rheology", "crop_mc", "crop_crs", "CRSFeature", "bounds_from_window",
           "crs_features", "p0_from_crs", "reliable_window"]
