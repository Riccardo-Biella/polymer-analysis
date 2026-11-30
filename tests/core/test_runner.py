"""Tests: parameters, fingerprints, store, runner and average."""

from __future__ import annotations

import os
import time

import numpy as np
import pytest

from poly_package import Project
from poly_package.core import params as P
from poly_package.core.errors import StepError
from poly_package.core.fingerprint import FileHashCache, fingerprint
from poly_package.core.analysis_steps import get
from tests.core.conftest import write_project

QUIET = {"progress": None}


# -- params and fingerprint ----------------------------------------------------

def test_param_layers_and_sources():
    spec = get("testtech.double")
    r = P.resolve(spec, [("project.yaml", {"factor": 3.0, "data_file": "x"}),
                         ("notebook", {"factor": 4.0}),
                         ("override", {"fail_on": "A-1"})])
    assert r["factor"].value == 4.0 and r["factor"].source == "notebook"
    assert r["fail_on"].source == "override"
    assert list(r) == list(spec.params)


def test_param_unknown_name_suggests():
    with pytest.raises(StepError, match="Did you mean 'factor'"):
        P.resolve(get("testtech.double"), [("notebook", {"factr": 1})])


def test_param_required():
    with pytest.raises(StepError, match="needs a value for: model"):
        P.resolve(get("rheology.fit"), [])


def test_fingerprint_is_stable():
    a = fingerprint("s.x", 1, {"a": 1, "b": [1, 2]}, {"in": "f"})
    b = fingerprint("s.x", 1, {"b": [1, 2], "a": 1}, {"in": "f"})
    assert a == b and len(a) == 16
    assert a != fingerprint("s.x", 2, {"a": 1, "b": [1, 2]}, {"in": "f"})


def test_file_hash_cache(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("one")
    c = FileHashCache(tmp_path / "analysis")
    h1 = c.hash(f)
    c.save()
    time.sleep(0.01)
    f.write_text("two")
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 10**9))
    assert FileHashCache(tmp_path / "analysis").hash(f) != h1


# -- runner -------------------------------------------------------------------

def test_compute_then_skip(project_dir, calls):
    p = Project(project_dir)
    r = p.run("testtech.load", **QUIET)
    assert r.counts["computed"] == 4 and r.ok          # B-3 is not active
    r = p.run("testtech.load", **QUIET)
    assert r.counts["skipped"] == 4 and calls["load"] == 4
    res = p.load("testtech.load", "A-2")
    assert np.allclose(res.y[0], 1.2 * 0.1)
    assert (p.analysis_root / "testtech" / "load" / "_index.csv").is_file()
    assert (p.analysis_root / "testtech" / "load" / "AA_README.md").is_file()
    assert len(p.history()) == 2


def test_new_params_replace_and_trash(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    r = p.run("testtech.load", scale=2.0, **QUIET)
    assert r.counts["computed"] == 4
    assert p.record("testtech.load", "A-1").params["scale"] == {"value": 2.0, "from": "notebook"}
    trash = list((p.analysis_root / "_trash").rglob("A-1__main*.yaml"))
    assert len(trash) == 1


def test_force(project_dir, calls):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.run("testtech.load", force=True, only="A-1", **QUIET)
    assert calls["load"] == 5


def test_failure_does_not_stop_batch(project_dir, calls):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    r = p.run("testtech.double", fail_on="A-2", **QUIET)
    assert r.counts == {"computed": 3, "skipped": 0, "failed": 1, "error": 0}
    rec = p.record("testtech.double", "A-2")
    assert rec.status == "failed" and "planned failure" in rec.error
    assert not (p.analysis_root / "testtech" / "double" / "A-2__main.npz").exists()
    # a failed result is calculated again at the next call
    r = p.run("testtech.double", fail_on="A-2", **QUIET)
    assert r.counts["failed"] == 1 and r.counts["skipped"] == 3


def test_missing_input_is_error_without_record(project_dir):
    p = Project(project_dir)
    r = p.run("testtech.double", **QUIET)
    assert r.counts["error"] == 4
    assert "Run proj.run('testtech.load') first" in r.outcomes[0].message
    assert p.store.read("testtech.double", "A-1", "main") is None


def test_versions_and_on(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.run("testtech.load", scale=10.0, version="x10", **QUIET)
    p.run("testtech.double", on={"data": "x10"}, version="from-x10", **QUIET)
    a = p.load("testtech.double", "A-1", "from-x10")
    b = p.load("testtech.load", "A-1")
    assert np.allclose(a.y, 20 * b.y)
    v = p.versions()
    assert set(v["version"]) == {"main", "x10", "from-x10"}
    with pytest.raises(StepError, match="no such input"):
        p.run("testtech.double", on={"mc": "x"}, **QUIET)
    with pytest.raises(StepError, match="not valid"):
        p.run("testtech.load", version="bad name", **QUIET)


def test_only_and_overrides(project_dir):
    p = Project(project_dir)
    r = p.run("testtech.load", only=["B"], **QUIET)
    assert {o.target for o in r.outcomes} == {"B-1", "B-2"}
    r = p.run("testtech.load", only=["B-3"], **QUIET)
    assert r.outcomes[0].status == "error" and "not active" in r.outcomes[0].message
    p.run("testtech.load", overrides={"A-1": {"scale": 5.0}}, **QUIET)
    assert p.record("testtech.load", "A-1").params["scale"]["from"] == "override"
    with pytest.raises(StepError, match="not a target"):
        p.run("testtech.load", overrides={"Z-9": {"scale": 1}}, **QUIET)


def test_sheet_column_and_saved_set(tmp_path):
    root = write_project(tmp_path / "p", measurements=(
        "id,material,technique,source_name,file,active,load.scale\n"
        "A-1,A,testtech,run1,,TRUE,3\n"
        "A-2,A,testtech,run2,,TRUE,\n"),
        yaml_extra="params:\n  testtech.load:\n    big: {scale: 7}\n")
    p = Project(root)
    p.run("testtech.load", params="big", **QUIET)
    assert p.record("testtech.load", "A-1").params["scale"] == {"value": 3, "from": "sheet"}
    assert p.record("testtech.load", "A-2").params["scale"] == {"value": 7, "from": "set:big"}


def test_properties_and_out_of_date(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.run("testtech.withprop", **QUIET)
    rec = p.record("testtech.withprop", "B-1")
    assert rec.properties["Mw"] == {"property": "Mw", "value": 20}
    assert "Mw" not in rec.params
    assert (p.status() == "ok").all().all()
    # change a property in the sheet -> the result is out of date
    f = project_dir / "project" / "materials.csv"
    f.write_text(f.read_text().replace("B,Material B,20", "B,Material B,25"))
    assert any("property Mw changed" in r for r in p.explain("testtech.withprop", "B-1"))
    assert p.status().loc["B-1", "testtech.withprop"] == "out of date"
    r = p.run("testtech.withprop", **QUIET)
    assert r.counts == {"computed": 2, "skipped": 2, "failed": 0, "error": 0}
    # upstream change -> downstream out of date
    p.run("testtech.load", scale=2.0, only="A-1", **QUIET)
    assert p.status().loc["A-1", "testtech.withprop"] == "out of date"


def test_missing_property_message(tmp_path):
    root = write_project(tmp_path / "p", materials="id,label\nA,a\nB,b\n")
    p = Project(root)
    p.run("testtech.load", **QUIET)
    r = p.run("testtech.withprop", **QUIET)
    assert r.counts["error"] == 4
    assert "has no value for property 'Mw'" in r.outcomes[0].message


def test_ids_with_dots(tmp_path):
    root = write_project(tmp_path / "p", measurements=(
        "id,material,technique,source_name,file,active\n"
        "A.1,A,testtech,run1,,TRUE\n"))
    p = Project(root)
    p.run("testtech.load", **QUIET)
    p.run("testtech.load", scale=3.0, **QUIET)
    assert p.load("testtech.load", "A.1").y is not None
    assert (p.analysis_root / "testtech" / "load" / "A.1__main.npz").is_file()


# -- average ------------------------------------------------------------------

def test_average_members_history_and_mixed(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.run("testtech.double", **QUIET)
    avg = p.average("testtech.double", progress=None)
    assert set(avg) == {"A", "B"}
    rec = p.record("testtech.average", "B", of="testtech.double")
    assert rec.members == ["B-1", "B-2"]
    assert rec.excluded == {"B-3": "noisy"}
    assert rec.history["testtech.double"]["factor"] == 2.0
    assert len(rec.history["testtech.load"]["files"]) == 2
    assert (p.analysis_root / "testtech" / "average" / "double" / "B__main.yaml").is_file()

    # different parameters between members -> error, unless allow_mixed
    p.run("testtech.double", factor=3.0, only="A-1", **QUIET)
    rep = p.run("testtech.average", of="testtech.double", **QUIET)
    msgs = {o.target: o.message for o in rep.outcomes}
    assert "different parameters" in msgs["A"]
    rep = p.run("testtech.average", of="testtech.double", allow_mixed=True, **QUIET)
    rec = p.record("testtech.average", "A", of="testtech.double")
    assert rec.mixed == {"factor": {"A-1": 3.0, "A-2": 2.0}}


def test_average_accepts_a_member_specific_value_in_one_member(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.run("testtech.double", overrides={"A-1": {"factor": 3.0}}, **QUIET)   # A-2: default
    rep = p.run("testtech.average", of="testtech.double", **QUIET)
    assert {o.target: o.status for o in rep.outcomes}["A"] == "computed", rep.outcomes
    assert not p.record("testtech.average", "A", of="testtech.double").mixed


def test_average_out_of_date_when_members_change(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", **QUIET)
    p.average("testtech.load", progress=None)
    f = project_dir / "project" / "measurements.csv"
    f.write_text(f.read_text().replace("B-2,B,testtech,run4,,TRUE,", "B-2,B,testtech,run4,,FALSE,slipped"))
    reasons = p.explain("testtech.average", "B", of="testtech.load")
    assert any("members changed" in r for r in reasons)
    r = p.run("testtech.average", of="testtech.load", **QUIET)
    assert r.counts["computed"] == 1 and r.counts["skipped"] == 1
    rec = p.record("testtech.average", "B", of="testtech.load")
    assert rec.excluded["B-2"] == "slipped"


def test_drop_version_and_orphans(project_dir):
    p = Project(project_dir)
    p.run("testtech.load", version="v2", **QUIET)
    p.run("testtech.double", on={"data": "v2"}, **QUIET)
    with pytest.raises(Exception, match="is an input"):
        p.drop_version("testtech.load", "v2")
    assert p.drop_version("testtech.double", "main") == 4
    assert p.drop_version("testtech.load", "v2") == 4
    p.run("testtech.load", **QUIET)
    f = project_dir / "project" / "measurements.csv"
    f.write_text(f.read_text().replace("A-2,A", "A-9,A"))
    rep = p.check()
    assert "orphan record" in repr(rep)
    assert p.clean_orphans() == 1
