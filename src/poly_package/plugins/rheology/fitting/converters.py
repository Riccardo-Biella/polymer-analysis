"""Converter models: a model of one domain (MC or CRS) on data of the other domain.

A converter wraps a model. It has the same name and fit variables as the model, and it
converts the values of the model to the grid of the data:

- ``CRSOnMC``: a model that gives H(λ), on a master curve. H on the λ grid of the fit
  becomes G'(ω) and G''(ω) with ``crs_to_mc``;
- ``MCOnCRS``: a model that gives G'(ω) and G''(ω), on a CRS. The master curve on the ω grid
  of the fit becomes H(λ) with ReSpect (``crs_fn``); the mask keeps the λ points of the fit.

The values are the same as in the legacy ``MCCRSFitting.model_calculation``.
"""

from __future__ import annotations

from typing import Callable, Optional

import numpy as np

from poly_package.api import Model

from ..crs import crs_to_mc
from ..data import CRSData, MasterCurve


class _Converter(Model):
    """Base class of the converters: the name and the fit variables of the wrapped model."""

    def __init__(self, model: Model):
        self.model = model
        self.name = model.name
        self.variables = model.variables


class CRSOnMC(_Converter):
    """A CRS model on a master curve: H(λ) on ``lambda_grid`` → G'(ω), G''(ω)."""

    output = MasterCurve

    def __init__(self, model: Model, lambda_grid: np.ndarray):
        super().__init__(model)
        self.lambda_grid = np.asarray(lambda_grid, float)

    def evaluate(self, x, *values):
        h = self.model.evaluate(self.lambda_grid, *values)
        mc = crs_to_mc(x, CRSData(lambda_=self.lambda_grid, H=h))
        return np.concatenate((mc.G_prime, mc.G_double_prime))


class MCOnCRS(_Converter):
    """An MC model on a CRS: G'(ω), G''(ω) on ``omega_grid`` → H(λ) with ReSpect, then the mask."""

    output = CRSData

    def __init__(self, model: Model, omega_grid: np.ndarray,
                 crs_fn: Callable[[MasterCurve], CRSData], mask: Optional[np.ndarray] = None):
        super().__init__(model)
        self.omega_grid = np.asarray(omega_grid, float)
        self.crs_fn = crs_fn
        self.mask = mask

    def evaluate(self, x, *values):
        g = self.model.evaluate(self.omega_grid, *values)
        n = len(self.omega_grid)
        h = self.crs_fn(MasterCurve(omega=self.omega_grid, G_prime=g[:n], G_double_prime=g[n:])).H
        return h[self.mask] if self.mask is not None else h
