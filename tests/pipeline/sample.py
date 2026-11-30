"""Helpers of the pipeline tests: the sample project, its versions and its fingerprints.

The fixtures (``conftest.py``), the tests and ``regen_fingerprints.py`` use these functions.
"""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import yaml

from poly_package import Project

SAMPLE = Path(__file__).resolve().parents[2] / "examples" / "sample_project"
EXPECTED = Path(__file__).with_name("expected_fingerprints.yaml")
BASE_FILES = ("project.yaml", "project", "plugins")


def load_pipelines():
    """Import ``pipelines.py`` of the sample project."""
    spec = importlib.util.spec_from_file_location("sample_pipelines", SAMPLE / "pipelines.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pipelines = load_pipelines()


def copy_sample(dst: Path) -> Path:
    """Copy the sample project (without ``variants/``) to ``dst``. Return ``dst``."""
    return Path(shutil.copytree(SAMPLE, dst, ignore=shutil.ignore_patterns(
        "variants", "analysis", "figures", "__pycache__")))


def apply_variant(root: Path, name: str = "v2") -> None:
    """Copy the files of ``variants/<name>/`` over the project files."""
    shutil.copytree(SAMPLE / "variants" / name, root, dirs_exist_ok=True)


def restore_base(root: Path) -> None:
    """Copy the files of version "main" over the project files again."""
    for name in BASE_FILES:
        src = SAMPLE / name
        if src.is_dir():
            shutil.copytree(src, root / name, dirs_exist_ok=True)
        else:
            shutil.copyfile(src, root / name)


def column(step: str, subdir: str | None) -> str:
    """Return the name of a step in the status table (``rheology.average/crs`` for averages)."""
    return f"{step}/{subdir}" if subdir else step


def fingerprints(proj: Project, version: str) -> dict[str, dict[str, str]]:
    """Return ``{step: {target: fingerprint}}`` of all ``ok`` records of a version."""
    out: dict[str, dict[str, str]] = {}
    for _, rec in proj.store.iter_records():
        if rec.version == version and rec.ok:
            out.setdefault(column(rec.step, rec.subdir), {})[rec.id] = rec.fingerprint
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def outdated(proj: Project, version: str = "main") -> set[tuple[str, str]]:
    """Return the (step, target) cells that ``status()`` gives as "out of date"."""
    s = proj.status(version=version)
    return {(c, i) for c in s.columns for i in s.index if s.loc[i, c] == "out of date"}


def computed(reports) -> set[tuple[str, str]]:
    """Return the (step, target) cells that the runner computed."""
    return {(column(r.step, o.subdir), o.target)
            for r in reports for o in r.outcomes if o.status == "computed"}


def assert_ok(reports) -> None:
    bad = [r for r in reports if not r.ok]
    assert not bad, "\n".join(map(repr, bad))


def assert_status_matches_run(proj: Project, run) -> set[tuple[str, str]]:
    """Check the contract: the run computes exactly the cells that ``status()`` gives as out of date.

    After the run, nothing is out of date. Return the computed cells.
    """
    before = outdated(proj)
    reports = run(proj, progress=None)
    assert_ok(reports)
    assert computed(reports) == before
    assert outdated(proj) == set()
    return before


def read_expected() -> dict:
    return yaml.safe_load(EXPECTED.read_text(encoding="utf-8"))


def compare(actual: dict, expected: dict) -> list[str]:
    """Return one line for each fingerprint that is different from the expected value."""
    lines = []
    for step in sorted(set(actual) | set(expected)):
        a, e = actual.get(step, {}), expected.get(step, {})
        for target in sorted(set(a) | set(e)):
            if a.get(target) != e.get(target):
                lines.append(f"{step:30s} {target:18s} expected {e.get(target)}, got {a.get(target)}")
    return lines


HINT = ("If the change is intended, raise code_version of the changed step, then run "
        "'python -m tests.pipeline.regen_fingerprints'.")


def golden(tmp: Path) -> dict:
    """Calculate the sample project in ``tmp``: version "main", then version "v2"."""
    root = copy_sample(tmp / "sample")
    proj = Project(root)
    assert_ok(pipelines.run_main(proj, progress=None))
    apply_variant(root)
    assert_ok(pipelines.run_v2(proj, progress=None))
    return {"main": fingerprints(proj, "main"), "v2": fingerprints(proj, "v2")}
