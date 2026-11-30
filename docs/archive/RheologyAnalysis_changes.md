# RheologyAnalysis package — backend changes for the GUI plan

Companion to [GUI_plan.md](GUI_plan.md). This file covers only the **non-GUI** changes — i.e. the rheology library itself: dataclasses, configuration, roster parser, CRS pipeline, persistence, plotter/exporter, path anchoring. Nothing here mentions Flask, JS, or endpoints; that surface lives in `src/GUI/` and is unchanged.

Scope: enable the GUI without changing the math. Every existing CLI entry point (`main.py`, `main_fit.py`, `workloads.py`) must continue to work — these refactors are additive or behind backwards-compatibility shims.

---

## 1) Roster parser: new module, new dataclass fields

### Why

The current parser at [`Analysis_base_class.py:60-91`](src/Common/Analysis_base_class.py#L60) reads only `parts[0]` and `parts[1]` from each colon-separated line — the "extras" column that the user has been hand-typing on some rows (e.g. `FF_137A_NP : … : FF-137A-5-NP`) is silently dropped, and there is no place for arbitrary properties (`label='ref'`, `Tg=215.0`). It also normalizes `Sample.name.replace('-', '_')` before matching, which is the cause of GUI startup rows being skipped at [`GUI/app.py:92-101`](src/GUI/app.py#L92-L101).

### What changes

**New module**: `src/Common/sample_roster.py`. Owns parsing and round-trip writing of `sample_list.dat`. Exposes:

```python
@dataclass
class RosterEntry:
    name: str
    active: list[str]
    extras: list[str]
    properties: dict[str, Any]

def read_roster(path: Path) -> list[RosterEntry]
def write_roster(path: Path, entries: list[RosterEntry]) -> None  # preserves comments + blank lines
```

- New row syntax: `name : active : extras : key=value : key=value`. Two-column rows still parse (extras and properties default empty).
- Property values: `ast.literal_eval` with string fallback (so `True`, `12.4`, `"foo"`, `[1,2]` all work; unquoted bare words become strings).
- Round-trip preserves comments and blank lines via a parallel "raw lines" list — mutated rows rewrite in place, untouched rows pass through verbatim.

**Dataclass changes** in [`Common/data_class.py`](src/Common/data_class.py):

- `Sample` ([line 264](src/Common/data_class.py#L264)) gains `extras: list[Specimen] = []` and `properties: dict = {}`. The pre-existing `attributes: dict` stays for ad-hoc bag-of-stuff use; `properties` is for user-curated, schema-friendly fields.
- `Specimen` is unchanged.

**Refactor `AnalysisBaseClass._populate_specimens`** ([Analysis_base_class.py:60](src/Common/Analysis_base_class.py#L60)):

- Drop the `replace('-', '_')` normalization. Names match exactly. Roster file is the source of truth; if a row says `D-2983`, the sample is named `D-2983`.
- Read via `sample_roster.read_roster()`; populate `sample.specimens` from `entry.active`, `sample.extras` from `entry.extras`, `sample.properties` from `entry.properties`.
- Same error semantics: unknown sample name → `ValueError`.

**Persistence** ([`RheologyPersistence`](src/Rheology/RheologyPersistence.py)) round-trips the new `Sample.extras` and `Sample.properties` for free because `np.save(... allow_pickle=True)` already pickles the whole dataclass tree. No code change, but tests should round-trip a sample with non-empty `extras` to confirm.

### Backwards compatibility

- Old 2-column `sample_list.dat` rows still parse — `extras=[]`, `properties={}`.
- CLI scripts that call `select_samples([…])` keep working; they pass names that match the roster exactly.
- The one user-visible behavior change is: any historical script that relied on writing `D-2983` in code and matching a `D_2983` row in `sample_list.dat` (or vice versa) breaks. The GUI startup probe at `app.py:92-101` will no longer need to skip rows.

---

## 2) Path anchoring (cwd-independent execution)

### Why

[`AnalysisConfig`](src/Common/config.py#L34) declares `settings_path = Path('Settings/analysis_parameters.dat')` and `plot_folder = Path('../Results/Pics/')` — both are cwd-relative. The CLI entry points work because `main.py` lives in `src/` and the user is told to `cd src` first. The Flask app papers over this by calling `os.chdir(_SRC_DIR)` at boot ([app.py:28](src/GUI/app.py#L28)). This is fragile and blocks the GUI from being launched from any other working directory.

### What changes

**Add a project-root anchor** to `Common/config.py`:

```python
# at module top
SRC_DIR = Path(__file__).resolve().parents[1]      # .../src
REPO_DIR = SRC_DIR.parent                          # .../Rheology_library
```

**Default paths become absolute and anchored**:

```python
settings_path: Path = SRC_DIR / 'Settings' / 'analysis_parameters.dat'
sample_list_path: Path = SRC_DIR / 'Settings' / 'sample_list.dat'
plot_folder: Path = REPO_DIR / 'Results' / 'Pics'
```

In the parser (`load_rheology_config`), relative paths read from `analysis_parameters.dat` are resolved against `SRC_DIR` so the existing `../Data/Analysis_Data/...` entries keep pointing where they should regardless of cwd.

**Side-effect cleanup**: remove `os.chdir(_SRC_DIR)` from `src/GUI/app.py`. CLI scripts that contained implicit `cd src` assumptions become cwd-independent too.

### Backwards compatibility

- Absolute external paths in `analysis_parameters.dat` (the `T_ramp_folder`, `raw_data_folder` etc. that point outside the repo) keep working — they're already absolute.
- Relative paths in `analysis_parameters.dat` (`../Data/...`, `../Results/...`) are now resolved against `SRC_DIR`, which is the same place they used to be resolved when `cwd == src/`. Net result: same files, no longer depends on the launcher's working directory.

---

## 3) Plotter / exporter decoupling

### Why

[`Rheology_analysis_plotter.py`](src/Rheology/Rheology_analysis_plotter.py) takes `analysis` (the `RheologyAnalysis` instance) and threads it through every method via `self.parent`, reaching into `self.parent.par.get('save_plots')`, `self.parent.par.get('plot_folder')`, `self.parent.select_samples(...)`, `self.parent.verbose`, `self.parent.MC_to_CRS(...)` — see grep results at [line 62, 174, 184, 216, 220, 246, 412, ...](src/Rheology/Rheology_analysis_plotter.py). This couples plotting to the analysis singleton's compatibility shim (`par` aliases `config`), and forces the GUI to instantiate `RheologyAnalysis` just to call a plotting helper.

This is on the [CLAUDE.md follow-ups list](CLAUDE.md) already; the GUI plan pulls it forward because §3 (plot features) and §7 (session save/load) both need the plotter usable from a non-analysis context.

### What changes

**Decouple by passing `(config, samples)` explicitly**:

- Each plotter method that today takes `samples_to_plot_str=None` and pulls everything else from `self.parent` becomes `(config: RheologyConfig, samples: list[Sample], samples_to_plot_str=None, *, verbose=1)`.
- `self.parent.MC_to_CRS(...)` calls move to a function-level import or accept a `crs_pipeline` argument (the plotter needs CRS for component plotting). Cleanest is to move `MC_to_CRS` into a pure function so the plotter calls it directly without instantiating `CRSPipeline`.
- Helper `_get_plot_folder(cfg)` and `_should_save(cfg)` / `_should_show(cfg)` replace the inline `self.parent.par.get(...)` calls.

**Add a "return data, don't write" mode**: every plotter method gains an optional `return_figure_data: bool = False` that returns the structured arrays + layout metadata instead of writing PNGs and showing matplotlib figures. The GUI consumes this; the CLI is unchanged.

Suggested return shape (matches what the JS Plotly layer wants):

```python
@dataclass
class FigureData:
    traces: list[dict]       # [{x, y, name, mode, ...}]
    layout: dict             # {xaxis: {...}, yaxis: {...}, title: ...}
```

**Same treatment for `Rheology_analysis_exporter.py`** — Origin-format text writers become `(config, samples)` functions; an optional return-string mode lets the GUI offer "Export to clipboard" without a file roundtrip.

### Backwards compatibility

- `RheologyAnalysis.plot_*` / `export_*` keep their thin delegation signatures. They construct the `(config, samples)` tuple from the singleton and pass it through. Existing CLI calls don't change.
- The `par.get(...)` shim is removed from the plotter only — the global `analysis.par[...]` alias on `AnalysisBaseClass` stays until `workloads.py` and `main_fit.py` migrate to `FitOptions`.

---

## 4) `RheologyPersistence` — explicit target folder

### Why

[`RheologyPersistence`](src/Rheology/RheologyPersistence.py) reads its target folder from `self.analysis.config.deconvoluted_samples_folder`. There's no way to redirect saves to a per-workspace folder without mutating the config and putting it back, which is racy under concurrent GUI requests.

GUI plan §7 requires sessions to live under `src/Settings/workspaces/<id>/data/`, separate from the CLI's `deconvoluted_samples_folder`.

### What changes

**`save` and `load` accept an explicit `folder` argument** ([`RheologyPersistence.py:34`](src/Rheology/RheologyPersistence.py#L34) and [:45](src/Rheology/RheologyPersistence.py#L45)):

```python
def save(self, suffix: str = '', folder: Optional[Path] = None) -> list[Path]:
    folder = folder or Path(self.analysis.config.deconvoluted_samples_folder)
    ...
    return paths_written

def load(self, suffix: str = '', folder: Optional[Path] = None) -> None:
    folder = folder or Path(self.analysis.config.deconvoluted_samples_folder)
    ...
```

- `save()` returns the list of files written (today it returns `None`). The GUI uses this for the "saved 5 file(s)" status message and for SSE progress; the CLI ignores the return.
- A `samples: Optional[list[str]] = None` filter lets the GUI snapshot only "touched" samples without restricting the analysis roster.

**Schema version tag**: each pickled `Sample` is wrapped in a small dict at save time:

```python
{'schema_version': 1, 'sample': sample}
```

`load` unwraps it; older pickles without the wrapper are detected (the unpickled object's type is `Sample` not `dict`) and treated as `schema_version=0`. No migration logic needed today; the version field is there so future field removals can be handled cleanly.

### Backwards compatibility

- Existing `.npy` files under `Data/Analysis_Data/AA_Decon/` still load — the version-0 path covers them.
- CLI scripts calling `analysis.save()` / `analysis.load()` (no args) get the old behavior.

---

## 5) Per-sample ReSpect overrides

### Why

GUI plan §5 lets the user override ReSpect knobs (Nv, FreqEnd, SmFacLam, lamC, MaxIter, plotting) on a per-sample basis. Today [`CRSPipeline.MC_to_CRS`](src/Rheology/CRSPipeline.py#L66) hard-codes `self._cfg.as_dict()` as the only knob source.

### What changes

**`Sample.respect_overrides: dict = {}`** — new typed field on `Sample` (preferred over stashing it in `attributes` because it's user-curated and persisted).

**`CRSPipeline.MC_to_CRS(mc, ..., overrides: dict | None = None)`**:

```python
def MC_to_CRS(self, mc, return_lamC=False, overrides: dict | None = None):
    par = self._cfg.as_dict()
    if overrides:
        par.update(overrides)
    s, Hc, _G0, lamC = getContSpec(par, mc.omega, mc.G_prime, mc.G_double_prime)
    ...
```

**`calculate_CRS_all_samples`** ([line 81](src/Rheology/CRSPipeline.py#L81)) reads `sample.respect_overrides` and forwards it per-specimen:

```python
for sample in samples:
    overrides = sample.respect_overrides or None
    for specimen in sample.specimens:
        specimen.crs_data, specimen.lamC = self.MC_to_CRS(
            specimen.master_curve, return_lamC=True, overrides=overrides,
        )
```

### Backwards compatibility

- Default `respect_overrides = {}` → behavior identical to today.
- `.npy` snapshots pickle the new field; loading an old `.npy` gives a `Sample` with `respect_overrides = {}` (dataclass default).

---

## 6) Cleanup of removed coupling

These follow from §3 above and aren't separate work, but worth listing so nothing gets missed:

- `RheologyAnalysis.par` shim ([Analysis_base_class.py:127](src/Common/Analysis_base_class.py#L127)) stays until `workloads.py` and `main_fit.py` migrate to typed `FitOptions`. Already a known follow-up.
- `RheologyConfig.extras` catch-all stays for the same reason.
- The `parent.MC_to_CRS` call from the plotter is removed by making `CRS_to_MC` / `MC_to_CRS` callable as module functions, not just methods on `CRSPipeline` (the static `CRS_to_MC` already is — `MC_to_CRS` becomes a plain function with the same signature, plus an `overrides=` kwarg per §5).

---

## What stays out of scope

- **Reading raw input files (RheoWin / RepTate / TAInstruments)** — the table-driven [`DataImporter`](src/Common/data_import.py) is unchanged. The GUI just calls `import_MC()` / `import_raw_data()` as today.
- **Fitting engine** ([`MCCRSFitting`](src/Rheology/MCCRSFitting.py)) — unchanged. The pre-existing mask-init wart at [GUI/app.py:322-326](src/GUI/app.py#L322-L326) should eventually move into `MCCRSFitting` proper (it's an engine bug, not a GUI bug), but that's a separate follow-up.
- **DSC submodule** — broken pre-existing import (per CLAUDE.md); not touched.
- **`pyKWW` / `pyLP2R`** compiled extensions — not touched.

---

## Suggested order

Same phasing as GUI_plan.md Phase A, plus per-feature dependencies:

1. **Roster + dataclass changes (§1)** first — everything else assumes `Sample.extras` and `Sample.properties` exist.
2. **Path anchoring (§2)** — independent; do alongside §1.
3. **Persistence folder argument (§4)** — independent; needed before GUI session save lands.
4. **CRSPipeline overrides (§5)** — independent; needed before ReSpect widget lands.
5. **Plotter / exporter decoupling (§3)** — last in this list because it's the biggest mechanical refactor and the GUI works without it (just renders less rich plots). Defer until §3 of GUI_plan.md actually needs it.

Each step keeps every CLI entry point working — no flag day.
