"""Validate that `pyLP2R` reproduces `LP2R_Original` (CLI) within tolerance.

For each `LP2RCase` we
  1. write `inp.dat` + `LP2R.rc` to a tmpdir,
  2. run `LP2R.exe -i inp.dat -r LP2R.rc` (skipped if LP2R.exe not built),
  3. parse the CLI's CSV output -> (omega, G', G''),
  4. call `pyLP2R.run_lp2r(case.to_pylp2r_input())`,
  5. assert numerical agreement using `case.rtol` / `case.atol`.

Add or edit cases in the `CASES` list below.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

# Allow `python tests/test_pyLP2R.py` (VSCode "Run Python File") in addition
# to `pytest`: when run as a script, only tests/ is on sys.path, so the
# `tests.` package import below cannot resolve until we add the repo root.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.native._lp2r_io import (
    LP2RCase,
    find_output_file,
    parse_lp2r_output,
    write_inp_dat,
    write_lp2r_rc,
)


# ---------------------------------------------------------------------------
# Cases — edit values here. `rtol` and `atol` are per-case overrides.
# ---------------------------------------------------------------------------

CASES: list[LP2RCase] = [
    # --- A. Example-folder reproductions ----------------------------------
    LP2RCase(
        name="01rcdefault_PI600k",
        # From examples/01rcdefault/inp.dat of the LP2R repository
        freq_min=1.0e-4, freq_max=1.0e7, freq_ratio=1.1,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[634_500.0], PDI=[1.03],
    ),
    LP2RCase(
        name="02PIblend",
        # From examples/02PIblend/inp.dat of the LP2R repository
        freq_min=1.0e-4, freq_max=1.0e7, freq_ratio=1.1,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0, 0], w_comp=[0.04, 0.96],
        n_poly=[50, 50], M_w=[225_900.0, 23_400.0], PDI=[1.03, 1.03],
    ),
    # 03PS8 uses p_type=2 (mass/weight from file); the harness does not yet
    # support that path. Re-enable once write_inp_dat handles p_type=2.
    LP2RCase(
        name="03PS8_ptype2_unsupported",
        freq_min=1.0e-5, freq_max=1.0e3, freq_ratio=1.5,
        M_kuhn=720.0, M_e=12_870.0, GN0=230_000.0, tau_e=2.0e-3,
        G_glass=1.20e9, tau_glass=1.30e-9, beta_G=0.380,
        p_type=[2], w_comp=[1.0],
        n_poly=[0], M_w=[0.0], PDI=[0.0],
        skip_reason="p_type=2 (file-based MWD) not yet supported by harness",
    ),

    # --- B. Monodisperse linear -------------------------------------------
    LP2RCase(
        name="monodisp_short_PI_5xMe",
        freq_min=1.0e-3, freq_max=1.0e6, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[5 * 4350.0], PDI=[1.05],
    ),
    LP2RCase(
        name="monodisp_long_PI_100xMe",
        freq_min=1.0e-6, freq_max=1.0e6, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[100 * 4350.0], PDI=[1.05],
    ),

    # --- C. Bidisperse blend (50/50 short + long) -------------------------
    LP2RCase(
        name="bidisperse_50_50_PI",
        freq_min=1.0e-5, freq_max=1.0e6, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0, 0], w_comp=[0.5, 0.5],
        n_poly=[50, 50], M_w=[10 * 4350.0, 200 * 4350.0], PDI=[1.05, 1.05],
    ),

    # --- D. Edge cases ----------------------------------------------------
    LP2RCase(
        name="rouse_only_unentangled",
        # Mw < M_e -> all chains routed through the unentangled Rouse branch
        # (Entangled_Dynamics=false in LP2R_Setup).
        freq_min=1.0e-2, freq_max=1.0e7, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[0.5 * 4350.0], PDI=[1.05],
    ),
    LP2RCase(
        name="wide_freq_range",
        # Spans well past glass and terminal regions.
        freq_min=1.0e-6, freq_max=1.0e10, freq_ratio=1.3,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.370,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[634_500.0], PDI=[1.03],
    ),
    LP2RCase(
        name="beta_G_low",
        freq_min=1.0e-3, freq_max=1.0e7, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.20,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[634_500.0], PDI=[1.03],
    ),
    LP2RCase(
        name="beta_G_high",
        freq_min=1.0e-3, freq_max=1.0e7, freq_ratio=1.2,
        M_kuhn=113.0, M_e=4350.0, GN0=476_000.0, tau_e=1.30e-5,
        G_glass=1.0e9, tau_glass=7.0e-11, beta_G=0.90,
        p_type=[0], w_comp=[1.0],
        n_poly=[50], M_w=[634_500.0], PDI=[1.03],
    ),
]


# Mark the slower / wider cases so they can be opted out via `-m "not slow"`.
SLOW_CASE_NAMES = {
    "monodisp_long_PI_100xMe",
    "bidisperse_50_50_PI",
    "wide_freq_range",
}


def _params(cases: list[LP2RCase]):
    out = []
    for c in cases:
        marks = []
        if c.name in SLOW_CASE_NAMES:
            marks.append(pytest.mark.slow)
        if c.skip_reason:
            marks.append(pytest.mark.skip(reason=c.skip_reason))
        out.append(pytest.param(c, id=c.name, marks=marks))
    return out


# ---------------------------------------------------------------------------
# Smoke test: pyLP2R imports and runs end-to-end on a known-good case.
# Runs even when LP2R.exe is unavailable.
# ---------------------------------------------------------------------------

def test_pyLP2R_runs():
    import pyLP2R

    case = CASES[0]  # 01rcdefault
    mc = pyLP2R.run_lp2r(case.to_pylp2r_input())
    omega = np.asarray(mc.omega, dtype=float)
    gp = np.asarray(mc.G_prime, dtype=float)
    gpp = np.asarray(mc.G_double_prime, dtype=float)
    assert omega.size > 0
    assert omega.shape == gp.shape == gpp.shape
    assert np.all(np.isfinite(gp)) and np.all(np.isfinite(gpp))
    assert np.all(gp > 0) and np.all(gpp > 0)


# ---------------------------------------------------------------------------
# Comparison driver
# ---------------------------------------------------------------------------

def _run_original(case: LP2RCase, workdir: Path, exe: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run LP2R.exe in `workdir` and return (omega, G', G'') from its output."""
    write_inp_dat(case, workdir / "inp.dat")
    write_lp2r_rc(workdir / "LP2R.rc")

    proc = subprocess.run(
        [str(exe), "-i", "inp.dat", "-r", "LP2R.rc"],
        cwd=workdir,
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"LP2R.exe failed (rc={proc.returncode}) for case {case.name!r}\n"
            f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
        )

    out_file = find_output_file(workdir)
    return parse_lp2r_output(out_file)


def _align_to_reference(
    omega_ref: np.ndarray,
    omega_test: np.ndarray,
    g_test: np.ndarray,
) -> np.ndarray:
    """Interpolate `g_test(omega_test)` onto `omega_ref` in log-log space.

    Only used when the two implementations emit grids of slightly different
    length (e.g. a FreqMin floor was hit in one but not the other). When
    grids already match within the 6-digit print precision of LP2R.exe, the
    caller skips this step.
    """
    order = np.argsort(omega_test)
    log_w_test = np.log(omega_test[order])
    log_g_test = np.log(g_test[order])
    log_w_ref = np.log(omega_ref)
    return np.exp(np.interp(log_w_ref, log_w_test, log_g_test))


def _plot_comparison(
    case: LP2RCase,
    omega: np.ndarray,
    gp_orig: np.ndarray, gpp_orig: np.ndarray,
    gp_py: np.ndarray, gpp_py: np.ndarray,
    out_path: Path,
    grid_was_aligned: bool,
) -> None:
    """Save a 2x2 PNG: G' / G'' overlays on top, relative-error panels below.

    Both arrays are on the LP2R_Original grid (test-side may have been
    log-log interpolated). The horizontal red line marks `case.rtol`.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with np.errstate(divide="ignore", invalid="ignore"):
        rel_gp = np.abs(gp_py - gp_orig) / np.abs(gp_orig)
        rel_gpp = np.abs(gpp_py - gpp_orig) / np.abs(gpp_orig)

    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True)

    suffix = " (test grid log-interp'd onto reference)" if grid_was_aligned else ""
    fig.suptitle(f"{case.name}{suffix}", fontsize=11)

    axes[0, 0].loglog(omega, gp_orig, "k-", lw=1.5, label="LP2R_Original")
    axes[0, 0].loglog(omega, gp_py, "C0--", lw=1.0, label="pyLP2R")
    axes[0, 0].set_ylabel("G' [Pa]")
    axes[0, 0].legend(fontsize=8)
    axes[0, 0].grid(True, which="both", alpha=0.3)

    axes[0, 1].loglog(omega, gpp_orig, "k-", lw=1.5, label="LP2R_Original")
    axes[0, 1].loglog(omega, gpp_py, "C1--", lw=1.0, label="pyLP2R")
    axes[0, 1].set_ylabel("G'' [Pa]")
    axes[0, 1].legend(fontsize=8)
    axes[0, 1].grid(True, which="both", alpha=0.3)

    axes[1, 0].loglog(omega, rel_gp, "C0-")
    axes[1, 0].axhline(case.rtol, color="r", ls=":", lw=1.0, label=f"rtol={case.rtol:g}")
    axes[1, 0].set_xlabel("omega [rad/s]")
    axes[1, 0].set_ylabel("|G'_py − G'_orig| / |G'_orig|")
    axes[1, 0].legend(fontsize=8)
    axes[1, 0].grid(True, which="both", alpha=0.3)

    axes[1, 1].loglog(omega, rel_gpp, "C1-")
    axes[1, 1].axhline(case.rtol, color="r", ls=":", lw=1.0, label=f"rtol={case.rtol:g}")
    axes[1, 1].set_xlabel("omega [rad/s]")
    axes[1, 1].set_ylabel("|G''_py − G''_orig| / |G''_orig|")
    axes[1, 1].legend(fontsize=8)
    axes[1, 1].grid(True, which="both", alpha=0.3)

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(out_path, dpi=110)
    plt.close(fig)


@pytest.mark.parametrize("case", _params(CASES))
def test_pyLP2R_matches_original(
    case: LP2RCase, lp2r_exe: Path, tmp_path: Path, artifacts_dir: Path,
):
    import pyLP2R

    omega_orig, gp_orig, gpp_orig = _run_original(case, tmp_path, lp2r_exe)
    mc = pyLP2R.run_lp2r(case.to_pylp2r_input())
    omega_py = np.asarray(mc.omega, dtype=float)
    gp_py = np.asarray(mc.G_prime, dtype=float)
    gpp_py = np.asarray(mc.G_double_prime, dtype=float)

    same_grid = (
        omega_py.size == omega_orig.size
        and np.allclose(omega_py, omega_orig, rtol=1e-5, atol=0.0)
    )
    if not same_grid:
        gp_py = _align_to_reference(omega_orig, omega_py, gp_py)
        gpp_py = _align_to_reference(omega_orig, omega_py, gpp_py)
        omega_py = omega_orig

    plot_path = artifacts_dir / f"{case.name}.png"
    _plot_comparison(
        case, omega_orig, gp_orig, gpp_orig, gp_py, gpp_py,
        plot_path, grid_was_aligned=not same_grid,
    )

    np.testing.assert_allclose(
        gp_py, gp_orig, rtol=case.rtol, atol=case.atol,
        err_msg=f"G' mismatch for case {case.name!r} — see {plot_path}",
    )
    np.testing.assert_allclose(
        gpp_py, gpp_orig, rtol=case.rtol, atol=case.atol,
        err_msg=f"G'' mismatch for case {case.name!r} — see {plot_path}",
    )


if __name__ == "__main__":
    # Enable `python tests/test_pyLP2R.py` (VSCode "Run Python File") to
    # actually invoke pytest on this module rather than silently importing it.
    sys.exit(pytest.main([__file__, "-v"]))
