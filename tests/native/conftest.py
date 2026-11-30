"""Pytest fixtures for the comparison of pyLP2R with the reference program LP2R."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "poly_package" / "plugins" / "rheology" / "models"


def find_lp2r_exe() -> Path | None:
    """Return the LP2R program: the environment variable ``LP2R_EXE``, or ``LP2R`` on the PATH."""
    env = os.environ.get("LP2R_EXE")
    if env:
        return Path(env)
    found = shutil.which("LP2R")
    return Path(found) if found else None


ARTIFACTS_DIR = Path(__file__).resolve().parent / "_artifacts"

# pyLP2R.pyd lives in src/poly_package/plugins/rheology/models/. Put that folder on sys.path
# so that the tests can use "import pyLP2R".
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


@pytest.fixture(scope="session")
def lp2r_exe() -> Path:
    """Path of the reference program LP2R (https://github.com/chinmaydaslds/LP2R).

    Give the path in the environment variable ``LP2R_EXE``, or put ``LP2R`` on the PATH.
    Without the program, the comparison tests skip. The pyLP2R-only tests still run.
    """
    exe = find_lp2r_exe()
    if exe is None or not exe.is_file():
        pytest.skip(
            "LP2R not found. Build it from https://github.com/chinmaydaslds/LP2R and set "
            "the environment variable LP2R_EXE to its path (see tests/BUILD.md)."
        )
    return exe


@pytest.fixture(scope="session")
def artifacts_dir() -> Path:
    """Per-session directory for human-readable test artifacts (plots, etc.)."""
    ARTIFACTS_DIR.mkdir(exist_ok=True)
    return ARTIFACTS_DIR
