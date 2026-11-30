"""DSC analyses: glass transition (tangent method) and peak enthalpy.

The calculations come from the legacy code (``DSCAnalysis.fit_glass_transition`` and
``fit_peak_enthalpy``) without change. The changes are in the interface only:

- The windows are necessary parameters (no values tuned on one material).
- A missing cycle or a window with too few points gives a failed record, not a skipped specimen.
- ``dsc.enthalpy`` gets the heating rate from the time column if ``heating_rate`` is not given.
- The heat flow is always the normalized heat flow (mW/g). Thus the legacy options
  ``hf_units`` and ``sample_mass`` are not necessary.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from scipy.ndimage import gaussian_filter1d

from poly_package.api import REQUIRED, ScalarResult, StepError, analysis_step

from .data import DSCData
from .result_types import DSCResult

NAN = float("nan")


def select_cycle(dsc: DSCResult, cycle: int) -> DSCData:
    """Return one cycle. Raise a ``StepError`` if the run does not have it."""
    n = len(dsc.cycles)
    if not 0 <= int(cycle) < n:
        raise StepError(f"cycle {cycle} does not exist: the run has {n} cycles (0 to {n - 1})",
                        hint="Change the parameter cycle")
    return dsc.cycles[int(cycle)]


def window(name: str, value) -> tuple[float, float]:
    """Return a window ``[low, high]`` as two floats. Raise a ``StepError`` if it is not valid."""
    try:
        lo, hi = (float(v) for v in value)
    except (TypeError, ValueError):
        raise StepError(f"{name} must be [low, high], not {value!r}") from None
    if not lo < hi:
        raise StepError(f"{name} must be [low, high] with low < high, not {value!r}")
    return lo, hi


def _sorted_finite(T, H) -> tuple[np.ndarray, np.ndarray]:
    T, H = np.asarray(T, dtype=float), np.asarray(H, dtype=float)
    m = np.isfinite(T) & np.isfinite(H)
    T, H = T[m], H[m]
    order = np.argsort(T)
    return T[order], H[order]


# ---------------------------------------------------------------------------
# Glass transition
# ---------------------------------------------------------------------------

def tangent_tg(T, H, *, T_window, base_before, base_after, deriv_sigma) -> dict:
    """Glass transition by the tangent method (ASTM E1356). Return a dictionary.

    Keys: ``onset``, ``inflection``, ``end`` (°C); ``slope`` and ``c_t`` of the inflection
    tangent (H = slope·T + c_t); ``b1`` and ``b2``, the baselines (a, b) or ``None``;
    ``Tt``, ``Ht``, ``dH`` (the data and the smoothed dH/dT in ``T_window``); ``k``.
    """
    T, H = _sorted_finite(T, H)
    if T.size < 10:
        raise StepError(f"the cycle has {T.size} points; the tangent method needs 10")
    w = (T >= T_window[0]) & (T <= T_window[1])
    if w.sum() < 10:
        raise StepError(f"T_window {list(T_window)} contains {int(w.sum())} points; "
                        "the tangent method needs 10",
                        hint=f"The cycle goes from {T.min():.1f} to {T.max():.1f} °C")
    Tt, Ht = T[w], H[w]
    dH = np.gradient(Ht, Tt)
    dH = gaussian_filter1d(dH, sigma=max(1, int(deriv_sigma)))
    k = int(np.argmax(np.abs(dH)))                 # steepest point = inflection
    T_inf, H_inf, slope = float(Tt[k]), float(Ht[k]), float(dH[k])

    def _baseline(lo, hi):
        mm = (Tt >= T_inf + lo) & (Tt <= T_inf + hi)
        if mm.sum() < 3:
            return None
        a, b = np.polyfit(Tt[mm], Ht[mm], 1)
        return float(a), float(b)

    b1 = _baseline(*base_before)
    b2 = _baseline(*base_after)
    c_t = H_inf - slope * T_inf                    # tangent: H = slope*T + c_t

    def _xsect(bl):
        if bl is None:
            return NAN
        a, b = bl
        if abs(slope - a) < 1e-30:
            return NAN
        return (b - c_t) / (slope - a)

    return {'onset': _xsect(b1), 'inflection': T_inf, 'end': _xsect(b2),
            'slope': slope, 'Tt': Tt, 'Ht': Ht, 'dH': dH, 'k': k,
            'b1': b1, 'b2': b2, 'c_t': c_t}


def _line(bl) -> np.ndarray:
    return np.array(bl if bl is not None else (NAN, NAN), dtype=float)


@analysis_step("dsc.tg", code_version=1, output=ScalarResult, inputs={"dsc": "dsc.import"})
def tg(dsc: DSCResult, *, cycle: int = 2, T_window: list = REQUIRED, base_before: list = REQUIRED,
       base_after: list = REQUIRED, deriv_sigma: float = 75.0) -> ScalarResult:
    """Glass transition temperature of one cycle, by the tangent method (ASTM E1356).

    The step uses the heat flow H(T) of ``cycle`` in ``T_window = [T_low, T_high]`` (°C):

    1. The inflection is the point where |dH/dT| is a maximum. The step smooths dH/dT with a
       Gaussian filter of ``deriv_sigma`` points.
    2. A straight baseline goes through the data in ``base_before = [low, high]`` (glassy side).
       A second baseline goes through the data in ``base_after`` (rubbery side). The limits are
       in °C, relative to the inflection (for example ``[-40, -12]`` and ``[12, 40]``).
    3. The tangent at the inflection crosses the two baselines at the onset and at the end.

    ``cycle``: 0 is the first step of the method. For heat, cool, heat: 2 is the second heating.
    The windows are necessary. ``examples/latex/params.yaml`` has a saved set for the latexes.

    Results (°C): ``Tg_onset``, ``Tg_inflection``, ``Tg_end``. If a baseline window has fewer
    than 3 points, its value is NaN. The arrays ``T``, ``H``, ``dHdT``, ``tangent``,
    ``base_before``, ``base_after`` and ``inflection_point`` are for ``plot_tg`` and ``plot_dsc``.
    """
    c = select_cycle(dsc, cycle)
    r = tangent_tg(c.T, c.H, T_window=window("T_window", T_window),
                   base_before=window("base_before", base_before),
                   base_after=window("base_after", base_after), deriv_sigma=deriv_sigma)
    k = r["k"]
    return ScalarResult(
        values={"Tg_onset": float(r["onset"]), "Tg_inflection": r["inflection"],
                "Tg_end": float(r["end"])},
        arrays={"T": r["Tt"], "H": r["Ht"], "dHdT": r["dH"],
                "tangent": np.array([r["slope"], r["c_t"]]),
                "base_before": _line(r["b1"]), "base_after": _line(r["b2"]),
                "inflection_point": np.array([r["Tt"][k], r["Ht"][k]], dtype=float)})


# ---------------------------------------------------------------------------
# Peak enthalpy
# ---------------------------------------------------------------------------

def peak_enthalpy(T, H, *, T_range, heating_rate, n_edge) -> dict:
    """Enthalpy of one peak by integration above a straight baseline. Return a dictionary.

    ``H`` is the normalized heat flow (mW/g). ``heating_rate`` is in °C/min.
    Keys: ``dH`` (J/g), ``prominence`` (mW/g), ``T_peak`` (°C), and the arrays ``Tt``, ``Ht``,
    ``base`` in ``T_range``.
    """
    T, H = _sorted_finite(T, H)
    if T.size < 5:
        raise StepError(f"the cycle has {T.size} points; the integration needs 5")
    w = (T >= T_range[0]) & (T <= T_range[1])
    if w.sum() < 5:
        raise StepError(f"T_range {list(T_range)} contains {int(w.sum())} points; "
                        "the integration needs 5",
                        hint=f"The cycle goes from {T.min():.1f} to {T.max():.1f} °C")
    Tt, Ht = T[w], H[w]
    ne = max(1, min(int(n_edge), len(Tt) // 5))
    x1, y1 = float(np.mean(Tt[:ne])), float(np.mean(Ht[:ne]))
    x2, y2 = float(np.mean(Tt[-ne:])), float(np.mean(Ht[-ne:]))
    if x2 == x1:
        raise StepError(f"T_range {list(T_range)}: the two ends of the baseline are at the same T")
    base = y1 + (y2 - y1) * (Tt - x1) / (x2 - x1)
    prominence = float(np.max(base - Ht))          # endothermic depth below baseline
    area = float(np.trapezoid(Ht - base, Tt))
    beta = float(heating_rate) / 60.0              # °C/s
    dH = area / beta / 1000.0                      # mW/g · °C / (°C/s) = mJ/g -> J/g
    k = int(np.argmax(base - Ht))
    return {'dH': dH, 'prominence': prominence, 'Tt': Tt, 'Ht': Ht, 'base': base,
            'T_peak': float(Tt[k])}


def heating_rate_from_time(c: DSCData, T_range) -> float:
    """Return |dT/dt| (°C/min) in ``T_range``: the slope of a straight line through T(t)."""
    if c.t is None:
        raise StepError("the cycle has no time column. Thus the heating rate is not known",
                        hint="Give heating_rate (°C/min)")
    T, t = np.asarray(c.T, dtype=float), np.asarray(c.t, dtype=float)
    m = np.isfinite(T) & np.isfinite(t) & (T >= T_range[0]) & (T <= T_range[1])
    if m.sum() < 2 or np.ptp(t[m]) == 0:
        raise StepError(f"T_range {list(T_range)} has not enough points for the heating rate",
                        hint="Give heating_rate (°C/min)")
    return abs(float(np.polyfit(t[m], T[m], 1)[0]))


@analysis_step("dsc.enthalpy", code_version=1, output=ScalarResult, inputs={"dsc": "dsc.import"})
def enthalpy(dsc: DSCResult, *, cycle: int = 2, T_range: list = REQUIRED,
             heating_rate: Optional[float] = None, min_prominence: float = 0.0,
             n_edge: int = 5) -> ScalarResult:
    """Enthalpy of one DSC peak (for example a melting endotherm), by integration.

    ΔH = (1 / β) · ∫ (H − baseline) dT over ``T_range = [T_low, T_high]`` (°C), on ``cycle``.

    - The straight baseline joins the heat flow at the two limits. At each limit, the step
      uses the mean of ``n_edge`` points.
    - β is the heating rate. Give ``heating_rate`` (°C/min). If you do not give it, the step
      calculates it from the time column (the slope of T against t in ``T_range``).
      The output ``heating_rate_from`` tells the origin.
    - The prominence is the maximum depth of the heat flow below the baseline (mW/g).
      An endothermic peak goes down. The step gives ΔH only if the prominence is at least
      ``min_prominence`` (mW/g). Else ``dH`` is NaN and ``detected`` is false.
      With the default 0, the step gives ΔH for all runs.

    The window is necessary. ``examples/latex/params.yaml`` has a saved set for the latexes.

    Results: ``dH`` (J/g, negative for an endotherm), ``abs_dH`` (J/g), ``prominence`` (mW/g),
    ``T_peak`` (°C, the deepest point), ``heating_rate`` (°C/min), ``detected``.
    The arrays ``T``, ``H`` and ``base`` are for ``plot_enthalpy``.
    """
    c = select_cycle(dsc, cycle)
    rng = window("T_range", T_range)
    if heating_rate is None:
        rate = heating_rate_from_time(c, rng)
        rate_from = "data (slope of T against t in T_range)"
    else:
        rate = float(heating_rate)
        if not rate > 0:
            raise StepError(f"heating_rate must be positive, not {heating_rate!r}")
        rate_from = "parameter"
    r = peak_enthalpy(c.T, c.H, T_range=rng, heating_rate=rate, n_edge=n_edge)
    detected = bool(r["prominence"] >= float(min_prominence))
    return ScalarResult(
        values={"dH": r["dH"] if detected else NAN,
                "abs_dH": abs(r["dH"]) if detected else NAN,
                "prominence": r["prominence"], "T_peak": r["T_peak"],
                "heating_rate": rate, "heating_rate_from": rate_from, "detected": detected},
        arrays={"T": r["Tt"], "H": r["Ht"], "base": r["base"]})
