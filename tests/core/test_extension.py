"""Tests of the extension API: plugins, registries, result templates, averages, fits.

The plugins of these tests are small files in a temporary folder. The tests check the
mechanism only. They do not test numerical results of a technique.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from poly_package import Project  # noqa: E402
from poly_package.api import CurveSet, Result  # noqa: E402
from poly_package.core import plugins  # noqa: E402
from poly_package.core.errors import UserError  # noqa: E402
from poly_package.core.registry import register  # noqa: E402

QUIET = {"progress": None}

PLUGIN = '''
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from poly_package.api import DataFile, Result, analysis_step


@dataclass(repr=False)
class {cls}(Result):
    x: np.ndarray
    y: np.ndarray

    def pack(self):
        return {{"x": self.x, "y": self.y}}, {{}}

    @classmethod
    def unpack(cls, arrays, scalars):
        return cls(x=arrays["x"], y=arrays["y"])


@analysis_step("{tech}.load", code_version=1, output={cls}, inputs={{"path": DataFile("data_file")}})
def load(path: Path, *, scale: float = 1.0) -> {cls}:
    """Read two columns."""
    d = np.loadtxt(path, ndmin=2)
    return {cls}(x=d[:, 0], y=d[:, 1] * scale)
'''


def make_project(root: Path, tech: str, yaml_extra: str = "") -> Path:
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    for i in (1, 2):
        np.savetxt(data / f"S-{i}.txt", np.column_stack([np.linspace(0, 1, 11),
                                                        np.linspace(0, 1, 11) * i]))
    (root / "project.yaml").write_text(
        f"data_root: data\n{tech}:\n  data_file: '{{id}}.txt'\n{yaml_extra}", encoding="utf-8")
    (root / "project").mkdir(exist_ok=True)
    (root / "project" / "materials.csv").write_text("id,label\nS,Sample\n", encoding="utf-8")
    (root / "project" / "measurements.csv").write_text(
        f"id,material,technique,file,active\nS-1,S,{tech},,TRUE\nS-2,S,{tech},,TRUE\n",
        encoding="utf-8")
    return root


# -- plugins -----------------------------------------------------------------------------

def test_plugin_from_project_yaml(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "plugins").mkdir()
    (root / "plugins" / "techa.py").write_text(PLUGIN.format(cls="TechAResult", tech="techa"),
                                              encoding="utf-8")
    make_project(root, "techa", "plugins: [plugins/techa.py]\n")
    p = Project(root)
    r = p.run("techa.load", **QUIET)
    assert r.counts["computed"] == 2, r
    rec = p.record("techa.load", "S-2")
    assert rec.code["plugin"].endswith("techa.py") and len(rec.code["plugin_sha1"]) == 40
    assert p.check().ok, p.check()


def test_plugin_folder_and_broken_plugin(tmp_path):
    folder = tmp_path / "plugin_folder"
    folder.mkdir()
    (folder / "techb.py").write_text(PLUGIN.format(cls="TechBResult", tech="techb"),
                                     encoding="utf-8")
    (folder / "broken_one.py").write_text("import not_a_module_xyz\n", encoding="utf-8")
    with pytest.warns(UserWarning, match="broken_one"):
        names = plugins.load_folder(folder)
    assert names == ["poly_plugin_techb"]
    assert "broken_one" in plugins.errors()

    root = make_project(tmp_path / "proj", "techb")
    report = Project(root).check()
    assert any("broken_one" in i.message and i.level == "error" for i in report), report
    plugins._errors.pop("broken_one")


def test_registry_rule():
    table = {}

    def make():
        def f():
            pass
        return f

    first, second = make(), make()       # same module, same name: a notebook cell runs again
    register(table, "k", first, "Thing")
    register(table, "k", second, "Thing")
    assert table["k"] is second

    other = type("Other", (), {"__module__": "somewhere.else"})
    with pytest.raises(UserError, match="already registered"):
        register(table, "k", other, "Thing")


def test_duplicate_result_type_from_other_module(tmp_path):
    f = tmp_path / "dup_result.py"
    f.write_text("from poly_package.api import Result\n\nclass ScalarResult(Result):\n    pass\n",
                 encoding="utf-8")
    with pytest.raises(UserError, match="Result type 'ScalarResult' is already registered"):
        plugins.import_path(f)


# -- curve sets and result templates -----------------------------------------------------

@dataclass
class Strain(CurveSet):
    strain: np.ndarray
    stress: np.ndarray
    dstress: Optional[np.ndarray] = None

    x_field = "strain"
    y_fields = ("stress",)
    optional_fields = ("dstress",)
    std_fields = {"stress": "dstress"}
    x_scale = "linear"


@dataclass(repr=False)
class Inner(Result):
    a: np.ndarray
    label: str = ""


@dataclass(repr=False)
class Outer(Result):
    curve: Strain
    any_curve: CurveSet
    curves: list[Strain]
    inner: Inner
    maybe: Optional[Strain] = None
    note: str = "x"
    count: int = 0


def strain(k=1.0, n=11):
    x = np.linspace(0, 1, n)
    return Strain(strain=x, stress=k * x)


def test_default_pack_unpack_round_trip():
    r = Outer(curve=strain(1), any_curve=strain(2), curves=[strain(3), strain(4)],
              inner=Inner(a=np.arange(3.0), label="in"), note="hello", count=np.int64(3))
    arrays, scalars = r.pack()
    assert "curve.strain" in arrays and "curves.1.stress" in arrays and "inner.a" in arrays
    assert scalars["any_curve_type"] == "Strain" and scalars["inner"] == {"label": "in"}
    assert scalars["count"] == 3 and type(scalars["count"]) is int
    back = Outer.unpack(arrays, scalars)
    assert back.maybe is None and back.note == "hello" and back.inner.label == "in"
    assert isinstance(back.any_curve, Strain) and len(back.curves) == 2
    assert np.allclose(back.curves[1].stress, strain(4).stress)


def test_old_records_load_with_default_unpack():
    from poly_package.plugins.rheology.data import CRSData, MasterCurve, TTSShiftFactors
    from poly_package.plugins.rheology.result_types import CRSResult, MCResult
    w = np.logspace(-2, 2, 5)
    old_mc = {**MasterCurve(omega=w, G_prime=w, G_double_prime=2 * w).to_arrays("mc."),
              **TTSShiftFactors(T=np.arange(3.0), aT=np.ones(3)).to_arrays("shift.")}
    r = MCResult.unpack(old_mc, {"err_scale": "log10", "n_points": 5})
    assert r.err_scale == "log10" and np.allclose(r.mc.G_double_prime, 2 * w)
    assert np.allclose(r.shift.aT, 1)
    c = CRSResult.unpack(CRSData(lambda_=w, H=w).to_arrays("crs."),
                         {"lamC": 0.5, "err_scale": "linear"})
    assert c.lamC == 0.5 and np.allclose(c.crs.H, w)
    assert MCResult.unpack(old_mc, {}).err_scale == "linear"


def test_crop_and_linear_average():
    s = strain(1).crop(0.2, 0.8)
    assert s.strain.min() >= 0.2 and s.strain.max() <= 0.8 and len(s.stress) == len(s.strain)
    avg = Strain.average([strain(1, 11), strain(3, 21)], n_points=5)
    assert np.allclose(avg.strain, np.linspace(0, 1, 5))       # linear grid, x = 0 allowed
    assert np.allclose(avg.stress, 2 * avg.strain) and avg.dstress is not None


# -- averages ---------------------------------------------------------------------------

def test_average_function_field_by_field():
    from poly_package.api import average
    a = Outer(curve=strain(1), any_curve=strain(1), curves=[strain(1), strain(2)],
              inner=Inner(a=np.arange(3.0), label="same"), note="a", count=1)
    b = Outer(curve=strain(3), any_curve=strain(3), curves=[strain(3), strain(4)],
              inner=Inner(a=np.arange(3.0), label="same"), maybe=strain(1), note="b", count=1)
    avg = average([a, b], n_points=5)
    assert np.allclose(avg.curve.stress, 2 * avg.curve.strain)
    assert np.allclose(avg.curves[1].stress, 3 * avg.curves[1].strain)
    assert avg.maybe is None                         # None in one member
    assert avg.note == "x" and avg.count == 1        # different -> default; equal -> kept
    assert avg.inner.label == "same" and np.allclose(avg.inner.a, np.arange(3.0))
    with pytest.raises(TypeError, match="different types"):
        average([a, Inner(a=np.zeros(1))])


def test_average_of_master_curves_skips_shift():
    from poly_package.api import average
    from poly_package.plugins.rheology.data import MasterCurve, TTSShiftFactors
    from poly_package.plugins.rheology.result_types import MCResult
    w = np.logspace(-2, 2, 9)
    sh = TTSShiftFactors(T=np.arange(3.0), aT=np.ones(3))
    m = [MCResult(mc=MasterCurve(omega=w, G_prime=k * w, G_double_prime=w), shift=sh)
         for k in (1.0, 3.0)]
    avg = average(m, log=True)
    assert avg.shift is None and avg.err_scale == "log10" and avg.mc.dG_prime is not None


def test_average_step_for_each_technique(tmp_path):
    from poly_package.core.analysis_steps import REGISTRY
    f = tmp_path / "techc.py"
    f.write_text(PLUGIN.format(cls="TechCResult", tech="techc"), encoding="utf-8")
    plugins.import_path(f)
    assert REGISTRY["techc.average"].one_result_per == "material"


# -- the generic fit engine --------------------------------------------------------------

FIT_PLUGIN = '''
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from poly_package.api import (REQUIRED, CurveSet, DataFile, FitVariable, Model, ModelFit, Result,
                              analysis_step, fit_models, loadtxt_reader, read, register_reader)


@dataclass
class Ramp(CurveSet):
    t: np.ndarray
    s: np.ndarray
    ds: Optional[np.ndarray] = None

    x_field = "t"
    y_fields = ("s",)
    optional_fields = ("ds",)
    std_fields = {"s": "ds"}
    x_scale = "linear"
    units = {"t": "s", "s": "MPa"}


@dataclass(repr=False)
class RampResult(Result):
    curve: Ramp


register_reader("csvtest", "ramp", loadtxt_reader(
    encoding="utf-8", usecols=(0, 1), skiprows=0, delimiter=None,
    make=lambda d: Ramp(t=d[:, 0], s=d[:, 1])))


class Line(Model):
    """A straight line."""
    name = "TestLine"
    output = Ramp
    variables = (FitVariable("a", "MPa"), FitVariable("b", "MPa/s"))

    def evaluate(self, x, a, b):
        return a + b * x

    def estimate(self, data):
        b, a = np.polyfit(data.x(), data.s, 1)
        return [a, b]


@analysis_step("techf.load", code_version=1, output=RampResult,
               inputs={"path": DataFile("data_file")})
def load(path: Path, *, fmt: str = "csvtest") -> RampResult:
    """Read a ramp."""
    return RampResult(curve=read(path, fmt, "ramp"))


@analysis_step("techf.fit", code_version=1, output=ModelFit, inputs={"data": "techf.load"})
def fit(data: RampResult, *, model: list = REQUIRED, t_range: Optional[list] = None,
        p0: Optional[list] = None, weights: Optional[str] = None) -> ModelFit:
    """Fit models to the ramp."""
    c = data.curve.crop(*(t_range or (None, None)))
    return fit_models(model, c, p0=p0, weights=weights)
'''


@pytest.fixture
def fit_plugin_project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "techf_plugin.py").write_text(FIT_PLUGIN, encoding="utf-8")
    make_project(root, "techf", "plugins: [techf_plugin.py]\n")
    return Project(root)


def test_fit_models_through_the_runner(fit_plugin_project):
    from poly_package.api import FitCurves, FitValues, ModelFit, average
    p = fit_plugin_project
    assert p.run("techf.load", **QUIET).ok
    r = p.run("techf.fit", model=["TestLine"], t_range=[0.1, 1.0], **QUIET)
    assert r.counts["computed"] == 2, r
    rec = p.record("techf.fit", "S-2")
    assert rec.outputs["fit_values"]["params"]["TestLine.b"] == pytest.approx(2.0, rel=1e-3)
    assert rec.outputs["info"]["p0_from"] == "estimated (TestLine)"

    fit = p.load("techf.fit", "S-2")
    assert isinstance(fit, ModelFit) and type(fit.fit_curves.data).__name__ == "Ramp"
    assert fit.fit_curves.data.t.min() >= 0.1 and len(fit.fit_curves.components) == 1

    avg = p.average("techf.fit", **QUIET)["S"]
    assert avg.fit_values.n == 2 and avg.fit_values.p_fit_std is not None
    assert avg.fit_curves.fit.ds is not None                  # curves averaged with std
    fits = [p.load("techf.fit", i) for i in ("S-1", "S-2")]
    assert isinstance(average([f.fit_values for f in fits]), FitValues)
    assert isinstance(average([f.fit_curves for f in fits]), FitCurves)

    table = p.table("techf.fit")
    assert {"TestLine.a", "TestLine.b", "r2"} <= set(table.columns)
    assert p.average("techf.load", **QUIET)["S"].curve.ds is not None

    from poly_package import plotting as pl
    fig = pl.plot_curves(p.collect("techf.load", materials=["S"]), "curve")
    fig.canvas.draw()
    ax = fig.axes[0]
    assert ax.get_xscale() == "linear" and ax.get_xlabel() == "t (s)" and ax.get_ylabel() == "s (MPa)"
    fig = pl.plot_model_fit(fit, source=rec)
    fig.canvas.draw()
    assert pl.sources_of(fig)[0]["id"] == "S-2"


def test_fit_models_needs_p0_for_two_models(fit_plugin_project):
    p = fit_plugin_project
    p.run("techf.load", **QUIET)
    r = p.run("techf.fit", model=["TestLine", "TestLine"], only="S-1", **QUIET)
    assert r.counts["failed"] == 1 and "Give p0" in r.outcomes[0].message
    r = p.run("techf.fit", model=["TestLine"], p0=[1.0], only="S-1", **QUIET)
    assert "p0 has 1 values" in p.record("techf.fit", "S-1").error


def test_old_fit_records_load():
    from poly_package.plugins.rheology.data import CRSData, MasterCurve
    from poly_package.plugins.rheology.result_types import FitResult
    w = np.logspace(-2, 2, 6)
    mc = MasterCurve(omega=w, G_prime=w, G_double_prime=w)
    labels = ["KWW1.A", "KWW1.tau", "KWW1.beta", "KWW2.A", "KWW2.tau", "KWW2.beta"]
    arrays = {"p0": np.ones(6), "p_fit": np.arange(6.0), "fixed": np.zeros(6, bool),
              "bounds_lo": np.zeros(6), "bounds_hi": np.full(6, 9.0),
              **mc.to_arrays("exp_mc."), **mc.to_arrays("mc_fit."), **mc.to_arrays("mc_init."),
              **mc.to_arrays("mc_fit_c0."), **mc.to_arrays("mc_fit_c1."),
              **CRSData(lambda_=w, H=w).to_arrays("exp_crs.")}
    scalars = {"models": ["KWW", "KWW"], "labels": labels,
               "params": dict(zip(labels, range(6))), "n_components": 2, "target": "MC",
               "weights": "y", "r2_G": 0.98, "r2_H": None, "sse": 1.0, "success": True,
               "units": {lbl: ("Pa" if lbl.endswith(".A") else "-") for lbl in labels}}
    fit = FitResult.unpack(arrays, scalars)
    assert fit.fit_values.units[0] == "Pa" and fit.params["KWW2.A"] == 3.0
    assert len(fit.mc_curves.components) == 2 and fit.crs_curves.fit is None
    assert fit.crs_curves.data is not None and fit.info["r2"] == 0.98
    nums = FitResult.numbers(scalars)
    assert nums["KWW1.tau"] == 1.0 and nums["r2_G"] == 0.98


# -- input type check --------------------------------------------------------------------

def test_wrong_input_annotation_is_an_error(fit_plugin_project, tmp_path):
    from poly_package.core.errors import StepError
    p = fit_plugin_project
    f = tmp_path / "techf_bad.py"
    f.write_text(textwrap.dedent('''
        from poly_package.api import ModelFit, analysis_step

        @analysis_step("techf.bad", code_version=1, output=ModelFit, inputs={"data": "techf.load"})
        def bad(data: ModelFit) -> ModelFit:
            """The input is a RampResult, not a ModelFit."""
            return data
        '''), encoding="utf-8")
    plugins.import_path(f)
    p.run("techf.load", **QUIET)
    with pytest.raises(StepError, match="input 'data' expects ModelFit, but techf.load gives RampResult"):
        p.run("techf.bad", **QUIET)
    assert any("expects ModelFit" in i.message for i in p.check())
    from poly_package.core.analysis_steps import REGISTRY
    del REGISTRY["techf.bad"]                  # the other tests use check()
    assert "RampResult" in __import__("poly_package").analysis_steps.describe("techf.fit")


# The tests of the DSC plugin are in test_dsc.py.

# -- the shipped plugins use only the public API -----------------------------------------

def test_plugins_use_only_the_public_api():
    import ast
    import warnings

    import poly_package
    root = Path(poly_package.__file__).parent / "plugins"
    public = {"poly_package.api", "poly_package.plotting"}
    bad = []
    for plugin in ("rheology", "dsc"):
        for f in (root / plugin).rglob("*.py"):
            depth = len(f.relative_to(root / plugin).parts) - 1
            with warnings.catch_warnings():          # old escape sequences in ReSpect.py
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.level and node.level - 1 > depth:
                        bad.append(f"{f.name}: relative import out of the plugin")
                    mod = node.module or ""
                    if (node.level == 0 and mod.startswith("poly_package") and mod not in public
                            and not mod.startswith("poly_package.plugins.")):
                        bad.append(f"{f.name}: from {mod}")
                elif isinstance(node, ast.Import):
                    bad += [f"{f.name}: import {a.name}" for a in node.names
                            if a.name.startswith("poly_package") and a.name not in public]
    assert not bad, bad
