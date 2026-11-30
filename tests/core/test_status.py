"""Tests: ``status()`` agrees with the next run.

For each edit, ``status()`` must say "out of date" for exactly the targets that the next run
calculates again. Edits that do not change a fingerprint must change nothing.
The tests use the ``testtech`` steps of ``conftest.py``.
"""

from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import pytest
import yaml

from poly_package import Project
from poly_package.core.analysis_steps import get
from tests.core.conftest import write_project
from tests.core.test_extension import PLUGIN, make_project

QUIET = {"progress": None}
SAVED_SET = "params:\n  testtech.double:\n    s: {factor: 3.0}\n"
ACTIVE = ("A-1", "A-2", "B-1", "B-2")


def run_all(p: Project) -> set[tuple[str, str]]:
    """Run the testtech pipeline. Return the (step, target) pairs that the runner computed."""
    done = set()
    for step, kw in [("testtech.load", {}), ("testtech.double", {"params": "s"}),
                     ("testtech.withprop", {}), ("testtech.average", {"of": "testtech.double"})]:
        rep = p.run(step, **kw, **QUIET)
        assert rep.ok, rep
        done |= {(step, o.target) for o in rep.outcomes if o.status == "computed"}
    return done


def outdated(p: Project) -> set[tuple[str, str]]:
    """Return the (step, target) pairs that ``status()`` gives as out of date."""
    s = p.status()
    return {(col.split("/")[0], i) for col in s.columns for i in s.index
            if s.loc[i, col] == "out of date"}


def every(*steps: str, targets=ACTIVE) -> set[tuple[str, str]]:
    return {(s, t) for s in steps for t in targets}


AVG_ALL = {("testtech.average", "A"), ("testtech.average", "B")}


def _replace(path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


@dataclass
class Case:
    name: str
    edit: Callable                      # edit(root, monkeypatch) -> new root or None
    expected: set = field(default_factory=set)
    reason: str = ""
    where: tuple = ()                    # (step, id[, of]) for proj.explain


def _copy(root, monkeypatch):
    return shutil.copytree(root, root.parent / "copy")


def _touch(root, monkeypatch):
    t = time.time_ns() + 10**9
    os.utime(root / "data" / "run1.txt", ns=(t, t))


def _new_data(root, monkeypatch):
    f = root / "data" / "run3.txt"
    f.write_text(f.read_text() + "1000.0 1.0\n")


def _sheet_column(root, monkeypatch):
    f = root / "project" / "measurements.csv"
    lines = f.read_text(encoding="utf-8").splitlines()
    out = [lines[0] + ",double.factor"] + [ln + (",5" if ln.startswith("A-1,") else ",")
                                           for ln in lines[1:]]
    f.write_text("\n".join(out) + "\n", encoding="utf-8")


CASES = [
    Case("project_yaml_value",
         lambda r, m: _replace(r / "project.yaml", "testtech:\n", "testtech:\n  scale: 2.0\n"),
         every("testtech.load", "testtech.double", "testtech.withprop") | AVG_ALL,
         "-> 2.0 (project.yaml)", ("testtech.load", "A-1")),
    Case("saved_set_edit",
         lambda r, m: _replace(r / "project.yaml", "factor: 3.0", "factor: 4.0"),
         every("testtech.double") | AVG_ALL, "-> 4.0 (set:s)", ("testtech.double", "A-1")),
    Case("code_default",
         lambda r, m: m.setitem(get("testtech.load").params, "scale", 0.5),
         every("testtech.load", "testtech.double", "testtech.withprop") | AVG_ALL,
         "-> 0.5 (default)", ("testtech.load", "A-1")),
    Case("new_sheet_column", _sheet_column,
         {("testtech.double", "A-1"), ("testtech.average", "A")},
         "-> 5 (sheet)", ("testtech.double", "A-1")),
    Case("data_file_content", _new_data,
         every("testtech.load", "testtech.double", "testtech.withprop", targets=["B-1"])
         | {("testtech.average", "B")},
         "file data_file changed", ("testtech.load", "B-1")),
    Case("material_property",
         lambda r, m: _replace(r / "project" / "materials.csv", "B,Material B,20", "B,Material B,25"),
         every("testtech.withprop", targets=["B-1", "B-2"]),
         "property Mw changed (20 -> 25)", ("testtech.withprop", "B-1")),
    Case("deactivated_member",
         lambda r, m: _replace(r / "project" / "measurements.csv", "B-2,B,testtech,run4,,TRUE,",
                               "B-2,B,testtech,run4,,FALSE,slipped"),
         {("testtech.average", "B")}, "members changed",
         ("testtech.average", "B", "main", "testtech.double")),
    Case("code_version",
         lambda r, m: m.setattr(get("testtech.double"), "code_version", 2),
         every("testtech.double") | AVG_ALL, "code version 1 -> 2", ("testtech.double", "A-1")),
    # edits that change no fingerprint
    Case("touch_data_file", _touch),
    Case("project_yaml_comment",
         lambda r, m: _replace(r / "project.yaml", "data_root", "# a comment\ndata_root")),
    Case("unused_sheet_column",
         lambda r, m: _replace(r / "project" / "measurements.csv", "notes\n", "notes,operator\n")),
    Case("copied_project", _copy),
]


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_status_matches_run(tmp_path, monkeypatch, case: Case):
    root = write_project(tmp_path / "p", yaml_extra=SAVED_SET)
    p = Project(root)
    run_all(p)
    assert outdated(p) == set()

    root = case.edit(root, monkeypatch) or root
    p = Project(root)
    assert outdated(p) == case.expected
    if case.reason:
        reasons = p.explain(*case.where[:3], of=case.where[3] if len(case.where) > 3 else None)
        assert any(case.reason in r for r in reasons), reasons
    assert run_all(p) == case.expected          # the run computes exactly these targets
    assert outdated(p) == set()


def test_call_values_are_kept(project_dir):
    """Values of the call (notebook, override, old sources) are not read again."""
    p = Project(project_dir)
    call = {"scale": 2.0, "overrides": {"A-1": {"scale": 3.0}}}
    p.run("testtech.load", **call, **QUIET)
    assert outdated(p) == set()

    # a record that an old version of the package made, with a source that is not known now
    path = p.store.record_path("testtech.load", "A-2", "main")
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    d["params"]["scale"]["from"] = "estimated (old record)"
    path.write_text(yaml.safe_dump(d, sort_keys=False), encoding="utf-8")
    assert outdated(p) == set()
    assert p.run("testtech.load", **call, **QUIET).counts["skipped"] == 4


def test_imported_record_checks_code_version_and_inputs(project_dir, monkeypatch):
    """A record of a converter has no call. Only its code version and inputs are compared."""
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    path = p.store.record_path("testtech.load", "A-1", "main")
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    d["fingerprint"] = "0123456789abcdef"
    d["code"]["legacy_dump"] = "A.npy"
    path.write_text(yaml.safe_dump(d, sort_keys=False), encoding="utf-8")
    assert outdated(p) == set()
    monkeypatch.setattr(get("testtech.load"), "code_version", 2)
    assert ("testtech.load", "A-1") in outdated(p)


def test_plugin_edit(tmp_path):
    """An edited plugin file loads again. Only code_version changes the fingerprint."""
    root = tmp_path / "proj"
    (root / "plugins").mkdir(parents=True)
    plugin = root / "plugins" / "techp.py"
    plugin.write_text(PLUGIN.format(cls="TechPResult", tech="techp"), encoding="utf-8")
    make_project(root, "techp", "plugins: [plugins/techp.py]\n")
    p = Project(root)
    assert p.run("techp.load", **QUIET).counts["computed"] == 2
    y0 = p.load("techp.load", "S-1").y.copy()

    # edit without a new code_version: status ok, the run skips, force uses the new code
    _replace(plugin, "d[:, 1] * scale", "d[:, 1] * scale * 10")
    assert (p.status() == "ok").all().all()
    assert p.run("techp.load", **QUIET).counts["skipped"] == 2
    assert p.run("techp.load", only="S-1", force=True, **QUIET).counts["computed"] == 1
    assert (p.load("techp.load", "S-1").y == 10 * y0).all()

    # a new code_version: out of date, and the run calculates again
    _replace(plugin, "code_version=1", "code_version=2")
    assert set(p.status()["techp.load"]) == {"out of date"}
    assert any("code version 1 -> 2" in r for r in p.explain("techp.load", "S-2"))
    assert p.run("techp.load", **QUIET).counts["computed"] == 2
