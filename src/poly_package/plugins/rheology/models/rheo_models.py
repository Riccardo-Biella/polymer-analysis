"""Rheological models: Maxwell element (log-normal CRS peak), KWW, HN and LP2R.

The mathematics of MaxwellElement, KWW and HN comes from the legacy code without change.
LP2R gives the output of LP2R_Original. The legacy LP2R wrapper did not. See ``LP2R``.
The legacy default bounds (tuned on acrylic latexes) are removed. The limits of the fit
variables are physical limits only. The kinds ``modulus``, ``time`` and ``width`` tell the
rheology fit how to estimate bounds from the measured window (``fitting/estimate.py``).
"""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
from scipy.interpolate import CubicSpline

from poly_package.api import FitVariable, Model, StepError

from ..data import CRSData, MasterCurve


def _ext(name: str):
    """Import a compiled extension of this package. Return None if it is not available."""
    try:
        if name == "pyKWW":
            from . import pyKWW as mod
        else:
            from . import pyLP2R as mod
        return mod
    except ImportError:
        return None


def _feature(feature):
    """Make sure that ``feature`` is a CRS feature (the rheology estimates need one)."""
    if not all(hasattr(feature, k) for k in ("tau", "H", "area", "width")):
        raise StepError(f"the estimate needs a CRS feature, not a {type(feature).__name__}",
                        hint="Give p0")
    return feature


class MaxwellElement(Model):
    """A log-normal peak in the CRS: H(λ) = A · exp(−(ln λ − ln τ)² / (2σ²))."""

    name = "MaxwellElement"
    output = CRSData
    variables = (FitVariable("A", "Pa", (0.0, np.inf), kind="modulus"),
                 FitVariable("tau", "s", (0.0, np.inf), kind="time"),
                 FitVariable("sigma", "-", (1e-3, np.inf), kind="width"))

    def evaluate(self, x, A, tau, sigma):
        return A * np.exp(-(((np.log(x) - np.log(tau)) ** 2) / (2 * sigma ** 2)))

    def estimate(self, feature):
        """A = H of the feature, tau = λ of the feature, sigma = width / 4 (0.2 to 2)."""
        f = _feature(feature)
        return [f.H, f.tau, float(np.clip(f.width / 4, 0.2, 2.0))]


class KWW(Model):
    """Kohlrausch-Williams-Watts (stretched exponential) relaxation, calculated by pyKWW.

    Fit variables: A (modulus), tau (relaxation time), beta (stretch exponent).
    """

    name = "KWW"
    output = MasterCurve
    variables = (FitVariable("A", "Pa", (0.0, np.inf), kind="modulus"),
                 FitVariable("tau", "s", (0.0, np.inf), kind="time"),
                 FitVariable("beta", "-", (0.15, 1.0)))    # pyKWW fails for beta < 0.15

    def evaluate(self, x, A, tau, beta):
        mod = _ext("pyKWW")
        if mod is None:
            raise ImportError("pyKWW is not available. See tests/BUILD.md.")
        return mod.pyKWW(x, A, tau, beta)

    def estimate(self, feature):
        """A = area of the CRS part, tau = λ of the feature, beta = 0.5."""
        f = _feature(feature)
        return [f.area, f.tau, 0.5]


class HN(Model):
    """Havriliak-Negami function: E* = einf + de / (1 + (iωτ)^alpha)^beta.

    The model gives the real part as G' and the imaginary part as G''.
    """

    name = "HN"
    output = MasterCurve
    variables = (FitVariable("einf", "Pa", (-np.inf, np.inf)),
                 FitVariable("de", "Pa", (-np.inf, np.inf)),
                 FitVariable("tau", "s", (0.0, np.inf)),
                 FitVariable("alpha", "-", (0.0, 1.0)),
                 FitVariable("beta", "-", (0.0, 1.0)))

    def evaluate(self, x, einf, de, tau, alpha, beta):
        z = 1 + (1j * x * tau) ** alpha
        estar = einf + de / (z ** beta)
        return np.concatenate((np.real(estar), np.imag(estar)))


class LP2R(Model):
    """The LP2R tube model for linear polymers, calculated by pyLP2R.

    Fit variables: M_Kuhn, M_e (g/mol), GN0 (Pa), tau_e (s), G_glass (Pa), tau_glass (s),
    beta_glass.

    The constructor receives the molecular-weight distribution ``mwd``:
    ``M_w`` (g/mol), ``PDI``, ``n_comp``, ``w_comp``, ``p_type``, ``n_poly``.
    ``freq_ratio`` is the ratio of two adjacent frequencies of the LP2R grid.
    The grid covers the frequencies ``x`` and one step more at each end.

    pyLP2R receives tau_glass / tau_e and (G_glass - 1.25 GN0) / GN0, as in LP2R_Original
    (``ReadInput.cpp``). Thus G' and G'' are equal to the output of LP2R.exe.
    The legacy wrapper (tag ``rheo-paper-v1``) gave LP2R with tau_e = 1 s.
    Its tau_e only moved the grid.
    """

    name = "pyLP2R"
    output = MasterCurve
    variables = (FitVariable("M_Kuhn", "g/mol", (0.0, np.inf)),
                 FitVariable("M_e", "g/mol", (0.0, np.inf)),
                 FitVariable("GN0", "Pa", (0.0, np.inf)),
                 FitVariable("tau_e", "s", (0.0, np.inf)),
                 FitVariable("G_glass", "Pa", (0.0, np.inf)),
                 FitVariable("tau_glass", "s", (0.0, np.inf)),
                 FitVariable("beta_glass", "-", (0.0, 1.0)))

    def __init__(self, mwd: Optional[dict[str, Any]] = None, *, freq_ratio: float = 1.2):
        mod = _ext("pyLP2R")
        if mod is None:
            raise ImportError("pyLP2R is not available. See tests/BUILD.md.")
        self._mod = mod
        inp = mod.LP2RInput()
        inp.FreqRatio = freq_ratio
        mwd = dict(mwd or {})

        def as_list(v):
            return list(v) if isinstance(v, (list, tuple)) else [v]

        inp.n_comp = int(mwd.get("n_comp", 1))
        inp.w_comp = as_list(mwd.get("w_comp", [1.0]))
        inp.p_type = as_list(mwd.get("p_type", [0]))
        inp.n_poly = as_list(mwd.get("n_poly", [150]))
        if "M_w" not in mwd or "PDI" not in mwd:
            raise ValueError("LP2R needs M_w and PDI in mwd")
        inp.M_w = as_list(mwd["M_w"])
        inp.PDI = as_list(mwd["PDI"])
        self.input_data = inp

    def evaluate(self, x, M_Kuhn, M_e, GN0, tau_e, G_glass, tau_glass, beta_glass):
        x = np.asarray(x, float)
        inp = self.input_data
        inp.FreqMin, inp.FreqMax = x.min() / inp.FreqRatio, x.max() * inp.FreqRatio
        inp.M_kuhn, inp.M_e, inp.GN0, inp.tau_e = M_Kuhn, M_e, GN0, tau_e
        # The input normalisation of LP2R_Original (ReadInput.cpp)
        inp.G_glass = (G_glass - 1.250 * GN0) / GN0
        inp.tau_glass = tau_glass / tau_e
        inp.beta_G = beta_glass
        res = self._mod.run_lp2r(inp)
        log_omega = np.log(res.omega)
        sp_gp = CubicSpline(log_omega, np.log(res.G_prime), bc_type="natural")
        sp_gpp = CubicSpline(log_omega, np.log(res.G_double_prime), bc_type="natural")
        lx = np.log(x)
        return np.concatenate((np.exp(sp_gp(lx)), np.exp(sp_gpp(lx))))
