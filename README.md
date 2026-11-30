# poly_package

`poly_package` is a Python package for the analysis of polymer measurements.
It keeps each result with its parameters and inputs. Thus it calculates only the results that a change affects.

The package has two techniques:

- **Rheology**: master curves, the continuous relaxation spectrum (CRS), model fits (Maxwell, KWW, HN, LP2R), WLF, van Gurp-Palmen plateau and terminal slopes.
- **DSC**: glass transition temperature (tangent method) and peak enthalpy.

You can add a technique, a step or a model with a plugin. See [docs/extending.md](docs/extending.md).

## Contents

- [How the package works](#how-the-package-works)
- [Install](#install)
  - [Compiled modules](#compiled-modules)
- [Quick start with the sample project](#quick-start-with-the-sample-project)
- [Start a new project](#start-a-new-project)
- [Command line](#command-line)
- [Python](#python)
- [Repository layout](#repository-layout)
- [Tests](#tests)
- [Documentation](#documentation)
- [Third-party code](#third-party-code)
- [Licence](#licence)

## How the package works

A **project** is one folder. It contains these files:

| File or folder | Contents | Who writes it |
|---|---|---|
| `project.yaml` | The settings: the data folder (`data_root`), file templates, parameter values, saved parameter sets. | You |
| `project.xlsx` or `project/*.csv` | The sheets `materials`, `measurements` and `figure_sets`. | You |
| `analysis/` | One record (YAML file) for each result. | The package |
| `figures/` | The saved figures. | The package |

A **step** is one analysis, for example `rheology.crs`. One call of `proj.run` runs a step on all active measurements.
Each result gets a fingerprint: a hash of the step, its `code_version`, the parameter values and the inputs.
If the fingerprint does not change, the next run skips the result.
`proj.status()` shows the results that are out of date.

The package never writes into the data folder or into the sheets.

## Install

The package needs Python 3.13 or later.

1. Get the repository:

   ```bash
   git clone https://github.com/Riccardo-Biella/Rheology_library.git
   cd Rheology_library
   ```

2. Make a new environment (conda or venv) with Python 3.13. For example:

   ```bash
   conda create -n Rheology python=3.13
   conda activate Rheology
   ```

3. Install the package in editable mode:

   ```bash
   python -m pip install -e ".[test]"
   ```

4. Build the compiled modules `pyKWW` and `pyLP2R` on your computer. See [Compiled modules](#compiled-modules).
5. Do a test of the installation:

   ```bash
   poly_package --version
   python -m pytest tests/core
   ```

### Compiled modules

The KWW and LP2R models use two compiled modules: `pyKWW` and `pyLP2R`.
Build them on your computer, in the Python environment of the package.
The compiled files are not in git. A compiled module operates only with the operating system and the Python version of its build.

You need CMake 3.18 or later and a C++23 compiler with OpenMP (MSVC, MinGW-w64, GCC 11 or later, or Clang).

1. Install `pybind11` in the environment:

   ```bash
   python -m pip install pybind11
   ```

2. Build the two modules:

   ```bash
   cmake -S native/pyKWW -B native/pyKWW/build
   cmake --build native/pyKWW/build --config Release
   cmake -S native/pyLP2R -B native/pyLP2R/build
   cmake --build native/pyLP2R/build --config Release
   ```

   CMake finds the Python of the active environment. After the build, it copies each module into `src/poly_package/plugins/rheology/models/`.

3. Do a test of the import:

   ```bash
   python -c "from poly_package.plugins.rheology.models import pyKWW, pyLP2R"
   ```

[tests/BUILD.md](tests/BUILD.md) gives the build options, for example a portable build for a cluster.
It also gives the solutions to frequent problems, and how to get the reference program LP2R for the tests.
The other models and steps do not use the compiled modules.

## Quick start with the sample project

The folder [examples/sample_project/](examples/sample_project/) contains a small project: three waterborne latexes, three rheology runs and two DSC runs each.

1. Copy the sample project to a different folder. The package writes `analysis/` and `figures/` into the project folder.
2. Open the notebook [templates/notebooks/rheology.ipynb](templates/notebooks/rheology.ipynb) (or [dsc.ipynb](templates/notebooks/dsc.ipynb)).
3. Run all cells. The notebook copies the sample project to `poly_package_sample` in your home folder if you did not do step 1.

To do the same analysis without a notebook, follow the quick start in [examples/sample_project/README.md](examples/sample_project/README.md).

## Start a new project

1. Make the project folder from the templates:

   ```bash
   poly_package new-project C:/Projects/MyLatexes --data-root "U:/Data/MyLatexes"
   ```

   Without `--data-root`, the data folder is `data/` in the project folder.

2. Put the instrument files into the data folder.
3. Open `project.xlsx`. Replace the example rows of `materials` with your materials.
   Put other names of a material (for example the names in the file names) in the column `aliases`.
4. Edit the file templates in `project.yaml` (for example `mc_file`). They give the path of each file from the measurement id or the `source_name`.
5. Let the package suggest the rows of the measurements sheet:

   ```bash
   poly_package suggest C:/Projects/MyLatexes
   ```

   The command writes `suggested_measurements.xlsx`. Examine the rows and the column `notes`.
   Copy the correct rows into the sheet `measurements` of `project.xlsx`. Delete the example rows.
6. Check the project:

   ```bash
   poly_package check C:/Projects/MyLatexes
   ```

7. Correct the problems that the check shows. Each problem gives the sheet, the row, the id and the correction.
8. Run the steps in Python or in a notebook. See [Python](#python).

## Command line

| Command | What it does |
|---|---|
| `poly_package new-project <folder>` | Makes a project folder: `project.yaml`, `project.xlsx`, `data/` and the tutorial notebooks. |
| `poly_package check <folder>` | Checks the sheets, the data files and `project.yaml`. |
| `poly_package status <folder>` | Shows the status of each result: `ok`, `failed`, `out of date` or `missing`. |
| `poly_package suggest <folder>` | Finds the data files that no measurement uses. Writes suggested rows for the measurements sheet to `suggested_measurements.xlsx`. |

Options:

| Command | Option | Effect |
|---|---|---|
| `new-project` | `--data-root PATH` | Sets the data folder. Use an absolute path, or a path relative to the project folder. |
| `new-project` | `--no-notebooks` | Does not copy the notebooks. |
| `check` | `--csv FILE` | Also writes the problems to a CSV file. |
| `status` | `--step STEP` | Shows only one step, for example `rheology.crs`. |
| `status` | `--version NAME` | Shows a different result version. The default is `main`. |
| `status` | `--csv FILE` | Also writes the table to a CSV file. |
| `suggest` | `--output FILE` | Writes the suggested rows to a different Excel file. |

The exit code of `check` is 1 if the check finds an error. Thus you can use it in a script.
`python -m poly_package <command>` gives the same commands.
Use `poly_package <command> --help` to see the help of a command.

## Python

```python
from poly_package import Project, analysis_steps

proj = Project("C:/Projects/MyLatexes")
proj.check()                                  # problems in the sheets, files and settings
proj.suggest_measurements()                   # rows for the data files that no measurement uses

analysis_steps.list()                         # all steps
analysis_steps.help("rheology.crs")           # the inputs and parameters of one step

proj.run("rheology.import_mc")                # read the master curves
proj.run("rheology.crs", FreqEnd=2)           # calculate the CRS with one changed parameter
proj.run("rheology.fit", params="latex-KWW-3")  # use a saved parameter set of project.yaml
avg = proj.average("rheology.crs")            # one average result for each material

proj.status()                                 # ok, failed, out of date, missing
proj.explain("rheology.crs", "WB100-Mw500-1")     # why one result is out of date
proj.table("rheology.fit")                    # fit parameters as a table
```

Parameter values come from these sources, from low to high priority:
code default, `project.yaml`, saved set, notebook (keyword argument), sheet column, override.
Each record keeps the source of each value.

Use a different `version` to keep two sets of results of the same step:

```python
proj.run("rheology.crs", version="strict", params="strict-window")
proj.versions()
```

## Repository layout

```
Rheology_library/
├── src/poly_package/        the package
│   ├── core/                project, sheets, settings, runner, store, status
│   ├── fitting/             the generic fit engine
│   ├── io/                  the file readers
│   ├── plotting/            styles and generic plots
│   ├── plugins/rheology/    rheology steps, ReSpect, models, plots
│   ├── plugins/dsc/         DSC steps and plots
│   └── cli.py               the command line
├── templates/               project.yaml, project.xlsx, tutorial notebooks
├── examples/
│   ├── sample_project/      three latexes; the tests use it
│   └── latex/               the fit protocols of the paper as saved parameter sets
├── native/                  C++ sources of pyKWW and pyLP2R
├── tests/                   core, pipeline and native tests
└── docs/                    documentation
```

## Tests

```bash
python -m pytest tests/core                  # the package mechanism and the plots
python -m pytest tests/pipeline              # the sample project (about 2 min)
python -m pytest tests/native -m "not slow"  # pyLP2R against the program LP2R
```

The tests in `tests/core` and `tests/pipeline` do not examine the numerical results of rheology.
`tests/native` compares `pyLP2R` with the original LP2R program. Without the program, the comparison tests skip.
See [tests/BUILD.md](tests/BUILD.md) for the builds.

## Documentation

| Document | Contents |
|---|---|
| [docs/README.md](docs/README.md) | The index of the documentation. |
| [docs/nomenclature.md](docs/nomenclature.md) | The terms of the package. |
| [docs/basic_classes.md](docs/basic_classes.md) | The project classes, sheet rows, curves, results and steps. |
| [docs/runner.md](docs/runner.md) | How `proj.run` selects targets, resolves parameters and writes results. |
| [docs/fingerprinting.md](docs/fingerprinting.md) | How the fingerprint finds changes. |
| [docs/store_load.md](docs/store_load.md) | The records, the arrays files, versions and the trash. |
| [docs/extending.md](docs/extending.md) | How to add plugins, steps, models, readers and techniques. |

## Third-party code

This repository contains modified copies of the code in this table.
Each copy keeps the copyright and the licence of its authors.

| Code | Authors | Licence | Where | Notice |
|---|---|---|---|---|
| LP2R 1.1 (the C++ core of `pyLP2R`) | Chinmay Das, Daniel J. Read | GPL-3.0-or-later | `native/pyLP2R/` | [native/pyLP2R/README.md](native/pyLP2R/README.md) |
| KWW (`kww.c` of libkww) | Joachim Wuttke | GPL-3.0-or-later | `native/pyKWW/src/`, `native/pyLP2R/src/Rheology/` | [native/pyKWW/README.md](native/pyKWW/README.md) |
| ReSpect (pyReSpect-freq) | Sachin Shanbhag | MIT | `src/poly_package/plugins/rheology/respect/` | [LICENSE](src/poly_package/plugins/rheology/respect/LICENSE) |

The notices give the origin of each copy and the changes.

- The original LP2R program is at <https://github.com/chinmaydaslds/LP2R>.
- The original KWW code is at <http://apps.jcns.fz-juelich.de/doku/sc/kww>.
- The original ReSpect code is at <https://github.com/shane5ul/pyReSpect-freq>.

If you use the CRS step (`rheology.crs`), also cite the ReSpect papers:

- S. Shanbhag, *Rheologica Acta* (2020).
- S. Shanbhag, *Macromolecular Theory and Simulations* (2019).
- F. Takeh and S. Shanbhag, *Applied Rheology* (2013).

If you use the LP2R model (`rheology.lp2r`), also cite the LP2R paper of C. Das and D. J. Read.

If you use the KWW model or the LP2R model, also cite J. Wuttke, *Algorithms* 5, 604–628 (2012), doi:10.3390/a5040604.

## Licence

© 2025–2026, Riccardo Biella.

This work is licensed under the GNU General Public License, version 3 or later (GPL-3.0-or-later). See [LICENSE](LICENSE).

The third-party code keeps its own licence (see [Third-party code](#third-party-code)).
The LP2R code and the KWW code have the licence GPL-3.0-or-later. The ReSpect code has the MIT licence.
