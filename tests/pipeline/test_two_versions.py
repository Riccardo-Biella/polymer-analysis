"""Test: two versions of the sample analysis (examples/sample_project/variants/v2).

The files of v2 change project.yaml, the sheets and the project plugin. The test checks:

1. ``status("main")`` gives the expected results as out of date, with the expected reasons;
2. ``run_v2`` does not change the results of "main"; the v2 fingerprints are the expected values;
3. ``run_main`` calculates exactly the results that step 1 gave;
4. with the files of "main" again, ``run_main`` gives the expected "main" fingerprints again.
"""

from __future__ import annotations

import pytest

from poly_package import Project
from tests.pipeline.sample import (HINT, apply_variant, assert_ok, assert_status_matches_run,
                                   compare, fingerprints, outdated, pipelines, read_expected,
                                   restore_base)

pytestmark = pytest.mark.pipeline

MATERIALS = ("WB100-Mw500", "WB150-Mw500", "WB200-Mw400")
ACTIVE_V2 = [f"{m}-{i}" for m in MATERIALS for i in (1, 2, 3) if f"{m}-{i}" != "WB200-Mw400-3"]

#: The results of "main" that the files of v2 make out of date (see the README of the sample).
EXPECTED_OUTDATED = (
    {(s, t) for s in ("rheology.vgp_plateau", "rheology.fit", "rheology.crossover")
     for t in ACTIVE_V2}
    | {("rheology.crs", "WB150-Mw500-2")}
    | {(f"rheology.average/{s}", m) for s in ("vgp_plateau", "fit", "crossover")
       for m in MATERIALS}
    | {("rheology.average/crs", "WB150-Mw500"), ("rheology.average/crs", "WB200-Mw400"),
       ("rheology.average/import_mc", "WB200-Mw400")})

#: One reason for each change of v2: (step, id, of, text in the reason).
EXPECTED_REASONS = [
    ("rheology.vgp_plateau", "WB100-Mw500-1", None,
     "parameter rho: 1050.0 (default) -> 1100.0 (project.yaml)"),
    ("rheology.vgp_plateau", "WB150-Mw500-1", None, "property Mw changed (512000 -> 518000)"),
    ("rheology.fit", "WB100-Mw500-1", None,
     "parameter max_iterations: 2000 (set:sample-maxwell-2) -> 4000 (set:sample-maxwell-2)"),
    ("rheology.crs", "WB150-Mw500-2", None, "parameter FreqEnd: 3 (default) -> 2.5 (sheet)"),
    ("rheology.crossover", "WB100-Mw500-1", None, "code version 1 -> 2"),
    ("rheology.average", "WB200-Mw400", "rheology.crs", "members changed"),
]


def test_two_versions(project):
    expected = read_expected()
    p = Project(project)
    main_before = fingerprints(p, "main")

    # 1. the files of v2 make some results of "main" out of date
    apply_variant(project)
    assert outdated(p) == EXPECTED_OUTDATED
    for step, target, of, text in EXPECTED_REASONS:
        reasons = p.explain(step, target, of=of)
        assert any(text in r for r in reasons), (step, target, reasons)

    # 2. version v2 does not change "main"
    assert_ok(pipelines.run_v2(p, progress=None))
    assert fingerprints(p, "main") == main_before
    v2 = fingerprints(p, "v2")
    diff = compare(v2, expected["v2"])
    assert not diff, "\n".join(diff + [HINT])
    assert "rheology.import_mc" not in v2                      # v2 uses import_mc@main
    assert p.record("rheology.crs", "WB100-Mw500-1", "v2").inputs["mc"]["version"] == "main"
    assert all(fp != main_before["rheology.crs"][t] for t, fp in v2["rheology.crs"].items())
    assert v2["dsc.tg"] == main_before["dsc.tg"]               # same settings, same inputs

    # 3. run_main calculates exactly the results of step 1
    assert assert_status_matches_run(p, pipelines.run_main) == EXPECTED_OUTDATED

    # 4. the files of "main" again: the fingerprints of "main" are the expected values again
    restore_base(project)
    assert_status_matches_run(p, pipelines.run_main)
    diff = compare(fingerprints(p, "main"), expected["main"])
    assert not diff, "\n".join(diff + [HINT])
