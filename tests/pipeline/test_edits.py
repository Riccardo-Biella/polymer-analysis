"""Test: edits of the sample project that the test of two versions does not include.

For each edit, ``status()`` gives the expected results as out of date, and ``run_main``
calculates exactly these results.
"""

from __future__ import annotations

import os
import shutil
import time

import pandas as pd
import pytest

from poly_package import Project
from tests.pipeline.sample import assert_status_matches_run, outdated, pipelines

pytestmark = pytest.mark.pipeline

STEPS_OF_MC = ("rheology.import_mc", "rheology.crs", "rheology.vgp_plateau",
               "rheology.crossover", "rheology.fit")
DSC_MATERIALS = ("WB100-Mw500", "WB150-Mw500", "WB200-Mw400")
DSC_RUNS = [f"{m}-DSC-{i}" for m in DSC_MATERIALS for i in (1, 2)]


def change_master_curve(root):
    """Increase one G'' value of WB150-44-2.tts by 1 %."""
    f = root / "data" / "rheology" / "mc" / "WB150-44-2.tts"
    lines = f.read_bytes().split(b"\n")
    cells = lines[10].split(b"\t")
    cells[2] = repr(float(cells[2]) * 1.01).encode()
    lines[10] = b"\t".join(cells)
    f.write_bytes(b"\n".join(lines))


def dsc_block(root):
    """Add ``deriv_sigma`` to a dsc block. The saved set of dsc.import gives its own value."""
    with open(root / "project.yaml", "a", encoding="utf-8") as f:
        f.write("\ndsc:\n  deriv_sigma: 50\n")


def touch(root):
    f = root / "data" / "rheology" / "mc" / "WB100-44-newBatch-1.tts"
    t = time.time_ns() + 10**9
    os.utime(f, ns=(t, t))


def sheets_to_xlsx(root):
    """Replace the CSV sheets with project.xlsx (all cells as text)."""
    with pd.ExcelWriter(root / "project.xlsx") as xw:
        for f in sorted((root / "project").glob("*.csv")):
            df = pd.read_csv(f, dtype=str, keep_default_na=False, encoding="utf-8")
            df.to_excel(xw, sheet_name=f.stem, index=False)
    shutil.rmtree(root / "project")


def move_data(root):
    """Move the data folder out of the project. data_root becomes an absolute path."""
    new = root.parent / "shared_data"
    shutil.move(root / "data", new)
    f = root / "project.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("data_root: data",
                                                       f"data_root: {new.as_posix()}"),
                 encoding="utf-8")


CASES = {
    "master_curve_value": (change_master_curve,
                           {(s, "WB150-Mw500-2") for s in STEPS_OF_MC}
                           | {(f"rheology.average/{s.split('.')[1]}", "WB150-Mw500")
                              for s in STEPS_OF_MC}),
    "dsc_block_masked_by_saved_set": (dsc_block,
                                      {("dsc.tg", r) for r in DSC_RUNS}
                                      | {("dsc.average/tg", m) for m in DSC_MATERIALS}),
    "touch_data_file": (touch, set()),
    "sheets_csv_to_xlsx": (sheets_to_xlsx, set()),
    "data_root_moved": (move_data, set()),
}


@pytest.mark.parametrize("name", CASES)
def test_edit(project, name):
    edit, expected = CASES[name]
    edit(project)
    p = Project(project)
    assert outdated(p) == expected
    assert assert_status_matches_run(p, pipelines.run_main) == expected
