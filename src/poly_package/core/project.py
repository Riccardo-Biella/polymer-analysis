"""The project: one folder with settings, sheets, results and figures.

Example::

    from poly_package import Project
    proj = Project(r"C:/…/Rheo_PCA_paper")
    proj.check()
    proj.run("rheology.import_mc")
    proj.run("rheology.crs", FreqEnd=2)
    proj.status()
    avg = proj.average("rheology.crs")

The project reads ``project.yaml`` and the sheets again at the start of each public method.
Thus a change in Excel applies at the next call (after you save the file).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable, Optional

import pandas as pd

from . import tables
from .analysis_steps import get
from .check import CheckReport, run_checks
from .errors import ConfigError, InputMissing, UserError
from .fingerprint import FileHashCache
from .plugins import load_project_plugins
from .record import Record
from .result_types import Result
from .runner import RunReport, print_progress, run
from .settings import ProjectSettings, load_settings
from .sheets import Measurement, Sheets, read_sheets
from .store import Store

ANALYSIS_DIR = "analysis"


class Project:
    """A project folder. See the module docstring."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise UserError(f"Project folder {self.root} does not exist")
        self.analysis_root = self.root / ANALYSIS_DIR
        self.store = Store(self.analysis_root)
        self._settings: Optional[ProjectSettings] = None
        self._sheets: Optional[Sheets] = None
        self._hash_cache: Optional[FileHashCache] = None

    def __repr__(self) -> str:
        return f"Project({str(self.root)!r})"

    # -- state ----------------------------------------------------------------

    def refresh(self) -> None:
        """Read ``project.yaml`` and the sheets again. Load the plugins of ``project.yaml``."""
        self._settings = load_settings(self.root)
        load_project_plugins(self._settings.plugins, self.root)
        self._sheets = read_sheets(self.root)

    @property
    def settings(self) -> ProjectSettings:
        if self._settings is None:
            self.refresh()
        return self._settings

    @property
    def sheets(self) -> Sheets:
        if self._sheets is None:
            self.refresh()
        return self._sheets

    @property
    def hash_cache(self) -> FileHashCache:
        if self._hash_cache is None:
            self._hash_cache = FileHashCache(self.analysis_root)
        return self._hash_cache

    # -- files ----------------------------------------------------------------

    def _relative_path(self, meas: Measurement, key: str) -> Optional[str]:
        if key in meas.files:
            return meas.files[key]
        if key == "raw_file" and meas.file:
            return meas.file
        tmpl = self.settings.file_templates(meas.technique).get(key)
        if tmpl is None:
            return None
        try:
            return tmpl.format(**meas.template_fields())
        except (KeyError, IndexError) as e:
            raise ConfigError(f"Template '{key}: {tmpl}' uses an unknown field {e}",
                              hint="Valid fields: {id}, {source_name}, {material}")

    def file_path_text(self, meas: Measurement, key: str) -> str:
        """Return the path of a file as text, also if the file does not exist."""
        rel = self._relative_path(meas, key)
        if rel is None:
            return "(no path)"
        p = Path(rel)
        return str(p if p.is_absolute() else self.settings.data_root / p)

    def file_path(self, meas: Measurement, key: str, *, required: bool = True) -> Optional[Path]:
        """Return the path of the data file ``key`` of a measurement.

        The order is: the column ``key`` in the measurements sheet; for ``raw_file``, the
        column ``file``; the template ``key`` in the technique block of ``project.yaml``.
        A relative path is relative to ``data_root``.
        If ``required`` is False, return ``None`` when there is no path or no file.
        """
        rel = self._relative_path(meas, key)
        if rel is None:
            if not required:
                return None
            raise InputMissing(
                f"no path for '{key}'", sheet="measurements", row=meas.row, id=meas.id,
                hint=f"Add a '{key}' column, or a '{key}' template in the "
                     f"'{meas.technique}' block of project.yaml")
        p = Path(rel)
        if not p.is_absolute():
            p = self.settings.data_root / p
        if not p.is_file():
            if not required:
                return None
            raise InputMissing(f"file {p} not found", sheet="measurements", row=meas.row,
                               id=meas.id, hint=f"Check the '{key}' path (column or template)")
        return p

    # -- main API ---------------------------------------------------------------

    def check(self) -> CheckReport:
        """Check the sheets, the files and ``project.yaml``. Return a ``CheckReport``."""
        self.refresh()
        return run_checks(self)

    def suggest_measurements(self, *, write: bool = True,
                             path: Optional[str | Path] = None) -> pd.DataFrame:
        """Suggest rows for the measurements sheet: the data files that no measurement uses.

        The method compares the files in ``data_root`` with the file templates of
        ``project.yaml``, and the run names with the material ids and aliases.
        If ``write`` is True, it writes the rows to ``suggested_measurements.xlsx`` in the
        project folder (or to ``path``). It does not change the sheets. See ``core/suggest.py``.
        """
        from .suggest import suggest
        self.refresh()
        return suggest(self, write=write, path=path)

    def run(self, step: str, *, version: str = "main", params: Optional[str] = None,
            overrides: Optional[dict[str, dict[str, Any]]] = None,
            on: Optional[dict[str, str]] = None, only: Optional[Iterable[str] | str] = None,
            force: bool = False, progress: Optional[Callable[[dict], None]] = print_progress,
            **kwargs) -> RunReport:
        """Run a step on all its targets.

        Parameters
        ----------
        step
            The step name, for example ``"rheology.crs"``.
        version
            The name of the result version. The default is ``"main"``.
            A new run with other parameters replaces the old results of the same version.
        params
            The name of a saved parameter set in ``project.yaml``.
        overrides
            Parameter values for single targets: ``{"Sample-A": {"FreqEnd": 1}}``.
        on
            Versions of the inputs, if not ``"main"``: ``{"mc": "paper"}``.
        only
            Run only these measurement ids or material ids.
        force
            Calculate again, also if a result with the same fingerprint exists.
        progress
            A function that receives progress events. ``None`` stops the output.
        **kwargs
            Parameter values for all targets.
        """
        self.refresh()
        return run(self, step, version=version, params=params, overrides=overrides, on=on,
                   only=only, force=force, progress=progress, **kwargs)

    def average(self, of: str, *, of_version: str = "main", version: str = "main",
                **kwargs) -> dict[str, Result]:
        """Average the results of ``of`` for each material. Return ``{material: result}``.

        This runs ``<technique>.average`` (see ``core/average.py``).
        """
        technique = get(of).technique
        avg_step = f"{technique}.average"
        report = self.run(avg_step, version=version, of=of, of_version=of_version, **kwargs)
        out = {}
        sub = of.split(".", 1)[1]
        for o in report.outcomes:
            if o.status in ("computed", "skipped"):
                rec = self.store.read(avg_step, o.target, version, sub)
                out[o.target] = self.store.load(rec)
        return out

    def record(self, step: str, id: str, version: str = "main",
               of: Optional[str] = None) -> Record:
        """Return the record of one result. For an average, give ``of``."""
        sub = of.split(".", 1)[1] if of else None
        rec = self.store.read(step, id, version, sub)
        if rec is None:
            raise InputMissing(f"no {step} result (version '{version}')", id=id)
        return rec

    def load(self, step: str, id: str, version: str = "main",
             of: Optional[str] = None) -> Result:
        """Return the result of one record. For an average, give ``of``."""
        return self.store.load(self.record(step, id, version, of))

    def describe(self, step: str, id: str, version: str = "main",
                 of: Optional[str] = None) -> str:
        """Return the record of one result as YAML text (parameters, history, outputs)."""
        return self.record(step, id, version, of).to_yaml()

    def explain(self, step: str, id: str, version: str = "main",
                of: Optional[str] = None) -> list[str]:
        """Return the reasons why one result is out of date."""
        self.refresh()
        return tables.explain(self, self.record(step, id, version, of))

    def status(self, step: Optional[str] = None, version: str = "main") -> pd.DataFrame:
        """Return a table: targets × steps. Values: ok, failed, out of date, missing."""
        self.refresh()
        return tables.status(self, step, version)

    def results(self, step: str, material: Optional[str] = None,
                version: Optional[str] = None) -> pd.DataFrame:
        """Return one row for each record of a step."""
        return tables.results(self, step, material, version)

    def table(self, step: str, version: str = "main", per: str = "measurement",
              materials: Optional[list[str]] = None) -> pd.DataFrame:
        """Return the numbers of the results of a step, per measurement or per material.

        See ``core.tables.table``. Use it for fit parameters, plateau values or WLF constants.
        """
        return tables.table(self, step, version, per, materials)

    def versions(self) -> pd.DataFrame:
        """Return all versions of all steps, with counts and downstream use."""
        return tables.versions(self)

    def history(self) -> pd.DataFrame:
        """Return the history of ``proj.run`` calls."""
        return tables.history(self)

    def materials(self) -> pd.DataFrame:
        """Return the materials sheet as a table (properties as columns)."""
        self.refresh()
        return pd.DataFrame([{"id": m.id, "label": m.label, **m.properties}
                             for m in self.sheets.materials.values()]).set_index("id")

    def measurements(self) -> pd.DataFrame:
        """Return the measurements sheet as a table."""
        self.refresh()
        return pd.DataFrame([{"id": m.id, "material": m.material, "technique": m.technique,
                              "file": m.file, "active": m.active, "notes": m.notes}
                             for m in self.sheets.measurements.values()]).set_index("id")

    def properties(self, names: Optional[list[str]] = None) -> pd.DataFrame:
        """Return material properties (all, or only ``names``)."""
        df = self.materials()
        return df if names is None else df[names]

    # -- plots --------------------------------------------------------------------

    def collect(self, step: str, **kwargs):
        """Return the results of a step for each material, ready for a plot.

        See ``poly_package.plotting.collect`` for the arguments (``materials``, ``figure``,
        ``version``, ``average_version``, ``members``, ``average``).
        """
        from ..plotting.select import collect
        return collect(self, step, **kwargs)

    def figure_set(self, name: str) -> pd.DataFrame:
        """Return the rows of one figure in the ``figure_sets`` sheet, sorted by ``order``."""
        from ..plotting.select import figure_set
        self.refresh()
        return figure_set(self, name)

    def figure_sets(self) -> list[str]:
        """Return the names of all figures in the ``figure_sets`` sheet."""
        self.refresh()
        return list(dict.fromkeys(r.figure for r in self.sheets.figure_sets))

    def save_fig(self, fig, name: str, **kwargs):
        """Save a figure into ``figures/`` with its record. See ``plotting.save_fig``."""
        from ..plotting.save import save_fig
        return save_fig(fig, name, self, **kwargs)

    # -- housekeeping -------------------------------------------------------------

    def drop_version(self, step: str, version: str, *, force: bool = False) -> int:
        """Move all results of a version of a step to the trash. Return the number of records.

        If a different result uses the version as an input, stop. ``force=True`` ignores this.
        """
        targets = [(p, r) for p, r in self.store.iter_records(step) if r.version == version]
        if not force:
            users = [f"{r.step}:{r.id}@{r.version}" for _, r in self.store.iter_records()
                     if any(e["step"] == step and e["version"] == version
                            for e in (r.inputs or {}).values())]
            if users:
                raise UserError(f"Version '{version}' of {step} is an input of "
                                f"{len(users)} result(s): {', '.join(users[:5])}",
                                hint="Drop those first, or use force=True")
        for p, _ in targets:
            self.store.remove_record(p)
        return len(targets)

    def empty_trash(self, older_than_days: Optional[int] = None) -> int:
        """Delete trash folders older than ``older_than_days`` (default: ``trash_days``)."""
        days = self.settings.trash_days if older_than_days is None else older_than_days
        return len(self.store.empty_trash(days))

    def clean_orphans(self) -> int:
        """Move records of measurements or materials that are not in the sheets to the trash."""
        self.refresh()
        n = 0
        for p, r in list(self.store.iter_records()):
            if ((r.kind == "measurement" and r.id not in self.sheets.measurements)
                    or (r.kind == "material" and r.id not in self.sheets.materials)):
                self.store.remove_record(p)
                n += 1
        return n
