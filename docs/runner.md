# Runner function

The runner applies one analysis step to its targets.
A target is a measurement or a material.
The step definition selects the target kind.

The public function is `Project.run()`.
It reads `project.yaml` and the sheets again before each run.
It then calls `poly_package.core.runner.run()`.

The runner uses [basic classes](basic_classes.md), [fingerprints](fingerprinting.md), and the [Store](store_load.md).
[Nomenclature](nomenclature.md) defines the project terms.

## Public call

```python
report = proj.run(
    step,
    version="main",
    params=None,
    overrides=None,
    on=None,
    only=None,
    force=False,
    progress=print_progress,
    **kwargs,
)
```

| Argument | Function |
|---|---|
| `step` | The registered step name, for example `"dsc.tg"`. |
| `version` | The result version. The default is `"main"`. |
| `params` | The name of a saved parameter set in `project.yaml`. |
| `overrides` | Parameter values for each specified target: `{target_id: {parameter: value}}`. |
| `on` | Upstream result versions, by input argument name: `{"dsc": "source"}`. |
| `only` | One target selector, or an iterable of target selectors. |
| `force` | `True` makes the runner calculate again when an equal fingerprint exists. |
| `progress` | A function that receives event dictionaries. `None` stops progress output. |
| `**kwargs` | Parameter values for all selected targets. |

A result version identifies the output of this run.
An upstream version identifies an input to this run.
The `on` keys name input arguments, such as `dsc` or `mc`.
They do not name upstream steps.
Each omitted input uses the default version in its `Upstream` source.

Version names contain only letters, digits, periods, hyphens, and underscores.
They contain no double underscore (`__`).
An empty version name is not valid.

### Target selection

For a measurement step, the default targets are all active measurements of its technique.
A measurement id selects that measurement.
A material id selects its active measurements of the technique.
Repeated selectors do not repeat a target.
An explicit inactive measurement id gives an `error` outcome.
An unknown selector also gives an `error` outcome.

For a material step, the default targets are materials with measurements of the technique.
This selection includes materials whose measurements are all inactive.
The `only` argument accepts material ids for these steps.
The average input check rejects a material with no usable members.

Each `overrides` key must identify a selected target.
For a measurement step, this key is a measurement id.
For a material step, this key is a material id.

## Run sequence

The runner first checks the step definition and the arguments that apply to all targets.
It checks upstream type annotations, version names, parameter names, input names, and override target ids.
A failed check stops the call before the target calculations.

For each target, the runner uses this sequence:

1. Make the target plan with `plan_target()`.
2. Read the existing record for the target, version, and subfolder.
3. Skip an `ok` record with the same fingerprint when `force` is `False`.
4. Load the upstream results with `load_inputs()`.
5. Make the new record.
6. Make an `AnalysisContext` when the step requests `ctx`.
7. Call the step function with the inputs and resolved parameter values.
8. Check the result type against the declared output type.
9. Save the record and result through the Store.
10. Add the target outcome to the run report.

The runner does not calculate upstream steps.
A required missing or failed upstream record prevents the target calculation.
An optional missing or failed upstream result gives the step function `None`.

After the target loop, the runner updates the affected `_index.csv` files.
It writes `AA_README.md` from the step definition.
It saves the data file hash cache.
It adds one run entry to `analysis/runs.jsonl`.
`proj.history()` reads this run log.

## Target plan

`plan_target(project, spec, target, call)` returns a `Plan`.
It resolves parameters, gathers input references, and calculates the fingerprint.
It does not call the step function or save a result.

The `Call` object contains four fields:

| Field | Contents |
|---|---|
| `set_name` | The saved parameter set name from `params`. |
| `notebook` | The parameter values from `**kwargs`. |
| `override` | The parameter values for this target from `overrides`. |
| `on` | The selected upstream versions. |

The parameter sources have this order, from lowest to highest priority:

1. `default`: values in the step definition.
2. `project.yaml`: values in the technique block.
3. `set:<name>`: values in the saved parameter set.
4. `notebook`: values in `**kwargs`.
5. `sheet`: values in `<action>.<parameter>` columns of the measurements sheet.
6. `override`: values in `overrides` for the target.

A higher source replaces the value from a lower source.
Material steps omit the `sheet` source.
A required parameter with no value gives an `error` outcome.
Each resolved `Param` keeps its value and source.
The fingerprint uses the parameter values.

The plan contains these input objects:

| Input source | Object in the plan | Step function receives |
|---|---|---|
| `DataFile` | A data file `Path`, or `None` for an absent optional file. | The same object. |
| `MaterialProperty` | A material property value. | The same value. |
| `Upstream` | A `Record`, or `None` for an absent optional result. | The loaded `Result`, or `None`. |
| Average members | A list of member records. | A list of loaded results. |

The plan also keeps input record details, data file hashes, material property values, and upstream parameter values.
The `subdir` field selects the output subfolder when the step declares `subdir_param`.

## Execution and errors

An `AnalysisContext` contains the target id, material id, output version, and upstream parameter values.
For a step with `writes_files=True`, it also contains a temporary folder for extra files.
For other steps, `files_dir` is `None`.
The context is an input object; it is not a parameter.

| Target outcome | Meaning | Record effect |
|---|---|---|
| `computed` | The step returns the declared result type. | The Store saves a record with status `ok` and its result. |
| `skipped` | An `ok` record has the same fingerprint, and `force` is `False`. | The existing record remains. |
| `failed` | The step function raises an exception or returns the wrong result type. | The Store saves a `failed` record with the error and traceback. |
| `error` | Target selection, planning, or input loading prevents execution. | The runner saves no new record. |

A failed record has no result arrays.
A new run tries a failed target again.
Handled target errors and step failures do not stop the other targets.
Store errors and progress callback errors can stop the call.
An existing record can remain after an `error` outcome.

The returned `RunReport` contains the step, version, and target outcomes.
`report.counts` gives the number of outcomes for each status.
`report.ok` is `False` when an outcome has status `failed` or `error`.
`report.table` returns one row for each outcome.
Each outcome contains the target, status, message, runtime, fingerprint, and subfolder when available.

The progress callback receives `start`, target outcome, and `finish` events.
The default callback prints the start and the `computed`, `failed`, and `error` target events.

## Average runs

The package registers `<technique>.average` for each technique.
This step uses the same runner and makes one result per material.
Its input collector selects active measurements with `ok` records for `of` and `of_version`.
The average record lists its members and excluded measurements.

The `of` parameter selects the measurement step to average.
The `of_version` parameter selects its member version.
The `version` argument selects the output average version.
The average uses `of_version`, instead of `on`, to select member records.

By default, the input collector rejects members with different common parameter values.
Values from `sheet` or `override` can differ between members.
`allow_mixed=True` accepts other parameter differences and records them in `mixed`.

For `of="dsc.tg"`, the runner stores average records in `analysis/dsc/average/tg/`.
`proj.average()` runs this step and returns `{material_id: result}` for computed and skipped targets.
`proj.run("dsc.average", of="dsc.tg")` returns a `RunReport` instead.

## Status and the next run

`proj.status()` and `proj.explain()` use `plan_target()` to check existing records.
They reconstruct the call from the record parameters, parameter sources, saved set name, and input entries.
They read the current defaults, settings, saved parameter set, and sheet values.
They retain recorded notebook and override values.

The status table uses `ok`, `failed`, `out of date`, and `missing`.
These states describe stored records.
Run report statuses describe events in one run.

The status check also follows upstream records and reports an upstream result that is out of date.
The runner uses each upstream record's stored fingerprint without this recursive check.
A downstream run can therefore skip a target until its upstream result changes.

Run upstream steps before downstream steps after an input or setting changes.
Use the same call parameters when you compare a run with the recorded call.
Increase `code_version` when a calculation changes.
The fingerprint does not detect source code edits directly.

## Example

Copy `examples/sample_project/` to a working folder.
Replace `<copy>` with the absolute path of that folder.
Run the upstream import before the glass transition step.

```python
from poly_package import Project

proj = Project(r"<copy>")

proj.run(
    "dsc.import",
    params="sample-import",
    version="source",
    only="WB100-Mw500",
    progress=None,
)

report = proj.run(
    "dsc.tg",
    params="sample-Tg",
    version="study",
    on={"dsc": "source"},
    only="WB100-Mw500",
    progress=None,
)

print(report.counts)
print(report.table)
print(proj.status("dsc.tg", version="study"))

averages = proj.average(
    "dsc.tg",
    of_version="study",
    version="study",
    only="WB100-Mw500",
    progress=None,
)
```

The material selector selects two active DSC measurements in the sample project.
An equal second call skips their existing `ok` results.
`force=True` calculates them again.
