"""Command line interface of ``poly_package``.

Commands::

    poly_package new-project <folder> [--data-root PATH] [--no-notebooks]
    poly_package check <folder> [--csv FILE]
    poly_package status <folder> [--step STEP] [--version VERSION] [--csv FILE]
    poly_package suggest <folder> [--output FILE]

``python -m poly_package`` gives the same commands.

Exit codes: 0 when the command is successful, 1 when ``check`` finds errors,
2 for an error that the user can correct (for example, a missing project folder).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Optional, Sequence

from . import __version__
from .core.errors import PolyError, UserError  # UserError is a PolyError
from .core.settings import SETTINGS_FILE
from .core.sheets import CSV_DIR, XLSX_FILE

TEMPLATE_FILES = (SETTINGS_FILE, XLSX_FILE)
NOTEBOOKS_DIR = "notebooks"
DEFAULT_DATA_ROOT = "data"


# -- helpers --------------------------------------------------------------------------------

def _print(text: str = "", *, err: bool = False) -> None:
    """Print text. Replace the characters that the console cannot show."""
    stream = sys.stderr if err else sys.stdout
    enc = getattr(stream, "encoding", None) or "utf-8"
    print(text.encode(enc, errors="replace").decode(enc, errors="replace"), file=stream)


def templates_dir() -> Path:
    """Return the folder with the templates (``project.yaml``, ``project.xlsx``, notebooks).

    The order is: ``poly_package/templates`` (package data), then ``templates/`` at the root
    of the repository (source checkout and ``pip install -e .``).
    """
    here = Path(__file__).resolve().parent
    for cand in (here / "templates", here.parents[1] / "templates"):
        if all((cand / f).is_file() for f in TEMPLATE_FILES):
            return cand
    raise UserError("The templates folder is not available",
                    hint="Install the package from the repository with 'pip install -e .'")


def _yaml_text(value: str) -> str:
    """Return ``value`` as a quoted YAML string. Use forward slashes in paths."""
    return json.dumps(value.replace("\\", "/"), ensure_ascii=False)


def _write_csv(frame, path: Optional[str]) -> None:
    if path:
        frame.to_csv(path, encoding="utf-8-sig")
        _print(f"Table written to {Path(path).resolve()}")


# -- commands -------------------------------------------------------------------------------

def new_project(folder: str | Path, *, data_root: Optional[str] = None,
                notebooks: bool = True) -> Path:
    """Make a project folder from the templates. Return the folder.

    The folder can exist, but it must not contain a project.
    Without ``data_root``, the data folder is ``<folder>/data``. The command makes it.
    """
    root = Path(folder).resolve()
    for name in (SETTINGS_FILE, XLSX_FILE, CSV_DIR):
        if (root / name).exists():
            raise UserError(f"{root} contains a project already ({name})",
                            hint="Give a new folder, or use the files that are in the folder")
    src = templates_dir()
    root.mkdir(parents=True, exist_ok=True)

    text = (src / SETTINGS_FILE).read_text(encoding="utf-8")
    value = data_root if data_root is not None else DEFAULT_DATA_ROOT
    text, n = re.subn(r"(?m)^data_root:.*$", f"data_root: {_yaml_text(value)}", text, count=1)
    if n == 0:
        text = f"data_root: {_yaml_text(value)}\n" + text
    (root / SETTINGS_FILE).write_text(text, encoding="utf-8")
    shutil.copy2(src / XLSX_FILE, root / XLSX_FILE)
    if data_root is None:
        (root / DEFAULT_DATA_ROOT).mkdir(exist_ok=True)
    if notebooks and (src / NOTEBOOKS_DIR).is_dir():
        shutil.copytree(src / NOTEBOOKS_DIR, root / NOTEBOOKS_DIR, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(".ipynb_checkpoints"))
    return root


def _cmd_new_project(args) -> int:
    root = new_project(args.folder, data_root=args.data_root, notebooks=not args.no_notebooks)
    _print(f"Project made in {root}")
    _print("Next steps:")
    _print(f"  1. Put the instrument files into the data folder (data_root in {SETTINGS_FILE}).")
    _print(f"  2. Fill in the sheet 'materials' of {XLSX_FILE}. Replace the example rows.")
    _print(f"  3. Edit the file templates in {SETTINGS_FILE}.")
    _print(f"  4. Run: poly_package suggest \"{root}\"")
    _print("     Copy the correct suggested rows into the sheet 'measurements'.")
    _print(f"  5. Run: poly_package check \"{root}\"")
    return 0


def _cmd_check(args) -> int:
    from .core.project import Project
    report = Project(args.folder).check()
    _print(repr(report))
    _write_csv(report.to_frame(), args.csv)
    return 0 if report.ok else 1


def _cmd_status(args) -> int:
    from .core.project import Project
    table = Project(args.folder).status(args.step, args.version)
    if table.empty:
        _print(f"No results of version '{args.version}'. Run a step first.")
        return 0
    _print(table.to_string())
    counts = table.stack().value_counts()
    counts = counts[counts.index != ""]
    _print()
    _print("Total: " + ", ".join(f"{n} {state}" for state, n in counts.items()))
    _write_csv(table, args.csv)
    return 0


def _cmd_suggest(args) -> int:
    from .core.project import Project
    from .core.suggest import SUGGEST_FILE
    proj = Project(args.folder)
    table = proj.suggest_measurements(path=args.output)
    if table.empty:
        _print("No new data files: all files in data_root have a measurement.")
        return 0
    _print(table.drop(columns=["notes"]).to_string(index=False))
    out = Path(args.output).resolve() if args.output else proj.root / SUGGEST_FILE
    _print()
    _print(f"{len(table)} suggested row(s) written to {out}")
    _print("Examine the rows and the 'notes' column. Then copy the rows into the measurements sheet.")
    return 0


# -- parser ---------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poly_package",
        description="Analysis of polymer measurements. Use Python or a notebook to run the steps.")
    parser.add_argument("--version", action="version", version=f"poly_package {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    p = sub.add_parser("new-project", help="make a project folder from the templates",
                       description="Make a project folder from the templates: project.yaml, "
                                   "project.xlsx and the tutorial notebooks.")
    p.add_argument("folder", help="the project folder (it can exist, but must not contain a project)")
    p.add_argument("--data-root", metavar="PATH",
                   help="the folder with the instrument files: absolute, or relative to the "
                        f"project folder. Default: '{DEFAULT_DATA_ROOT}' in the project folder")
    p.add_argument("--no-notebooks", action="store_true", help="do not copy the notebooks")
    p.set_defaults(func=_cmd_new_project)

    p = sub.add_parser("check", help="check the sheets, the files and project.yaml",
                       description="Check the sheets, the data files and project.yaml. "
                                   "The exit code is 1 if the check finds an error.")
    p.add_argument("folder", help="the project folder")
    p.add_argument("--csv", metavar="FILE", help="also write the problems to a CSV file")
    p.set_defaults(func=_cmd_check)

    p = sub.add_parser("status", help="show the status of the results",
                       description="Show one row for each target and one column for each step. "
                                   "Values: ok, failed, out of date, missing.")
    p.add_argument("folder", help="the project folder")
    p.add_argument("--step", help="only this step, for example rheology.crs")
    p.add_argument("--version", default="main", help="the result version (default: main)")
    p.add_argument("--csv", metavar="FILE", help="also write the table to a CSV file")
    p.set_defaults(func=_cmd_status)

    p = sub.add_parser("suggest", help="suggest rows for the measurements sheet",
                       description="Find the data files that no measurement uses. Write one "
                                   "suggested row for each new run to suggested_measurements.xlsx. "
                                   "The command does not change the sheets.")
    p.add_argument("folder", help="the project folder")
    p.add_argument("--output", metavar="FILE",
                   help="the Excel file for the rows (default: suggested_measurements.xlsx "
                        "in the project folder)")
    p.set_defaults(func=_cmd_suggest)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the command line interface. Return the exit code."""
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except PolyError as e:
        _print(f"error: {e}", err=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
