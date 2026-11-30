"""Tests: sheets, settings and checks."""

from __future__ import annotations

import pandas as pd
import pytest

from poly_package import Project
from poly_package.core.errors import ConfigError, SheetError
from poly_package.core.sheets import parse_value, read_sheets, split_header
from tests.core.conftest import write_project


def test_parse_value():
    assert parse_value("") is None
    assert parse_value("TRUE") is True
    assert parse_value("2") == 2
    assert parse_value("1e-3") == 1e-3
    assert parse_value("[1, 2.5, [3, 4]]") == [1, 2.5, [3, 4]]
    assert parse_value("KWW") == "KWW"


def test_split_header():
    assert split_header("Mw [g/mol]") == ("Mw", "g/mol")
    assert split_header("label") == ("label", None)


def test_read_csv_sheets(project_dir):
    s = read_sheets(project_dir)
    assert list(s.materials) == ["A", "B"]
    assert s.materials["A"].properties["Mw"] == 10
    assert s.units["Mw"] == "g/mol"
    assert s.measurements["B-3"].active is False
    assert s.measurements["B-3"].notes == "noisy"
    assert s.measurements["A-1"].row == 2


def test_read_xlsx_sheets(tmp_path):
    root = write_project(tmp_path / "p")
    mats = pd.read_csv(root / "project" / "materials.csv", dtype=str)
    meas = pd.read_csv(root / "project" / "measurements.csv", dtype=str, keep_default_na=False)
    with pd.ExcelWriter(root / "project.xlsx") as xw:
        mats.to_excel(xw, sheet_name="materials", index=False)
        meas.to_excel(xw, sheet_name="measurements", index=False)
    with pytest.raises(SheetError, match="Both"):
        read_sheets(root)
    for f in (root / "project").iterdir():
        f.unlink()
    s = read_sheets(root)
    assert set(s.measurements) == {"A-1", "A-2", "B-1", "B-2", "B-3"}


def test_missing_column(tmp_path):
    root = write_project(tmp_path / "p", measurements="id,material,technique,file\nA-1,A,testtech,\n")
    with pytest.raises(SheetError, match="active"):
        read_sheets(root)


def test_duplicate_and_bad_active(tmp_path):
    root = write_project(tmp_path / "p", measurements=(
        "id,material,technique,source_name,file,active\n"
        "A-1,A,testtech,run1,,TRUE\n"
        "A-1,A,testtech,run2,,TRUE\n"
        "A-2,A,testtech,run2,,maybe\n"))
    s = read_sheets(root)
    msgs = [(i.row, i.message) for i in s.issues]
    assert any(r == 3 and "more than once" in m for r, m in msgs)
    assert any(r == 4 and "'active'" in m for r, m in msgs)
    assert s.measurements["A-2"].active is False


def test_check_finds_problems(tmp_path):
    root = write_project(tmp_path / "p", measurements=(
        "id,material,technique,source_name,file,active,double.factr,data_file\n"
        "A-1,A,testtech,run1,,TRUE,,\n"
        "A-2,X,testtech,run2,,TRUE,,\n"
        "A 3,A,testtech,run2,,TRUE,,\n"
        "A-4,A,testtech,run9,,TRUE,,\n"
        "A-5,A,testtech,run1,,TRUE,3,\n"
        "A-6,A,othertech,run1,,TRUE,,\n"),
        yaml_extra="  unknown_key: 1\n")
    rep = Project(root).check()
    text = repr(rep)
    assert not rep.ok
    assert "unknown material 'X'" in text
    assert "not safe" in text
    assert "run9.txt" in text and "not found" in text
    assert "unknown parameter of testtech.double" in text
    assert "no step uses it yet" in text                  # othertech
    assert "unknown key 'unknown_key'" in text
    assert "material has no active measurements" in text  # B


def test_settings_errors(tmp_path):
    root = write_project(tmp_path / "p")
    (root / "project.yaml").write_text("data_root: data\nfoo: 3\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="Unknown key 'foo'"):
        Project(root).check()
    (root / "project.yaml").write_text("plot_style: paper\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="data_root"):
        Project(root).check()
