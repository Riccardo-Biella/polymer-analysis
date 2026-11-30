"""Tests: plot selection, plot functions and save_fig.

The tests use synthetic RepTate files (one Maxwell mode for each run). They make sure
that the plots draw and that the figure record is correct. They do not test numbers.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402
import yaml  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from poly_package import Project  # noqa: E402
from poly_package import plotting as pl  # noqa: E402
from poly_package.plugins.rheology import plots as rp  # noqa: E402
from poly_package.plugins.rheology.data import CRSData  # noqa: E402
from poly_package.core.errors import UserError  # noqa: E402

QUIET = {"progress": None}


def _write_tts(path, g, tau):
    w = np.logspace(-3, 3, 40)
    wt = w * tau
    gp, gpp = g * wt ** 2 / (1 + wt ** 2), g * wt / (1 + wt ** 2)
    lines = ["Mw=126.0;T=40.0;", "# synthetic", "# test", "w\tG'\tG''\tT\t"]
    lines += [f"{a:.6e}\t{b:.6e}\t{c:.6e}\t40.0\t" for a, b, c in zip(w, gp, gpp)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_ttsf(path, c1):
    T = np.arange(20, 81, 10)
    aT = 10 ** (-c1 * (T - 40) / (50 + T - 40))
    lines = ["Mw=126.0;", "T aT bT", "[C] [-] [-]"] + [f"{t} {a:.6g} 1" for t, a in zip(T, aT)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.fixture
def rheo_project(tmp_path):
    root = tmp_path / "proj"
    data = root / "data"
    data.mkdir(parents=True)
    runs = {"A-1": (1e5, 1.0), "A-2": (1.2e5, 1.1), "B-1": (2e5, 10.0), "B-2": (2.1e5, 12.0)}
    for rid, (g, tau) in runs.items():
        _write_tts(data / f"{rid}.tts", g, tau)
    _write_ttsf(data / "A-1.ttsf", 8.0)
    (root / "project.yaml").write_text(
        "data_root: data\nrheology:\n  mc_file: '{id}.tts'\n  ttsf_file: '{id}.ttsf'\n",
        encoding="utf-8")
    (root / "project").mkdir()
    (root / "project" / "materials.csv").write_text(
        "id,label,Mw [g/mol]\nA,Mat A,50000\nB,Mat B,150000\n", encoding="utf-8")
    (root / "project" / "measurements.csv").write_text(
        "id,material,technique,file,active\n"
        "A-1,A,rheology,,TRUE\nA-2,A,rheology,,TRUE\nB-1,B,rheology,,TRUE\nB-2,B,rheology,,TRUE\n",
        encoding="utf-8")
    (root / "project" / "figure_sets.csv").write_text(
        "figure,material,x_value,legend_label,order,x_label,x_scale\n"
        "fig_Mw,B,150,Mw 150,2,Mw (kg/mol),log\n"
        "fig_Mw,A,50,Mw 50,1,Mw (kg/mol),log\n", encoding="utf-8")
    p = Project(root)
    p.run("rheology.import_mc", **QUIET)
    p.average("rheology.import_mc", **QUIET)
    return p


def test_figure_set_and_collect(rheo_project):
    p = rheo_project
    assert p.figure_sets() == ["fig_Mw"]
    rows = p.figure_set("fig_Mw")
    assert list(rows["material"]) == ["A", "B"]          # sorted by 'order'
    assert rows.loc[0, "x_label"] == "Mw (kg/mol)"
    items = p.collect("rheology.import_mc", figure="fig_Mw")
    assert [i.label for i in items] == ["Mw 50", "Mw 150"]
    assert [len(i.members) for i in items] == [2, 2]
    assert all(i.average is not None for i in items)
    assert len(items[0].sources) == 3                       # 2 members + 1 average
    with pytest.raises(UserError, match="No figure"):
        p.figure_set("nothing")


def test_collect_without_average_and_missing(rheo_project):
    p = rheo_project
    items = p.collect("rheology.import_mc", materials=["B"], average=False)
    assert items[0].average is None and items[0].label == "Mat B"
    with pytest.warns(UserWarning, match="no rheology.crs results"):
        assert p.collect("rheology.crs", materials=["A"]) == []


def test_plots_draw_and_save(rheo_project, tmp_path):
    p = rheo_project
    pl.use_style("paper")
    mc = p.collect("rheology.import_mc", figure="fig_Mw")
    figs = {"mc": rp.plot_mc(mc, legend_loc="outside"),
            "vgp": rp.plot_vgp(mc),
            "at": rp.plot_shift_factors(mc)}
    for name, fig in figs.items():
        assert isinstance(fig, Figure)
        fig.canvas.draw()
    paths = p.save_fig(figs["mc"], "Fig 1: master curves", formats=("png", "pdf"))
    names = sorted(x.name for x in paths)
    assert names == ["Fig_1_master_curves.pdf", "Fig_1_master_curves.png",
                     "Fig_1_master_curves.yaml"]
    meta = yaml.safe_load((p.root / "figures" / "Fig_1_master_curves.yaml").read_text())
    steps = {s["step"] for s in meta["sources"]}
    assert steps == {"rheology.import_mc", "rheology.average"}
    assert len(meta["sources"]) == 6


def test_plot_crs_and_mc_crs(rheo_project):
    p = rheo_project
    # CRS records made by hand: the plot test must not depend on ReSpect.
    from poly_package.core.record import Record
    from poly_package.plugins.rheology.result_types import CRSResult
    lam = np.logspace(-3, 3, 30)
    for mid, mat in (("A-1", "A"), ("A-2", "A"), ("B-1", "B"), ("B-2", "B")):
        rec = Record(step="rheology.crs", version="main", id=mid, kind="measurement",
                     material=mat, status="ok", fingerprint=mid)
        p.store.save(rec, CRSResult(crs=CRSData(lambda_=lam, H=1e4 * np.exp(-np.log(lam) ** 2)),
                                    lamC=1.0))
    mc = p.collect("rheology.import_mc", figure="fig_Mw")
    crs = p.collect("rheology.crs", figure="fig_Mw")
    rp.plot_crs(crs).canvas.draw()
    rp.plot_mc_crs(mc, crs).canvas.draw()
    with pytest.raises(ValueError, match="same materials"):
        rp.plot_mc_crs(mc, crs[::-1])


def test_plot_sweep(rheo_project):
    p = rheo_project
    rows = p.figure_set("fig_Mw")
    values = p.properties(["Mw"])
    values["y"] = [1.0, 2.0]
    values["dy"] = [0.1, 0.2]
    values.attrs["poly_sources"] = [{"step": "test", "id": "x", "version": "main"}]
    fig = pl.plot_sweep(rows, values, ["y", "Mw"], yerr=["dy", None], logy=[False, True])
    fig.canvas.draw()
    assert fig.axes[0].get_xscale() == "log"
    assert fig.axes[0].get_xlabel() == "Mw (kg/mol)"
    assert pl.sources_of(fig) == [{"step": "test", "id": "x", "version": "main"}]
    with pytest.raises(KeyError, match="no row"):
        pl.plot_sweep(rows, values.drop(index="A"), ["y"])


def test_safe_name():
    assert pl.safe_name("['WB100-44', 'WB150-44']_overlap") == "WB100-44_WB150-44_overlap"
    with pytest.raises(ValueError):
        pl.safe_name("///")
