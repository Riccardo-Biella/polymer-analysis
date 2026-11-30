"""Import step of DSC: read the cycles of one run and clean them in memory."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from poly_package.api import DataFile, analysis_step, read

from . import readers  # noqa: F401  (registers the formats)
from .data import DSCData
from .result_types import DSCResult


def _keep(cycle: DSCData, mask: np.ndarray) -> DSCData:
    """Return a new cycle with only the points of ``mask`` (all arrays)."""
    return DSCData.from_arrays({k: v[mask] for k, v in cycle.to_arrays().items()})


def clean_nan(cycle: DSCData) -> DSCData:
    """Remove the points where T or H is NaN."""
    return _keep(cycle, ~np.isnan(cycle.T) & ~np.isnan(cycle.H))


def cut_ends(cycle: DSCData, T_cutoff: float = 3.0) -> DSCData:
    """Remove the first and the last ``T_cutoff`` degrees of a cycle (artifacts of the start
    and the end of a temperature step). If no point is left, the cycle does not change.
    """
    T = np.asarray(cycle.T)
    mask = (T >= np.min(T) + T_cutoff) & (T <= np.max(T) - T_cutoff)
    if not np.any(mask):
        return cycle
    return _keep(cycle, mask)


def derivative(cycle: DSCData, deriv_sigma: float = 75.0) -> DSCData:
    """Add dH/dT, smoothed with a Gaussian filter of ``deriv_sigma`` points."""
    dHdt = gaussian_filter1d(np.gradient(cycle.H, cycle.T), sigma=deriv_sigma)
    return DSCData(T=cycle.T, H=cycle.H, dHdt=dHdt, t=cycle.t)


@analysis_step("dsc.import", code_version=2, output=DSCResult,
               inputs={"path": DataFile("raw_file")})
def import_dsc(path: Path, *, dsc_format: str = "TAInstruments", T_cutoff: float = 3.0,
               deriv_sigma: float = 75.0) -> DSCResult:
    """Read the cycles of one DSC run, clean them and calculate dH/dT.

    File: ``raw_file`` (the ``file`` column of the measurements sheet, or a template).
    Each cycle is one step of the method (for example 0 = first heating, 1 = cooling,
    2 = second heating).

    Parameters:

    - ``dsc_format``: the format of the file (``TAInstruments``).
    - ``T_cutoff``: the step removes this number of degrees at the start and at the end of each
      cycle. It also removes the points with NaN.
    - ``deriv_sigma``: the width (number of points) of the Gaussian filter on dH/dT.

    The cleaning is the legacy ``clean_nan_from_data`` and ``cut_first_last_data``.
    The derivative is the legacy ``calculate_first_derivative``. The calculations did not change.
    The plots and the averages use dH/dT. ``dsc.tg`` calculates its own derivative in its window.
    """
    cycles = read(path, dsc_format, "dsc")
    return DSCResult(cycles=[derivative(cut_ends(clean_nan(c), T_cutoff), deriv_sigma)
                             for c in cycles])
