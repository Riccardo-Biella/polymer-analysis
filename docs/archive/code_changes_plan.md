# Code changes plan — `poly_package`

This plan gives the procedure to make the package in [Polymer analysis package.md](Polymer%20analysis%20package.md).
In this plan, "the design doc" is that file. "§N" is a section of the design doc.

This plan uses ASD-STE100 (Simplified Technical English).

- Date: 2026-10-12.
- Start point: branch `laptop`, commit `d9442eb`, plus the changes that were not committed.
- Status: Phases 0, 1, 2, 3, E (extension API), 4.1 (DSC), T (sample project and tests) and 5 (first use) are complete, except the first-use test with a colleague (5.6) and the cleanup of the data folders (5.7). Phase 4.2 (PCA) is next. See the status column in each phase.
- Branches: `pkg/phase-0` (cleanup), `pkg/phase-1` (core and plots), `pkg/phase-2` (fits), `pkg/phase-ext` (extension API), `pkg/phase-4` (DSC, PCA), `pkg/sample-tests` (sample project and tests). The tag `rheo-paper-v1` is on the freeze commit.

Items with the mark **[Q#]** are not decided. Section 11 gives each question and its temporary default.

---

## 0. Decisions

| Topic | Decision |
|---|---|
| Plan depth | Give the full procedure for all phases (0 to 5). |
| Repository | Change this repository. Keep the git history. Move the old code to `legacy/`. |
| Package name | `poly_package`. |
| Sheets | Read `project.xlsx` or a `project/` folder with CSV files. If the two are present, stop with an error. |
| TTS | Use RepTate for the shift. Shift in the package is out of scope. |
| GUI | Out of scope. `src/GUI/` goes to `legacy/` with the other old code. |
| DSC and other techniques | Subpackages of the same package. |
| Trash retention | 30 days (`trash_days` in `project.yaml`). |
| Freeze | Commit all the current changes. Then make the tag `rheo-paper-v1`. |
| Legacy bugs | Do not repair bugs in the legacy code. Keep the legacy code as it is. |
| Reference outputs | Do not record outputs of the legacy code as test references. The legacy outputs can have errors. |
| Numerical tests | The user defines the test inputs and the expected outputs. This occurs after some code operates. |

### Out of scope

Do not do these tasks. The user must ask for them first.

- Shift for TTS in the package.
- A GUI or a viewer.
- TGA, PALS or other techniques. The sheet accepts these technique names, but no step uses them.
- Parallel runs in the runner. The runner runs one item at a time. It has a progress hook.
- Changes to the mathematics of ReSpect, the fit engine, `pyLP2R` or `pyKWW`. Move and disconnect these parts only.
- Repairs to the DSC code in `legacy/`. Phase 4 ports DSC to the package.
- A new name for the repository folder or the GitHub repository.

---

## 1. Repository layout at the end

```
Rheology_library/                       ← repository root (name does not change)
├── pyproject.toml                      ← package data, dependencies, console script
├── README.md                           ← Phase 5: quick start
├── CLAUDE.md                           ← new text for the new layout (AGENTS.md is removed)
├── code_changes_plan.md                ← this file
├── src/poly_package/
│   ├── __init__.py                     ← Project, analysis_steps, __version__
│   ├── api.py                          ← Phase E: the public API for plugins
│   ├── fitting/                        ← Phase E: Model, FitVariable, fit_models, least_squares, ModelFit
│   ├── plugins/                        ← Phase E: the plugin folder (rheology/, dsc/, user plugins)
│   ├── core/
│   │   ├── project.py                  ← Project: settings, sheets, check, run, status, results
│   │   ├── settings.py                 ← project.yaml schema and loader
│   │   ├── sheets.py                   ← xlsx/csv readers; tables of materials, measurements, figure sets
│   │   ├── check.py                    ← Issue, CheckReport, all checks of sheets and files
│   │   ├── data.py                     ← CurveSet, MasterCurve, CRSData, RawData, TTSShiftFactors, TRamp, DSCData
│   │   ├── result_types.py             ← Result base class; pack / unpack; ScalarResult
│   │   ├── analysis_steps.py           ← @analysis_step decorator, AnalysisStep, registry, list(), help()
│   │   ├── params.py                   ← parameter resolution with the source of each value
│   │   ├── fingerprint.py              ← hashes; cache of raw-file hashes
│   │   ├── record.py                   ← Record dataclass; YAML read and write; schema_version
│   │   ├── store.py                    ← paths, safe write, load, trash, _index.csv, AA_README.md
│   │   ├── runner.py                   ← the runner, RunReport, runs.jsonl
│   │   ├── average.py                  ← the average step and the history of parameters
│   │   ├── tables.py                   ← results(), status(), versions(), history()
│   │   └── errors.py                   ← user errors with sheet and row data
│   ├── io/
│   │   ├── readers.py                  ← file readers from Common/data_import.py; cleaning in memory
│   │   └── export.py                   ← CSV and Origin export with a history header
│   ├── rheology/                       ← Phase E: now plugins/rheology/ (with data.py, readers.py, plots.py)
│   │   ├── result_types.py             ← MCResult, CRSResult, RawResult, SplitResult, FitResult, FitAverage
│   │   ├── import_steps.py             ← rheology.import_mc, rheology.import_raw, rheology.split_by_T
│   │   ├── crs.py                      ← rheology.crs (ReSpect), crs_to_mc
│   │   ├── respect/                    ← ReSpect.py and ReSpect_common.py
│   │   ├── fitting/                    ← engine.py, estimate.py, fit_step.py, lp2r_step.py (Phase 2)
│   │   ├── models/                     ← BaseModel, Maxwell, KWW, HN, LP2R, pyKWW.pyd, pyLP2R.pyd
│   │   ├── wlf.py, vgp.py, terminal.py ← Phase 2
│   ├── dsc/                            ← Phase 4 (Phase E: plugins/dsc/ with dsc.import)
│   ├── datadriven/                     ← Phase 4
│   ├── plotting/                       ← Phase 3
│   ├── migrate/                        ← one-time converters (remove after Phase 4)
│   └── cli.py                          ← Phase 5
├── templates/                          ← project.xlsx, project.yaml, notebooks/
├── examples/latex/                     ← Phase 2: the latex protocols as an example
├── native/                             ← C/C++ sources: pyKWW/, pyLP2R/, LP2R_Original/
├── tests/
│   ├── core/                           ← tests of the package mechanism
│   └── native/                         ← the pyLP2R ↔ LP2R.exe tests
├── docs/
│   ├── nomenclature.md                 ← the terms of the package
│   └── archive/                        ← GUI_plan.md, RheologyAnalysis_changes.md
└── legacy/
    ├── src/                            ← all of the old src/ tree, with no changes
    └── notebooks/                      ← rheo_analysis, rheo_fitting, PCA, PCA copy, PCA_DSC
```

Keep all of the old `src/` in `legacy/src/`. The `.npy` dumps contain pickles of `Common.data_class.Sample`. The converter can read these pickles only if the old module names do not change.

---

## 2. Rules for all phases

- **Python.** Use Python 3.13 in the `Rheology` conda environment. The `.pyd` files agree with this version.
- **New dependencies.** `openpyxl` and `pyyaml` are now installed in the environment. Before Phase 1, the environment did not have them.
- **Paths.** Do not use the current working directory. Get all paths from the `Project` root or from `project.yaml`.
- **State.** Do not keep project data in module variables or class variables.
- **Output.** Analysis functions do not print. The runner sends events to a `progress` callback.
- **Errors.** A user error is a subclass of `UserError`. The message gives the measurement or material, the sheet, the Excel row and the correction.
- **Documentation.** Write all documentation in ASD-STE100. This includes docstrings and `AA_README.md` files.
- **Tests.** Phase 1 adds tests for the package mechanism only (sheets, store, runner). The user defines the numerical tests later.
- **Commits.** Make one commit for each task or small group of tasks. Use one branch for each phase (`pkg/phase-0`, `pkg/phase-1`, …). Do not push without approval from the user.

---

## 3. Phase 0 — Freeze and clean

Result: a tag that contains the state used for the paper, and a repository that contains only code.

| Task | Status |
|---|---|
| 0.1 Freeze commit and tag | done |
| 0.2 Cleanup triage | done |
| 0.3 Stop tracking data and results | done |

### 0.1 Freeze commit and tag

1. Put back the two documents that the working tree deletes. Put them in `docs/archive/`.
2. Add all the changes and the files that git does not track. Do not add `__pycache__/` or `*:Zone.Identifier`.
3. Commit with the message `Freeze: state used for the rheology paper`.
4. Make the annotated tag `rheo-paper-v1`.

### 0.2 Cleanup triage (§12)

| Item | Action |
|---|---|
| `main.py`: `from re import I` | Remove the line. |
| `main_fit.py`: the block in a `"""` string (old lines 216–304) | Remove the block. |
| `AGENTS.md` | Remove it. `CLAUDE.md` stays. |
| `CLAUDE.md`: the note "DSC is broken" | Correct the note. Phase 1 writes a new `CLAUDE.md`. |
| `ReSpect.py:Zone.Identifier`, `__pycache__/` | Remove from the disk. |
| `image.png` (part of a screenshot) | Keep it **[Q1]**. |
| Roster `WB100_44_DSC` | Add the comma: `WB100-44-3, WB100-44-7`. |
| Roster `WB100_44` | Remove `_lamFac0_01` from the excluded list. It is a file suffix. |
| Roster `WB200_44_DSC` | Change the excluded run `WB100-44-1` to `WB200-44-1`. The file `DSC/RawData/WB200-44-1.txt` exists. |
| Roster `FF_94A` | Do not change it. No `FF-94A` raw file is on U:, so the typo is not confirmed **[Q2]**. |
| Roster rows `WB100-44-trial`, `samples_to_split`, `PMMA_MEK` | Remove the rows. |
| `.gitignore` | Add `/Data/`, `/Results/`, `Thumbs.db`, `.ipynb_checkpoints/`. |

### 0.3 Stop tracking data and results

1. Run `git rm -r --cached Data Results`. The files stay on the disk. The tag keeps a copy.
2. `Data/Analysis_Data/MC_RepTate` (repository) and `…/Data/Rheology/Analysis_Data/MC_RepTate` (U:) are different. Eight files have different contents. Each folder has files that the other folder does not have. The data root for the paper project is not decided **[Q3]**.

---

## 4. Phase 1 — Core

Result: the runner runs `rheology.import_mc`, `rheology.crs` and `rheology.average` on the paper project. The user then defines the numerical tests.

| Task | Status |
|---|---|
| 1.0 Template notebooks | done (first version) |
| 1.1 New repository structure | done |
| 1.2 – 1.13 Core modules | done |
| 1.14 First steps | done |
| 1.15 Converters | done |
| 1.16 Paper project | done (local folder, see [Q8]) |
| 1.17 Tests of the mechanism | done |
| 1.18 Documentation | done |

### 1.0 Template notebooks

1. Write `templates/notebooks/01_project_check.ipynb` and `02_rheology_mc_crs.ipynb`.
2. Use the API that this plan specifies.
3. Before the API is final, a colleague reads the notebooks **[Q4]**. This does not stop the work on the code.

### 1.1 New repository structure

1. Move `src` to `legacy/src` with `git mv`.
2. Move the notebooks `rheo_analysis`, `rheo_fitting`, `PCA`, `PCA copy` and `PCA_DSC` to `legacy/notebooks/`.
3. Move the native sources to `native/`: `pyKWW`, `pyLP2R` and `LP2R_Original`. Change the paths in `tests/BUILD.md`.
4. Copy `pyLP2R.pyd` and `pyKWW.pyd` to `src/poly_package/rheology/models/`. The legacy code keeps its copies.
5. Move the pyLP2R tests to `tests/native/`. Mark them `native`. Change the paths in `conftest.py`.
6. Add `pyproject.toml`:
   - name `poly_package`, Python 3.13 or higher;
   - dependencies: numpy, scipy, pandas, openpyxl, pyyaml, matplotlib, scikit-learn;
   - package data: `*.pyd`;
   - pytest settings and the markers `slow`, `native`.
7. Install the package with `pip install -e .` in the `Rheology` environment.
8. Add `legacy/README.md`. It tells how to run the old code and that nobody maintains it.

### 1.2 `core/data.py`

1. Copy `CurveSet`, `RawData`, `MasterCurve`, `CRSData`, `TTSShiftFactors`, `TRamp` and `DSCData` from the legacy code. Do not change their behavior.
2. Do not copy `Sample`, `Specimen`, `ModelOut` and `WLFParams`. Sheets, records and result types replace them.
3. Add `to_arrays(prefix)` and `from_arrays(arrays, prefix)` to `CurveSet`. With these methods, all curve sets go into `.npz` files without pickle.

### 1.3 `core/result_types.py`

- `Result` is the base class. It has `pack() -> (arrays, scalars)`, `unpack(arrays, scalars)` and an optional `average(members, log=False)`.
- `ScalarResult` is also in this file, because all techniques can use it.
- The result types of one technique are in `<technique>/result_types.py`. Phase 1 types: `MCResult(mc, shift)`, `CRSResult(crs, lamC)`, `RawResult(sweeps)`.
- Arrays go into the `.npz` file. Scalars go into `outputs:` in the record.
- Load `.npz` files with `allow_pickle=False`.

### 1.4 `core/settings.py`

- `ProjectSettings` reads `project.yaml`.
- Fields: `data_root`, one block for each technique (file templates and formats), `plot_style`, `trash_days`, `params` (saved parameter sets).
- `data_root` can be absolute or relative to the project root.
- An unknown key causes an error. The error gives the valid keys.

### 1.5 `core/sheets.py`

- Read `project.xlsx` with `pandas.read_excel(dtype=str)`, or read `project/*.csv`.
- `materials`: `id` and `label` are necessary. `aliases` is optional. All other columns are properties. A header `name [unit]` gives the unit.
- `measurements`: `id`, `material`, `technique`, `file` and `active` are necessary. `source_name` and `notes` are optional. A column `<action>.<param>` (for example `crs.FreqEnd`) is a parameter for one measurement. A column with a file key (for example `mc_file`) replaces the template for one measurement.
- `figure_sets`: `figure`, `material`, `x_value`, `legend_label`, `order`. Phase 3 uses it.
- The `file` column and the templates in `project.yaml` give the file paths. The templates accept `{id}`, `{source_name}` and `{material}`.
- `active` accepts TRUE, FALSE, 1, 0, yes and no.

### 1.6 `core/check.py`

`Project.check()` gives a `CheckReport`. Each `Issue` has a level, a sheet, a row, an id and a message. The checks are:

- a file that does not exist;
- a material that has no active measurement;
- a measurement with an unknown material;
- an id that occurs two times, or an id that is not safe for a file name;
- an unknown technique;
- an unknown `<action>.<param>` column;
- an unknown file key column;
- records that have no measurement or material in the sheet (orphans).

Phase 5 adds the check for data files that no measurement uses.

### 1.7 `core/analysis_steps.py`

```python
@analysis_step("rheology.crs", code_version=1,
               inputs={"mc": "rheology.import_mc"},
               output=CRSResult, one_result_per="measurement")
def crs(mc: MCResult, *, ns=..., FreqEnd=..., lamC=0.0, SmFacLam=0.0) -> CRSResult: ...
```

- The keyword-only arguments of the function are the parameters. Their default values are the code defaults.
- The docstring is the help text. It is also the text of `AA_README.md`.
- An import step declares `inputs={"path": DataFile("mc_file")}`. It receives the path of the file.
- `one_result_per` is `"measurement"` or `"material"`. Phase 4 adds `"group"`.
- `poly_package.analysis_steps.list()` gives a table of all steps. `analysis_steps.help(name)` shows the parameters and the docstring.

### 1.8 `core/params.py`

The order of the sources is: `default`, `project.yaml`, `set:<name>`, `notebook`, `sheet`, `override`. A later source replaces an earlier source.

- `project.yaml`: a key in the technique block with the name of a parameter (for example `mc_format`).
- Material properties are inputs (`MaterialProperty`), not parameters (task 2.11).
- A value that the step calculates from the data (for example `p0`) is not a source. The step function calculates it (task 2.11).
- Each value keeps its source. The record shows the source.
- An unknown parameter name causes an error. The error gives the nearest valid name.
- Values become plain Python types (lists, floats, strings). Then YAML and the fingerprint use the same values.

### 1.9 `core/fingerprint.py`

- The fingerprint is 16 hex characters of SHA-1. The input is a canonical JSON of the step, `code_version`, the parameter values and the input fingerprints.
- The fingerprint does not include the package version.
- `file_hash(path)` is the SHA-1 of the file. A cache in `analysis/.filehash_cache.json` keeps hashes by path, size and modification time.

### 1.10 `core/record.py` and `core/store.py`

- `Record` agrees with the YAML in §3. It also has `schema_version: 1`.
- Path: `analysis/<technique>/<action>/<id>__<version>.yaml` and `.npz`.
- **Change from the design doc.** The path for an average is `analysis/<technique>/average/<action>/<material>__<version>`. With the path in the design doc, the averages of `crs` and of `fit` for one material have the same name.
- Write each file to a temporary file. Then rename it. Write the `.npz` first and the `.yaml` last.
- A failed record has `status: failed` and no `.npz`.
- When a new result replaces an old result, move the old files to `analysis/_trash/<date>/`.
- `rebuild_index()` writes `_index.csv`. `write_readme()` writes `AA_README.md`.
- `drop_version()` stops if a record uses the version as an input. `force=True` ignores this.
- `empty_trash(older_than_days)` and `clean_orphans()` are available.

### 1.11 `core/runner.py`

`Project.run(step, *, version="main", params=None, overrides=None, on=None, only=None, force=False, allow_mixed=False, progress=None, **kwargs) -> RunReport`

For each target (an active measurement or a material):

1. Find the input records. `on={"mc": "paper"}` selects a different version. If an input is missing or failed, record an error for this target. Do not run the upstream step **[Q5]**.
2. Resolve the parameters. Calculate the fingerprint.
3. If a record with the same fingerprint and `status: ok` exists, skip the target. `force=True` stops the skip.
4. Run the function. If it is successful, write the `.npz` and the record. If it fails, write a failed record with the error message.
5. Send events to `progress`.

After the loop:

- write `_index.csv` again;
- add one line to `analysis/runs.jsonl`;
- return a `RunReport` (counts and a table of targets).

### 1.12 `core/average.py`

- `rheology.average` has `one_result_per="material"`. Its parameter `of` gives the step to average. Its version comes from `on`.
- Members are the active measurements with an `ok` record.
- `excluded` contains the inactive measurements (with their `notes`) and the failed measurements.
- All members must have the same parameter values. Values from the sheet or from `overrides` are not compared. If the values are different, the step stops. `allow_mixed=True` ignores this and records the differences.
- `history` contains the parameters of all upstream steps.
- For curves: interpolate on a common log grid (100 points), then calculate the mean and the standard deviation. `log=True` uses the log10 values.
- **Changes from the legacy averages:**
    - The grid covers only the overlap of the member ranges. The legacy grid covered the union, and `np.interp` kept the end values constant outside a member range.
    - Interpolation is in log10(x) and, for positive values, in log10(y). The legacy interpolation was linear.
    - The standard deviation uses ddof=1. The legacy code used ddof=0.
- The fingerprint contains the sorted fingerprints of the members.
- `proj.average(step)` runs the average step and returns a dictionary of results.

### 1.13 `core/tables.py`

- `proj.status(step=None, version="main")`: a table of measurements and steps. Values: ok, failed, out of date, missing.
- `proj.results(step, material=None, version=None)`: one row for each record. Parameters are columns.
- `proj.versions()`, `proj.history()`, `proj.load(step, id, version)`, `result.describe()`.
- A record is out of date if an input fingerprint changed, a raw file changed, or the `code_version` increased.

### 1.14 First steps

| Step | Origin | Notes |
|---|---|---|
| `rheology.import_mc` | readers `reptate.mc`, `rheowin.mc`, `reptate.tts_shift_factors` | Gives `MCResult`. If the `ttsf_file` is missing, `shift` is empty and a warning occurs. |
| `rheology.import_raw` | readers `rheowin.rawdata`, `tainstruments.rawdata` | For `split_by_T` and later vGP plots. |
| `rheology.split_by_T` | `split_raw_data_for_TTS` | Writes one RepTate `.osc` file for each temperature into `analysis/rheology/split_by_T/<id>__<version>/`. Replaces `split_RawData.py`. |
| `rheology.crs` | `mc_to_crs`, `getContSpec` | Makes the ReSpect parameter dictionary from the arguments. Code defaults are from `analysis_parameters.dat` (`ns=110`, `FreqEnd=3`) **[Q6]**. Records `lamC`. |
| `rheology.average` | `RheologyAverager` | See 1.12. |

- `io/readers.py` contains the reader table. The RheoWin cleaning and the DSC split occur in memory. The readers do not write files.
- `rheology/respect/` contains copies of `ReSpect.py` and `ReSpect_common.py`. Only the import line changed.
- The `file` column of the measurements sheet gives the file key `raw_file`. Other file keys come from templates or from their own columns.
- `crs_to_mc` uses a vector form of the same integrals. The mathematics did not change.

### 1.15 Converters (`poly_package/migrate/`)

1. `roster_to_sheets`: reads `sample_list.dat`, `lp2r_mwd.yaml` and the `RENAME` dictionary. Writes `project.xlsx`.
   - It merges the roster rows of one material (`WB100_44`, `WB100_44_DSC`, `TA_WB100_44` → `WB100-44`).
   - Material ids use dashes.
   - `label` comes from `RENAME` or from `label=` in the roster.
   - `Mw [g/mol]` and `PDI` come from `lp2r_mwd.yaml`.
   - Excluded runs get `active = FALSE` and the note "excluded in legacy roster".
   - Id collisions **[Q7]**: rheology ids do not change. DSC ids get `-DSC`. TA rheology ids get `-TA`. `source_name` keeps the original name.
   - Properties come from `lp2r_mwd.yaml` first (values of the paper table), then from the notebooks `PCA copy`, `PCA` and `PCA_DSC`. The converter writes each conflict into `conversion_report.md` **[Q13]**.
   - TA rheology rows get `file` in `RawData_TA/`, `mc_file` in `MC_RepTate_TA/` and the column `import_raw.raw_format = TAInstruments`.
   - `figure_sets` gets the rows of `SWEEPS` and `KWW_SWEEPS`, with the extra columns `x_label` and `x_scale`.
2. `dumps.convert_paper_final`: reads the `*paper_final.npy` dumps with `legacy/src` on `sys.path`. Writes `rheology.import_mc` and `rheology.crs` records with the version `paper`.
   - It infers `ns` (number of λ points) and `FreqEnd` (from λ_min · ω_max). The source of these values is `inferred (legacy dump)`. The other ReSpect parameters get `unknown (legacy dump)`.
   - The `KWW` and `pyLP2R` dumps are for Phase 2. Phase 2 adds their conversion.
3. `python -m poly_package.migrate.make_paper_project <folder>` runs 1 and 2 and writes `project.yaml`.

### 1.16 Paper project

- The project folder is `C:/…/Rheo_PCA_paper/` **[Q8]**. Move it later if necessary.
- `data_root` is the folder that contains `Analysis_Data`. All paths in the project are relative to it.
    - Local copy (now): `C:/…/Rheology_library/Data`.
    - U: drive: `U:/…/Research/Data/Rheology`. `project.yaml` contains this line as a comment.
- The local `MC_RepTate` and the U: copy are different **[Q3]**.
- Result of the first run (2026-10-12):
    - 49 materials, 172 measurements, 51 specimens converted from the `paper_final` dumps.
    - All dumps give `ns=110` and `FreqEnd=3`.
    - `proj.check()`: 50 errors. 49 are rheology runs without a master-curve file on U: **[Q14]**. 1 is the duplicate id `FF-93A-3` **[Q2]**.
    - `rheology.import_mc`: 67 master curves read.
    - `rheology.crs` with the code defaults on `D-298-1` and `WB100-44-newBatch-1`: the same lamC and the same H as the `paper_final` dumps. This is a smoke check, not a test.

### 1.17 Tests of the mechanism

`tests/core/` tests these parts with small projects in a temporary folder:

- sheets (xlsx and csv, wrong rows);
- check (each type of issue);
- params (each source, the recorded source);
- fingerprint (same input gives same output);
- store (safe write, trash, index);
- runner (skip, run again, failed target, out of date, `only`, `on`);
- average (members, excluded, different parameters).

These tests use simple steps that the test file registers. They do not test numerical results of rheology. The user defines those tests **[Q9]**.

Status: 27 tests pass. The native tests run from `tests/native/`: 6 pass, 1 fails (`beta_G_low`), 1 is skipped. The move did not change `pyLP2R.pyd` or `LP2R.exe`. Thus the failure is probably older than the move.

### 1.18 Documentation

- Write a new `CLAUDE.md` for the new layout. Use ASD-STE100.
- Write the docstrings of the core modules in ASD-STE100.
- Keep the changes from the design doc in this plan only **[Q10]**.

---

## 5. Phase 2 — Rheology fits

Result: the fit steps operate. The user defines the numerical tests for the fits.

The user started Phase 2 after Phase 3 (2026-10-14).

| Task | Status |
|---|---|
| 2.1 Models | done |
| 2.2 Fit engine | done |
| 2.3 Start values and bounds from the data | done |
| 2.4 Steps (`fit`, `lp2r`, `vgp_plateau`, `terminal_slopes`, `wlf`) | done |
| 2.5 Tables (`proj.table`) | done |
| 2.6 Fit plots (`plot_fit`, `plot_wlf`, `pick_range`) | done |
| 2.7 Converter for the fit dumps | done |
| 2.8 Latex example and notebook 03 | done |
| 2.9 Tests of the mechanism | done |
| 2.10 Names ([docs/nomenclature.md](docs/nomenclature.md)) | done |
| 2.11 Fewer parameter sources | done |
| Export to CSV / Origin (`io/export.py`) | not done: use `proj.table(...).to_csv(...)` for now |

### 2.1 Models (`rheology/models/`)

- `base.py`: `BaseModel`, the registry `MODELS`, `get_model`, `param_labels`.
- `rheo_models.py`: `MaxwellElement`, `KWW`, `HN`, `LP2R`. The mathematics did not change.
- Each model has `PARAM_NAMES`, `UNITS` and `LIMITS` (physical limits only).
- The legacy default bounds (tuned on latexes) are removed.
- `KWW` beta has the limit 0.15 to 1: `pyKWW` cannot integrate for beta < 0.15.
- `LP2R` receives the molecular-weight distribution in its constructor. It does not read `lp2r_mwd.yaml`.
- `param_labels(["KWW", "KWW"])` gives `KWW1.A`, `KWW1.tau`, … A single model has no number (`KWW.tau`).

### 2.2 Fit engine (`fitting/engine.py`)

`FitEngine(mc, crs, crs_fn=..., compute_crs=True)` is the legacy `MCCRSFitting` without `parent` and `specimen`.
The objective function, the crop logic and the weights did not change.

Corrections of legacy errors (the user must know them):

- **p0 changed during the fit.** Each legacy model received a view of `p0`. The optimizer wrote into it.
  Thus the legacy `p0` (and the "init" curves) in the dumps are equal to `p_fit`. Now each model gets a copy.
- **CRS models with target MC.** The legacy engine called `recrop_MC` without a mask when `crop_MC` was off.
  Each evaluation failed and returned `inf`. Now the engine calculates on the fit grid.
- **Global lamC.** `crs_fn` uses the ReSpect parameters of the input CRS record and a fixed lamC.
  No global setting changes.

Additions: `seed` (scipy `rng`) for basin hopping; `compute_crs=False` skips the CRS of the model curves (ReSpect is slow).

### 2.3 Start values and bounds (`fitting/estimate.py`)

- `crs_features(crs, n, window)`: the peaks of ln H (most prominent first), then shoulders (maxima of the negative curvature). The window is the reliable λ window.
- `p0_from_crs`: `KWW` → A = area of the part, tau = λ of the feature, beta = 0.5. `MaxwellElement` → A = H, tau, sigma = width / 4.
- `bounds_from_window`: A from 1e-6 · max G′ to 10 · max G′; tau from 1/(10 ω_max) to 10/ω_min; beta 0.15 to 1; sigma 0.05 to 5.
- For `HN` and `LP2R` there is no estimate of p0.
- Test on the paper data: the estimates agree approximately with the legacy start values.

### 2.4 Steps

| Step | Inputs | Notes |
|---|---|---|
| `rheology.fit` | `mc`, `crs` | `model` is necessary. `p0` and `bounds` are estimated if not given (outputs `p0_from`, `bounds_from`). `sort_by="tau"` puts equal components in order. |
| `rheology.lp2r` | `mc`, `crs`, `Mw`, `PDI` (material properties), `glass` (`rheology.fit@glass`), `plateau` (optional) | `M_kuhn` is a parameter. GN0 from the plateau, M_e = ρRT0/GN0 (outputs `GN0_from`, `M_e_from`). `tau_e` is necessary (no reliable estimate: the high-frequency crossover gives approximately 1e-2 s, the legacy fits approximately 1e-5 s). Bounds: start value ÷ and × `bounds_factor` (tau: factor²). |
| `rheology.vgp_plateau` | `mc`, `Mw` (material property, optional) | G_N0, Me_app, Ne. |
| `rheology.terminal_slopes` | `mc` | `omega_range` is necessary. |
| `rheology.wlf` | `mc` | ln aT, as in the legacy code (C1 in ln units). Adds dC1 and dC2. |

Runner changes for these steps:

- `Upstream(step, version, required)`: an input with a default version (`"rheology.fit@glass"`) or an optional input.
- `ctx.input_params`: the parameter values of the input records (for the ReSpect parameters).
- (Replaced by task 2.11: the steps estimate their start values in the step function.)

Durations on the paper data: 3-KWW fit approximately 100 s (Nelder-Mead, no CRS of the model curves). LP2R approximately 0.5 s for each evaluation.

The default `max_iterations` of `rheology.fit` is 1e5 (as in all legacy workloads). The legacy `.dat` value 1e7 is not used: a glass fit of D-298-2 did not converge and used 1e7 evaluations (2.5 hours).

### 2.5 Tables

`proj.table(step, version, per="measurement" | "material")`:

- fit parameters with labels, r2_G, r2_H, or the values of a small analysis;
- `per="material"`: `<name>_mean`, `<name>_std` (ddof=1), `n` (active measurements only);
- `attrs["poly_sources"]` for `plot_sweep` and `save_fig`.

### 2.6 Fit plots

- `plot_fit(fit, source=record)`: data, model, components (one color each); H(λ) if present.
- `plot_wlf(items)`: ln aT and the WLF curve for each run.
- `pick_range(mc)`: two clicks give an ω range (interactive backends only).

### 2.7 Converter for the fit dumps

`python -m poly_package.migrate.make_paper_project <project> --fits-only`:

| Dump | Step and version |
|---|---|
| `<sample>KWW.npy` | `rheology.fit@paper-KWW` |
| `<sample>pyLP2R_KWW_component_MC.npy` | `rheology.fit@paper-glass` |
| `<sample>pyLP2R.npy` | `rheology.lp2r@paper` |

The source of `p0` in these records is "legacy dump (… p0 equals p_fit)".

### 2.8 Latex example and notebook 03

- `examples/latex/params.yaml`: the sets `latex-KWW-3`, `latex-KWW-2`, `latex-glass`, `latex-LP2R` (values of `workloads.py`).
- `examples/latex/README.md`: how to use the sets and the staged LP2R procedure.
- `templates/notebooks/03_rheology_fits.ipynb`: fit, plateau, staged LP2R, tables, sweep, WLF, terminal slopes.
- `project.yaml` now reads `1e5` as a number. (PyYAML needs `1e+5`.)

### 2.9 Tests

`tests/core/test_fitting.py` uses synthetic data (KWW curves from `pyKWW`, CRS with log-normal peaks):
estimates, fit with estimates, fixed values and p0, errors, Maxwell on CRS, plateau, terminal slopes, WLF,
tables, average of fits, plots and LP2R (slow). They do not use legacy outputs.

### 2.10 Names

[docs/nomenclature.md](docs/nomenclature.md) defines the terms. The names in the code changed to agree with it:

| Old name | New name |
|---|---|
| `@step`, `StepSpec`, `StepContext` | `@analysis_step`, `AnalysisStep`, `AnalysisContext` |
| module `core/steps.py`, `poly_package.steps` | `core/analysis_steps.py`, `poly_package.analysis_steps` |
| `per=` | `one_result_per=` |
| `RawFile` | `DataFile` |
| `SeriesData` | `CurveSet` |
| `resolve_measurement_inputs`, `resolve_members`, `extra["resolver"]` | `gather_inputs`, `gather_members`, `extra["gather_inputs"]` |
| `TargetResult` | `TargetOutcome` |
| `core/results.py`, `rheology/fit_results.py` | `core/result_types.py` (generic, with `ScalarResult`), `rheology/result_types.py` |
| `Result.to_store`, `Result.from_store` | `Result.pack`, `Result.unpack` |
| `Store.remove_result` | `Store.remove_record` |

The record format did not change. Old records stay valid: `outputs.type` keeps the class name, and the class names did not change.

### 2.11 Fewer parameter sources

Two parameter sources were not places where the user writes a value. They are removed:

- `estimated (…)`: the step function now calculates the missing start values (`fit`: `p0`, `bounds`; `lp2r`: `GN0`, `M_e`).
  The result keeps the values. The outputs `p0_from`, `bounds_from`, `GN0_from` and `M_e_from` give their origin.
  `@analysis_step` has no `estimate=` argument.
- `material:<property>`: a material property is now an input source, `MaterialProperty("Mw")`.
  The record keeps the value in the new optional field `properties`. The value is part of the fingerprint.
  `@analysis_step` has no `uses_properties=` argument.

The sources are now: `default`, `project.yaml`, `set:<name>`, `notebook`, `sheet`, `override`.

- `rheology.lp2r`: `Mw` and `PDI` are inputs. `M_kuhn` stays a parameter, because it is a start value of the fit (`fit_M_kuhn`).
  A column `M_kuhn` in the materials sheet is not used any more.
- `rheology.vgp_plateau`: `Mw` is an optional input.
- `rheology.fit` without `p0` for a model that has no estimate: the status is now `failed` (with a record), not `error`.
- Old records stay valid. `explain()` and the average still understand the old sources.
- The calculations did not change. The fingerprints of `fit`, `lp2r` and `vgp_plateau` change, so the next run calculates these results again.

### Findings in the legacy fits

- The glass KWW fits (`paper-glass`) stopped at the legacy bound tau = 1e-5 s. With the bound removed, the glass tau of D-298-1 is 2.6e-4 s.
- r2_H of the glass and LP2R fits is strongly negative. The model CRS does not agree with the measured CRS outside the glassy window.

---

## 6. Phase 3 — Plots

Result: the paper figures come from `project.xlsx` and one notebook.

The user started Phase 3 before Phase 2 (2026-10-13). Thus the plots of fits wait for Phase 2.

| Task | Status |
|---|---|
| 3.1 Style and save | done |
| 3.2 Selection of results (`collect`) | done |
| 3.3 Plot functions for MC, CRS, vGP, shift factors, sweeps | done |
| 3.4 Plot functions for fits and WLF | done (Phase 2) |
| 3.5 Paper notebook | done (first version) |
| 3.6 Tests | done |

### 3.1 Style and save

- `plotting/paper.mplstyle` and `plotting/notebook.mplstyle`. Apply one with `pl.use_style("paper")`, or only inside `with pl.style("paper"):`.
- The `paper` style has sizes for print at the real column width (font 8 pt). The legacy sizes (24 pt at 19.5 × 11 in) were for large figures. They do not apply.
- `figsize("single" | "double", aspect)`: 3.35 in or 7.0 in wide.
- `save_fig(fig, name, project)` (or `proj.save_fig(fig, name)`) writes `figures/<name>.pdf`, `.png` and `.yaml`. The YAML file gives the step, id, version and fingerprint of each record in the figure.
- `safe_name` removes characters that are not safe for a file name. Thus file names do not contain list text.

### 3.2 Selection of results

- `proj.collect(step, figure=… | materials=…, version=…, average_version=…, members=…, average=…)` gives one `PlotItem` for each material: the label, the member results, the average and the record sources.
- `collect` does not calculate. If an average is missing, the item has no average. Run `proj.average` first.
- `proj.figure_set(name)` gives the rows of one figure, sorted by `order`. Extra columns (for example `x_label`, `x_scale`) stay in the table.
- `proj.figure_sets()` gives the names of all figures.

### 3.3 Plot functions

All functions return a `Figure`. No function calculates a CRS or a fit.

| Function | Input | Origin | Status |
|---|---|---|---|
| `plot_mc` | `collect("rheology.import_mc")` | `plot_average_curves_overlap` (G′, G″) | done |
| `plot_crs` | `collect("rheology.crs")` | the CRS part of the same plot | done |
| `plot_mc_crs` | the two lists above | `plot_average_curves_overlap` (three panels) | done |
| `plot_vgp` | MC or raw results | `plot_vanGulp_Palmen_plot` | done |
| `plot_shift_factors` | `collect("rheology.import_mc")` | aT(T) from the `.ttsf` files | done |
| `plot_sweep` | `proj.figure_set(name)` and a table with one row for each material | the sweep plots in `replot_LP2R_figures_renamed.py` | done |
| `plot_wlf` | `rheology.wlf` records | WLF plots, `plot_TTS_SI_figures.py` | done |
| `plot_fit` | one `FitResult` | `plot_fit_results` (uses the recorded curves) | done |
| `pick_range` | one master curve | interactive range for terminal slopes | done |
| `plot_dsc`, `plot_tg`, `plot_enthalpy` | DSC results | `CC_DSC_analysis_plotter`, the `plot=True` figures of the legacy Tg and enthalpy | done (Phase 4.1, `plugins/dsc/plots.py`) |
| PCA plots | PCA results | the plot methods in `PCA.py` | Phase 4 |

- Colors: one palette color for each material (tab10, as in the legacy plots). The runs of a material use darker shades.
- Averages: a thick line and a band of ± one standard deviation. For a log average, the band is G·10^(±sd).
- `legend_loc="outside"` puts one legend below the figure. `legend_loc=None` draws no legend.
- The legends and x values come from `figure_sets`. If a value is missing, the material `label` is used.

### 3.5 Paper notebook

`templates/notebooks/05_paper_figures.ipynb`:

1. makes the missing averages (log averages);
2. makes one MC + CRS figure for each figure set;
3. makes a van Gurp-Palmen and a shift-factor figure;
4. shows a sweep plot with material properties (Phase 2 adds fit parameters);
5. shows how to make one figure with special settings.

Run on the paper project with `VERSION = "paper"`: 12 figures in approximately 3 minutes. The user examines and approves each figure.

The `paper` dumps contain no shift factors. Thus the shift-factor figure is empty for `VERSION = "paper"`. It is correct for `main`.

### 3.6 Tests

`tests/core/test_plotting.py` uses a small project with synthetic RepTate files. The tests check that:

- `collect` and `figure_set` give the correct order, labels and sources;
- each plot function draws with the `Agg` backend;
- `save_fig` writes the files and the YAML record;
- `plot_mc_crs` and `plot_sweep` stop with a clear error when the inputs do not agree.

The tests do not compare figures with reference images.

---

## 6b. Phase E — Extension API

Result: users add techniques, steps, models and readers as plugins. The core knows no technique.
`rheology` and `dsc` are plugins in the plugin folder. They use only the public API.

- Date: 2026-10-18. Branch: `pkg/phase-ext` (from `pkg/phase-2`).
- Plan: one public module `poly_package.api`, one generic fit engine, rheology and DSC as plugins.
- Procedures for plugin authors: [docs/extending.md](docs/extending.md).

| Task | Status |
|---|---|
| E.0 Commit tasks 2.10–2.11; equivalence baseline of the old fit engine | done |
| E.1 Move `rheology` into `plugins/`; rheology plots into `plugins/rheology/plots.py` | done |
| E.2 Plugin loader, registry rule, `poly_package.api`, public drawing helpers | done |
| E.3 Templates: `CurveSet` attributes, default `pack`/`unpack` of `Result`, `Result.numbers` | done |
| E.4 Average: free function `average`; one average step for all techniques | done |
| E.5 Reader registry; rheology and DSC data and readers move into their plugins | done |
| E.6 Generic fit engine (`poly_package.fitting`) | done |
| E.7 Rheology on the generic fit engine | done |
| E.8 Input type check; `AnalysisContext` without `properties` | done |
| E.9 DSC plugin skeleton (`dsc.import`) | done |
| E.10 Generic plots (`plot_curves`, `plot_model_fit`) | done |
| E.11 Documentation | done |

### Decisions of the user

- Steps stay decorated functions. The templates are `CurveSet`, `Result` and `Model`.
- The plugin folder is `src/poly_package/plugins/`. `plugins:` in `project.yaml` and a plain import also load plugins.
- `on=` selects versions only. There is no replacement of an upstream step.
- The fit engine is generic. A fit gives `fit_values` and `fit_curves`. `average` accepts the full fit or either part.
- A quantity of a model is a `FitVariable`. "Parameter" stays the term for a step setting.
- DSC: a skeleton with `dsc.import`. Phase 4 adds `dsc.tg` and `dsc.enthalpy`.

### Changes for the existing results

- No fingerprint changes: step names, parameters, code versions and model names did not change.
- All records load. Old `FitResult` and `FitAverage` records load through compatibility code.
- New `rheology.fit` and `rheology.lp2r` records have `fit_values`, `fit_curves`, `other` and `info`.
  The fitted values are in `outputs.fit_values.params`. r2_G, r2_H, `p0_from` and `bounds_from` are in `outputs.info`.
- An average of fits is a `FitResult`: mean values and mean curves. Before, it was a `FitAverage` (values only).
- An average keeps a field value when all members have the same value (for example `lamC`).
- `AnalysisContext.properties` is removed. No step used it.
- `poly_package.plotting` keeps only the generic parts. The rheology plots are in `poly_package.plugins.rheology.plots` (`rp`).

### Verification

- Equivalence of the fit engine: 7 fit cases on synthetic data (KWW on MC with the CRS of the curves, Maxwell on CRS,
  KWW on CRS through ReSpect, Maxwell on MC through `crs_to_mc`, HN, logarithmic weights with fixed values, LP2R),
  the estimates and the averages. 211 arrays are equal to the old engine (rtol 1e-12).
- The new readers give arrays identical to the old readers on the paper files (master curve, shift factors, RheoWin sweeps).
- Paper project: `proj.status()` gives the same table with the old and the new code (versions `main` and `paper`).
  All 443 records load. A KWW×3 fit and a Maxwell×2 fit on D-298-1 give the same values with the old and the new code.
- Tests: `tests/core` 60 pass (16 new in `test_extension.py`), the slow LP2R test passes.
  `tests/native`: 6 pass, 1 known failure (`beta_G_low`), as before.
- Template notebooks: all calls of `pl.`, `rp.`, `analysis_steps.` and `proj.` exist. The notebooks did not run on the paper project.
- Not checked: `dsc.import` on the paper DSC files (the files are on the U: drive).

### Findings

- **pyKWW is not always repeatable.** Sometimes pyKWW prints `numeric integration failed ... error code -6`
  (for example beta = 0.21 at ω ≈ 1e-5 rad/s). In these runs, the same KWW×3 fit on D-298-1 gave
  r2_G = 0.969, else 0.980. This occurred with the old and with the new code. The cause is in `native/pyKWW` **[Q15]**.

---

## 7. Phase 4 — DSC and PCA

Result: the PCA notebook for DSC runs with no properties typed by hand.

### 4.1 DSC

Date: 2026-10-18. Branch: `pkg/phase-4` (from `pkg/phase-ext`). The plugin `plugins/dsc/` uses only the public API (`docs/extending.md`).

| Step or part | Origin | Status |
|---|---|---|
| `dsc.import` (code version 2) | reader `tainstruments.dsc`, `clean_nan_from_data`, `cut_first_last_data`, `calculate_first_derivative` | done. Gives `DSCResult(cycles)` with dH/dT and the time. Parameters `dsc_format`, `T_cutoff`, `deriv_sigma`. |
| `dsc.tg` | `fit_glass_transition` | done. `ScalarResult`: `Tg_onset`, `Tg_inflection`, `Tg_end`. Windows `T_window`, `base_before`, `base_after` are necessary **[Q12]**. |
| `dsc.enthalpy` | `fit_peak_enthalpy` | done. `ScalarResult`: `dH`, `abs_dH`, `prominence`, `T_peak`, `heating_rate`, `detected`. `T_range` is necessary **[Q12]**. |
| `dsc.average` | `average_curves` | done (Phase E). The average of Tg and ΔH uses `ScalarResult.average`. |
| Plots | `CC_DSC_analysis_plotter` | done: `plot_dsc`, `plot_tg`, `plot_enthalpy` (`plugins/dsc/plots.py`). |
| Saved sets | the legacy defaults and the notebook `PCA_DSC` | done: `latex-import`, `latex-Tg`, `latex-surfactant-peak` in `examples/latex/params.yaml`. |
| Notebook | `PCA_DSC.ipynb` (Tg part) | done: `templates/notebooks/04_dsc_tg.ipynb`. |
| Tests | — | done: `tests/core/test_dsc.py` (10 tests, synthetic TRIOS files). |

#### Changes from the legacy code and from the Phase E skeleton

- **Reader.** The Phase E reader stopped at 76 of 231 local files. At the end of a method, TRIOS writes rows with time and empty cells.
  Now an empty cell becomes NaN, and `dsc.import` removes the row. The reader also:
    - finds the columns by name (`Time`, `Temperature`, `Heat Flow (Normalized)`) and checks their units (min, °C, mW/g);
    - reads the file as UTF-8 (the TRIOS export), else as cp1252;
    - keeps the first data row of each cycle. The legacy `skiprows=5` removed it. The cut of `T_cutoff` removes it again.
- **dH/dT.** `dsc.import` calculates dH/dT (the legacy `calculate_first_derivative`) for the plots and the averages.
  `dsc.tg` calculates its own derivative in `T_window`, as the legacy code did.
- **Heating rate.** Without `heating_rate`, `dsc.enthalpy` gets the rate from the time column. The output `heating_rate_from` gives the origin.
- **Units.** `DSCData.H` is the normalized heat flow (mW/g). Thus the legacy options `hf_units` and `sample_mass` are not ported.
- **Defaults.** No window has a default **[Q12]**. The default `min_prominence` is 0 (no threshold). The legacy value 3 mW/g is in the set `latex-surfactant-peak`.
- **Errors.** A missing cycle or a window with too few points gives a failed record. The legacy code skipped the specimen.
- **Average.** The standard deviation uses ddof=1 (as for all averages). `ScalarResult.average` now adds `<name>_n` when some values are NaN.

#### Changes in the core

- `CurveSet.average` also averages an optional field with an entry in `std_fields`, if all members have it (`dHdt`). The rheology curve sets do not change.
- `ScalarResult.average`: `<name>_n` (see above).
- **Correction in `core/average.py`.** A sheet or override value in one member caused "different parameters", because the other members compared their value with `None`.
  Now a parameter with a member-specific value in one member is not compared in any member. `tests/core/test_runner.py` has a test for it.

#### Verification

- 103 local runs (`Documents/Rheology/Analysis_Data/DSC/RawData`): the cleaning, dH/dT, Tg (set `latex-Tg`) and ΔH (set `latex-surfactant-peak`, 10 °C/min) are equal to the legacy methods, bit for bit.
- The old reader reads 155 of the 231 local files. For these files, the new reader gives the same arrays plus the first row.
- The heating rate from the time column is 10.000 to 10.014 °C/min. ΔH changes by less than 0.15 %.
- A copy of the paper project with the local DSC folder: 35 active runs, 12 materials. `dsc.import`, `dsc.tg`, `dsc.enthalpy` and the averages run in approximately 11 s.
  The mean Tg (inflection) agrees with the values typed by hand in `PCA_DSC.ipynb` (for example WB100-44: 24.7 °C and 24 °C).
- Notebook 04 runs on that copy.
- Tests: `tests/core` 70 pass (10 in `test_dsc.py`, 1 new in `test_runner.py`; the DSC test of `test_extension.py` moved to `test_dsc.py`).
  `tests/native`: 6 pass, 1 known failure (`beta_G_low`), as before.

#### Findings

- The 150 nm and 200 nm latexes (not annealed) have a peak prominence of approximately 2 mW/g. With the set `latex-surfactant-peak`, their ΔH is NaN, as in the legacy code.
- The local DSC files are not in the folder of the paper project. See **[Q16]**.

### 4.2 PCA and correlation

1. Divide `DataDriven/PCA.py` into `datadriven/pca.py` (calculation) and `plotting/pca.py` (plots).
2. The data collectors receive a list of `(label, material, curve)`. They do not use `analysis.samples`.
3. Add the target kind `one_result_per="group"`. `datadriven.pca` receives a set of records, a `name` (the record id) and the PCA parameters. The record keeps the members and their fingerprints.
4. `correlation.py` gets the properties from the materials sheet with `proj.properties([...])`.
5. Merge `PCA.ipynb` and `PCA copy.ipynb` into `templates/notebooks/06_pca.ipynb`.

### 4.3 Tests

Tests of the mechanism only. The user defines the numerical tests.

---

## 7b. Phase T — Sample project and pipeline tests

Date: 2026-10-19. Branch: `pkg/sample-tests` (from `pkg/phase-4`).

Result: a sample project with real data, and tests of the core contract:
`status()` gives "out of date" for a target exactly when the next run calculates it again.

| Task | Status |
|---|---|
| T.1 `status()` makes the call of the record again; plugin reload | done |
| T.2 Sample project `examples/sample_project/` | done (data files not committed, see [Q17]) |
| T.3 Tests `tests/pipeline/` and golden fingerprints | done |
| T.4 Documentation | done |
| T.5 Commit of the data files | done (2026-11-30): the user decided that the data can be public |

### Decisions of the user

- The fingerprint is a chain of hashes. Each result gets the hash of its step, `code_version`, parameter values and input fingerprints.
  A data file gives the SHA-1 of its content. An upstream result gives its fingerprint.
- Only `code_version` puts the code into the fingerprint. The package does not find edits of the code itself.
  Automatic hashes of the source files would calculate the results again after each small edit. This makes development slow.
- The golden fingerprints of the sample project are in the repository (`tests/pipeline/expected_fingerprints.yaml`).
- No CI.

### T.1 Status and the run call

Before T.1, `explain()` was a list of special checks. It did not agree with the runner in these cases:
a changed `project.yaml` value, saved set, code default or new sheet column (status "ok", but the run calculated again),
and a moved project (status "file missing", but the run skipped).

Now:

- `runner.plan_target(project, spec, target, call)` resolves the parameters, gathers the inputs and calculates the fingerprint.
  The runner and `status()` use it. The runner loads the upstream results only when it calculates a target.
- The parameter sources are of two kinds. `default`, `project.yaml`, the content of a saved set and `sheet` are files: `status()` reads them again.
  `notebook`, `override`, the name of the saved set and `on=` are the call: the record keeps them. The new record field `param_set` keeps the name of the saved set.
- `explain()` makes the call of the record again and compares the fingerprints. The reasons come from a comparison of each field.
- A record of a converter (`code.legacy_dump`) has no call. `explain()` compares only its code version and its inputs, as before.
- `import_path` loads a plugin file again when its SHA-1 changes. It compiles the source, not the file in `__pycache__`
  (Python examines only the size and the time in seconds of the source).
- Fingerprints did not change. All records stay valid.

Verification on the paper project: the status of the versions `paper`, `glass`, `paper-KWW` and `paper-glass` did not change.
In version `main`, 6 cells changed from "ok" to "out of date": `import_mc` and `crs` of WB150-44-1-TA and WB150-44-2-TA and two averages of WB150-44.
The records of the TA runs have paths on the U: drive. The project now uses the local `data_root`, and the TA files are not in it.
The next run would stop with "file not found", so "out of date" is correct.

### T.2 Sample project

- Materials `WB100-Mw500`, `WB150-Mw500`, `WB200-Mw400` (aliases `WB100-44`, `WB150-44`, `WB200-44`). 9 rheology runs, 6 DSC runs, 8.3 MB.
- The data files are copies of the original files, byte for byte. `.gitattributes` stops changes of the line endings.
- `pipelines.py`: `run_main` (15 runs, approximately 20 s) and `run_v2` (on the imports of `main`, approximately 12 s).
- `variants/v2/` changes `project.yaml`, both sheets and the project plugin. The README of the sample gives the expected effects.
- The saved set `sample-maxwell-2` (two Maxwell elements on the CRS) shows the chain import → CRS → fit → average.
  Its fits are not good (r2_H < 0.5 for most runs). Other settings did not give better fits. For the method of the paper, use `examples/latex/`.

### T.3 Tests

`tests/pipeline/` (marker `pipeline`, approximately 2 min). The sample project is calculated one time for each session. Each test uses a copy.

- `test_sample_project`: check, case of the file names, golden fingerprints of `main`, a second run calculates nothing.
- `test_two_versions`: the files of v2 make the expected results of `main` out of date (with the reasons); `run_v2` does not change `main`;
  golden fingerprints of `v2`; `run_main` calculates exactly the out-of-date results; with the files of `main` again, the golden fingerprints of `main` again.
- `test_edits`: a master-curve value, a `dsc` block that a saved set masks, `touch`, CSV to xlsx, `data_root` moved.

`tests/core/test_status.py` checks the same contract with the `testtech` steps (12 edits), the call values, the converted records and the plugin edits.

---

## 8. Phase 5 — First use by a new user

Date: 2026-11-30. Branch: `pkg/sample-tests`.

| Task | Status |
|---|---|
| 5.1 CLI `new-project`, `check`, `status` (and `suggest`) | done (`cli.py`, `tests/core/test_cli.py`) |
| 5.2 `proj.suggest_measurements()` | done (`core/suggest.py`, `tests/core/test_suggest.py`) |
| 5.3 Template notebooks agree with the API | done: two notebooks (`rheology.ipynb`, `dsc.ipynb`) replace 01 to 06. Both run on the sample project. |
| 5.4 Quick start in `README.md` | done |
| 5.5 Test of the error messages with incorrect sheets | done (`tests/core/test_error_messages.py`). New checks: empty material or technique, technique typing errors, text in number columns and number properties. |
| 5.6 First-use test with a colleague [Q4] | open: the user does it |
| 5.7 Data folders; remove `migrate/` | `migrate/` removed. The cleanup of the data folders is open (files on U: and in `Data/`: the user decides). |

Other changes in Phase 5: licence GPL-3.0-or-later (`LICENSE`, `pyproject.toml`), MIT notice of ReSpect,
CMake builds of `pyKWW` and `pyLP2R` without fixed paths (`tests/BUILD.md`), removal of `native/LP2R_Original`
(the tests use the program LP2R from its own repository, environment variable `LP2R_EXE`), and T.5 (the sample data goes into git).

Original procedure:

1. `cli.py`: `poly_package new-project <folder>`, `poly_package check <folder>`, `poly_package status <folder>`. `new-project` copies the templates. In `project.xlsx`, the `material` column is a list of the material ids.
2. `proj.suggest_measurements()`: finds data files, compares their names with material ids and aliases, and writes `suggested_measurements.xlsx`.
3. Make the template notebooks 01 to 06 agree with the API.
4. Write a quick start in `README.md`. It uses the sample project `examples/sample_project/` (Phase T).
5. Do a test of the error messages with incorrect sheets.
6. Give the package to a colleague **[Q4]**. Repair the problems.
7. Clean the data folders (§12): move old dumps to `_archive/`, remove `RawData_RheoWin/*_clean.txt` and `DSC/RawData/*_step*.txt`. Ask the user before you remove files on U:. Remove `poly_package/migrate/`.

---

## 9. Order and size

| Phase | Needs | Size |
|---|---|---|
| 0 | — | small |
| 1 | 0 | large |
| 2 | 1 | medium to large |
| 3 | 1 (MC, CRS, vGP plots); 2 (fit plots) | medium |
| 4 | 1 (can occur at the same time as 3) | medium |
| 5 | 1 to 4 | small to medium |

---

## 10. Risks

| Risk | Action |
|---|---|
| ReSpect does not give the same result two times (L-curve) | Measure the difference between two runs before numerical tests. |
| The parameters of the `paper_final` dumps are not known | The converter writes the source `legacy`. The user decides the parameters **[Q6]**. |
| Python does not find the `.pyd` files after `pip install -e .` | Phase 1.1 imports them as a test. |
| The pickles do not load after the move | `legacy/src` keeps the old module names. |
| The U: drive is slow or not available | Cache of file hashes. `check()` gives a clear message. Tests use temporary projects. |
| Excel holds the file open | The package only reads the file. It uses the last saved version. |

---

## 11. Questions

| # | Question | Temporary default |
|---|---|---|
| Q1 | `image.png` is a small part of a screenshot. Can I remove it? | Keep it. |
| Q2 | Is `FF-93A-3` in `FF_94A` a typo for `FF-94A-3`? No `FF-94A` raw file is on U:. The converted sheet now has the duplicate id `FF-93A-3` (rows 28 and 31). | No change. Correct the sheet by hand. |
| Q3 | `MC_RepTate` in the repository and on U: are different (8 files, plus files only in one folder). Which copy is correct? | Use the U: copy for the paper project. |
| Q4 | Which colleague reads the notebooks and does the first-use test? | User decides. |
| Q5 | Must `proj.run` run missing upstream steps? | No. It reports them. |
| Q6 | Which ReSpect parameters made `paper_final`? The dumps show `ns=110, FreqEnd=3` (inferred). The other parameters are not known. | `ns=110, FreqEnd=3`, other values from the `.dat`. |
| Q7 | Rule for ids that occur for more than one technique. | DSC `…-DSC`, TA `…-TA`, original name in `source_name`. |
| Q8 | Where must the paper project be? | `C:/…/Rheo_PCA_paper/`. |
| Q9 | Test data and example data: synthetic or real? | Answered (2026-10-19): real data of three latexes in `examples/sample_project/` (Phase T). The user defines the numerical tests. |
| Q10 | Must I change the design doc where this plan is different? | No. |
| Q11 | (Removed. The user defines the numerical tests.) | — |
| Q12 | DSC windows: code defaults (latex values) or necessary parameters? | Necessary parameters (applied in 4.1). The latex values are saved sets in `examples/latex/params.yaml`. |
| Q13 | Property conflicts: `FF-SB` Mw 42000 or 40000; `WB150-44` Mw 512000 or 518000, PDI 11.5 or 11.8. | The sheet uses the `lp2r_mwd.yaml` values. |
| Q14 | 49 active rheology runs have no master-curve file on U: (mostly old `FF-…` series, `FF-213`, `FF-215`, `D-302-2`, 2 TA runs). Set them to `active = FALSE`? | No change. `check()` reports them. |
| Q15 | pyKWW sometimes fails its numeric integration (error code -6), and a fit then gives different values (Phase E findings). Examine `native/pyKWW`? | No change. The mathematics of pyKWW needs approval. |
| Q16 | The DSC rows of the paper project have the path `../DSC/RawData/…` relative to `data_root` (correct for the U: drive). The local copy of the files is in `C:/…/Rheology/Analysis_Data/DSC/RawData`, not under the local `data_root`. Copy the files, or change the paths? | No change. `proj.check()` reports the 35 missing files when U: is not available. |
| Q17 | Can the sample data go to GitHub (rules of TU Delft and of the project)? The file headers contain the operator name, the instrument IP and a serial number. Which licence? | Answered (2026-11-30): the data can go to GitHub. Remove the line from `.git/info/exclude`. The licence of the data is open. |
