"""Result types of the rheology analysis steps.

- ``MCResult``: a master curve, with optional shift factors (``rheology.import_mc``).
- ``CRSResult``: a continuous relaxation spectrum (``rheology.crs``).
- ``RawResult``: the frequency sweeps of one run (``rheology.import_raw``).
- ``SplitResult``: the temperatures and the files of a split (``rheology.split_by_T``).
- ``FitResult``: one model fit (``rheology.fit``, ``rheology.lp2r``): a ``ModelFit`` with the
  curves in the other domain.
- ``FitAverage``: the average of old fit records (records made before the generic fit engine).

``ScalarResult`` and ``ModelFit`` come from ``poly_package.api``, because all techniques use them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from poly_package.api import FitCurves, FitValues, ModelFit, Result

from .data import CRSData, MasterCurve, RawData, TTSShiftFactors


@dataclass(repr=False)
class MCResult(Result):
    """A master curve, with optional shift factors.

    ``err_scale`` tells the unit of ``dG_prime`` and ``dG_double_prime``:
    ``"linear"`` (Pa) or ``"log10"`` (decades, from a log average).
    """

    mc: MasterCurve
    shift: Optional[TTSShiftFactors] = None
    err_scale: str = "linear"

    not_averaged = ("shift",)       # the shift factors of the runs are not averaged

    def pack(self):
        arrays, scalars = super().pack()
        scalars["n_points"] = int(len(self.mc.omega))
        return arrays, scalars


@dataclass(repr=False)
class CRSResult(Result):
    """A continuous relaxation spectrum and the regularisation parameter of ReSpect.

    ``err_scale`` tells the unit of ``dH`` (see ``MCResult``).
    ``lamC`` is ``None`` for an average.
    """

    crs: CRSData
    lamC: Optional[float] = None
    err_scale: str = "linear"


@dataclass(repr=False)
class RawResult(Result):
    """Frequency sweeps of one run (all temperatures in one curve set)."""

    raw: RawData

    def pack(self):
        arrays, scalars = super().pack()
        scalars["n_points"] = int(len(self.raw.omega))
        scalars["n_temperatures"] = int(len(np.unique(np.round(self.raw.T, 1))))
        return arrays, scalars

    @classmethod
    def average(cls, members, *, log=False, n_points=100):
        raise NotImplementedError("RawResult has no average: omega repeats for each temperature")


@dataclass(repr=False)
class SplitResult(Result):
    """The temperatures of a sweep after the split, and the names of the written files."""

    temperatures: np.ndarray
    files: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Fits
# ---------------------------------------------------------------------------

@dataclass(repr=False)
class FitResult(ModelFit):
    """One rheology fit: a ``ModelFit`` and the curves in the other domain.

    - ``fit_values``: the fitted values, with labels (for example ``KWW1.tau``) and units;
    - ``fit_curves``: the curves in the target domain (``info["target"]``: ``"MC"`` or ``"CRS"``);
    - ``other``: the curves in the other domain: the CRS of the MC curves (ReSpect, only with
      ``compute_crs``), or the MC of the CRS curves;
    - ``info``: also ``target``, ``r2_G`` and ``r2_H``.

    ``mc_curves`` and ``crs_curves`` give the curves by domain.
    """

    other: Optional[FitCurves] = None

    @property
    def mc_curves(self) -> Optional[FitCurves]:
        """Return the curves of the master curve (G', G'')."""
        return self.fit_curves if self.info.get("target", "MC") == "MC" else self.other

    @property
    def crs_curves(self) -> Optional[FitCurves]:
        """Return the curves of the relaxation spectrum (H)."""
        return self.other if self.info.get("target", "MC") == "MC" else self.fit_curves

    @classmethod
    def unpack(cls, arrays, scalars):
        if "p_fit" in arrays:              # a record made before the generic fit engine
            return cls._unpack_old(arrays, scalars)
        return super().unpack(arrays, scalars)

    @classmethod
    def _unpack_old(cls, arrays, scalars):
        """Read the old layout: arrays ``p_fit``, ``exp_mc.*``, ``mc_fit_c<i>.*``; flat info."""
        def one(prefix, ctype):
            return ctype.from_arrays(arrays, prefix) if ctype.has_arrays(arrays, prefix) else None

        def many(stem, ctype):
            out = []
            while ctype.has_arrays(arrays, f"{stem}{len(out)}."):
                out.append(ctype.from_arrays(arrays, f"{stem}{len(out)}."))
            return out

        def curves(domain, ctype):
            c = FitCurves(data=one(f"exp_{domain}.", ctype), init=one(f"{domain}_init.", ctype),
                          fit=one(f"{domain}_fit.", ctype), components=many(f"{domain}_fit_c", ctype))
            empty = c.data is None and c.fit is None and c.init is None and not c.components
            return None if empty else c

        info = {k: v for k, v in scalars.items()
                if k not in ("models", "labels", "params", "n_components")}
        units = info.pop("units", None) or {}
        labels = list(scalars["labels"])
        values = FitValues(labels=labels, units=[units.get(lbl, "-") for lbl in labels],
                           p0=arrays["p0"], p_fit=arrays["p_fit"],
                           fixed=np.asarray(arrays["fixed"]).astype(bool),
                           bounds_lo=arrays["bounds_lo"], bounds_hi=arrays["bounds_hi"])
        mc, crs = curves("mc", MasterCurve), curves("crs", CRSData)
        target = info.get("target", "MC")
        main, other = (mc, crs) if target == "MC" else (crs, mc)
        info.setdefault("r2", info.get("r2_G") if target == "MC" else info.get("r2_H"))
        return cls(models=list(scalars["models"]), fit_values=values,
                   fit_curves=main if main is not None else FitCurves(), info=info, other=other)

    @classmethod
    def numbers(cls, outputs):
        if "fit_values" in outputs:
            return super().numbers(outputs)
        out = Result.numbers(outputs)      # old layout: params and r2 at the top
        for k in ("r2_G", "r2_H"):
            if isinstance(outputs.get(k), (int, float)) and not isinstance(outputs.get(k), bool):
                out[k] = float(outputs[k])
        return out


@dataclass(repr=False)
class FitAverage(Result):
    """Mean and standard deviation (ddof=1) of the fit values of the members.

    Only old average records have this type. A new average of fits is a ``FitResult``.
    """

    labels: list[str]
    mean: np.ndarray
    std: np.ndarray
    n: int

    @property
    def params(self) -> dict[str, float]:
        return {k: float(v) for k, v in zip(self.labels, self.mean)}

    def pack(self):
        return ({"mean": np.asarray(self.mean, float), "std": np.asarray(self.std, float)},
                {"labels": list(self.labels), "n": int(self.n), "params": self.params,
                 "params_std": {k: float(v) for k, v in zip(self.labels, self.std)}})

    @classmethod
    def unpack(cls, arrays, scalars):
        return cls(labels=list(scalars["labels"]), mean=arrays["mean"], std=arrays["std"],
                   n=int(scalars["n"]))
