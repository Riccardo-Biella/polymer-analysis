# Basic data classes and project classes

This document describes the main classes in `poly_package`.
A data class contains named fields.
The package uses Python `dataclass` types for sheet rows, curve sets, results, records, and run reports.

The [nomenclature](nomenclature.md) defines the project terms.
The [extension guide](extending.md) gives the procedures for new plugins.

## 1. Class relationships

`Project` connects the settings, the sheets, and the store.
The runner uses these objects to call an analysis step.
The step returns a result.
The store writes the result arrays and its record.

```mermaid
flowchart TD
    Project --> ProjectSettings
    Project --> Sheets
    Project --> Store
    Sheets --> Material
    Sheets --> Measurement
    Sheets --> FigureRow
    AnalysisStep --> Result
    Result --> CurveSet
    Store --> Record
```

The arrows show use or containment.
They do not show Python inheritance.

## 2. Project and sheet classes

Source files: [project.py](../src/poly_package/core/project.py),
[settings.py](../src/poly_package/core/settings.py), and [sheets.py](../src/poly_package/core/sheets.py).

| Class | Purpose | Main fields or access points |
|---|---|---|
| `Project` | Connects one study folder to the package. | `root`, `analysis_root`, `settings`, `sheets`, `store`, `hash_cache` |
| `ProjectSettings` | Contains the settings from `project.yaml`. | `data_root`, `techniques`, `params`, `plugins`, `plot_style`, `trash_days` |
| `Sheets` | Contains all sheet rows and their units. | `source`, `materials`, `measurements`, `figure_sets`, `units`, `issues` |
| `Material` | Describes one formulation. | `id`, `label`, `aliases`, `properties`, `row` |
| `Measurement` | Describes one instrument run on one material. | `id`, `material`, `technique`, `file`, `active`, `files`, `params`, `extra`, `row` |
| `FigureRow` | Describes one material in one figure set. | `figure`, `material`, `x_value`, `legend_label`, `order`, `row`, `extra` |

`Sheets.materials` and `Sheets.measurements` are dictionaries with ids as keys.
`Sheets.figure_sets` is a list of `FigureRow` objects.
`Sheets.measurements_of()` returns measurement objects in sheet order.
Its default selection contains only active measurements.

`Material.properties` contains material values from the materials sheet.
`Measurement.files` contains paths from file columns.
`Measurement.params` contains parameter values by action.
For example, `{"crs": {"FreqEnd": 2}}` gives a sheet value for the `rheology.crs` step.
`Measurement.template_fields()` gives `id`, `source_name`, and `material` for file templates.

`Project(root)` requires an existing folder.
The constructor does not read the settings or the sheets.
`Project.refresh()` reads them and loads the project plugins.
The first access to `settings` or `sheets` also calls `refresh()` when necessary.
`run()`, `check()`, `status()`, and `explain()` call `refresh()` directly.

### Procedure: inspect the project data

1. Set `project_root` to the absolute path of your project folder.
2. Run this code.

```python
from poly_package import Project

proj = Project(project_root)
proj.refresh()

for material in proj.sheets.materials.values():
    measurements = proj.sheets.measurements_of(material.id)
    print(material.id, material.label, len(measurements))
```

The package reads the data root and the sheets.
It writes analysis files under `analysis/`.
It does not write into the data root or the sheets.

## 3. Curve sets

Source file: [data.py](../src/poly_package/core/data.py).

`CurveSet` is the base class for curves with one common x array.
Each y channel has one array.
Optional arrays can contain standard deviations or other data.
Each subclass declares the field names and the units as class attributes.

| Class attribute | Meaning |
|---|---|
| `x_field` | Name of the x array field. |
| `y_fields` | Names of the y channel fields. |
| `optional_fields` | Names of the optional array fields. |
| `std_fields` | Dictionary from a channel name to its standard deviation field. |
| `x_scale` | `"log"` or `"linear"` for the average grid and plots. |
| `units` | Dictionary from a field name to its unit. |

The constructor converts declared array values to NumPy arrays.
It checks that each present y array and optional array has the same length as the x array.
It does not convert units or sort the points.

| Method | Result |
|---|---|
| `x()` | The x array. |
| `channels()` | A dictionary of the y arrays. |
| `errors()` | A dictionary of the optional arrays, including `None` values. |
| `crop(lo, hi)` | A new curve set with points inside the inclusive x limits. |
| `to_arrays(prefix="")` | A dictionary of present arrays. |
| `from_arrays(arrays, prefix="")` | A new curve set from an array dictionary. |
| `average(members, log=False, n_points=100)` | Mean curves on a common grid within the x overlap. |

The average uses `x_scale` for the grid.
The `log` argument selects the mean of log10 y values.
With `log=True`, all interpolated y values must be positive.
The result contains geometric means and standard deviations in log10 units.
The default average uses sample standard deviations when more than one member exists.

### Curve sets in the plugins

Source files: [rheology/data.py](../src/poly_package/plugins/rheology/data.py)
and [dsc/data.py](../src/poly_package/plugins/dsc/data.py).

| Class | x array | y channels | Purpose |
|---|---|---|---|
| `MasterCurve` | `omega` | `G_prime`, `G_double_prime` | A rheology master curve. |
| `CRSData` | `lambda_` | `H` | A continuous relaxation spectrum. |
| `TTSShiftFactors` | `T` | `aT` | Shift factors, with optional `bT`. |
| `RawData` | `omega` | `G_prime`, `G_double_prime`, `T` | Frequency sweeps at one or more temperatures. |
| `TRamp` | `T` | `G_prime`, `G_double_prime`, `delta` | A temperature ramp. |
| `DSCData` | `T` | `H` | The heat flow of one DSC cycle. |

`RawData.compute_delta()` returns the stored value or calculates it from the modulus arrays.
`RawData.compute_modGstar()` returns the stored modulus magnitude or calculates it from the modulus arrays.

## 4. Results

Source files: [result_types.py](../src/poly_package/core/result_types.py),
[rheology/result_types.py](../src/poly_package/plugins/rheology/result_types.py),
and [dsc/result_types.py](../src/poly_package/plugins/dsc/result_types.py).

`Result` is the base class for analysis outputs.
A result subclass normally uses `@dataclass(repr=False)`.
Its field types control the default `pack()`, `unpack()`, and `average()` methods.
Subclass creation registers the result class under its class name.

| Method or attribute | Purpose |
|---|---|
| `pack()` | Returns `(arrays, scalars)` for storage. |
| `unpack(arrays, scalars)` | Constructs the result from those dictionaries. |
| `average(members, log=False, n_points=100)` | Combines result fields according to their types. |
| `numbers(outputs)` | Selects named numbers from record outputs for result tables. |
| `not_averaged` | Names fields that use their defaults in an average. |
| `type_name` | Gives the result type name for the record. |

`pack()` and `unpack()` do not read or write files.
The [store and load document](store_load.md) explains the array names and the record layout.

| Result class | Main contents |
|---|---|
| `ScalarResult` | Named values and optional arrays. |
| `MCResult` | A `MasterCurve`, optional shift factors, and `err_scale`. |
| `CRSResult` | A `CRSData`, optional `lamC`, and `err_scale`. |
| `RawResult` | A `RawData`. |
| `SplitResult` | Temperature values and names of extra files. |
| `DSCResult` | A list of `DSCData` cycles. |
| `ModelFit` | Model names, fitted values, fit curves, and fit information. |
| `FitResult` | A rheology `ModelFit` with optional curves in the other domain. |
| `FitAverage` | Fitted means and standard deviations from old average records. |

The generic `average(results)` function requires at least one result.
All results must have the same concrete type.
The default result average combines curve sets and nested results through their own average methods.
Other fields retain a common value or use their default when member values differ.
A field without a common value or a default causes an error.

`MCResult` excludes shift factors from its average.
`RawResult` has no average because its frequency values repeat between temperatures.
`DSCResult` averages cycles by position and requires the same cycle count in each member.
`ScalarResult` calculates means and standard deviations from finite numeric values.

### Procedure: construct and pack a result

1. Run this example.

```python
import numpy as np

from poly_package.plugins.rheology.data import MasterCurve
from poly_package.plugins.rheology.result_types import MCResult

mc = MasterCurve(
    omega=np.array([1.0, 10.0, 100.0]),
    G_prime=np.array([100.0, 300.0, 900.0]),
    G_double_prime=np.array([200.0, 400.0, 800.0]),
)
result = MCResult(mc=mc)
arrays, scalars = result.pack()
restored = MCResult.unpack(arrays, scalars)

print(sorted(arrays))
print(restored.mc.x())
```

The array keys include `mc.omega`, `mc.G_prime`, and `mc.G_double_prime`.
The scalar dictionary contains `err_scale` and `n_points`.

## 5. Analysis and run classes

Source files: [analysis_steps.py](../src/poly_package/core/analysis_steps.py),
[params.py](../src/poly_package/core/params.py), and [runner.py](../src/poly_package/core/runner.py).

| Class | Purpose |
|---|---|
| `AnalysisStep` | Contains the registered function, input sources, output type, parameter defaults, target kind, and code version. |
| `DataFile` | Describes a measurement file input through its file key and `required` flag. |
| `MaterialProperty` | Describes a material input through its property name and `required` flag. |
| `Upstream` | Describes an upstream result through its step, version, and `required` flag. |
| `Param` | Contains one resolved parameter value and its source. |
| `AnalysisContext` | Gives the step its target id, material id, version, extra files folder, and upstream parameter values. |
| `Call` | Contains the saved set name, notebook values, target overrides, and upstream version selections for one target. |
| `Plan` | Contains the resolved parameters, input references, record entries, fingerprint, and optional output subfolder for one target. |
| `TargetOutcome` | Contains the outcome of one target in one run. |
| `RunReport` | Contains the step, version, and target outcomes for one run. |

`DataFile`, `MaterialProperty`, and `Upstream` are frozen data classes.
They describe input sources.
They do not contain the input data.
The runner replaces these descriptions with paths, property values, or loaded results before the function call.

An `AnalysisStep` describes the same function for all targets.
`Call` and `Plan` describe one target at a time.
`Call` and `Plan` are internal runner classes.
Plugins import the public classes from `poly_package.api`.

`RunReport.counts` gives totals by outcome.
`RunReport.ok` is false when a target has status `failed` or `error`.
`RunReport.table` gives a pandas table of the outcomes.
The [runner document](runner.md) explains these outcomes and the execution order.

## 6. Store and record classes

Source files: [store.py](../src/poly_package/core/store.py),
[record.py](../src/poly_package/core/record.py), and [fingerprint.py](../src/poly_package/core/fingerprint.py).

| Class | Purpose |
|---|---|
| `Store` | Reads and writes records, arrays files, extra files, and derived indexes under `analysis/`. |
| `Record` | Contains result identity, inputs, parameter values and sources, outputs, status, fingerprint, and code information. |
| `FileHashCache` | Reuses a file SHA-1 when its resolved path, modification time, and size match the cached entry. |

The YAML record is the source of truth for a result.
The arrays file contains the numerical arrays.
The record refers to that file through `outputs.arrays`.
`Record.ok` checks for record status `ok`.
`Record.param_values()` returns parameter values without their sources.

The [store and load document](store_load.md) explains persistence.
The [fingerprint document](fingerprinting.md) explains change detection and the file hash cache.

## 7. Fit classes

Source files: [model.py](../src/poly_package/fitting/model.py),
[results.py](../src/poly_package/fitting/results.py), and [engine.py](../src/poly_package/fitting/engine.py).

| Class | Purpose | Main fields or methods |
|---|---|---|
| `FitVariable` | Describes one quantity that a fit can change. | `name`, `unit`, `limits`, `kind`, `description` |
| `Model` | Defines a pure function of x and fit variables. | `name`, `output`, `variables`, `evaluate()`, optional `estimate()` |
| `FitOutcome` | Contains the output of `least_squares()`. | Start values, fitted values, fixed flags, bounds, success, error sum, message, evaluation count. |
| `FitValues` | Contains fitted values and their labels, units, start values, fixed flags, and bounds. | `p_fit`, `params`, optional `p_fit_std`, `n` |
| `FitCurves` | Contains curves for one fit domain. | `data`, `init`, `fit`, `components` |
| `ModelFit` | Combines the fitted values, fit curves, and fit information. | `models`, `fit_values`, `fit_curves`, `info`, `params` |

`FitVariable` is a frozen data class.
`Model` is a base class with calculation methods.
`FitValues`, `FitCurves`, and `ModelFit` inherit from `Result`.
`FitOutcome` is an optimizer output, not a stored result type.

A fit variable belongs to a model.
A parameter belongs to an analysis step.
`FitValues.params` gives fitted values by label.
It does not give analysis step parameters.

## 8. Checks, errors, and plot data

| Class | Purpose | Source |
|---|---|---|
| `Issue` | Describes one check problem with its level, message, sheet, row, and id. | [sheets.py](../src/poly_package/core/sheets.py) |
| `CheckReport` | Contains issues and gives `ok`, `errors`, `warnings`, and `to_frame()`. | [check.py](../src/poly_package/core/check.py) |
| `PolyError` | Base class for package errors. | [errors.py](../src/poly_package/core/errors.py) |
| `UserError` | Contains an error message and correction details for the user. | [errors.py](../src/poly_package/core/errors.py) |
| `ConfigError` | Identifies a settings error. | [errors.py](../src/poly_package/core/errors.py) |
| `SheetError` | Identifies a sheet error. | [errors.py](../src/poly_package/core/errors.py) |
| `StepError` | Identifies an invalid step call. | [errors.py](../src/poly_package/core/errors.py) |
| `InputMissing` | Identifies a missing file or upstream result. | [errors.py](../src/poly_package/core/errors.py) |
| `PlotItem` | Contains one material label, member results, optional average, x value, and source references. | [select.py](../src/poly_package/plotting/select.py) |

`CheckReport` inherits from `list`.
Warnings do not make `CheckReport.ok` false.
The error classes inherit from `UserError`, except `PolyError` and `UserError` themselves.
`PlotItem` contains results that already exist.
Plot functions use these results to draw figures.
