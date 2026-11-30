---
tags:
  - technique/Rheology
---
# Polymer analysis package — plan

> [!summary]
> Turn `RheologyAnalysis` into a small multi-technique package with three rules. (1) Materials and measurements are defined once, in a spreadsheet. (2) Every analysis is a plain Python function, run through one generic runner that saves each result under a version name, together with the full history of parameters that produced it. (3) Plotting reads results and never computes. Port rheology first, then DSC.
> *Revised 2026-09-30 after a pass through the `Rheology_library` repo. The original brainstorm is kept at the bottom.*

## 1. What makes the current package hard for a new user

Evidence from the repo (Sept 2026):

- **One material has many names.** The same material is `WB100_44` in the rheology roster, `WB100_44_DSC` in the DSC roster, `WB100-44` in scripts and dump files, and `WB-Mw500-Ps100-Sc40-RT` in the paper. `sample_roster.py` papers over this by treating dashes and underscores as equal.
- **Sample properties are copy-pasted in at least 6 places:**
	- the `physical_params` dicts in `PCA.ipynb` and `PCA_DSC.ipynb`, which use different key spellings (`particle size` vs `particle_size`)
	- `Mw_nominal` in `rheo_analysis.ipynb`
	- `Settings/lp2r_mwd.yaml`
	- `RENAME` and `SWEEPS` in `replot_LP2R_figures_renamed.py`
	- the legend-label lists in `main.py` and `workloads.py`

	The `label=` property in `sample_list.dat` is the only "official" copy.
- **Results are pickled `Sample` trees** (`AA_Decon/<name><suffix>.npy`). They don't record which parameters produced them. They can't be read outside this codebase, and renaming any module breaks every dump. The only provenance is the filename suffix (`paper_final`, `KWW`, `pyLP2R`, `gtest`, …).
- **Hidden state:**
	- Workloads change `analysis.par[...]` between calls.
	- The fitter overwrites the global `config.lamC` for every specimen.
	- `fit_model_to_data` re-saves *all* samples after *every* specimen.
- **The data folder isn't actually read-only.** The RheoWin importer writes `*_clean.txt` next to the raw files. The DSC importer writes `*_stepN.txt` next to the raw files.
- **cwd and path problems:**
	- Everything assumes `cwd = src/`. The notebooks start with an `os.chdir` cell, and the paper scripts hard-code `../Data/...`.
	- The path-anchoring refactor introduced a bug: fit plots are saved into `Results/` as `PicsD-298-1_fit_results_KWW.png` (missing path separator).
	- Figure filenames are Python list reprs, e.g. `['WB100-44', 'WB150-44', 'WB200-44']_average_curves_overlap.png`.
- **Every entry point means editing a script:** `main.py`, `main_fit.py`, `workloads.py`, four untracked paper scripts, and three notebooks that duplicate them.

**Worth keeping:**

- the typed series dataclasses (`CurveSet`, `MasterCurve`, `CRSData`, …)
- the table-driven importer
- the pure `mc_to_crs` / `crs_to_mc` functions
- the model classes, plus `pyKWW` / `pyLP2R`
- the `MCCRSFitting` engine
- the PCA, correlation and PLS code
- DSC Tg and enthalpy fitting
- the comment-preserving writers for the settings file and the roster

## 2. Data model (the "deceptively hard" part)

Five concepts, kept strictly separate:

| Concept | What it is | Example | Where it lives |
|---|---|---|---|
| **Material** | One formulation or condition you would name in a paper. Carries the properties. | `WB100-44`: label `WB-Mw500-Ps100-Sc40-RT`, Mw 518 kg/mol, particle size 102 nm | `materials` sheet |
| **Measurement** | One run, on one material, with one technique. Points to the raw file(s). | `WB100-44-1` (rheology), `TGA-S1` (a "Sample1" from another lab) | `measurements` sheet |
| **Step** | A named analysis function with parameters, called `<technique>.<action>`. | `rheology.crs`, `rheology.fit`, `rheology.average`, `dsc.tg` | code |
| **Version** | A name for one set of results of a step. The default is `main`. | `main`, `paper`, `try-FreqEnd3` | chosen when you run a step |
| **Result** | The output of one step, for one measurement (or one material, for averages), in one version. | CRS of `D-298-1`, version `main` | `analysis/rheology/crs/D-298-1__main.yaml` + `.npz` |

What this changes:

- `WB100_44` and `WB100_44_DSC` become one material. Technique is a column on the measurement, so "the DSC runs of WB100-44" is a filter, not a second roster row.
- Measurements can be called anything (`WB100-44-1`, `Sample1`, `Run_0042`). The only link to the material is the `material` column (§5).
- The material `id` is short, stable and never renamed. The publication name is only the `label` column. Renaming things for a paper then touches no files and no results, which makes the `RENAME` dict unnecessary.
- To exclude a bad measurement, set `active = FALSE` in the sheet and write the reason in `notes`. There's no `eliminate_specimen()` call in code.
- **Averages are per material only.** There's no physical-specimen level between material and measurement; material-level averages are enough.
- **Grouping comes last.** Steps run per measurement. Averaging is its own step (`rheology.average`) that runs on the per-measurement results. Analysis functions never need to know about samples, which gives the decoupling asked for in the Introduction.

### Nesting (Rheology → TTS → CRS → CRS fit)

Model the nesting as a chain of steps where each result records what it was made from. Don't nest the sample structures themselves.

```
raw sweeps ─► rheology.split_by_T ─► [TTS: RepTate, external for now] ─► rheology.import_mc
rheology.import_mc ─► rheology.crs (FreqEnd=2) ─► CRS
rheology.import_mc ─► rheology.fit (KWW, crop_MC=[0.9, 1e5]) ─► glass fit ─┐
rheology.import_mc ────────────────────────────────────────────────────────┴─► rheology.fit (LP2R, glass fixed)
any per-measurement result ─► rheology.average ─► one result per material (mean ± SD)
```

A step can have more than one input. For example, the staged LP2R fit takes the master curve *and* the glass-KWW result. Today that link is the hand-built `p0_tmp` dict in `workloads.py`.

Each step knows its default input (`rheology.crs` reads `rheology.import_mc`, version `main`), so a normal call needs no wiring. `on=` is only for non-default inputs.

## 3. Results: versions, records and history

### Versions

- Every result belongs to a **version**. Unless you say otherwise, it's `main`.
- Re-running a step with new parameters under the same version **replaces** the old results. The old files move to `analysis/_trash/<date>/`, so you can undo.
- Parallel versions exist only when you ask for them: `proj.run("rheology.crs", FreqEnd=3, version="try-FreqEnd3")`.
- This is the current suffix system (`paper_final`, `KWW`, `pyLP2R`), made reliable.
- **Trade-off:** switching back to old parameters recomputes them, unless you kept them as a named version. That's fine for ReSpect (seconds). Keep slow LP2R fits under a named version.

### The record

Each result is a pair of files: `<id>__<version>.yaml` (the record) and `<id>__<version>.npz` (the arrays). `<id>` is the measurement id, or the material id for averages. **The record is the only source of truth.** Everything else in `analysis/` is generated from the records.

```yaml
# analysis/rheology/crs/D-298-1__main.yaml
step: rheology.crs
version: main
measurement: D-298-1
material: D-298
inputs: {rheology.import_mc: main}
params:                                      # fully resolved, with where each value came from (§6)
  FreqEnd:  {value: 2, from: notebook}
  ns:       {value: 100, from: default}
  lamC:     {value: 0.0, from: default}
  SmFacLam: {value: 0.0, from: default}
outputs: {arrays: D-298-1__main.npz, lamC_selected: 0.013}
fingerprint: 3f9a1c2e
input_fingerprints: {rheology.import_mc: a1b2c3d4}
status: ok                                   # or: failed + error message
created: 2026-09-30T14:02:11
runtime_s: 12.4
code: {package: 0.3.0, git: d9442eb, dirty: true}
raw_files: {MC_RepTate/D-298-1.tts: sha1:9e1f…}
```

The **fingerprint** is a hash of the step, its code version, the fully resolved parameters and the inputs' fingerprints. For the import step, the input is the raw file's hash. Users never see it; it's used for two things:

- **Skip unchanged work:** if a run would produce the same fingerprint as the existing record, it's loaded, not recomputed.
- **Detect out-of-date results:** a result is **out of date** when an input's current fingerprint differs from the one recorded, when a raw file changed, or when the step's code version is newer. `proj.status()` shows this, and re-running only recomputes what's missing, failed or out of date.

Writing order: the `.npz` first, the `.yaml` last. If a run crashes midway, it leaves an `.npz` with no record, which is ignored and overwritten. A failed computation writes a record with `status: failed` and the error, and no `.npz`. It is retried on the next call.

### Averages carry their full history

The average's record **copies** the parameters of everything upstream, rather than pointing to parent records:

```yaml
# analysis/rheology/average/D-298__main.yaml
step: rheology.average
version: main
material: D-298
of: {rheology.fit: main}
members: [D-298-1, D-298-2]
excluded: {D-298-3: "slipped at 80 °C"}      # from active=FALSE + notes
history:
  rheology.import_mc: {files: [MC_RepTate/D-298-1.tts, MC_RepTate/D-298-2.tts]}
  rheology.crs:       {FreqEnd: 2, ns: 100, lamC: 0.0, SmFacLam: 0.0}
  rheology.fit:       {model: [KWW, KWW, KWW], p0: estimated (CRS peaks), weights: y, crop_MC: false}
created: 2026-10-02
```

- **Readable on its own**, even after a parent has been replaced or deleted.
- **Easy to inspect:** `avg.describe()` prints the history, and exported CSVs (for Origin) carry it as a header block.
- **No silent mixing:** averaging refuses members made with different parameters ("D-298-1 used FreqEnd=2, D-298-2 used FreqEnd=3") unless you explicitly allow it.
- **Chains carry forward:** if you later fit or run PCA on averages, their records include this history too.

### History and inspection

- Every `proj.run(...)` call appends one line to `analysis/runs.jsonl`: when, which step, parameters, version, which measurements, and how many results were computed, skipped or failed. This is the lab notebook of analysis sessions.
- Inspection, all returning tables:

```python
proj.status()                       # measurement × step grid: ok / failed / out of date / missing
proj.results(step="rheology.fit", material="WB100-44", version="paper")   # one row per record, params as columns
proj.versions()                     # every version per step: date, count, used downstream?
proj.history()                      # runs.jsonl as a table
avg.describe()                      # full parameter history of one result
```

- The code side has its own registry: `polyan.analysis_steps.list()` shows every available step with its parameters and defaults, and `polyan.analysis_steps.help("rheology.crs")` shows its documentation.

### Housekeeping

Garbage is bounded by design: at most (measurements × versions you created) results per step, and the files are small (a CRS is a few kB).

- `proj.drop_version("rheology.crs", "try-FreqEnd3")` moves a version to `_trash/`.
- `proj.empty_trash(older_than="30d")` deletes for real.
- A version that anything downstream still uses can't be dropped without `force=True`.

## 4. Folder layout

Three separate roots, as in the original design:

- **Data root (read-only):** instrument exports. The package never writes here. Cleaning (comma decimals, DSC step splitting) happens in memory.
- **Project root:** one per study or paper. It holds the spreadsheet, results, figures and the user's notebooks, and it can point at any data root.
- **Package:** installed with `pip install -e .`, with no assumptions about the working directory.

```
Rheo_PCA_paper/                              ← project root
├── project.yaml                             ← settings: data_root, path templates per technique
├── project.xlsx                             ← INPUT: materials | measurements | figure_sets
├── analysis/
│   ├── runs.jsonl                           ← history: one line per proj.run() call
│   ├── _trash/2026-10-02/…                  ← replaced / dropped results
│   ├── rheology/
│   │   ├── import_mc/                       ← step "rheology.import_mc"
│   │   │   ├── AA_README.md                 ← generated from the step's docstring
│   │   │   ├── _index.csv                   ← generated: one row per record in this folder
│   │   │   ├── D-298-1__main.yaml           ← RECORD
│   │   │   ├── D-298-1__main.npz            ← its arrays
│   │   │   └── D-298-2__main.yaml / .npz
│   │   ├── crs/
│   │   │   ├── D-298-1__main.yaml / .npz            ← FreqEnd=2
│   │   │   └── D-298-1__try-FreqEnd3.yaml / .npz    ← parallel version, on request
│   │   ├── fit/
│   │   │   ├── D-298-1__main.yaml / .npz
│   │   │   └── D-298-1__paper.yaml / .npz
│   │   └── average/
│   │       └── D-298__main.yaml / .npz              ← one per MATERIAL
│   └── dsc/
│       └── tg/…
├── figures/
│   ├── fig3_Mw_sweep.pdf
│   └── fig3_Mw_sweep.yaml                   ← which records (and versions) the figure used
└── notebooks/                               ← copied from the templates
```

What each file is:

| File | Role | Written by | Safe to delete? |
|---|---|---|---|
| `project.xlsx` | Your inputs | you | no |
| `project.yaml` | Settings | you (from a template) | no |
| `<id>__<version>.yaml` | **The record** of one result | runner | yes: the result is recomputed next time |
| `<id>__<version>.npz` | That result's arrays | runner | only together with its yaml |
| `_index.csv` | Table of the records in one folder, for browsing in Excel | runner, rebuilt after every run | yes, always regenerable |
| `AA_README.md` | What the step does and its parameters | runner | yes |
| `runs.jsonl` | History of every call | runner, append-only | yes: you only lose the history |
| `_trash/` | Replaced and dropped results | runner | yes |
| `figures/*.yaml` | Which results a figure was drawn from | `save_fig` | yes |

Nothing ever reads `_index.csv` or `AA_README.md` to make a decision; `proj.results()` reads the records directly.

> [!note] Change from the original sketch
> Use **one flat folder per step**, with inputs recorded inside each record, instead of physically nested sub-analysis folders. Three reasons:
> - Nesting depth varies from analysis to analysis.
> - A step can have two inputs.
> - Deep nested paths under `U:/...` will hit the Windows 260-character path limit.
>
> Parameter variants don't need their own folders either: they're versions, and they show up in the filename.

## 5. The spreadsheet (sample grouping)

A single `project.xlsx` replaces `sample_list.dat`, every `physical_params` dict, `lp2r_mwd.yaml`, `RENAME` and `SWEEPS`. It has three sheets.

**`materials`**: any extra column becomes a property, with units in the header.

| id | label | aliases | Mw [g/mol] | particle_size [nm] | … |
|---|---|---|---|---|---|
| WB100-44 | WB-Mw500-Ps100-Sc40-RT | Sample1 | 518000 | 102 | |
| D-298 | WB-Mw70-Ps100-Sc40-RT | D298 | 70000 | 95 | |

**`measurements`**:

| id | material | technique | source_name | file | active | notes |
|---|---|---|---|---|---|---|
| WB100-44-1 | WB100-44 | rheology | WB100-44-newBatch-1 | RawData_RheoWin/WB100-44-newBatch-1.txt | TRUE | |
| TGA-S1 | WB100-44 | tga | Sample1 | Faculty_X/2026-05/Sample1.csv | TRUE | from lab X |
| TGA-S2 | WB100-44 | tga | Sample2 | Faculty_X/2026-05/Sample2.csv | FALSE | pan leaked |
| D-298-DSC-1 | D-298 | dsc | D298-1 | DSC/RawData/D298-1.txt | TRUE | |

**`figure_sets`**: `figure | material | x_value | legend_label | order`. This defines the sweeps and legends for the paper plots.

### How the sheets connect

- **The only link is `measurements.material` → `materials.id`.** File names, lab labels and measurement ids don't have to match anything. In the Excel template the `material` column is a dropdown filled from the `materials` ids, so typos can't happen.
- **`id`** is your name for the run. It must be unique across the project and safe to use in a filename. Prefix runs from other labs (`TGA-S1`), because two labs will both have a "Sample1" sooner or later.
- **`source_name`** (optional) records what the other lab or the instrument called the run, for traceability. It matters when files are auto-named (`Run_0042.csv`).
- **`file`** is where the data actually is, relative to the data root. It's the source of truth, not the id.
- **`aliases`** on a material is only used when scanning folders for new files, to guess that `D298-1` belongs to `D-298`. It's never used as an identity.

### Several files per measurement

A rheology run has several files: the raw sweep, the RepTate master curve (`.tts`) and the shift factors (`.ttsf`). Instead of building those paths from the specimen name in code, `project.yaml` holds a path template per technique:

```yaml
data_root: U:/Research/Data
rheology:
  mc_file:   Rheology/Analysis_Data/MC_RepTate/{id}.tts
  ttsf_file: Rheology/Analysis_Data/MC_RepTate/{id}.ttsf
```

If one run doesn't follow the pattern, add an `mc_file` column to the sheet and fill in that one cell.

### Editing the sheet

The package reads `project.xlsx` fresh on every `proj.check()` and `proj.run()`. There's no import or sync step: save in Excel and re-run the notebook. The package **never writes** to `project.xlsx`, so it can stay open in Excel; the package sees the last *saved* version.

What happens depends on what you change:

| You… | What happens on the next run |
|---|---|
| **Add a material with no measurements** | Nothing is computed. `check()` warns "material X has no active measurements". |
| **Add measurements** (new or existing material) | Only the new ones are computed. Existing results are skipped because their fingerprints haven't changed, and `status()` shows the new rows as "missing" until you run. |
| **Add a measurement to an existing material** | That material's member list changes, so its average becomes out of date and is recomputed. Other materials are untouched. |
| **Set `active = FALSE`** | Same: only that material's average is recomputed. |
| **Change a property** (e.g. correct Mw) | Tables and plots read properties when they're drawn, so they're always current. Steps that *use* a property (LP2R reads Mw and PDI) declare it; the value becomes part of their parameters, so exactly those fits become out of date. |
| **Change a `label`** | Only the plots change. |
| **Rename or delete a measurement id** | Treated as a new measurement, and the old results become orphans. `check()` lists them, and `proj.clean_orphans()` moves them to the trash. Better not to rename ids: put the other name in `source_name`. |
| **Rename a material id** | `check()` flags every measurement still pointing to the old id (fix with find/replace in Excel). The material's average is then recomputed under the new id. |

### Checking

The package reads the sheet with pandas. `proj.check()` reports, in plain words and with the row number:

- files that don't exist
- files in the data root that no measurement references
- materials with no active measurements
- measurements pointing to an unknown material
- duplicate or non-filename-safe ids

**Nice-to-have:** `proj.suggest_measurements()` scans the data root, matches file names against material ids and aliases, and writes proposed rows to a separate `suggested_measurements.xlsx`, ready to paste in.

**Why Excel instead of building the Flask bulk editor (GUI_plan §5):** Excel already *is* the comfy spreadsheet environment. It costs no code, and colleagues already know it.

## 6. Settings and parameters

Today `analysis_parameters.dat` mixes paths, file formats, plot flags, averaging grids, ReSpect settings and fit settings in one global object that the code changes as it runs. That global state is what made the `lamC` bug possible. In the new design each kind of setting has one home, and there is no global state.

### Where each setting lives

| What | Where | Examples |
|---|---|---|
| **Project settings**: describe the data, rarely change | `project.yaml` | data root, path templates, file formats per technique, plot style, trash retention |
| **Algorithm settings**: the same for every material | defaults in the step's code, documented with their rationale and reference | ReSpect `ns`, `FreqEnd`, λ range; optimizer method, tolerance |
| **Fit starting point**: material-specific | estimated from the data by the step function, unless you give it | model list, `p0`, bounds |
| **Physical inputs** | the `materials` sheet. Steps declare the properties they read as inputs (`MaterialProperty`), not as parameters. | Mw, PDI for LP2R |
| **Your choice for this run** | arguments in the notebook call | `proj.run("rheology.crs", FreqEnd=2)` |
| **Saved parameter sets**: reuse across notebooks | a `params:` section in `project.yaml`. Project-level only; the package ships none. | `latex-KWW-3` |
| **Exceptions for single measurements** | a column in the `measurements` sheet for simple values (e.g. `crs.FreqEnd`), or `overrides={...}` in the call for vectors such as `p0` | one noisy run that needs `FreqEnd=1` |
| **Plot appearance** | `paper.mplstyle` plus plot-function arguments | fonts, column width |

**Order of precedence:** code default → `project.yaml` → saved parameter set → notebook argument → per-measurement value (sheet column, then `overrides`). The most specific source wins. Values estimated from the data and material properties are not parameter sources: the step function estimates missing start values, and properties are inputs (task 2.11 of the plan).

The resolved value is written into each result's record, together with where it came from. "Which settings were used?" is always answered by the record, not by a settings file that may have changed since. The fingerprint uses the values only, so moving a setting from one place to another doesn't trigger a recompute.

What disappears: `analysis_parameters.dat`, the global config object, the `save_plots` / `show_plots` flags (plots are shown in the notebook and saved with `save_fig`), and `model_default_params.yaml`.

To see what can be set: `polyan.analysis_steps.help("rheology.crs")` lists a step's parameters and defaults, and `proj.params()` lists the saved parameter sets.

### No fit parameters ship with the package

Initial guesses and bounds tuned on acrylic latexes (e.g. today's `model_default_params.yaml` with `GN0: 451404`, `M_e: 15000`) would silently mislead someone fitting thermosets. So the package ships no fit starting points. Instead, anything not given explicitly is estimated from the data, which works the same way for any material:

- **Maxwell / KWW / HN components:** find the peaks in the CRS. Peak positions give τ, peak areas give the amplitudes, and the number of clear peaks suggests the number of components (you still decide).
- **Bounds:** set relative to the measured window. τ stays within 1/ω_max … 1/ω_min, widened by a margin. Amplitudes stay between 0 and about the maximum G′.
- **LP2R:** chain existing analyses. G_N⁰ comes from the vGP δ-minimum (`fit_vGP_plateau` already does this), M_e ≈ ρRT/G_N⁰ follows from it, and the glass parameters come from the high-frequency KWW fit. This is today's staged protocol, done automatically.
- **Seed from a sibling measurement** as an option. This is what `refit_KWW_outliers.py` does by hand.

Caveat: estimation won't always converge. Broad, overlapping modes are the typical failure. You can always override it.

The published latex protocols become a documented worked example in `examples/latex/`, clearly labelled as such, instead of defaults.

### Example

```yaml
# project.yaml
data_root: U:/Research/Data
rheology:
  mc_file:   Rheology/Analysis_Data/MC_RepTate/{id}.tts
  ttsf_file: Rheology/Analysis_Data/MC_RepTate/{id}.ttsf
  mc_format: RepTate
dsc:
  raw_file:  DSC/RawData/{source_name}.txt
  format:    TAInstruments
plot_style: paper
trash_days: 30
params:                          # saved parameter sets, this project only
  rheology.fit:
    latex-KWW-3:
      model: [KWW, KWW, KWW]
      p0: [1.5e8, 1.03e-3, 0.47, 1.3e7, 0.5, 0.21, 3e5, 1.5e3, 0.21]
      bounds: [[1e2, 1e9], [1e-5, 1e6], [0.15, 0.9], …]
      weights: y
```

```python
proj.run("rheology.fit", model=["KWW"]*3)                           # p0 + bounds estimated per measurement
proj.run("rheology.fit", params="latex-KWW-3")                      # a saved parameter set
proj.run("rheology.fit", model=["KWW"]*3, p0=[...], version="manual")
```

The record then shows where every value came from, so an estimated starting point is never confused with a chosen one:

```yaml
params:
  model:  {value: [KWW, KWW, KWW], from: notebook}
  p0:     {value: null, from: default}
  bounds: {value: null, from: default}
  method: {value: Nelder-Mead, from: default}
outputs:
  p0_from: estimated (CRS features)
  bounds_from: estimated (measured window)
```

The result keeps the start values and the bounds that the fit used.

## 7. Analysis functions: the entry/exit contract

This answers "Have wrapper around them? Generic wrapper? How to program that?"

1. **An analysis function is plain and pure.** Typed data and keyword params go in, typed data comes out. It has no samples, files, config, printing or plotting inside it.
2. **It is registered with a decorator** that declares its step name, code version, default input and output type:
   ```python
   @analysis_step("rheology.crs", code_version=1, input="rheology.import_mc", output=CRSResult)
   def respect(mc, *, ns=100, FreqEnd=3, lamC=0.0, SmFacLam=0.0): ...
   ```
   The `code_version` is for the developer: bump it when the function's maths changes, and old results show up as out of date. Users only ever deal with result versions (`main`, `paper`, …).
3. **One generic runner does everything else.** It is the only framework code (roughly 300 lines):
	- loop over the active measurements (or materials, for averages)
	- resolve inputs from the sheet or from upstream results
	- resolve the parameters in the order given in §6, recording where each value came from
	- compute the fingerprint; skip if unchanged, otherwise compute
	- write the `.npz`, then the record, and move replaced results to `_trash/`
	- catch errors per measurement, so one failed fit doesn't kill the batch
	- append to `runs.jsonl`, rebuild `_index.csv`, report progress (a hook a GUI can use later)
4. **Per-measurement parameters** are passed as an `overrides={id: {...}}` argument or read from a column in the sheet, never from global state. This covers today's per-specimen `p0` dicts and per-sample `respect_overrides`.
5. **Fit starting points** that aren't given are estimated from the data (§6). Parameter combinations you want to reuse are saved by name in the project, never shipped with the package. Today's `workloads.py` functions become the documented latex example.

A new user's notebook looks like this:

```python
from polyan import Project
proj = Project(r"C:\...\Rheo_PCA_paper")
proj.check()                                  # checks the sheets, lists problems in plain words

proj.run("rheology.import_mc")                # all active rheology measurements
proj.run("rheology.crs", FreqEnd=2)
proj.run("rheology.fit", model=["KWW"]*3)     # starting points estimated from each CRS

proj.status()                                 # table: done / failed / out of date
avg = proj.average("rheology.fit")            # one result per material
proj.plot("params_vs_property", avg, x="Mw")
```

The concepts a user needs are material, measurement, step and version. Fingerprints, records and the runner stay invisible. You can still call any function directly on a single curve when exploring; the runner is for batches.

### Where simplicity is won or lost

- **Fitting still needs judgement.** Initial guesses, bounds and crop windows are physics, not programming. Estimated starting points and a fit-check plot help, but nothing removes that judgement.
- **Error messages are most of the user experience.** Compare a stack trace with: "Measurement D-298-3: file MC_RepTate/D-298-3.tts not found. Check the `file` column in project.xlsx, row 14." Writing messages like the second one is a real share of the work.
- **The complexity moves into code you maintain.** Tests on the example dataset are what keep the runner trustworthy.
- **Test simplicity, don't assume it.** Write the template notebook *before* the code, and have a colleague walk through it, even on paper (Phase 1).

## 8. Plotting

- Plot functions take results or tables plus a figure set, and **return a `Figure`**.
- Saving is a separate call: `save_fig(fig, "fig3_Mw_sweep")` writes to `figures/`.
- Plot functions never compute CRS or fits. Today the plotter calls `MC_to_CRS`; that moves out.
- A `paper.mplstyle` sets fonts and single/double column widths, so every figure matches.
- The plot catalogue:
	- MC overlay with ± band
	- CRS overlay
	- vGP
	- TTS/WLF
	- fit with its components
	- parameter-vs-property sweep
	- DSC trace with Tg markers
	- the existing PCA plots
- Legends and x-values come from the `figure_sets` sheet, so each paper figure is one call.
- For quantities that span decades (moduli, H), add an option to average in log space (mean and SD), so the bands are symmetric on log axes.

## 9. How a new user gets started

1. Install and create a project: `pip install -e .`, then `polyan new-project <folder>`. This creates the folder skeleton, a template `project.xlsx` and the template notebooks.
2. Fill in the two sheets, then run `proj.check()`.
3. Run the template notebooks in order: `01_project_check`, `02_rheology_mc_crs`, `03_rheology_fits`, `04_dsc_tg`, `05_paper_figures`, `06_pca`.
4. The README quickstart runs end-to-end in a few minutes on a tiny bundled example dataset (2 materials, each with 2 rheology files and 2 DSC files). The same dataset doubles as the test fixture.

**GUI:** frozen for now. If it's wanted later, rebuild it as a viewer over a project folder (read the records, browse curves). The Excel sheet stays the editor.

## 10. Package structure

```
polymer-analysis/
├── pyproject.toml
├── src/polyan/            # name TBD
│   ├── core/              # project (sheet I/O, check), data (CurveSet classes), steps (registry, runner, parameter resolution), store (records + npz, trash), average
│   ├── io/                # rheowin, reptate, tainstruments readers (from data_import.py)
│   ├── rheology/          # master curve, crs (ReSpect), fitting (MCCRSFitting + starting-point estimation), models/ (+ pyKWW, pyLP2R), tts/WLF, vgp, terminal slopes
│   ├── dsc/               # cleaning, Tg (tangent), peak enthalpy
│   ├── datadriven/        # PCA, correlation, PLS
│   ├── plotting/          # style, rheology, dsc, sweeps
│   └── cli.py             # new-project, status, check
├── templates/             # notebooks + project.xlsx + project.yaml
├── examples/latex/        # the published latex protocols, as a documented worked example
├── tests/                 # fixtures/ + unit tests; native/ (pyLP2R vs LP2R.exe, optional)
└── legacy/rheo_paper/     # frozen scripts that produced the published figures
```

## 11. Phases

Each phase ends with something usable. No big-bang rewrite.

| Phase | Content | Done when |
|---|---|---|
| **0. Freeze and clean** | Commit the untracked paper scripts and tag the commit `rheo-paper-v1`. Run the cleanup triage in §12. Fix the live bugs: the `Pics` path, the `lamC` mutation, save-per-specimen, and writes into the data folder. | The published figures can be reproduced from the tag, and the repo tree contains only code. |
| **1. Core** | Write the template notebook first and walk a colleague through it. Then build `Project` (sheets and `check`), the record store with versions and trash, `project.yaml`, parameter resolution and the runner. First steps: `rheology.import_mc`, `rheology.crs`, `rheology.average`. One-off converters: roster, dicts and yaml → `project.xlsx`; old `.npy` dumps → records under version `paper` (unpickled once, with the legacy code). | The CRS of every paper sample, run through the runner, matches the `paper_final` dumps. |
| **2. Rheology fits** | Port fitting as the `rheology.fit` step (KWW, Maxwell, HN, staged LP2R), with starting points and bounds estimated from the data. Move the latex values from `model_default_params.yaml` and `workloads.py` to `examples/latex/`. Add parameter tables (replacing `export_fit_tables.py`), the vGP plateau and the terminal slopes. | The KWW and LP2R tables match the published ones within tolerance. |
| **3. Plotting** | Add the style, the plot catalogue and `figure_sets`, then regenerate the paper figures. | The paper figures come from `project.xlsx` plus one notebook. |
| **4. DSC + PCA** | Port DSC Tg/enthalpy and PCA onto the core. PCA reads properties from the sheet. | The `PCA_DSC` notebook runs without a hand-typed dict. |
| **5. Onboarding** | Finish the templates, the example dataset and the README quickstart. Hand the package to one colleague and watch them use it. | A new user can produce an MC + CRS plot without help. |
| **Later** | In-package TTS shifting to remove the RepTate step (e.g. evaluate the `mastercurves` package by Lennon, McKinley & Swan). A GUI viewer. Other techniques (PALS, TGA, …). | — |

## 12. Cleanup triage (leftovers from earlier tests)

Rule: nothing that produced a published figure gets deleted. It moves to `legacy/`, protected by the tag. Everything else is removed or regenerated.

### Scripts and notebooks

| Item | Verdict |
|---|---|
| `refit_KWW_outliers.py`, `regenerate_figures.py`, `replot_LP2R_figures_renamed.py`, `export_fit_tables.py` (**untracked!**) | Commit now, then move to `legacy/rheo_paper/`. Their dicts become the `materials` and `figure_sets` sheets. |
| `start_LP2R_fit.py`, `workloads.py` | Move to `legacy/`. Their fitting protocols become the documented example in `examples/latex/`. |
| `main_fit.py` | Its tail (lines 216–304) is a block commented out inside a `"""` string. The Maxwell workload functions above it are never called. Delete the dead block, move the Maxwell workloads to `legacy/`, and let `rheology.average` replace the r² summary. |
| `main.py` | Move to `legacy/` (vGP paper plots). It also has a stray `from re import I`. |
| `split_RawData.py` + roster row `samples_to_split` | Replace with a `rheology.split_by_T` step and remove the hack row. |
| `rheo_analysis.ipynb`, `rheo_fitting.ipynb` | They duplicate `main.py` and `main_fit.py`. Replace them with the templates. |
| `PCA.ipynb` vs `PCA copy.ipynb` (untracked) | The "copy" has more sections (channel variants, raw-data PCA, CRS PCA). Merge both into one template and delete the other. |
| `CLAUDE.md` / `AGENTS.md` | Identical apart from their own filename. Keep one. Its "DSC is broken" note is out of date: DSC now uses the shared importer and has Tg fitting. |
| `GUI_plan.md`, `RheologyAnalysis_changes.md` | Mostly implemented or superseded. Move to `docs/archive/`. |
| `tests/` (pyLP2R vs `LP2R.exe`) | Keep as an optional `tests/native/` suite. Add real tests on the fixture dataset. |
| `Settings/analysis_parameters.dat`, `model_default_params.yaml`, `lp2r_mwd.yaml`, `sample_list.dat` | Replaced (§6). Paths and file formats go to `project.yaml`; ReSpect and optimizer settings become code defaults; latex starting points go to `examples/latex/`; Mw/PDI and the roster go to `project.xlsx`. |

### Roster rows to fix before converting (`sample_list.dat`)

- `FF_94A` lists `FF-93A-3` as active. This is probably a typo; `FF-93A-3` is also an extra of `FF_93A`.
- `WB200_44_DSC` lists `WB100-44-1` as an extra. Probably meant `WB200-44-1`.
- `WB100_44_DSC` extras: `WB100-44-3 WB100-44-7` has no comma, so it's parsed as a single specimen name.
- `WB100_44`: the extras column holds `_lamFac0_01`, which is a filename suffix, not a specimen.
- Test rows to remove: `WB100-44-trial`, `samples_to_split`, `PMMA_MEK : No : 0`.

### Data and results

- **`AA_Decon/`** mixes two generations of dumps:
	- old `D_298.npy`-style dumps
	- current dumps with the suffixes `paper_final`, `KWW`, `pyLP2R` and `pyLP2R_KWW_component_MC`
	- leftovers: `gtest`, `trial`, `samples_to_split`, `*_preRefit_backup`

	Convert the four current suffixes into records (version `paper`) and move everything else to `_archive/`. Delete only after Phase 3 has reproduced the figures.
- **`RawData_RheoWin/*_clean.txt`** (46 files) are by-products of the importer. Remove them once the importer cleans in memory.
- **`Results/`:** delete the 113 `Pics*.png` files (the path bug) and the list-repr filenames once the bug is fixed. Everything in `Results/` can be regenerated from the dumps.
- **Git:** `Data/` and `Results/` are tracked (about 600 files), so every run shows them as modified. Untrack them and add them to `.gitignore`, along with `Thumbs.db`.

## 13. Open decisions

- **Package name:** `polyan`, or something else?
- **Spreadsheet format:** `project.xlsx` or CSVs? xlsx is comfier; CSV diffs cleanly in git. The package could accept both.
- **TTS:** keep RepTate for the shifting, or bring shifting into the package? In-package shifting is the bigger usability win for new users, but more work.
- **GUI:** rebuild the Flask GUI at all, or stop at notebooks + Excel?
- **Where DSC and future techniques live:** as subpackages of one repo (simplest while there's a single developer), or as separate packages sharing `core`?
- **Record format:** compare with the manifest in the PALS script and reuse what fits. That script isn't in this vault.
- **Trash retention:** how long replaced results stay in `_trash/` before `empty_trash` removes them (30 days?).

---

## Original notes (brainstorm, before 2026-09-30)

### Introduction
- the idea is to create a package to streamline polymer analysis. This has 3 components: 
	1) Allow to easily group different measurements into samples to be averaged and plotted
	2) Provide a library with standard polymer analysis functions to run on the samples (Tg, peak(tan(delta)), CRS, Rheology analysis etc etc…
	3) Provide some easy plotting for paper production
- The whole thing should be as much python as possible (easy to modify)
- Decouple completely the analysis function from the sample selection stage and plotting stage
	- The analysis functions should be highly customizeable → have clear entry / exit points 
	- Have wrapper around them? Generic wrapper? How to program that? 

#### How should the user interact with the package?
- Provide easy entry / access points: jupyter notebooks to be copy / pasted? 
- GUI to prepare the data ingestion and sample | file | property associations? 
	- Would like a comfy, spreadsheet-like environment


#### Sample grouping 
- Deceptively hard part about the whole endevour, and worth a think in itself.
- Problem: parameters can nest in each other depending on analysis
	- Eg: Rheology → TTS temp shift → CRS params → CRS  fitting params 
	- Sample grouping is intertwined with analysis stage
		- Make analyses clearly depend on each other
		- 
##### Necessary features
- Define sample names for publication
- Define which measurements (files) go in which sample
- Define some property fields for each sample (eg:  particle size, annealing temperature etc…)

- Recover the original structure 
- Save and recover and inspect analysis parameters
	- keep track and avoid recalculations unless explicitly requested

##### Optional, nice-to-have features
- Define filename rules for automatic grouping? Maybe just look at initial filename

### Design choices
- Keep Data folder separate from analysis folder: the analysis script should be able to be pointed at a Data folder. Similarly, keep further analysis separate from analysis script folder
	- Data: read-only files (preserve experimental data truth) | allow creating new files (eg. save spectra)
	- Analysis: should have the analysis-relevant subfolders: .npz  saving spectra etc…
		- Create subfolders for each analysis → create AA_README.md in each to explain structure / how it is created / what it contains
		- Subfolders can in turn have nested subfolders.
		- Eg structure:
		- ``` Analysis/ 
			├── DSC/ | 
				├── AA_README.md  │
				├── manifest.yaml │
				├── analysis-data/│
					└── sample_hash.npz 
			├── Rheology/ |
				├── AA_README.md  │
				├── manifest.yaml │
				├── analysis1-data/│
					├── AA_README.md  │
					├── manifest.yaml │
					└── mc-fitting-data/
						└── sub-analysis1/
						└── sub-analysis1/
					└── crs-calculation/
						└── crs-fitting-1/
						└── crs-fitting-2/
			```
- Index analysis by yaml manifest (see PALS script)
