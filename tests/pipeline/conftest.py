"""Fixtures of the pipeline tests.

The sample project needs approximately 20 s for its calculation (ReSpect). The fixture
``main_state`` calculates version "main" one time for each session. Each test gets its own
copy in a new temporary folder (fixture ``project``), so the tests do not affect each other.
The tests skip if the data files of the sample project are not present.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass

import pytest

from poly_package import Project
from tests.pipeline.sample import SAMPLE, copy_sample, pipelines


@dataclass
class MainState:
    root: object
    reports: list


@pytest.fixture(scope="session")
def main_state(tmp_path_factory) -> MainState:
    if not (SAMPLE / "data").is_dir():
        pytest.skip("the data files of examples/sample_project are not present")
    root = copy_sample(tmp_path_factory.mktemp("main") / "sample")
    reports = pipelines.run_main(Project(root), progress=None)
    return MainState(root=root, reports=reports)


@pytest.fixture
def project(main_state, tmp_path):
    """A copy of the calculated sample project (version "main")."""
    return shutil.copytree(main_state.root, tmp_path / "sample")
