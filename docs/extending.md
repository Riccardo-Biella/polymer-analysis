# Extending poly_package

This document tells you how to add a technique, an analysis step, a fit model or a file reader.
It uses ASD-STE100 (Simplified Technical English).
The terms are in [nomenclature.md](nomenclature.md).

The package has a small core and plugins.
The core runs the steps, keeps the records and draws generic plots. It knows no technique.
Each technique is a plugin. The plugins `rheology` and `dsc` come with the package.
They use the same public API as your plugins. Use them as examples.

---

## 1. The extension points

Import all templates and functions from one module: `poly_package.api`.

| Extension point | Template | Contract |
|---|---|---|
| Curves | subclass `CurveSet` | A dataclass. It declares `x_field`, `y_fields`, `optional_fields`, `std_fields`, `x_scale` and `units`. |
| Result | subclass `Result` | A dataclass. Save, load and average come from the field types. |
| File reader | `register_reader(fmt, kind, func)` | `func(path)` returns a curve set, or a list of curve sets. |
| Analysis step | `@analysis_step` on a function | Positional arguments are the inputs. Keyword-only arguments are the parameters. The function returns one result. |
| Fit model | subclass `Model` | `variables` is a tuple of `FitVariable`. `evaluate(x, *values)` is a pure function. `estimate(...)` is optional. |
| Fit | `fit_models(models, data, ...)` | It fits a sum of models to any curve set. It returns a `ModelFit`. |
| Plugin | a module or a package | It registers the items above when Python imports it. |

The result types connect the steps.
The type annotation of an upstream argument is the contract.
Before the first target, the runner compares the annotation with the output type of the upstream step:

```
StepError: rheology.fit: input 'crs' expects CRSResult, but rheology.import_mc gives MCResult
```

`proj.check()` also does this check for all steps.

---

## 2. Plugins

The package loads plugins from three places:

1. The plugin folder `src/poly_package/plugins/`. The package imports each module and each package in this folder one time, at start.
2. The key `plugins:` in `project.yaml`. It contains module names, or paths relative to the project folder.
3. A plain `import` in a notebook.

```
src/poly_package/plugins/
├── rheology/          # shipped
├── dsc/               # shipped
├── my_tensile.py      # your plugin: one file ...
└── lab_models/        # ... or a package folder
```

```yaml
# project.yaml
plugins:
  - plugins/my_crs_method.py      # relative to the project folder
  - lab_rheology_models           # an installed module
```

To make a plugin:

1. Make a file or a package folder in the plugin folder.
2. Import the templates from `poly_package.api`.
3. Import plot helpers from `poly_package.plotting` only.
4. Do not import other modules of the core.
5. Run `proj.check()`. It shows a plugin that does not load.

Each record of a plugin step keeps the plugin file (`code.plugin`) and its SHA-1 (`code.plugin_sha1`).
A step from a notebook gets `code.plugin: <notebook>`.
`analysis_steps.list()` shows the plugin of each step.

A plugin that does not load gives a warning. The other plugins load.

### 2.1 Edit a plugin

The package loads a plugin of `project.yaml` again when its file changes. You do not restart the notebook.

The source of the plugin is not part of the fingerprint. Only `code_version` is part of it.
Thus an edit (for example a new name or a comment) does not make the results out of date.
To develop a step, do these steps:

1. Edit the step function.
2. Run the step on one target with `force=True`, for example `proj.run("rheology.crossover", only="X-1", force=True)`.
3. Examine the result. Do steps 1 to 3 again if necessary.
4. When the calculation is final, increase `code_version`. Then all old results of the step are out of date.

The record keeps `code.plugin_sha1`, `code.git` and `code.dirty`. Use them to find the code that made a result.

---

## 3. Procedure: add a model to rheology

1. Make a plugin file, for example `plugins/lab_models.py`.
2. Subclass `Model`. Give `name`, `output` and `variables`.
3. Write `evaluate(self, x, *values)`. Return G′ and G″ together (2n values) for `MasterCurve`.
4. Give the fit variables a `kind` if the rheology estimates apply: `modulus`, `time` or `width`.
5. Write `estimate(self, feature)` if the model can get start values from one CRS feature.
6. Run `proj.run("rheology.fit", model=[...])` with the name of the model.

```python
import numpy as np

from poly_package.api import FitVariable, Model
from poly_package.plugins.rheology.data import MasterCurve


class MaxwellMode(Model):
    """One Maxwell mode."""

    name = "MaxwellMode"
    output = MasterCurve
    variables = (FitVariable("G", "Pa", (0, np.inf), kind="modulus"),
                 FitVariable("tau", "s", (0, np.inf), kind="time"))

    def evaluate(self, omega, G, tau):
        wt = omega * tau
        return np.concatenate((G * wt**2 / (1 + wt**2), G * wt / (1 + wt**2)))

    def estimate(self, feature):          # one CRS feature for each component
        return [feature.area, feature.tau]
```

The rheology fit uses the model on the master curve and on the CRS.
A model that gives a CRS (`output = CRSData`) is also correct. The fit converts the values to the target domain.
The kinds give the bounds from the measured window. A variable without a kind uses its limits.
The limits are physical limits. Do not put values tuned on one material into the limits.

---

## 4. Procedure: add a technique

The `dsc` plugin is the example. Its files are in `src/poly_package/plugins/dsc/`.

### 4.1 Curve set

1. Make a dataclass that subclasses `CurveSet`.
2. Give the x field, the y fields and the optional fields.
3. Give `std_fields` if an average must keep the standard deviation.
4. Give `x_scale = "linear"` if the x axis is linear. The default is `"log"`.

```python
@dataclass
class DSCData(CurveSet):
    T: np.ndarray
    H: np.ndarray
    dHdt: Optional[np.ndarray] = None
    H_std: Optional[np.ndarray] = None
    dHdt_std: Optional[np.ndarray] = None
    t: Optional[np.ndarray] = None

    x_field = "T"
    y_fields = ("H",)
    optional_fields = ("dHdt", "H_std", "dHdt_std", "t")
    std_fields = {"H": "H_std", "dHdt": "dHdt_std"}
    x_scale = "linear"
    units = {"T": "°C", "H": "mW/g", "dHdt": "mW/(g·°C)", "t": "min"}
```

An optional field with an entry in `std_fields` (here `dHdt`) also gets an average, if all members have it.

### 4.2 Result type

1. Make a dataclass that subclasses `Result`.
2. Use curve sets, lists of curve sets, results, arrays and plain values as fields.
3. Do not write `pack` or `unpack`. The field types give them.

```python
@dataclass(repr=False)
class DSCResult(Result):
    cycles: list[DSCData] = field(default_factory=list)
```

The store writes the arrays into the `.npz` file and the other values into the record.
A field with the type `CurveSet` itself also keeps the class name in the record.

### 4.3 File reader

1. Write a function `func(path)` that returns a curve set or a list of curve sets.
2. Register it with `register_reader(format, kind, func)`.
3. For a text table, use `loadtxt_reader(...)`.

```python
register_reader("tainstruments", "dsc", read_tainstruments)
register_reader("reptate", "mc", loadtxt_reader(
    encoding="utf-8", usecols=(0, 1, 2), skiprows=4, delimiter="\t",
    make=lambda d: MasterCurve(omega=d[:, 0], G_prime=d[:, 1], G_double_prime=d[:, 2])))
```

The readers do not write files. A reader can clean the text in memory (`clean=`).

### 4.4 Import step

1. Write a function with a `Path` input from `DataFile(key)`.
2. Call `read(path, fmt, kind)`. Make the format a parameter.
3. Return the result.

```python
@analysis_step("dsc.import", code_version=2, output=DSCResult,
               inputs={"path": DataFile("raw_file")})
def import_dsc(path: Path, *, dsc_format: str = "TAInstruments", T_cutoff: float = 3.0,
               deriv_sigma: float = 75.0) -> DSCResult:
    """Read the cycles of one DSC run, clean them and calculate dH/dT."""
    cycles = read(path, dsc_format, "dsc")
    return DSCResult(cycles=[derivative(cut_ends(clean_nan(c), T_cutoff), deriv_sigma)
                             for c in cycles])
```

The key `raw_file` comes from the `file` column of the measurements sheet.
Other keys come from a template in `project.yaml` or from a column with the same name.

### 4.5 Analysis steps

1. Give the upstream results as positional arguments. Annotate them with their result types.
2. Give the parameters as keyword-only arguments. Their defaults are the code defaults.
3. Give a material property as an input: `MaterialProperty("Mw")`.
4. Return one result. Use `ScalarResult` for named numbers.
5. Make a window or a range that depends on the material a `REQUIRED` parameter. Put the values for one group of materials into a saved parameter set.
6. If the step calculates a value from the data, put the value and its origin into the result.

```python
@analysis_step("dsc.tg", code_version=1, output=ScalarResult, inputs={"dsc": "dsc.import"})
def tg(dsc: DSCResult, *, cycle: int = 2, T_window: list = REQUIRED, base_before: list = REQUIRED,
       base_after: list = REQUIRED, deriv_sigma: float = 75.0) -> ScalarResult:
    """Glass transition temperature of one cycle, by the tangent method."""
    c = select_cycle(dsc, cycle)
    r = tangent_tg(c.T, c.H, ...)
    return ScalarResult(values={"Tg_onset": ..., "Tg_inflection": ..., "Tg_end": ...},
                        arrays={"T": ..., "H": ..., "tangent": ...})   # the arrays are for the plots
```

`dsc.enthalpy` is an example of point 6: without `heating_rate`, it calculates the rate from the time column.
The output `heating_rate_from` gives the origin.

### 4.6 Average

You do not register an average step.
`proj.average("dsc.import")` works for each step with one result per measurement.

### 4.7 Plots

1. Use `poly_package.plotting.plot_curves` for the curves of any curve set.
2. Use `plot_model_fit` for a `ModelFit`.
3. Write a special plot in your plugin. Use the helpers of `poly_package.plotting`.

```python
items = proj.collect("dsc.import", materials=["WB100-44"])
fig = pl.plot_curves(items, lambda r: r.cycles[1])
```

The special plots of DSC are in `poly_package.plugins.dsc.plots`: `plot_dsc` (H and dH/dT of one cycle, with Tg markers),
`plot_tg` (the tangent construction of one run) and `plot_enthalpy` (the baseline and the area of one run).
A plot does not calculate. If a plot needs a line or a point, the step puts it into the result arrays.

The axes come from the curve set: `x_scale` gives the x scale, and `units` gives the labels.
The bands come from `std_fields`.

---

## 5. Fits on any data

`fit_models` fits a sum of models to one curve set of any type.

```python
class TgStep(Model):
    name = "TgStep"
    output = DSCData
    variables = (FitVariable("H0", "W/g"), FitVariable("dH", "W/g"),
                 FitVariable("Tg", "°C"), FitVariable("w", "K", (0, np.inf)))

    def evaluate(self, T, H0, dH, Tg, w):
        return H0 + dH / (1 + np.exp(-(T - Tg) / w))


cycle = proj.load("dsc.import", "WB100-44-1-DSC").cycles[1]
fit = fit_models([TgStep()], cycle.crop(40, 120), p0=[0.1, -0.05, 60, 3], weights=None)
```

A fit step returns the `ModelFit`. Then the runner keeps it, `proj.table` shows its values, and `proj.average` averages it.

| Field of `ModelFit` | Class | Content |
|---|---|---|
| `fit_values` | `FitValues` | Labels, units, start values, fitted values, fixed flags, bounds. An average also has `p_fit_std` and `n`. |
| `fit_curves` | `FitCurves` | The data, the start curve, the fit curve and the components. They have the curve type of the data. |
| `info` | dict | r², sse, success, message, number of evaluations, weights, origin of the start values and of the bounds. |

The objective is the sum of the squared, weighted residuals.
The weights are `None`, `"y"`, `"sqrt(y)"` or `"logarithmic"`.
`least_squares(predict, y, p0, ...)` is the optimizer alone. Use it for a model that is not a sum of curves.

If `p0` is `None` and the fit has one model with an estimate, the estimate gives the start values.
`info["p0_from"]` then tells the origin.

---

## 6. Averages

`average(results, log=False, n_points=100)` is a free function. It accepts a list of results of one type:

```python
fits = [proj.load("rheology.fit", i) for i in ids]
average(fits)                              # the full fit
average([f.fit_values for f in fits])      # mean and standard deviation of each value
average([f.fit_curves for f in fits])      # mean curves, with standard deviation
```

The default rule works field by field:

| Field | Average |
|---|---|
| A curve set | A common grid on the overlap of the members. The mean, and the standard deviation in `std_fields`. |
| A list of curve sets | Item by item. All members must have the same number of items. |
| A result | The average of that result type. |
| `None` in one member | `None`. |
| `err_scale` | `"log10"` or `"linear"`. The plots read it. |
| Another field | The value if all members have the same value, else the default. |

`ScalarResult` has its own average: the mean and the standard deviation of each number.
It uses only the finite values. If some members have NaN, `<name>_n` gives the number of finite values.

A result type overrides `average` only when the rule is not correct for it.
`not_averaged` gives fields that keep their default (for example the shift factors of `MCResult`).

---

## 7. Registries

A registry is a dictionary. It maps a name to a class or a function.
Python fills it during the import, when it runs a decorator or defines a subclass.
The records contain only names. The registries change the names back into code.

| Registry | Key | Filled by |
|---|---|---|
| `REGISTRY` | step name | `@analysis_step` |
| `RESULT_TYPES` | class name of a result | the class definition |
| `CURVE_TYPES` | class name of a curve set | the class definition |
| `MODELS` | model name | the class definition |
| `READERS` | (format, kind) | `register_reader` |

A second registration with the same name and the same module replaces the first one.
This occurs when a notebook cell runs again.
A registration from a different module causes an error:

```
UserError: Model 'KWW' is already registered by poly_package.plugins.rheology.models.rheo_models.KWW.
Use a different name in my_plugin.KWW
```

---

## 8. The analysis context

A step function can have the keyword argument `ctx`.
The runner then gives it an `AnalysisContext`. `ctx` is not a parameter.

| Field | Content |
|---|---|
| `target`, `material`, `version` | The ids of this result. |
| `files_dir` | A folder for extra files of the result (only with `writes_files=True`). |
| `input_params` | The parameter values of each upstream record. |

`rheology.split_by_T` uses `files_dir`. `rheology.fit` uses `input_params` for the ReSpect settings of the input CRS.

---

## 9. Rules

- A step function does not print or plot. Only an import step reads a file. A step writes files only into `ctx.files_dir`.
- Increase `code_version` when the calculation changes. Then the old results are out of date. The package does not find edits of the code itself (see 2.1).
- A value that the step estimates from the data is not a parameter. Put the value and its origin into the result.
- Do not ship start values or bounds that are tuned on one material. Put them in a saved parameter set.
- Raise `UserError` (or `StepError`) for a problem that the user can correct. Give the correction in `hint=`.
- Annotate the upstream arguments with their result types.
