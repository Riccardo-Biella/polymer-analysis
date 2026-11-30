"""Steps of the sample project. ``project.yaml`` loads this file (``plugins:``).

A project plugin imports only ``poly_package.api`` and other plugins.
"""

from __future__ import annotations

import numpy as np

from poly_package.api import ScalarResult, analysis_step
from poly_package.plugins.rheology import MCResult


@analysis_step("rheology.crossover", code_version=1, output=ScalarResult,
               inputs={"mc": "rheology.import_mc"})
def crossover(mc: MCResult) -> ScalarResult:
    """Terminal crossover of the master curve: the lowest frequency where G' = G''.

    The function finds the first sign change of log G' − log G'' and interpolates linearly
    in ω and G' between the two points.
    Results: ``omega_c`` (rad/s), ``G_c`` (Pa) and ``found``. If the curves do not cross,
    ``omega_c`` and ``G_c`` are NaN and ``found`` is False.
    """
    m = mc.mc
    w = np.asarray(m.omega, float)
    gp, gpp = np.asarray(m.G_prime, float), np.asarray(m.G_double_prime, float)
    ok = (w > 0) & (gp > 0) & (gpp > 0)
    w, gp, gpp = w[ok], gp[ok], gpp[ok]
    d = np.log10(gp) - np.log10(gpp)
    cross = np.nonzero(np.sign(d[:-1]) != np.sign(d[1:]))[0]
    if len(cross) == 0:
        return ScalarResult(values={"omega_c": float("nan"), "G_c": float("nan"), "found": False})
    i = int(cross[0])
    t = d[i] / (d[i] - d[i + 1])                  # the position of d = 0 in the interval
    omega_c = w[i] + t * (w[i + 1] - w[i])
    G_c = gp[i] + t * (gp[i + 1] - gp[i])
    return ScalarResult(values={"omega_c": float(omega_c), "G_c": float(G_c), "found": True})
