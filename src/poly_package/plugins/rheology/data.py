"""Curve sets of rheology: master curve, relaxation spectrum, raw sweeps, shift factors, T ramp."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Optional

import numpy as np

from poly_package.api import CurveSet


@dataclass
class TRamp(CurveSet):
    """Temperature ramp: T (°C), G' (Pa), G'' (Pa), delta (-)."""

    T: np.ndarray
    G_prime: np.ndarray
    G_double_prime: np.ndarray
    delta: np.ndarray

    x_field: ClassVar[str] = 'T'
    y_fields: ClassVar[tuple[str, ...]] = ('G_prime', 'G_double_prime', 'delta')
    x_scale: ClassVar[str] = "linear"
    units: ClassVar[dict[str, str]] = {"T": "°C", "G_prime": "Pa", "G_double_prime": "Pa",
                                       "delta": "-"}


@dataclass
class RawData(CurveSet):
    """Frequency sweeps of one run at one or more temperatures.

    ``delta`` and ``modGstar`` are optional.
    ``compute_delta()`` and ``compute_modGstar()`` calculate them from G' and G''.
    """

    omega: np.ndarray
    G_prime: np.ndarray
    G_double_prime: np.ndarray
    T: np.ndarray

    delta: Optional[np.ndarray] = None
    modGstar: Optional[np.ndarray] = None

    x_field: ClassVar[str] = 'omega'
    y_fields: ClassVar[tuple[str, ...]] = ('G_prime', 'G_double_prime', 'T')
    optional_fields: ClassVar[tuple[str, ...]] = ('delta', 'modGstar')
    units: ClassVar[dict[str, str]] = {"omega": "rad/s", "G_prime": "Pa", "G_double_prime": "Pa",
                                       "T": "°C"}

    def compute_delta(self) -> np.ndarray:
        """Return delta. If it is not stored, calculate arctan(G'' / G')."""
        if self.delta is not None:
            return self.delta
        return np.arctan(np.divide(self.G_double_prime, self.G_prime))

    def compute_modGstar(self) -> np.ndarray:
        """Return |G*|. If it is not stored, calculate sqrt(G'^2 + G''^2)."""
        if self.modGstar is not None:
            return self.modGstar
        return np.sqrt(np.power(self.G_prime, 2) + np.power(self.G_double_prime, 2))


@dataclass
class MasterCurve(CurveSet):
    """Master curve: G'(ω) and G''(ω), with optional standard deviations."""

    omega: np.ndarray
    G_prime: np.ndarray
    G_double_prime: np.ndarray

    dG_prime: Optional[np.ndarray] = None
    dG_double_prime: Optional[np.ndarray] = None

    x_field: ClassVar[str] = 'omega'
    y_fields: ClassVar[tuple[str, ...]] = ('G_prime', 'G_double_prime')
    optional_fields: ClassVar[tuple[str, ...]] = ('dG_prime', 'dG_double_prime')
    std_fields: ClassVar[dict[str, str]] = {"G_prime": "dG_prime",
                                            "G_double_prime": "dG_double_prime"}
    units: ClassVar[dict[str, str]] = {"omega": "rad/s", "G_prime": "Pa", "G_double_prime": "Pa"}


@dataclass
class CRSData(CurveSet):
    """Continuous relaxation spectrum: H(λ), with optional dH."""

    lambda_: np.ndarray
    H: np.ndarray
    dH: Optional[np.ndarray] = None

    x_field: ClassVar[str] = 'lambda_'
    y_fields: ClassVar[tuple[str, ...]] = ('H',)
    optional_fields: ClassVar[tuple[str, ...]] = ('dH',)
    std_fields: ClassVar[dict[str, str]] = {"H": "dH"}
    units: ClassVar[dict[str, str]] = {"lambda_": "s", "H": "Pa"}


@dataclass
class TTSShiftFactors(CurveSet):
    """TTS shift factors aT(T) and bT(T)."""

    T: np.ndarray
    aT: np.ndarray
    daT: Optional[np.ndarray] = None
    bT: Optional[np.ndarray] = None
    dbT: Optional[np.ndarray] = None

    x_field: ClassVar[str] = 'T'
    y_fields: ClassVar[tuple[str, ...]] = ('aT',)
    optional_fields: ClassVar[tuple[str, ...]] = ('daT', 'bT', 'dbT')
    std_fields: ClassVar[dict[str, str]] = {"aT": "daT"}
    x_scale: ClassVar[str] = "linear"
    units: ClassVar[dict[str, str]] = {"T": "°C", "aT": "-", "bT": "-"}
