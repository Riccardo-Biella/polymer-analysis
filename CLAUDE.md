# CLAUDE.md

This repository contains `poly_package`, a Python package for the analysis of polymer measurements.
The first technique is rheology: master curves, the continuous relaxation spectrum (CRS) and model fits.
The second technique is DSC: glass transition and peak enthalpy. Data-driven analyses (PCA) come later.

- Design: [docs/archive/Polymer analysis package.md](docs/archive/Polymer%20analysis%20package.md) ("the design doc").
- Procedure and status of phases 0 to 5: [docs/archive/code_changes_plan.md](docs/archive/code_changes_plan.md).
- Current behavior: [docs/README.md](docs/README.md). Read it before you change the code.
- Terms: [docs/nomenclature.md](docs/nomenclature.md). Use these terms in code and documentation.
- Extension API (plugins, templates, fits): [docs/extending.md](docs/extending.md).

## Rules for documentation

Write all documentation in ASD-STE100 (Simplified Technical English).
This includes Markdown files, docstrings and generated `AA_README.md` files.

- Procedures: one instruction per sentence, maximum 20 words, imperative.
- Descriptions: maximum 25 words per sentence, active voice.
- Do not use "should", "would" or "could". Do not use contractions.

---

## Repository layout

```
Rheology_library/
├── pyproject.toml           # package data, licence (GPL-3.0-or-later); pytest settings
├── LICENSE                  # GNU GPL version 3
├── src/poly_package/        # the package
│   ├── api.py               # the public API for plugins (re-exports only)
│   ├── core/                # project, sheets, settings, steps, params, store, runner, average, tables,
│   │                        # check, suggest, plugins (loader), registry, data (CurveSet), result_types
│   ├── fitting/             # generic fit engine: Model, FitVariable, fit_models, least_squares, ModelFit
│   ├── io/                  # reader registry (register_reader, loadtxt_reader, read)
│   ├── plotting/            # styles, collect, generic plots (plot_curves, plot_model_fit), sweeps, save_fig
│   ├── plugins/             # the plugin folder: every module here loads at start
│   │   ├── rheology/        # data, readers, steps; respect/ (ReSpect, MIT); models/ (pyKWW, pyLP2R);
│   │   │                    # fitting/ (converters, estimates, fit and lp2r steps); analyses.py; plots.py
│   │   └── dsc/             # data, reader, dsc.import, dsc.tg, dsc.enthalpy (analyses.py); plots.py
│   └── cli.py               # command line: new-project, check, status, suggest (also python -m poly_package)
├── templates/               # project.yaml, project.xlsx, notebooks/ (rheology.ipynb, dsc.ipynb: tutorials on the sample)
├── examples/latex/          # the fit protocols of the paper as saved parameter sets
├── examples/sample_project/ # three latexes (real data), pipelines.py, variants/v2; used by tests/pipeline
├── native/                  # C++ sources and CMake builds: pyKWW, pyLP2R
├── tests/
│   ├── core/                # tests of the package mechanism
│   ├── pipeline/            # the sample project: fingerprints, versions, status (golden fingerprints)
│   └── native/              # pyLP2R compared with the program LP2R (environment variable LP2R_EXE)
└── docs/
    ├── README.md            # index: classes, runner, fingerprints, store, extension guide
    ├── nomenclature.md      # the terms of the package
    └── archive/             # the design doc and the plans of phases 0 to 5
```

`Data/` and `Results/` are not tracked.
The private archive repository keeps the old code, the data and the state that made the paper (tag `rheo-paper-v1`).

## Environment

Use the `Rheology` conda environment (`conda activate Rheology`, Python 3.13).

Install the package in editable mode one time:

```powershell
python -m pip install -e .
```

## Tests

```powershell
python -m pytest tests/core                 # package mechanism and plots
python -m pytest tests/pipeline             # the sample project (about 2 min); needs examples/sample_project/data
python -m pytest tests/native -m "not slow" # pyLP2R; needs LP2R.exe (see tests/BUILD.md)
```

The tests in `tests/core` and `tests/pipeline` do not test numerical results of rheology.
`tests/pipeline/expected_fingerprints.yaml` contains the fingerprints of the sample project.
If a fingerprint changes on purpose (for example a new `code_version`), make the file again with
`python -m tests.pipeline.regen_fingerprints`. Do not edit the files in `examples/sample_project/data/`.
The user defines the numerical tests (inputs and expected outputs). Do not add reference outputs from the legacy code.

---

## Concepts

| Concept | Meaning | Where |
|---|---|---|
| Material | One formulation. It has the properties. | `materials` sheet |
| Measurement | One run, on one material, with one technique. | `measurements` sheet |
| Step | A registered function `<technique>.<action>`. | code (`@analysis_step`) |
| Plugin | A module that registers steps, result types, curve sets, models or readers. | `src/poly_package/plugins/`, `plugins:` of `project.yaml` |
| Version | A name for one set of results of a step. Default `main`. | argument of `proj.run` |
| Record | The YAML file of one result. It is the only source of truth. | `analysis/<technique>/<action>/<id>__<version>.yaml` |

A project folder contains `project.yaml`, `project.xlsx` (or `project/*.csv`), `analysis/` and `figures/`.
The package never writes into the data folder (`data_root`) or into the sheets.

## How a step works

1. Write a plain function. Positional arguments are the inputs. Keyword-only arguments are the parameters.
   Their defaults are the code defaults.
2. Register it with `@analysis_step(name, code_version=…, inputs=…, output=…)`. See `core/analysis_steps.py`.
   An input source is `Upstream` (a result of a different step), `DataFile` or `MaterialProperty`.
   Annotate each upstream argument with its result type. The runner checks it before the first target.
3. Return a `Result` subclass (`plugins/<technique>/result_types.py`). It is a dataclass.
   The default `pack()`, `unpack()` and `average()` come from the field types.
4. Do not print or plot in the function. Only an import step reads a file. The runner does the input and output.
5. If the function estimates a value from the data (for example `p0` when `p0` is `None`), put the origin into the result.
6. Increase `code_version` when the calculation changes.

The runner (`core/runner.py`) makes the plan of each target (`plan_target`): it resolves the parameters,
gathers the inputs and calculates the fingerprint. Then it skips unchanged results, writes the record and continues after a failed target.
`status()` makes the same plan with the call that the record keeps. Thus "out of date" agrees with the next run.
Only `code_version` puts the code into the fingerprint. The package does not find edits of the code itself.
The average step `<technique>.average` exists for each technique. A plugin does not register it.

Parameter sources, from low to high priority: `default`, `project.yaml`, `set:<name>`, `notebook`, `sheet`, `override`.
The record keeps the source of each value. Material properties are inputs, not parameters.

## Rules for code

- Plot functions read results and return a `Figure`. They do not calculate a CRS or a fit.
- The core (`core/`, `fitting/`, `io/`, `plotting/`) knows no technique. Put technique code into its plugin.
- A plugin imports only `poly_package.api`, `poly_package.plotting` and other plugins. A test checks `rheology` and `dsc`.

- Do not use the current working directory. Get paths from the `Project`.
- Do not keep project data in module or class variables.
- Raise `UserError` (or a subclass) for problems that the user can correct. Give the sheet, the row and the correction.
- Do not change the mathematics of ReSpect, the fit engine, `pyKWW` or `pyLP2R` without approval from the user.
- Do not ship start values or bounds that are tuned on one material. Estimate them from the data, or put them in `examples/` as saved parameter sets.

## Native modules

`pyKWW` and `pyLP2R` are in `src/poly_package/plugins/rheology/models/` (`.pyd` on Windows, `.so` on Linux and macOS).
Their sources are in `native/`. The compiled files are not in git: build them on each computer.
The CMake build copies each module into the models folder.
[tests/BUILD.md](tests/BUILD.md) gives the build procedures for `pyKWW`, `pyLP2R` and `LP2R.exe`.
