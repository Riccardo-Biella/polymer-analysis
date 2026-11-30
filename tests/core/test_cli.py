"""Tests of the command line interface: new-project, check, status."""

from __future__ import annotations

import pandas as pd
import pytest
import yaml

from poly_package import Project
from poly_package.cli import main, templates_dir

from .conftest import write_project


def test_templates_dir_has_the_files():
    d = templates_dir()
    assert (d / "project.yaml").is_file()
    assert (d / "project.xlsx").is_file()


def test_new_project_makes_the_files(tmp_path, capsys):
    root = tmp_path / "new"
    assert main(["new-project", str(root)]) == 0
    assert (root / "project.yaml").is_file()
    assert (root / "project.xlsx").is_file()
    assert (root / "data").is_dir()
    assert any((root / "notebooks").glob("*.ipynb"))
    settings = yaml.safe_load((root / "project.yaml").read_text(encoding="utf-8"))
    assert settings["data_root"] == "data"
    assert "Project made in" in capsys.readouterr().out
    # The new project loads. The example rows have no data files: check gives errors.
    assert main(["check", str(root)]) == 1


def test_new_project_data_root_and_no_notebooks(tmp_path):
    root = tmp_path / "new"
    assert main(["new-project", str(root), "--data-root", r"D:\My Data\Rheo",
                 "--no-notebooks"]) == 0
    settings = yaml.safe_load((root / "project.yaml").read_text(encoding="utf-8"))
    assert settings["data_root"] == "D:/My Data/Rheo"
    assert not (root / "notebooks").exists()
    assert not (root / "data").exists()


def test_new_project_does_not_replace_a_project(tmp_path, capsys):
    root = write_project(tmp_path / "proj")
    before = (root / "project.yaml").read_text(encoding="utf-8")
    assert main(["new-project", str(root)]) == 2
    assert "contains a project already" in capsys.readouterr().err
    assert (root / "project.yaml").read_text(encoding="utf-8") == before


def test_check_ok_and_csv(project_dir, tmp_path, capsys):
    out_csv = tmp_path / "issues.csv"
    assert main(["check", str(project_dir), "--csv", str(out_csv)]) == 0
    assert "Check:" in capsys.readouterr().out
    assert out_csv.is_file()


def test_check_errors_give_exit_code_1(tmp_path, capsys):
    root = write_project(tmp_path / "proj", measurements=(
        "id,material,technique,source_name,file,active,notes\n"
        "A-1,NOPE,testtech,run1,,TRUE,\n"))
    assert main(["check", str(root)]) == 1
    assert "unknown material 'NOPE'" in capsys.readouterr().out


def test_missing_folder_gives_exit_code_2(tmp_path, capsys):
    assert main(["check", str(tmp_path / "missing")]) == 2
    assert capsys.readouterr().err.startswith("error:")


def test_status_before_and_after_a_run(project_dir, tmp_path, capsys):
    assert main(["status", str(project_dir)]) == 0
    assert "No results" in capsys.readouterr().out

    Project(project_dir).run("testtech.load", progress=None)
    out_csv = tmp_path / "status.csv"
    assert main(["status", str(project_dir), "--step", "testtech.load",
                 "--csv", str(out_csv)]) == 0
    out = capsys.readouterr().out
    assert "A-1" in out and "ok" in out and "Total: 4 ok" in out
    table = pd.read_csv(out_csv, index_col=0, encoding="utf-8-sig")
    assert set(table["testtech.load"]) == {"ok"}


def test_version_and_help(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert "poly_package" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2
