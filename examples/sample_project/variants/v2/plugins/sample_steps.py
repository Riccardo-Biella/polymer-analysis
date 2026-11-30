"""Steps of the sample project. ``project.yaml`` loads this file (``plugins:``).

A project plugin imports only ``poly_package.api`` and other plugins.

Version v2 of this file: ``rheology.crossover`` interpolates in log ω and log G'.
The calculation changed, so ``code_version`` is 2.
"""

from __future__ import annotations

import numpy as np

from poly_package.api import ScalarResult, analysis_step
from poly_package.plugins.rheology import MCResult


@analysis_step("rheology.crossover", code_version=2, output=ScalarResult,
               inputs={"mc": "rheology.import_mc"})
def crossover(mc: MCResult) -> ScalarResult:
    """Terminal crossover of the master curve: the lowest frequency where G' = G''.

    The function finds the first sign change of log G' − log G'' and interpolates linearly
    in log ω and log G' between the two points.
    Results: ``omega_c`` (rad/s), ``G_c`` (Pa) and ``found``. If the curves do not cross,
    ``omega_c`` and ``G_c`` are NaN and ``found`` is False.
    """
    m = mc.mc
    w = np.asarray(m.omega, float)
    gp, gpp = np.asarray(m.G_prime, float), np.asarray(m.G_double_prime, float)
    ok = (w > 0) & (gp > 0) & (gpp > 0)
    lw, lgp, lgpp = np.log10(w[ok]), np.log10(gp[ok]), np.log10(gpp[ok])
    d = lgp - lgpp
    cross = np.nonzero(np.sign(d[:-1]) != np.sign(d[1:]))[0]
    if len(cross) == 0:
        return ScalarResult(values={"omega_c": float("nan"), "G_c": float("nan"), "found": False})
    i = int(cross[0])
    t = d[i] / (d[i] - d[i + 1])                  # the position of d = 0 in the interval
    omega_c = 10 ** (lw[i] + t * (lw[i + 1] - lw[i]))
    G_c = 10 ** (lgp[i] + t * (lgp[i + 1] - lgp[i]))
    return ScalarResult(values={"omega_c": float(omega_c), "G_c": float(G_c), "found": True})
