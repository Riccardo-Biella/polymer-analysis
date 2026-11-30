"""Tests of the DSC plugin: reader, dsc.import, dsc.tg, dsc.enthalpy, averages and plots.

The data are synthetic TRIOS text files: a heat, cool, heat method at 10 °C/min.
The heat flow has a logistic glass step at Tg = 20 °C (width w = 2 °C) and, in the heating
cycles, a Gaussian endotherm at 100 °C. The expected values come from these functions,
not from the legacy code.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from poly_package import Project  # noqa: E402
from poly_package.api import UserError  # noqa: E402
from poly_package.plugins.dsc import analyses  # noqa: E402
from poly_package.plugins.dsc.data import DSCData  # noqa: E402
from poly_package.plugins.dsc.readers import read_tainstruments  # noqa: E402
from poly_package.plugins.dsc.result_types import DSCResult  # noqa: E402

QUIET = {"progress": None}
TG, WIDTH = 20.0, 2.0                      # °C
PEAK_T, PEAK_SIGMA, PEAK_DEPTH = 100.0, 3.0, 10.0
RATE = 10.0                                # °C/min
# ΔH = -(depth · σ · sqrt(2π)) / (rate / 60) / 1000, in J/g
DH_EXPECTED = -PEAK_DEPTH * PEAK_SIGMA * np.sqrt(2 * np.pi) / (RATE / 60) / 1000
TG_PARAMS = {"T_window": [-40, 60], "base_before": [-40, -12], "base_after": [12, 40],
             "deriv_sigma": 5}

HEADER = ("Filename\t{name}\nSample name\t{name}\n"
          "proceduresegments\tRamp 10,00 °C/min to 120,00 °C; Ramp 10,00 °C/min to -50,00 °C; "
          "Ramp 10,00 °C/min to 120,00 °C\n[Procedure]\nSample Mass\t5,5 mg\n")
COLUMNS = "Time\tTemperature\tHeat Flow (Normalized)\tHeat Flow\tDelta T\nmin\t{unit}\tmW/g\tµW\tµV\n"


def heat_flow(T, shift=0.0, peak=True):
    H = -30.0 + 0.05 * T + 4.0 / (1.0 + np.exp(-(T - TG) / WIDTH)) + shift
    if peak:
        H = H - PEAK_DEPTH * np.exp(-0.5 * ((T - PEAK_T) / PEAK_SIGMA) ** 2)
    return H


def write_trios(path: Path, shift: float = 0.0, encoding: str = "utf-8",
                T_unit: str = "°C") -> None:
    """Write a TRIOS text file: three ramps, decimal commas, empty cells at the end."""
    out = [HEADER.format(name=path.stem)]
    t0, dt = 0.0, 0.01                                  # min
    ramps = [(-50.0, 120.0, True), (120.0, -50.0, False), (-50.0, 120.0, True)]
    for i, (a, b, peak) in enumerate(ramps):
        target = f"{b:.2f}".replace(".", ",")
        out.append(f"[step]\nRamp 10,00 °C/min to {target} °C\n" + COLUMNS.format(unit=T_unit))
        t = t0 + np.arange(0.0, abs(b - a) / RATE + dt / 2, dt)
        T = a + np.sign(b - a) * RATE * (t - t0)
        H = heat_flow(T, shift, peak)
        for ti, Ti, Hi in zip(t, T, H):
            out.append(f"{ti:.5f}\t{Ti:.4f}\t{Hi:.6f}\t{Hi * 5.5:.3f}\t-0,66\t\n".replace(".", ","))
        t0 = t[-1] + dt
        if i == len(ramps) - 1:                         # the instrument records only time
            for k in range(5):
                out.append(f"{t0 + k * dt:.4f}\t\t\t\t-4,58\t\n".replace(".", ","))
    path.write_text("".join(out), encoding=encoding)


def make_project(root: Path, yaml_extra: str = "") -> Project:
    (root / "data").mkdir(parents=True)
    write_trios(root / "data" / "D-1.txt")
    write_trios(root / "data" / "D-2.txt", shift=0.02, encoding="cp1252")
    write_trios(root / "data" / "E-1.txt", shift=0.5)
    (root / "project.yaml").write_text(f"data_root: data\n{yaml_extra}", encoding="utf-8")
    (root / "project").mkdir()
    (root / "project" / "materials.csv").write_text("id,label\nD,Dsc\nE,Other\n", encoding="utf-8")
    (root / "project" / "measurements.csv").write_text(
        "id,material,technique,file,active\nD-1,D,dsc,D-1.txt,TRUE\nD-2,D,dsc,D-2.txt,TRUE\n"
        "E-1,E,dsc,E-1.txt,TRUE\n", encoding="utf-8")
    return Project(root)


@pytest.fixture
def dsc_project(tmp_path):
    p = make_project(tmp_path / "proj")
    assert p.run("dsc.import", **QUIET).counts["computed"] == 3
    return p


# -- reader and import ------------------------------------------------------------------

def test_reader_trios_layout(tmp_path):
    write_trios(tmp_path / "a.txt")
    write_trios(tmp_path / "b.txt", encoding="cp1252")
    a, b = read_tainstruments(tmp_path / "a.txt"), read_tainstruments(tmp_path / "b.txt")
    assert len(a) == 3 and all(c.t is not None for c in a)
    assert np.array_equal(a[1].H, b[1].H, equal_nan=True)            # UTF-8 and cp1252
    assert a[0].T[0] == pytest.approx(-50.0) and a[1].T[0] == pytest.approx(120.0)
    assert np.isnan(a[2].T).sum() == 5 and not np.isnan(a[0].T).any()  # empty cells
    write_trios(tmp_path / "c.txt", T_unit="K")
    with pytest.raises(UserError, match="unit 'K'"):
        read_tainstruments(tmp_path / "c.txt")
    (tmp_path / "d.txt").write_text("Filename\td\n1\t2\t3\n", encoding="utf-8")
    with pytest.raises(UserError, match=r"no '\[step\]' line"):
        read_tainstruments(tmp_path / "d.txt")


def test_dsc_import_and_average(dsc_project):
    p = dsc_project
    r = p.load("dsc.import", "D-1")
    assert len(r.cycles) == 3 and p.record("dsc.import", "D-1").outputs["n_cycles"] == 3
    c = r.cycles[2]
    assert c.T.min() >= -47 and c.T.max() <= 117 and not np.isnan(c.T).any()
    assert c.dHdt is not None and c.t is not None and len(c.dHdt) == len(c.T)
    avg = p.average("dsc.import", **QUIET)["D"]
    a = avg.cycles[0]
    assert len(avg.cycles) == 3 and a.H_std is not None and a.dHdt_std is not None
    assert a.t is None                                    # the time is not averaged
    assert np.allclose(a.H, heat_flow(a.T, 0.01), atol=2e-3)
    from poly_package import plotting as pl
    fig = pl.plot_curves(p.collect("dsc.import", materials=["D"]), lambda r: r.cycles[1],
                         channels=["H", "dHdt"])
    fig.canvas.draw()
    assert fig.axes[0].get_xlabel() == "T (°C)" and fig.axes[0].get_ylabel() == "H (mW/g)"


# -- dsc.tg -----------------------------------------------------------------------------

def test_tg_needs_the_windows(dsc_project):
    r = dsc_project.run("dsc.tg", **QUIET)
    assert r.counts["error"] == 3 and "T_window" in r.outcomes[0].message


def test_tg_tangent_method(dsc_project):
    p = dsc_project
    r = p.run("dsc.tg", **TG_PARAMS, **QUIET)
    assert r.counts["computed"] == 3, r
    rec = p.record("dsc.tg", "D-1")
    assert rec.params["T_window"] == {"value": [-40, 60], "from": "notebook"}
    assert rec.params["cycle"]["from"] == "default"
    v = rec.outputs["values"]
    assert v["Tg_inflection"] == pytest.approx(TG, abs=0.15)
    # a logistic step: the tangent meets the two asymptotes at Tg ± 2w
    assert v["Tg_onset"] == pytest.approx(TG - 2 * WIDTH, abs=0.3)
    assert v["Tg_end"] == pytest.approx(TG + 2 * WIDTH, abs=0.3)
    res = p.load("dsc.tg", "D-1")
    assert set(res.arrays) >= {"T", "H", "dHdT", "tangent", "base_before", "inflection_point"}
    assert res.arrays["T"].min() >= -40 and res.arrays["T"].max() <= 60

    avg = p.average("dsc.tg", **QUIET)["D"]
    assert avg.values["n"] == 2 and "Tg_inflection_std" in avg.values
    t = p.table("dsc.tg", per="material")
    assert list(t.index) == ["D", "E"] and "Tg_onset_mean" in t.columns


def test_tg_failures_and_missing_baseline(dsc_project):
    p = dsc_project
    r = p.run("dsc.tg", **{**TG_PARAMS, "cycle": 5}, only="D-1", **QUIET)
    assert r.counts["failed"] == 1 and "cycle 5 does not exist" in p.record("dsc.tg", "D-1").error
    r = p.run("dsc.tg", **{**TG_PARAMS, "T_window": [200, 300]}, only="D-1", **QUIET)
    assert "contains 0 points" in p.record("dsc.tg", "D-1").error
    r = p.run("dsc.tg", **{**TG_PARAMS, "T_window": [60, -40]}, only="D-1", **QUIET)
    assert "low < high" in p.record("dsc.tg", "D-1").error

    # a baseline window with fewer than 3 points gives NaN; the average counts the values
    p.run("dsc.tg", **TG_PARAMS, overrides={"D-1": {"base_before": [-0.01, 0.0]}}, **QUIET)
    assert np.isnan(p.record("dsc.tg", "D-1").outputs["values"]["Tg_onset"])
    avg = p.average("dsc.tg", **QUIET)["D"]
    assert avg.values["Tg_onset_n"] == 1 and avg.values["n"] == 2
    assert np.isfinite(avg.values["Tg_onset"]) and "Tg_end_n" not in avg.values


# -- dsc.enthalpy -----------------------------------------------------------------------

def test_enthalpy_with_rate_from_data(dsc_project):
    p = dsc_project
    r = p.run("dsc.enthalpy", T_range=[85, 115], **QUIET)
    assert r.counts["computed"] == 3, r
    v = p.record("dsc.enthalpy", "D-1").outputs["values"]
    assert v["heating_rate"] == pytest.approx(RATE, rel=1e-6)
    assert v["heating_rate_from"].startswith("data")
    assert v["dH"] == pytest.approx(DH_EXPECTED, rel=0.01) and v["abs_dH"] == pytest.approx(-v["dH"])
    assert v["detected"] is True and v["T_peak"] == pytest.approx(PEAK_T, abs=0.1)
    assert v["prominence"] == pytest.approx(PEAK_DEPTH, rel=0.01)

    p.run("dsc.enthalpy", T_range=[85, 115], heating_rate=5.0, version="slow", **QUIET)
    slow = p.record("dsc.enthalpy", "D-1", version="slow").outputs["values"]
    assert slow["heating_rate_from"] == "parameter"
    assert slow["dH"] == pytest.approx(2 * v["dH"], rel=1e-5)


def test_enthalpy_not_detected_and_errors(dsc_project):
    p = dsc_project
    p.run("dsc.enthalpy", T_range=[85, 115], min_prominence=50.0, only="D", **QUIET)
    v = p.record("dsc.enthalpy", "D-1").outputs["values"]
    assert v["detected"] is False and np.isnan(v["dH"]) and v["prominence"] > 9
    avg = p.average("dsc.enthalpy", **QUIET)["D"]
    assert np.isnan(avg.values["dH"]) and avg.values["dH_n"] == 0

    r = p.run("dsc.enthalpy", T_range=[85, 115], heating_rate=-1.0, only="D-1", **QUIET)
    assert "must be positive" in p.record("dsc.enthalpy", "D-1").error
    cyc = DSCData(T=np.linspace(80, 120, 50), H=np.zeros(50))
    with pytest.raises(UserError, match="no time column"):
        analyses.enthalpy(DSCResult(cycles=[cyc]), cycle=0, T_range=[85, 115])


def test_parameters_from_project_yaml_and_saved_set(tmp_path):
    yaml_extra = ("dsc:\n  heating_rate: 10\nparams:\n  dsc.tg:\n    lab-Tg:\n"
                  "      T_window: [-40, 60]\n      base_before: [-40, -12]\n"
                  "      base_after: [12, 40]\n      deriv_sigma: 5\n")
    p = make_project(tmp_path / "proj", yaml_extra)
    assert p.check().ok, p.check()
    p.run("dsc.import", **QUIET)
    p.run("dsc.enthalpy", T_range=[85, 115], only="D-1", **QUIET)
    rec = p.record("dsc.enthalpy", "D-1")
    assert rec.params["heating_rate"] == {"value": 10, "from": "project.yaml"}
    assert p.run("dsc.tg", params="lab-Tg", only="D-1", **QUIET).ok
    assert p.record("dsc.tg", "D-1").params["base_after"]["from"] == "set:lab-Tg"


def test_example_sets_use_known_parameters():
    import yaml

    from poly_package.core.analysis_steps import REGISTRY, _load_plugins
    _load_plugins()
    path = Path(__file__).parents[2] / "examples" / "latex" / "params.yaml"
    sets = yaml.safe_load(path.read_text(encoding="utf-8"))["params"]
    assert {"dsc.tg", "dsc.enthalpy"} <= set(sets)
    for step, named in sets.items():
        for name, values in named.items():
            unknown = set(values) - set(REGISTRY[step].params)
            assert not unknown, f"{step} set {name}: unknown parameters {unknown}"


# -- plots ------------------------------------------------------------------------------

def test_dsc_plots(dsc_project):
    from poly_package import plotting as pl
    from poly_package.plugins.dsc import plots as dp
    p = dsc_project
    p.run("dsc.tg", **TG_PARAMS, **QUIET)
    p.run("dsc.enthalpy", T_range=[85, 115], **QUIET)
    p.average("dsc.import", **QUIET)
    p.average("dsc.tg", **QUIET)

    items = p.collect("dsc.import", materials=["D", "E"])
    tg = p.collect("dsc.tg", materials=["D", "E"])
    fig = dp.plot_dsc(items, 2, tg=tg)
    fig.canvas.draw()
    assert len(fig.axes) == 2 and fig.axes[1].get_xlabel() == "T (°C)"
    assert {s["step"] for s in pl.sources_of(fig)} >= {"dsc.import", "dsc.tg"}
    fig = dp.plot_dsc(items, 1, derivative=False, members=False)
    assert len(fig.axes) == 1
    with pytest.raises(UserError, match="cycle 7 does not exist"):
        dp.plot_dsc(items, 7)

    fig = dp.plot_tg(p.load("dsc.tg", "D-1"), title="D-1", source=p.record("dsc.tg", "D-1"))
    fig.canvas.draw()
    assert pl.sources_of(fig)[0]["id"] == "D-1" and "inflection" in fig.axes[0].get_title()
    with pytest.raises(UserError, match="one measurement"):
        dp.plot_tg(p.average("dsc.tg", **QUIET)["D"])
    fig = dp.plot_enthalpy(p.load("dsc.enthalpy", "D-1"), source=p.record("dsc.enthalpy", "D-1"))
    fig.canvas.draw()
    assert "J/g" in fig.axes[0].get_title()
