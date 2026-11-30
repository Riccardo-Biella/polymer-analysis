"""Helpers shared by the pyLP2R vs LP2R_Original comparison tests.

Owns the `LP2RCase` dataclass, file writers for `inp.dat` / `LP2R.rc`, and a
parser that reads the CSV/text result file produced by `LP2R.exe`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class LP2RCase:
    name: str

    # Frequency grid
    freq_min: float
    freq_max: float
    freq_ratio: float

    # Material parameters (the 7 fitted by RheoModels.LP2R)
    M_kuhn: float
    M_e: float
    GN0: float
    tau_e: float
    G_glass: float
    tau_glass: float
    beta_G: float

    # Composition: parallel arrays, one entry per component.
    # Only p_type == 0 (log-normal generated) is supported here;
    # p_type == 2 (mass/weight table) needs an external .dat file.
    p_type: list[int] = field(default_factory=list)
    w_comp: list[float] = field(default_factory=list)
    n_poly: list[int] = field(default_factory=list)
    M_w: list[float] = field(default_factory=list)
    PDI: list[float] = field(default_factory=list)

    # Per-case tolerances; sensible defaults baked in.
    # LP2R.exe writes 6 significant digits, so the comparison floor is about
    # 5e-6. The measured residual is at most 5.7e-6 (2026-10-23).
    rtol: float = 1e-5
    atol: float = 0.0

    # If set, the case will be marked skip with this reason.
    skip_reason: str | None = None

    @property
    def n_comp(self) -> int:
        return len(self.p_type)

    def to_pylp2r_input(self):
        """Build a populated `pyLP2R.LP2RInput` (imported lazily).

        pyLP2R expects the glass parameters to arrive **pre-normalized**:
        `tau_glass` in units of `tau_e`, and `G_glass` as
        `(G_glass_physical - 1.25*GN0)/GN0`. LP2R_Original applies the same
        transform in `ReadInput.cpp:111-112`; doing it Python-side keeps the
        case-table fields in intuitive physical units.
        """
        import pyLP2R

        inp = pyLP2R.LP2RInput()
        inp.FreqMin = self.freq_min
        inp.FreqMax = self.freq_max
        inp.FreqRatio = self.freq_ratio

        inp.M_kuhn = self.M_kuhn
        inp.M_e = self.M_e
        inp.GN0 = self.GN0
        inp.tau_e = self.tau_e
        inp.G_glass = (self.G_glass - 1.250 * self.GN0) / self.GN0
        inp.tau_glass = self.tau_glass / self.tau_e
        inp.beta_G = self.beta_G

        inp.n_comp = self.n_comp
        inp.p_type = list(self.p_type)
        inp.w_comp = list(self.w_comp)
        inp.n_poly = list(self.n_poly)
        inp.M_w = list(self.M_w)
        inp.PDI = list(self.PDI)

        inp.pyVerbose = False
        return inp


def write_inp_dat(case: LP2RCase, path: Path) -> None:
    """Write the case parameters in the `inp.dat` format consumed by LP2R.exe.

    Format mirrors examples/01rcdefault/inp.dat of the LP2R repository:
        % comment lines (% prefix)
        FreqMin FreqMax FreqRatio
        M_kuhn M_e GN0 tau_e
        G_glass tau_glass beta_G
        n_comp
        for each component (p_type == 0):
            p_type w_comp
            n_poly M_w PDI
    """
    if any(pt != 0 for pt in case.p_type):
        raise NotImplementedError(
            f"case {case.name!r} uses p_type != 0; only log-normal generated "
            "components are currently supported by the test harness."
        )

    lines: list[str] = []
    lines.append(f"% pytest case: {case.name}")
    lines.append(f"{case.freq_min:g} {case.freq_max:g} {case.freq_ratio:g}")
    lines.append(
        f"{case.M_kuhn:g} {case.M_e:g} {case.GN0:g} {case.tau_e:g}"
    )
    lines.append(f"{case.G_glass:g} {case.tau_glass:g} {case.beta_G:g}")
    lines.append(f"{case.n_comp}")
    for pt, w, n, mw, pdi in zip(
        case.p_type, case.w_comp, case.n_poly, case.M_w, case.PDI
    ):
        lines.append(f"{pt} {w:g}")
        lines.append(f"{n} {mw:g} {pdi:g}")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# Algorithmic constants compiled into pyLP2R; see
# native/pyLP2R/src/main/LP2R.cpp:99-119
LP2R_RC_DEFAULTS: dict[str, str] = {
    "Alpha": "1.0",
    "t_CR_START": "1.0",
    "deltaCR": "0.30",
    "B_zeta": "2.0",
    "A_eq": "2.0",
    "B_eq": "10.0",
    "ret_pref": "0.189",
    "ret_pref_0": "0.020",
    "ret_switch_exponent": "0.42",
    "Rept_Switch_Factor": "1.664",
    "Rouse_Switch_Factor": "1.5",
    "Disentanglement_Switch": "1.0",
    "Start_time": "1.0e-3",
    "Time_ratio": "1.02",
    "CalcDielectric": "no",
    "OutTermRelaxPathways": "no",
    "OutPhiPhiST": "yes",
    "Output_G_of_t": "no",
    "OutputFormat": "CSV",
    "CSVdelimiter": ",",
    "Add_header": "yes",
}


def write_lp2r_rc(path: Path, overrides: dict[str, str] | None = None) -> None:
    """Write an `LP2R.rc` file matching pyLP2R's compile-time constants.

    Pass `overrides` to change individual values (e.g. switch to text output).
    """
    values = dict(LP2R_RC_DEFAULTS)
    if overrides:
        values.update(overrides)
    body = "% Generated by tests/_lp2r_io.py — matches pyLP2R defaults\n"
    body += "\n".join(f"{k}={v}" for k, v in values.items()) + "\n"
    path.write_text(body, encoding="utf-8")


def parse_lp2r_output(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Parse the mechanical-spectra output file produced by LP2R.exe.

    Returns (omega, G_prime, G_double_prime).

    Auto-detects CSV vs whitespace-separated; tolerates an optional header
    (two lines: column names + units, see RepTateOut.cpp:55-67). Any line that
    does not parse as three+ floats is skipped.
    """
    rows: list[tuple[float, float, float]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            # Normalise delimiters: replace commas with spaces, then split.
            tokens = line.replace(",", " ").split()
            if len(tokens) < 3:
                continue
            try:
                w = float(tokens[0])
                gp = float(tokens[1])
                gpp = float(tokens[2])
            except ValueError:
                # Header row (e.g. "w G'(w) G\"(w) eta(w)") — skip.
                continue
            rows.append((w, gp, gpp))

    if not rows:
        raise RuntimeError(f"no numeric rows parsed from LP2R output at {path}")

    arr = np.asarray(rows, dtype=float)
    return arr[:, 0], arr[:, 1], arr[:, 2]


def find_output_file(tmpdir: Path) -> Path:
    """Return the most-recently-written mechanical-spectra file in `tmpdir`.

    The default output filenames are listed in
    src/prep/assign_FNMs.cpp of the LP2R repository; the exact name depends
    on the OutputFormat selected in LP2R.rc. We glob for the canonical
    candidates and pick whichever exists.
    """
    candidates = [
        "RelSpec.csv",   # OutputFormat=CSV
        "RelSpec.txt",   # OutputFormat=Text
        "RelSpec.dat",   # OutputFormat=Default
        "MechSpec.tts",  # OutputFormat=RepTate
    ]
    for name in candidates:
        p = tmpdir / name
        if p.is_file():
            return p
    matches = list(tmpdir.glob("RelSpec.*")) + list(tmpdir.glob("MechSpec.*"))
    if matches:
        return max(matches, key=lambda p: p.stat().st_mtime)
    raise FileNotFoundError(
        f"no LP2R output file found in {tmpdir}; expected one of {candidates}"
    )
