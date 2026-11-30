"""Curve sets of DSC."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Optional

import numpy as np

from poly_package.api import CurveSet


@dataclass
class DSCData(CurveSet):
    """DSC heat flow of one cycle: H(T).

    - ``H``: the normalized heat flow (mW/g). A reader must give this unit.
    - ``dHdt``: the smoothed derivative dH/dT (``dsc.import`` calculates it).
    - ``t``: the time (min), if the file gives it.
    - ``H_std``, ``dHdt_std``: the standard deviations (an average writes them).
    """

    T: np.ndarray
    H: np.ndarray
    dHdt: Optional[np.ndarray] = None
    H_std: Optional[np.ndarray] = None
    dHdt_std: Optional[np.ndarray] = None
    t: Optional[np.ndarray] = None

    x_field: ClassVar[str] = 'T'
    y_fields: ClassVar[tuple[str, ...]] = ('H',)
    optional_fields: ClassVar[tuple[str, ...]] = ('dHdt', 'H_std', 'dHdt_std', 't')
    std_fields: ClassVar[dict[str, str]] = {"H": "H_std", "dHdt": "dHdt_std"}
    x_scale: ClassVar[str] = "linear"
    units: ClassVar[dict[str, str]] = {"T": "°C", "H": "mW/g", "dHdt": "mW/(g·°C)", "t": "min"}
