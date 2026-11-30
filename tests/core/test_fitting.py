"""Tests: fit steps, estimates, small analyses, tables and the fit plot.

The data are synthetic: master curves from known KWW components (pyKWW) and CRS records
with log-normal peaks. The tests check the mechanism and simple self-consistency
(for example: a fit to a curve made by the model itself). They do not use reference
outputs of the legacy code.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from poly_package import Project  # noqa: E402
from poly_package import plotting as pl  # noqa: E402
from poly_package.plugins.rheology import plots as rp  # noqa: E402
from poly_package.plugins.rheology.data import CRSData, MasterCurve, TTSShiftFactors  # noqa: E402
from poly_package.core.errors import StepError  # noqa: E402
from poly_package.core.record import Record  # noqa: E402
from poly_package.plugins.rheology.result_types import CRSResult, MCResult  # noqa: E402
from poly_package.plugins.rheology.fitting import crs_features  # noqa: E402
from poly_package.plugins.rheology.models import KWW, param_labels  # noqa: E402

QUIET = {"progress": None}
OMEGA = np.logspace(-4, 4, 50)
TRUE = [1e8, 1e-2, 0.5, 1e6, 1e2, 0.4]          # two KWW components: A, tau, beta


def kww_mc(p) -> MasterCurve:
    total = np.zeros(2 * len(OMEGA))
    for i in range(0, len(p), 3):
        total += KWW().evaluate(OMEGA, *p[i:i + 3])
    n = len(OMEGA)
    return MasterCurve(omega=OMEGA, G_prime=total[:n], G_double_prime=total[n:])


def two_peak_crs() -> CRSData:
    lam = np.logspace(-4, 4, 120)
    x = np.log(lam)
    H = 1e7 * np.exp(-(x - np.log(1e-2)) ** 2 / 2) + 1e5 * np.exp(-(x - np.log(1e2)) ** 2 / 2)
    return CRSData(lambda_=lam, H=H)


def save(p, step, mid, mat, result, version="main"):
    rec = Record(step=step, version=version, id=mid, kind="measurement", material=mat,
                 status="ok", fingerprint=f"{step}-{mid}-{version}")
    p.store.save(rec, result)


@pytest.fixture
def fit_project(tmp_path):
    root = tmp_path / "proj"
    (root / "data").mkdir(parents=True)
    (root / "project.yaml").write_text("data_root: data\n", encoding="utf-8")
    (root / "project").mkdir()
    (root / "project" / "materials.csv").write_text(
        "id,label,Mw [g/mol],PDI\nA,Mat A,100000,2.0\nB,Mat B,,\n", encoding="utf-8")
    (root / "project" / "measurements.csv").write_text(
        "id,material,technique,file,active\nA-1,A,rheology,,TRUE\nA-2,A,rheology,,TRUE\n"
        "B-1,B,rheology,,TRUE\n", encoding="utf-8")
    p = Project(root)
    T = np.array([20.0, 30.0, 40.0, 50.0, 60.0])
    aT = np.exp(-8.0 * (T - 40) / (100.0 + T - 40))      # WLF with C1 = 8, C2 = 100 K
    for k, (mid, mat) in enumerate((("A-1", "A"), ("A-2", "A"), ("B-1", "B"))):
        scale = 1.0 + 0.02 * k
        mc = kww_mc([TRUE[0] * scale] + TRUE[1:])
        save(p, "rheology.import_mc", mid, mat,
             MCResult(mc=mc, shift=TTSShiftFactors(T=T, aT=aT)))
        save(p, "rheology.crs", mid, mat, CRSResult(crs=two_peak_crs(), lamC=1.0))
    return p


# -- estimates -------------------------------------------------------------------

def test_crs_features_finds_the_peaks():
    feats = crs_features(two_peak_crs(), 2)
    taus = [f.tau for f in feats]
    assert taus[0] == pytest.approx(1e-2, rel=0.5) and taus[1] == pytest.approx(1e2, rel=0.5)
    assert feats[0].area > feats[1].area
    with pytest.raises(StepError, match="clear peaks or shoulders"):
        crs_features(two_peak_crs(), 12)


def test_param_labels():
    assert param_labels(["KWW", "KWW"])[:4] == ["KWW1.A", "KWW1.tau", "KWW1.beta", "KWW2.A"]
    assert param_labels(["KWW"]) == ["KWW.A", "KWW.tau", "KWW.beta"]


# -- rheology.fit -------------------------------------------------------------------

def test_fit_with_estimates(fit_project):
    p = fit_project
    r = p.run("rheology.fit", model=["KWW", "KWW"], compute_crs=False, only="A-1",
              max_iterations=4000, **QUIET)
    assert r.counts["computed"] == 1, r
    rec = p.record("rheology.fit", "A-1")
    assert rec.params["p0"] == {"value": None, "from": "default"}
    out = rec.outputs
    assert out["info"]["p0_from"] == "estimated (CRS features)"
    assert out["info"]["bounds_from"] == "estimated (measured window)"
    assert out["info"]["r2_G"] > 0.99
    params = out["fit_values"]["params"]
    assert params["KWW1.tau"] < params["KWW2.tau"]      # sort_by="tau"
    fit = p.load("rheology.fit", "A-1")
    assert fit.fit_values.labels == param_labels(["KWW", "KWW"])
    assert len(fit.mc_curves.components) == 2 and fit.crs_curves.fit is None


def test_fit_keeps_p0_and_fixed(fit_project):
    p = fit_project
    p0 = [1.2e8, 2e-2, 0.5, 1e6, 1e2, 0.4]
    fixed = [False, False, True, False, False, True]
    p.run("rheology.fit", model=["KWW", "KWW"], p0=p0, fixed=fixed, compute_crs=False,
          only="A-1", max_iterations=500, **QUIET)
    fit = p.load("rheology.fit", "A-1")
    fv = fit.fit_values
    assert np.allclose(fv.p0, p0)                      # the start values are not changed
    assert fv.p_fit[2] == 0.5 and fv.p_fit[5] == 0.4
    assert np.isnan(fv.bounds_lo[2]) and np.isfinite(fv.bounds_lo[0])
    assert np.allclose(fit.mc_curves.init.G_prime, kww_mc(p0).G_prime)


def test_fit_errors(fit_project):
    p = fit_project
    r = p.run("rheology.fit", model=["HN"], only="A-1", **QUIET)
    assert r.counts["failed"] == 1 and "Give p0" in r.outcomes[0].message
    r = p.run("rheology.fit", model=["KWW"], p0=[1, 2], only="A-1", compute_crs=False, **QUIET)
    assert r.counts["failed"] == 1
    assert "p0 has 2 values" in p.record("rheology.fit", "A-1").error


def test_maxwell_on_crs(fit_project):
    p = fit_project
    r = p.run("rheology.fit", model=["MaxwellElement", "MaxwellElement"], target="CRS",
              crop_CRS=False, only="A-1", max_iterations=3000, **QUIET)
    assert r.counts["computed"] == 1, r
    out = p.record("rheology.fit", "A-1").outputs
    assert out["info"]["r2_H"] > 0.99
    assert out["fit_values"]["params"]["MaxwellElement1.tau"] == pytest.approx(1e-2, rel=0.2)


def test_average_of_crs_fits_keeps_the_domains(fit_project):
    """The average keeps info["target"], so mc_curves and crs_curves stay in their domain."""
    p = fit_project
    p.run("rheology.fit", model=["MaxwellElement", "MaxwellElement"], target="CRS",
          crop_CRS=False, only="A", max_iterations=500, **QUIET)
    avg = p.average("rheology.fit", only="A", **QUIET)["A"]
    assert avg.info["target"] == "CRS" and "r2_G" not in avg.info
    assert type(avg.crs_curves.data).__name__ == "CRSData"
    assert type(avg.mc_curves.data).__name__ == "MasterCurve"
    rp.plot_fit(avg).canvas.draw()


# -- small analyses ----------------------------------------------------------------------

def test_vgp_terminal_wlf(fit_project):
    p = fit_project
    p.run("rheology.vgp_plateau", **QUIET)
    v = p.record("rheology.vgp_plateau", "A-1").outputs["values"]
    assert v["G_N0"] > 0 and np.isfinite(v["Ne"])
    assert np.isnan(p.record("rheology.vgp_plateau", "B-1").outputs["values"]["Ne"])   # no Mw

    p.run("rheology.terminal_slopes", omega_range=[1e-4, 1e-3], **QUIET)
    t = p.record("rheology.terminal_slopes", "A-1").outputs["values"]
    assert t["n_prime"] > t["n_double_prime"] > 0

    p.run("rheology.wlf", **QUIET)
    w = p.record("rheology.wlf", "A-1").outputs["values"]
    assert w["C1"] == pytest.approx(8.0, rel=1e-3) and w["C2"] == pytest.approx(100.0, rel=1e-3)
    assert w["T_ref"] == pytest.approx(40.0)


def test_terminal_slopes_needs_range(fit_project):
    r = fit_project.run("rheology.terminal_slopes", **QUIET)
    assert r.counts["error"] == 3 and "omega_range" in r.outcomes[0].message


# -- tables, average, plots --------------------------------------------------------

def test_table_average_and_plot(fit_project, tmp_path):
    p = fit_project
    p.run("rheology.fit", model=["KWW", "KWW"], p0=TRUE, compute_crs=False,
          max_iterations=300, **QUIET)
    t = p.table("rheology.fit")
    assert list(t.index) == ["A-1", "A-2", "B-1"] and "KWW1.tau" in t.columns
    tm = p.table("rheology.fit", per="material")
    assert list(tm.index) == ["A", "B"] and tm.loc["A", "n"] == 2
    assert "KWW1.tau_mean" in tm.columns and "KWW1.tau_std" in tm.columns
    assert len(tm.attrs["poly_sources"]) == 3

    rep = p.run("rheology.average", of="rheology.fit", **QUIET)
    assert rep.ok, rep
    avg = p.average("rheology.fit", **QUIET)
    assert avg["A"].fit_values.n == 2 and avg["A"].fit_values.labels[0] == "KWW1.A"
    assert avg["A"].mc_curves.fit.dG_prime is not None          # the fit curves are averaged

    fig = rp.plot_fit(p.load("rheology.fit", "A-1"), source=p.record("rheology.fit", "A-1"))
    fig.canvas.draw()
    assert pl.sources_of(fig)[0]["id"] == "A-1"
    p.run("rheology.wlf", **QUIET)
    fig = rp.plot_wlf(p.collect("rheology.wlf", materials=["A", "B"], average=False))
    fig.canvas.draw()


# -- rheology.lp2r ----------------------------------------------------------------------

def test_lp2r_needs_properties_and_glass(fit_project):
    p = fit_project
    r = p.run("rheology.lp2r", M_kuhn=1122, tau_e=1e-5, **QUIET)
    msgs = {o.target: o.message for o in r.outcomes}
    assert "no rheology.fit result (version 'glass')" in msgs["A-1"]
    assert "has no value for property 'Mw'" in msgs["B-1"]


@pytest.mark.slow
def test_lp2r_runs(fit_project):
    p = fit_project
    p.run("rheology.fit", model=["KWW"], p0=TRUE[:3], compute_crs=False, only="A-1",
          version="glass", max_iterations=100, **QUIET)
    r = p.run("rheology.lp2r", M_kuhn=1122, tau_e=1e-5, GN0=1e6, M_e=5000, compute_crs=False,
              max_iterations=3, only="A-1", **QUIET)
    assert r.counts["computed"] == 1, r
    rec = p.record("rheology.lp2r", "A-1")
    assert rec.properties["Mw"] == {"property": "Mw", "value": 100000}
    assert rec.outputs["info"]["GN0_from"] == "given" and rec.outputs["info"]["M_e_from"] == "given"
    assert rec.inputs["glass"]["version"] == "glass"
    assert rec.outputs["fit_values"]["params"]["pyLP2R.G_glass"] == pytest.approx(
        p.record("rheology.fit", "A-1", "glass").outputs["fit_values"]["params"]["KWW.A"])
