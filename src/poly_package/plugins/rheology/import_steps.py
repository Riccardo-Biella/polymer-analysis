"""Import steps for rheology: master curves, raw sweeps, split by temperature."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np

from poly_package.api import AnalysisContext, DataFile, analysis_step, read

from . import readers  # noqa: F401  (registers the formats)
from .result_types import MCResult, RawResult, SplitResult


@analysis_step("rheology.import_mc", code_version=1, output=MCResult,
               inputs={"path": DataFile("mc_file"),
                       "shift_path": DataFile("ttsf_file", required=False)})
def import_mc(path: Path, shift_path: Optional[Path], *, mc_format: str = "RepTate",
              ttsf_format: str = "RepTate") -> MCResult:
    """Read a master curve, and the TTS shift factors if the file exists.

    Files:

    - ``mc_file``: the master curve (for RepTate: a ``.tts`` file).
    - ``ttsf_file`` (optional): the shift factors (for RepTate: a ``.ttsf`` file).

    Parameters:

    - ``mc_format``: the format of the master curve file (``RepTate`` or ``RheoWin``).
    - ``ttsf_format``: the format of the shift-factor file (``RepTate``).

    You can set the two formats in the ``rheology`` block of ``project.yaml``.
    """
    mc = read(path, mc_format, "mc")
    order = np.argsort(mc.omega)
    mc = type(mc)(omega=mc.omega[order], G_prime=mc.G_prime[order],
                  G_double_prime=mc.G_double_prime[order])
    shift = read(shift_path, ttsf_format, "tts_shift_factors") if shift_path else None
    return MCResult(mc=mc, shift=shift)


@analysis_step("rheology.import_raw", code_version=1, output=RawResult,
               inputs={"path": DataFile("raw_file")})
def import_raw(path: Path, *, raw_format: str = "RheoWin") -> RawResult:
    """Read the frequency sweeps of one run (all temperatures).

    File: ``raw_file`` (the ``file`` column of the measurements sheet, or a template).

    Parameter ``raw_format``: ``RheoWin`` or ``TAInstruments``.
    """
    return RawResult(raw=read(path, raw_format, "rawdata"))


@analysis_step("rheology.split_by_T", code_version=1, output=SplitResult,
               inputs={"raw": "rheology.import_raw"}, writes_files=True)
def split_by_T(raw: RawResult, *, round_to: float = 5.0, ctx: AnalysisContext) -> SplitResult:
    """Divide the sweeps of one run by temperature, for TTS in RepTate.

    Each temperature is rounded to the nearest multiple of ``round_to`` (°C).
    The step writes one RepTate ``.osc`` file for each temperature into the folder
    ``<id>__<version>.files/`` next to the record. Load these files into RepTate.
    """
    r = raw.raw
    T = np.round(np.round(r.T / round_to) * round_to).astype(int)
    files = []
    for t in np.unique(T):
        idx = np.where(T == t)[0]
        name = f"{ctx.target}_T{t}.osc"
        np.savetxt(ctx.files_dir / name,
                   np.column_stack((r.omega[idx], r.G_prime[idx], r.G_double_prime[idx],
                                    np.full(len(idx), t))),
                   delimiter="\t", header=f"T={t}", comments="")
        files.append(name)
    return SplitResult(temperatures=np.unique(T).astype(float), files=files)
