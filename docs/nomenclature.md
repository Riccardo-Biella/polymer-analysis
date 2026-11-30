# Nomenclature

This document defines the terms of `poly_package`.
Use these terms in the code, in the docstrings and in the documentation.
Each term has one meaning only.

---

## 1. Data and project

| Term | Definition | In the code |
|---|---|---|
| **Project** | One folder with the settings, the sheets, the records and the figures of one study. | `Project` (`core/project.py`) |
| **Data root** | The folder with the data files. The package reads this folder. It never writes into it. | `ProjectSettings.data_root` |
| **Sheet** | One table that the user writes: `materials`, `measurements` or `figure_sets`. The package never writes into a sheet. | `Sheets` (`core/sheets.py`) |
| **Material** | One formulation. A material has properties, for example `Mw` or `Tg`. One row of the `materials` sheet. | `Material` |
| **Property** | One value of a material, in one column of the `materials` sheet. | `Material.properties` |
| **Technique** | One type of instrument or method, for example `rheology` or `dsc`. A plugin gives the steps of a technique. | first part of a step name |
| **Measurement** | Data from an instrument, and only data from an instrument. One run, on one material, with one technique. One row of the `measurements` sheet. | `Measurement` |
| **Data file** | One file that an instrument or an external program (for example RepTate) made. It is in the data root. | `DataFile` |

A measurement is never the output of a calculation in this package.
A calculation makes a **result**, not a measurement.

---

## 2. Analysis steps

| Term | Definition | In the code |
|---|---|---|
| **Analysis step** | One registered calculation. Its name has the form `<technique>.<action>`, for example `rheology.crs`. The import steps are also analysis steps. | `AnalysisStep`, `@analysis_step` (`core/analysis_steps.py`) |
| **Action** | The second part of a step name, for example `crs` or `fit`. | `AnalysisStep.action` |
| **Step function** | The Python function of an analysis step. It receives inputs and parameters. It returns one result. Only an import step reads a file. | `AnalysisStep.func` |
| **Registry** | A dictionary that maps a name to code. The records contain only names. The registries change them back into code. Python fills a registry at import. | `REGISTRY` (steps), `RESULT_TYPES`, `CURVE_TYPES`, `MODELS`, `READERS` (`core/registry.py`) |
| **Code version** | An integer of an analysis step. Increase it when the calculation changes. Then all old results of the step are out of date. | `code_version` |
| **Upstream step** | An analysis step whose result is an input of a different step. `rheology.import_mc` is upstream of `rheology.crs`. | `Upstream` |
| **Downstream step** | An analysis step that uses the result of a different step as an input. | — |
| **Analysis context** | Extra data for a step function that has a `ctx` argument: the target, a folder for extra files, the parameters of the upstream records. It is not a parameter. | `AnalysisContext` |
| **Input type check** | Before the first target, the runner compares the annotation of each upstream argument with the output type of the upstream step. | `check_inputs` |

The `AnalysisStep` object contains the fixed data of one step: its name, input sources, parameters, output type and code version.
It is the same for all targets.

---

## 3. Targets and inputs

| Term | Definition | In the code |
|---|---|---|
| **Target** | The item that one result belongs to. Its id is the first part of the record name. A target is a measurement or a material. | `<target id>__<version>.yaml` |
| **One result per measurement** | The step makes one result for each active measurement of its technique. The target is the measurement. Most steps are of this kind. | `one_result_per="measurement"` |
| **One result per material** | The step makes one result for each material. The target is the material. The average is of this kind. | `one_result_per="material"` |
| **Input source** | The description of one input in an analysis step: where the input comes from, the default version, and "required" or "optional". It contains no data. | `DataFile`, `MaterialProperty`, `Upstream` |
| **Input** | The real object that a step function receives as a positional argument, for one target. | a `Path`, a value or a `Result` |
| **Member** | One result of one measurement that an average uses. | `Record.members` |

The target is not the input. The target answers the question "whose result is this?".
For example, the CRS of measurement `D-298-3` belongs to `D-298-3`, but its input is the `import_mc` result of `D-298-3`.
The average of the CRS of material `WB100-44` belongs to `WB100-44`. Its inputs are the CRS results of the measurements of `WB100-44`.

An input source has one of three kinds:

| Kind | In the code | The step function receives | The record keeps it in |
|---|---|---|---|
| A data file of the measurement | `DataFile("mc_file")` | the `Path` of the file | `raw_files` (path, SHA-1) |
| A property of the material of the target | `MaterialProperty("Mw")` | the value from the materials sheet | `properties` (property, value) |
| The result of an upstream step, for the same target | `Upstream("rheology.import_mc")` | the `Result` object | `inputs` (step, version, fingerprint) |

The runner uses the input sources and the target to gather the inputs (`gather_inputs`).
All inputs are part of the fingerprint. A change of a data file, a property or an upstream result makes the result out of date.

A material property is data about the material. It is an input, not a parameter.
A value that describes a choice of the user (for example `M_kuhn`, a start value of the LP2R fit) is a parameter.

---

## 4. Parameters

| Term | Definition | In the code |
|---|---|---|
| **Parameter** | One setting of an analysis step. It is a keyword-only argument of the step function. | `AnalysisStep.params` |
| **Code default** | The default value of a parameter in the step function. | `def crs(mc, *, FreqEnd=3)` |
| **Required parameter** | A parameter without a code default. A source must give a value. | `REQUIRED` |
| **Parameter source** | The origin of one parameter value. The record keeps the source of each value. | `Param.source` |
| **Saved parameter set** | A named group of parameter values for one step, in `project.yaml`. | `params="paper"` |
| **Override** | Parameter values for one target only. | `overrides={"D-298-3": {...}}` |
| **Estimate** | A value that the step function calculates from its inputs when the parameter is `None`. It is not a parameter source. The result keeps the value and its origin. | `p0_from`, `bounds_from` in `info` of a fit |

The parameter sources, from low to high priority:

1. `default`: the code default.
2. `project.yaml`: the technique block of `project.yaml`.
3. `set:<name>`: a saved parameter set.
4. `notebook`: a keyword argument of `proj.run`.
5. `sheet`: a parameter column of the `measurements` sheet.
6. `override`: the `overrides` argument of `proj.run`.

Each source is a place where the user writes a value:

| | In a file | In the notebook |
|---|---|---|
| All targets | `project.yaml`, `set:<name>` | `notebook` |
| One target | `sheet` | `override` |

A source with a higher priority replaces the value of a source with a lower priority.

---

## 5. Results and storage

| Term | Definition | In the code |
|---|---|---|
| **Result** | The Python object that a step function returns. It contains curves and numbers. A result type is a dataclass. | `Result` and subclasses (`plugins/<technique>/result_types.py`) |
| **Curve set** | A group of curves with one common x array. Each curve is one y array. A result contains one or more curve sets. | `CurveSet` (`core/data.py`) and subclasses in the plugins |
| **Pack, unpack** | Change a result into arrays and scalars, and back. The default comes from the field types. These methods do not write files. | `Result.pack`, `Result.unpack` |
| **Record** | The YAML file of one result. It is the only source of truth. It gives the step, the version, the inputs, the parameters with their sources, the status and the numbers. | `Record`, `<id>__<version>.yaml` |
| **Arrays file** | The file with the arrays of one result. | `<id>__<version>.npz` |
| **Version** | A name for one set of results of a step. The default is `main`. | `version=` |
| **Fingerprint** | A code of 16 characters. It comes from the step name, the code version, the parameter values and the fingerprints of the inputs. | `fingerprint()` |
| **Store** | The part of the package that reads and writes records and arrays files in `analysis/`. | `Store` (`core/store.py`) |
| **Trash** | The folder `analysis/_trash/<date>/`. A replaced or removed record and its files go there. | `Store.trash()`, `Store.remove_record()` |
| **Out of date** | A result whose fingerprint is not equal to the fingerprint of a new calculation. An input, a parameter or the code version changed. | `proj.explain()` |

Examples of curve sets: a `MasterCurve` has the x array ω and the curves G′ and G″.
A `DSCData` has the x array T and the curve H. It is one **cycle**: one step of the DSC method (for example heat, cool, heat gives the cycles 0, 1 and 2).
`TTSShiftFactors` has the x array T and the curves aT and bT.
An `MCResult` contains both, because their x arrays are different.

The fingerprint does not include the version name or the parameter sources.
Two results with the same fingerprint are equal.

---

## 6. Runs

| Term | Definition | In the code |
|---|---|---|
| **Run** | One call of `proj.run`. A run applies one analysis step to all its targets. | `Project.run`, `runner.run` |
| **Runner** | The part of the package that does a run. It finds the targets, gathers the inputs, resolves the parameters, calls the step function and writes the record. | `core/runner.py` |
| **Run report** | The object that `proj.run` returns. It contains one target outcome for each target. | `RunReport` |
| **Target outcome** | What happened to one target in one run. | `TargetOutcome` (see section 7) |
| **Run log** | The file `analysis/runs.jsonl`. It has one line for each run. | `proj.history()` |

---

## 7. Status values

Three different status lists exist. Do not mix them.

**Status of a target outcome** (in a run report):

| Value | Meaning | Record |
|---|---|---|
| `computed` | The step function ran without an error. | A new record with status `ok`. |
| `skipped` | A record with status `ok` and the same fingerprint exists. | No change. |
| `failed` | The step function started and raised an exception. | A new record with status `failed`. |
| `error` | The step function did not start. For example, an input is missing. | No record. |

**Status of a record** (in the YAML file):

| Value | Meaning |
|---|---|
| `ok` | The record has a valid result. |
| `failed` | The record has the error and the traceback. It has no arrays. |

**State in the status table** (`proj.status()`):

| Value | Meaning |
|---|---|
| `ok` | The record is valid and not out of date. |
| `failed` | The record has status `failed`. |
| `out of date` | The record is valid, but it is out of date. |
| `missing` | No record exists. |

---

## 8. Plots

| Term | Definition | In the code |
|---|---|---|
| **Figure set** | The rows of the `figure_sets` sheet with the same figure name. They give the materials of one figure and their order. | `FigureRow` |
| **Plot item** | The results of one material for one plot: the member results and the average. | `PlotItem` |
| **Plot function** | A function that reads plot items and returns a figure. It does not calculate. | `plot_mc`, `plot_crs`, ... |

---

## 9. Extension

[extending.md](extending.md) gives the procedures.

| Term | Definition | In the code |
|---|---|---|
| **Plugin** | A Python module or package that registers analysis steps, result types, curve sets, models or readers when Python imports it. | a module |
| **Plugin folder** | The folder `src/poly_package/plugins/`. The package imports each plugin in it one time, at start. `rheology` and `dsc` are in it. | `PLUGIN_FOLDER` (`core/plugins.py`) |
| **Public API** | The module that a plugin imports its templates from. A plugin also imports `poly_package.plotting`. | `poly_package.api` |
| **Template** | A base class that a plugin subclasses: `CurveSet`, `Result` or `Model`. | — |
| **Reader** | A function that reads one file format and gives a curve set. It is registered by format and kind. | `register_reader`, `read` |
| **Model** | A pure function of x and of its fit variables. Its values are the y channels of its output curve set. | `Model` (`fitting/model.py`) |
| **Fit variable** | One quantity of a model that a fit can change, with its unit and its physical limits. It is not a parameter. | `FitVariable` |
| **Variable kind** | A tag of a fit variable. A technique uses it to estimate bounds. Rheology uses `modulus`, `time` and `width`. | `FitVariable.kind` |
| **Model fit** | The result of a fit: the fit values, the fit curves and `info`. | `ModelFit` |
| **Fit values** | The fitted value of each fit variable, with labels, units, start values, fixed flags and bounds. | `FitValues` |
| **Fit curves** | The data, the start curve, the fit curve and the components, all of the curve type of the data. | `FitCurves` |
| **Average function** | The function that averages a list of results of one type. `proj.average` uses it. | `average` |

A model has fit variables. An analysis step has parameters. The two terms do not mean the same thing.
The fit records made before phase E keep the fitted values in `outputs.params`. New fit records keep them in `outputs.fit_values.params`.

---

## 10. Open items

| Item | Problem | Status |
|---|---|---|
| `sheet` and `override` | The two sources do the same job (a value for one target). They can become one source, `target`. | not done (user decision) |
| `proj.explain()` | It does not find a change in `project.yaml` or in a saved set. Then `proj.status()` shows `ok`, but a new run calculates the result again. | open |

The names in the code agree with this document. The plan (`code_changes_plan.md`, tasks 2.10 and 2.11, and phase E) lists the old names and the removed sources.
Old records stay valid. Records made before task 2.11 can contain the sources `estimated (...)` and `material:<property>`.
