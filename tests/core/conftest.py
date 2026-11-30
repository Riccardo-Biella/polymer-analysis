"""Fixtures for the tests of the package mechanism.

The tests use the technique ``testtech`` with simple steps. These steps do not
calculate rheology. They only make the runner, the store and the checks operate.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from poly_package.core.analysis_steps import (AnalysisContext, DataFile, MaterialProperty,
                                              analysis_step)
from poly_package.core.result_types import Result, average_curves

CALLS: dict[str, int] = {}


def _count(name: str) -> None:
    CALLS[name] = CALLS.get(name, 0) + 1


@dataclass(repr=False)
class XYResult(Result):
    x: np.ndarray
    y: np.ndarray
    note: str = ""

    def pack(self):
        return {"x": np.asarray(self.x), "y": np.asarray(self.y)}, {"note": self.note}

    @classmethod
    def unpack(cls, arrays, scalars):
        return cls(x=arrays["x"], y=arrays["y"], note=scalars.get("note", ""))

    @classmethod
    def average(cls, members, *, log=False, n_points=100):
        grid, m, s = average_curves([r.x for r in members], {"y": [r.y for r in members]},
                                    log=log, n_points=n_points)
        return cls(x=grid, y=m["y"], note=f"sd max {float(np.max(s['y'])):.3g}")


@analysis_step("testtech.load", code_version=1, output=XYResult, inputs={"path": DataFile("data_file")})
def load(path: Path, *, scale: float = 1.0) -> XYResult:
    """Read two columns (x, y). Multiply y by ``scale``."""
    _count("load")
    d = np.loadtxt(path, ndmin=2)
    return XYResult(x=d[:, 0], y=d[:, 1] * scale)


@analysis_step("testtech.double", code_version=1, output=XYResult, inputs={"data": "testtech.load"})
def double(data: XYResult, *, factor: float = 2.0, fail_on: str = "", ctx: AnalysisContext) -> XYResult:
    """Multiply y by ``factor``. Fail for the target ``fail_on``."""
    _count("double")
    if ctx.target == fail_on:
        raise ValueError("planned failure")
    return XYResult(x=data.x, y=data.y * factor)


@analysis_step("testtech.withprop", code_version=1, output=XYResult,
               inputs={"data": "testtech.load", "Mw": MaterialProperty("Mw")})
def withprop(data: XYResult, Mw: float) -> XYResult:
    """Multiply y by the material property ``Mw``."""
    _count("withprop")
    return XYResult(x=data.x, y=data.y * Mw)




def write_project(root: Path, *, measurements: str | None = None,
                  materials: str | None = None, yaml_extra: str = "") -> Path:
    """Make a small project with CSV sheets and data files."""
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    for i, (a, b) in enumerate([(1.0, 1.0), (1.0, 1.2), (1.0, 2.0), (1.0, 2.2), (1.0, 3.0)]):
        x = np.logspace(-1, 2, 20)
        np.savetxt(data / f"run{i + 1}.txt", np.column_stack((x, b * x ** a)))
    (root / "project.yaml").write_text(
        "data_root: data\n"
        "testtech:\n"
        "  data_file: '{source_name}.txt'\n" + yaml_extra, encoding="utf-8")
    sheets = root / "project"
    sheets.mkdir(exist_ok=True)
    (sheets / "materials.csv").write_text(materials or (
        "id,label,Mw [g/mol]\n"
        "A,Material A,10\n"
        "B,Material B,20\n"), encoding="utf-8")
    (sheets / "measurements.csv").write_text(measurements or (
        "id,material,technique,source_name,file,active,notes\n"
        "A-1,A,testtech,run1,,TRUE,\n"
        "A-2,A,testtech,run2,,TRUE,\n"
        "B-1,B,testtech,run3,,TRUE,\n"
        "B-2,B,testtech,run4,,TRUE,\n"
        "B-3,B,testtech,run5,,FALSE,noisy\n"), encoding="utf-8")
    return root


@pytest.fixture
def project_dir(tmp_path):
    CALLS.clear()
    return write_project(tmp_path / "proj")


@pytest.fixture
def calls():
    return CALLS
