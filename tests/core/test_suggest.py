"""Tests of Project.suggest_measurements and the command ``poly_package suggest``."""

from __future__ import annotations

import pandas as pd

from poly_package import Project
from poly_package.cli import main
from poly_package.core.suggest import SUGGEST_FILE, _material_for, _template_regex

from .conftest import write_project

MATERIALS = ("id,label,aliases,Mw [g/mol]\n"
             "A,Material A,LatexA,10\n"
             "B,Material B,\"LatexB, LB\",20\n")


def _add(root, rel, text="1 1\n2 2\n"):
    p = root / "data" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def test_template_regex():
    rx = _template_regex("mc/{source_name}.tts")
    assert rx.fullmatch("mc/S-1.tts").group("source_name") == "S-1"
    assert rx.fullmatch("mc/sub/S-1.tts") is None
    rx = _template_regex("{material}/{id}_{id}.txt")
    assert rx.fullmatch("M/x_x.txt").groupdict() == {"material": "M", "id": "x"}
    assert rx.fullmatch("M/x_y.txt") is None


def test_material_from_id_or_alias():
    cands = [("A", "A"), ("LatexA", "A"), ("B", "B"), ("LatexB", "B"), ("LB", "B")]
    assert _material_for("LatexB-run3", cands) == ("B", "material from 'LatexB'")
    assert _material_for("a_1", cands)[0] == "A"          # case and separators do not count
    assert _material_for("xyz", cands) == ("", "no material found")
    mat, note = _material_for("old-LatexA-2", cands)       # alias in the middle of the name
    assert mat == "A" and "part of the name" in note
    mat, note = _material_for("Sam-1", [("Sam", "S1"), ("sam", "S2")])
    assert mat == "" and "more than one material" in note


def test_no_suggestions_when_all_files_are_used(project_dir):
    proj = Project(project_dir)
    table = proj.suggest_measurements()
    assert table.empty
    assert not (project_dir / SUGGEST_FILE).exists()


def test_suggestions_for_new_files(tmp_path):
    root = write_project(tmp_path / "proj", materials=MATERIALS)
    _add(root, "LatexB-7.txt")              # agrees with the template '{source_name}.txt'
    _add(root, "LB-8.txt")                  # alias LB
    _add(root, "unknown-1.txt")             # no material
    _add(root, "other/notes.dat")           # no template, no technique
    _add(root, "testtech/extra.dat")        # no template; the folder gives the technique
    _add(root, "_archive/LatexA-9.txt")     # folders that start with '_' are ignored
    _add(root, "~$project.txt")             # Excel lock file

    table = Project(root).suggest_measurements()
    rows = {r.id: r for r in table.itertuples()}
    assert set(rows) == {"LatexB-7", "LB-8", "unknown-1", "notes", "extra"}

    r = rows["LatexB-7"]
    assert (r.material, r.technique, r.source_name, r.file, r.active) == \
        ("B", "testtech", "LatexB-7", "", "TRUE")
    assert "material from 'LatexB'" in r.notes
    assert rows["LB-8"].material == "B"
    assert rows["unknown-1"].material == "" and "no material found" in rows["unknown-1"].notes
    assert rows["notes"].technique == "" and rows["notes"].file == "other/notes.dat"
    assert "no technique found" in rows["notes"].notes
    assert rows["extra"].technique == "testtech"
    assert "agrees with no template" in rows["extra"].notes

    written = pd.read_excel(root / SUGGEST_FILE, sheet_name="measurements", dtype=str,
                            keep_default_na=False)
    assert list(written.columns) == ["id", "material", "technique", "source_name", "file",
                                     "active", "notes"]
    assert len(written) == 5


def test_suggested_rows_load_as_a_sheet(tmp_path):
    """The suggested rows, copied into the sheet, give a project without errors."""
    root = write_project(tmp_path / "proj", materials=MATERIALS)
    _add(root, "LatexA-5.txt")
    table = Project(root).suggest_measurements(write=False)
    assert not (root / SUGGEST_FILE).exists()
    sheet = pd.read_csv(root / "project" / "measurements.csv", dtype=str, keep_default_na=False)
    sheet = pd.concat([sheet, table.drop(columns=["notes"])], ignore_index=True).fillna("")
    sheet.to_csv(root / "project" / "measurements.csv", index=False)
    proj = Project(root)
    assert proj.check().ok
    assert proj.suggest_measurements(write=False).empty


def test_unique_ids_and_known_runs(tmp_path):
    root = write_project(tmp_path / "proj", materials=MATERIALS)
    _add(root, "A-1.txt")               # the id A-1 exists in the sheet (for run1.txt)
    _add(root, "B-1.txt")
    (root / "project" / "measurements.csv").write_text(
        "id,material,technique,source_name,file,active,notes\n"
        "A-1,A,testtech,run1,,TRUE,\n"
        "B-1x,B,testtech,B-1,,TRUE,\n", encoding="utf-8")     # B-1 is a known source_name
    table = Project(root).suggest_measurements(write=False)
    ids = set(table["id"])
    assert "B-1" not in ids and "B-1-TESTTECH" not in ids
    assert "A-1-TESTTECH" in ids          # the same name as an existing id: suffix


def test_cli_suggest(tmp_path, capsys):
    root = write_project(tmp_path / "proj", materials=MATERIALS)
    assert main(["suggest", str(root)]) == 0
    assert "No new data files" in capsys.readouterr().out
    _add(root, "LatexA-5.txt")
    out_file = tmp_path / "rows.xlsx"
    assert main(["suggest", str(root), "--output", str(out_file)]) == 0
    out = capsys.readouterr().out
    assert "LatexA-5" in out and "1 suggested row(s)" in out
    assert out_file.is_file() and not (root / SUGGEST_FILE).exists()


def test_cli_suggest_without_data_root(tmp_path, capsys):
    root = write_project(tmp_path / "proj")
    (root / "project.yaml").write_text("data_root: missing\n", encoding="utf-8")
    assert main(["suggest", str(root)]) == 2
    assert "data_root" in capsys.readouterr().err
