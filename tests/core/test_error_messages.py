"""Tests of the error messages for incorrect sheets (Phase 5).

Each case makes one typical mistake in the sheets. ``poly_package check`` must report it with
the sheet, the Excel row, the id (if there is one) and the correction.
"""

from __future__ import annotations

import pytest

from poly_package import Project
from poly_package.cli import main

from .conftest import write_project

H = "id,material,technique,source_name,file,active,notes\n"
MAT = "id,label,Mw [g/mol]\nA,Material A,10\nB,Material B,20\n"

# name: (materials, measurements, expected texts in the output). None: the default sheet.
CASES = {
    "unknown material": (None, H + "A-1,X,testtech,run1,,TRUE,\n",
                         ["error", "[measurements row 2] A-1", "unknown material 'X'",
                          "Add it to the materials sheet"]),
    "material typo": (MAT.replace("B,Material B", "Latex-B,Material B"),
                      H + "A-1,Latex-8,testtech,run1,,TRUE,\n",
                      ["[measurements row 2] A-1", "Did you mean 'Latex-B'?"]),
    "empty material": (None, H + "A-1,,testtech,run1,,TRUE,\n",
                       ["[measurements row 2] A-1", "column 'material' is empty"]),
    "unsafe id": (None, H + "A 1,A,testtech,run1,,TRUE,\n",
                  ["[measurements row 2] A 1", "not safe for a file name", "use letters"]),
    "duplicate id": (None, H + "A-1,A,testtech,run1,,TRUE,\nA-1,A,testtech,run2,,TRUE,\n",
                     ["[measurements row 3] A-1", "more than once (first at row 2)",
                      "different id"]),
    "empty id": (None, H + ",A,testtech,run1,,TRUE,\n",
                 ["[measurements row 2]", "without id", "Fill in the id"]),
    "bad active": (None, H + "A-1,A,testtech,run1,,yes?,\n",
                   ["[measurements row 2] A-1", "must be TRUE or FALSE, not 'yes?'"]),
    "missing file": (None, H + "A-1,A,testtech,run9,,TRUE,\n",
                     ["[measurements row 2] A-1", "run9.txt", "not found",
                      "set 'active' to FALSE"]),
    "technique typo": (None, H + "A-1,A,testtch,run1,,TRUE,\n",
                       ["error", "[measurements row 2]", "unknown technique 'testtch'",
                        "Did you mean 'testtech'?"]),
    "empty technique": (None, H + "A-1,A,,run1,,TRUE,\n",
                        ["[measurements row 2] A-1", "column 'technique' is empty",
                         "Known techniques:"]),
    "parameter typo": (None, H.replace("notes", "double.factr") + "A-1,A,testtech,run1,,TRUE,3\n",
                       ["[measurements row 2] A-1", "column 'double.factr'",
                        "Did you mean 'factor'?"]),
    "unknown step column": (None, H.replace("notes", "tripl.factor")
                            + "A-1,A,testtech,run1,,TRUE,3\n",
                            ["[measurements row 2] A-1", "column 'tripl.factor'",
                             "no step testtech.tripl", "Steps of testtech:"]),
    "text in a number column": (None, H.replace("notes", "double.factor")
                                + "A-1,A,testtech,run1,,TRUE,abc\n",
                                ["[measurements row 2] A-1", "column 'double.factor'",
                                 "must be a number, not 'abc'"]),
    "material without id": ("id,label,Mw [g/mol]\n,Material A,10\nB,Material B,20\n", None,
                            ["[materials row 2]", "Material without id", "Fill in the id"]),
    "duplicate material": ("id,label,Mw [g/mol]\nA,M,10\nA,M2,20\nB,Material B,20\n", None,
                           ["[materials row 3] A", "more than once (first at row 2)"]),
    "text property": ("id,label,Mw [g/mol]\nA,Material A,abc\nB,Material B,20\n", None,
                      ["[materials row 2] A", "property 'Mw' must be a number, not 'abc'",
                       "testtech.withprop"]),
}


@pytest.mark.parametrize("name", list(CASES))
def test_check_reports_the_mistake(name, tmp_path, capsys):
    materials, measurements, expected = CASES[name]
    root = write_project(tmp_path / "proj", materials=materials, measurements=measurements)
    assert main(["check", str(root)]) == 1, name
    out = capsys.readouterr().out
    for text in expected:
        assert text in out, f"{name}: '{text}' not in:\n{out}"


def test_other_technique_is_only_a_warning(tmp_path, capsys):
    """A technique that no step uses (and that is not a typing error) is only a warning."""
    root = write_project(tmp_path / "proj", measurements=(
        H + "A-1,A,testtech,run1,,TRUE,\nA-2,A,TA,run2,,TRUE,\nA-3,A,TA,run3,,TRUE,\n"))
    assert main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    assert "technique 'ta' (rows 3, 4): no step uses it yet" in out


def test_missing_column_and_missing_sheet(tmp_path, capsys):
    root = write_project(tmp_path / "proj", measurements="id,material,technique,file\nA-1,A,testtech,\n")
    assert main(["check", str(root)]) == 2
    err = capsys.readouterr().err
    assert "Column(s) active missing (sheet 'measurements')" in err
    assert "Necessary columns: id, material, technique, file, active" in err

    (root / "project" / "materials.csv").unlink()
    assert main(["check", str(root)]) == 2
    assert "Sheet 'materials' missing" in capsys.readouterr().err


def test_two_sheet_sources(tmp_path, capsys):
    root = write_project(tmp_path / "proj")
    (root / "project.xlsx").write_bytes(b"")
    assert main(["check", str(root)]) == 2
    assert "Keep only one of the two" in capsys.readouterr().err


def test_run_errors_give_the_row_and_the_correction(tmp_path):
    """Values that check() reports also stop the run with a clear message (no Python error)."""
    root = write_project(tmp_path / "p1", measurements=(
        H.replace("notes", "double.factor") + "A-1,A,testtech,run1,,TRUE,abc\n"))
    proj = Project(root)
    proj.run("testtech.load", progress=None)
    (o,) = proj.run("testtech.double", progress=None).outcomes
    assert o.status == "error"
    assert "must be a number, not 'abc'" in o.message
    assert "Correct the column 'double.factor'" in o.message

    root = write_project(tmp_path / "p2", materials="id,label,Mw [g/mol]\nA,M,abc\nB,MB,\n")
    proj = Project(root)
    proj.run("testtech.load", progress=None)
    out = {o.target: o for o in proj.run("testtech.withprop", progress=None).outcomes}
    assert out["A-1"].status == "error"
    assert "property 'Mw' must be a number" in out["A-1"].message
    assert "sheet 'materials', row 2" in out["A-1"].message
    assert "has no value for property 'Mw'" in out["B-1"].message
    assert "row 3" in out["B-1"].message


def test_missing_upstream_says_what_to_run(project_dir):
    outcomes = Project(project_dir).run("testtech.double", progress=None).outcomes
    assert all(o.status == "error" for o in outcomes)
    assert "Run proj.run('testtech.load') first" in outcomes[0].message
