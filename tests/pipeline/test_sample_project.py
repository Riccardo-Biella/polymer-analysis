"""Test: the sample project runs, and its fingerprints are equal to the expected values."""

from __future__ import annotations

import os

import pytest

from poly_package import Project
from poly_package.core.analysis_steps import REGISTRY
from tests.pipeline.sample import (HINT, assert_ok, compare, computed, fingerprints, pipelines,
                                   read_expected)

pytestmark = pytest.mark.pipeline


def test_sample_project(main_state, project):
    assert_ok(main_state.reports)
    p = Project(project)
    errors = [i for i in p.check() if i.level == "error"]
    assert not errors, errors

    # each data path has the exact case of the file name (Linux needs it)
    data_root = p.settings.data_root
    for m in p.sheets.measurements.values():
        for spec in REGISTRY.values():
            if spec.technique != m.technique:
                continue
            for src in spec.data_files().values():
                path = p.file_path(m, src.key, required=False)
                if path is None:
                    continue
                folder = data_root
                for part in path.relative_to(data_root).parts:
                    assert part in os.listdir(folder), f"{folder / part}: the case is not correct"
                    folder = folder / part

    diff = compare(fingerprints(p, "main"), read_expected()["main"])
    assert not diff, "\n".join(diff + [HINT])

    # a second run (in a copy of the project) calculates nothing
    reports = pipelines.run_main(p, progress=None)
    assert_ok(reports)
    assert computed(reports) == set()
