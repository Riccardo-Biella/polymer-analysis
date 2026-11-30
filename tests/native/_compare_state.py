"""One-off diagnostic: compare t_ar/phi_ar/phi_ST_ar between pyLP2R and LP2R.exe.

Pick a case from test_pyLP2R.CASES, run it through both implementations, then
plot the state arrays side by side. Helps localize whether the residual
mismatch lives in the time-domain integration or in the frequency-domain
assembly.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

# Local repo paths
REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "poly_package" / "plugins" / "rheology" / "models"
# The reference program LP2R: the environment variable LP2R_EXE, or LP2R on the PATH.
LP2R_EXE = Path(os.environ.get("LP2R_EXE") or shutil.which("LP2R") or "LP2R")

sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(REPO_ROOT))

from tests.native._lp2r_io import LP2RCase, write_inp_dat, write_lp2r_rc  # noqa
from tests.native.test_pyLP2R import CASES  # noqa


def _read_stube_csv(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Parse LP2R.exe's STube.csv (t, phi, phi_ST, phi_eq, phi_rept, Psi_min)."""
    rows = []
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            tokens = line.replace(",", " ").split()
            if len(tokens) < 3:
                continue
            try:
                t = float(tokens[0]); phi = float(tokens[1]); phi_st = float(tokens[2])
            except ValueError:
                continue
            rows.append((t, phi, phi_st))
    if not rows:
        raise RuntimeError(f"no rows parsed from {path}")
    arr = np.asarray(rows, dtype=float)
    return arr[:, 0], arr[:, 1], arr[:, 2]


def run_original(case: LP2RCase, workdir: Path):
    write_inp_dat(case, workdir / "inp.dat")
    write_lp2r_rc(workdir / "LP2R.rc")
    proc = subprocess.run(
        [str(LP2R_EXE), "-i", "inp.dat", "-r", "LP2R.rc"],
        cwd=workdir, capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"LP2R.exe rc={proc.returncode}\n{proc.stderr}")
    stube = next(workdir.glob("STube*.csv"), None)
    if stube is None:
        candidates = list(workdir.glob("STube*"))
        raise FileNotFoundError(f"no STube*.csv; found: {candidates}")
    return _read_stube_csv(stube)


def run_python(case: LP2RCase):
    import pyLP2R
    mc = pyLP2R.run_lp2r(case.to_pylp2r_input())
    # The Python side stores t in tau_e units (internal); the LP2R.exe file
    # dumps t*tau_e in physical seconds (see time_step.cpp:38). Convert to
    # match.
    t = np.asarray(mc.t_ar, dtype=float) * case.tau_e
    phi = np.asarray(mc.phi_ar, dtype=float)
    phi_st = np.asarray(mc.phi_ST_ar, dtype=float)
    return t, phi, phi_st


def main(case_name: str):
    case = next(c for c in CASES if c.name == case_name)
    print(f"=== Case: {case.name} ===")

    with tempfile.TemporaryDirectory() as td:
        t_o, phi_o, phist_o = run_original(case, Path(td))
    t_p, phi_p, phist_p = run_python(case)

    print(f"  LP2R.exe   array sizes: t={t_o.size}, phi={phi_o.size}, phi_ST={phist_o.size}")
    print(f"  pyLP2R     array sizes: t={t_p.size}, phi={phi_p.size}, phi_ST={phist_p.size}")
    print(f"  LP2R.exe   t range: [{t_o.min():.3e}, {t_o.max():.3e}]")
    print(f"  pyLP2R     t range: [{t_p.min():.3e}, {t_p.max():.3e}]")
    print(f"  LP2R.exe   phi range: [{phi_o.min():.4f}, {phi_o.max():.4f}]")
    print(f"  pyLP2R     phi range: [{phi_p.min():.4f}, {phi_p.max():.4f}]")
    print(f"  LP2R.exe   phi_ST range: [{phist_o.min():.4f}, {phist_o.max():.4f}]")
    print(f"  pyLP2R     phi_ST range: [{phist_p.min():.4f}, {phist_p.max():.4f}]")

    if t_o.size != t_p.size:
        print(f"!! SIZE MISMATCH: LP2R.exe={t_o.size}, pyLP2R={t_p.size}")
        # Compare the overlapping prefix.
        n = min(t_o.size, t_p.size)
        print(f"   Comparing first {n} entries")
        t_o, phi_o, phist_o = t_o[:n], phi_o[:n], phist_o[:n]
        t_p, phi_p, phist_p = t_p[:n], phi_p[:n], phist_p[:n]

    with np.errstate(divide="ignore", invalid="ignore"):
        t_rel = np.abs(t_p - t_o) / np.abs(t_o)
        phi_rel = np.abs(phi_p - phi_o) / np.maximum(np.abs(phi_o), 1e-30)
        phist_rel = np.abs(phist_p - phist_o) / np.maximum(np.abs(phist_o), 1e-30)

    print(f"  Max rel diff in t      : {t_rel.max():.3e}")
    print(f"  Max rel diff in phi    : {phi_rel.max():.3e}  (at idx={phi_rel.argmax()})")
    print(f"  Max rel diff in phi_ST : {phist_rel.max():.3e}  (at idx={phist_rel.argmax()})")

    if t_o.size > 0:
        i = phi_rel.argmax()
        print(f"    @idx {i}: t={t_o[i]:.3e}, phi_orig={phi_o[i]:.6f}, phi_py={phi_p[i]:.6f}")
        i = phist_rel.argmax()
        print(f"    @idx {i}: t={t_o[i]:.3e}, phi_ST_orig={phist_o[i]:.6f}, phi_ST_py={phist_p[i]:.6f}")


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "02PIblend"
    main(name)
