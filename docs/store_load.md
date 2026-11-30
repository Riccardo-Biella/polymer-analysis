# Store and load

The `Store` reads and writes results in the project folder `analysis/`.
The YAML record is the only source of truth for one result.
The arrays file contains the arrays that the record identifies.

The [basic classes](basic_classes.md) describe the objects that the store uses.
The [runner](runner.md) makes records during a run.
The [fingerprint function](fingerprinting.md) identifies the calculation of each result.
The [nomenclature](nomenclature.md) defines the project terms.

## Files and versions

The store uses this layout:

```text
analysis/
  <technique>/<action>/
    <id>__<version>.yaml
    <id>__<version>.npz
    <id>__<version>.files/
    _index.csv
    AA_README.md
  <technique>/average/<source action>/
    <material id>__<version>.yaml
    <material id>__<version>.npz
    _index.csv
  _trash/<date>/<original relative path>
  runs.jsonl
```

| File or folder | Content |
|---|---|
| `.yaml` | The record, including parameter sources and scalar outputs. |
| `.npz` | The compressed NumPy arrays of a successful result. |
| `.files/` | Extra files from a step with `writes_files=True`. |
| `_index.csv` | A generated table of records in this folder. |
| `AA_README.md` | Generated help for the step, from its registered description. |
| `_trash/` | Previous records and files from replacement or removal. |
| `runs.jsonl` | One JSON line for each completed run. |

The default version is `main`.
A different version name gives a separate set of files.
The version name does not change the fingerprint.
A run replaces an existing result with the same step, target, version and subfolder.

Use only letters, digits, dots, hyphens and underscores in version names.
Do not use `__` in a version name.
The runner checks version names.
The direct `Store` methods do not validate names.

The store appends file extensions to the complete base name.
Thus an id with a dot, such as `A.1`, keeps its dot.
For averages, the source action selects the subfolder.
For example, an average of `rheology.crs` uses `rheology/average/crs/`.

## Record contents

The `Record` dataclass represents one YAML record in memory.
Its `status` is `ok` or `failed`.
The `ok` property tests for `status == "ok"`.

| Fields | Content |
|---|---|
| `step`, `version`, `id` | The step name, version name and target id. |
| `kind`, `material` | The target kind and material id. |
| `inputs` | Upstream records, with their steps, versions and fingerprints. |
| `raw_files` | Data file keys, paths and SHA-1 values. |
| `properties` | Material property names and values. |
| `params` | Parameter entries with `value` and `from`. |
| `param_set` | The saved parameter set name from the run. |
| `outputs` | The result type name, arrays file name and scalar outputs. |
| `fingerprint` | The fingerprint of the calculation. |
| `subdir` | The optional subfolder within the step folder. |
| `members`, `excluded` | Average members and excluded measurements. |
| `history`, `mixed` | The input history and mixed parameter values of an average. |
| `created`, `runtime_s`, `code` | The creation time, calculation time and code information. |
| `error`, `traceback` | Error details from a failed calculation. |
| `schema_version` | The record schema number; the current number is `1`. |

`Record.to_dict()` omits empty optional mappings, lists and `None` values.
It keeps `params`, including an empty mapping.
`Record.to_yaml()` writes UTF-8-compatible YAML text with a fixed field order.
`Record.read(path)` reads the YAML file.
`Record.from_dict(data)` ignores unknown field names.
These methods do not validate the schema number or migrate the record.

`Record.param_values()` returns the parameter values without their sources.
The record keeps scalar outputs in `outputs`.
It keeps only the arrays file name, without the project path, in `outputs.arrays`.

## Load through Project

Use `Project.record()` to inspect the record.
Use `Project.load()` to reconstruct the result object.
Use `Project.describe()` to get the record as YAML text.

The example uses an existing result in the sample project.
Run `rheology.import_mc` first if the result does not exist.

```python
from poly_package import Project

proj = Project("examples/sample_project")
proj.refresh()

record = proj.record("rheology.import_mc", "WB100-Mw500-1")
print(record.status)
print(record.param_values())
print(proj.describe("rheology.import_mc", "WB100-Mw500-1"))

result = proj.load("rheology.import_mc", "WB100-Mw500-1")
omega = result.mc.omega
g_prime = result.mc.G_prime
```

`record()`, `load()` and `describe()` do not refresh the project settings or sheets.
Call `proj.refresh()` first to load custom plugins from `project.yaml` in a new session.

For another version, give its name:

```python
result = proj.load("rheology.import_mc", "WB100-Mw500-1", version="paper")
```

For an average, give the source step through `of`:

```python
record = proj.record("rheology.average", "WB100-Mw500", of="rheology.crs")
result = proj.load("rheology.average", "WB100-Mw500", of="rheology.crs")
```

The average must exist before these calls.
`Project.record()` raises `InputMissing` when no record exists.
`Project.load()` raises `UserError` when the record has status `failed`.
Loading does not test if the result is out of date.
Loading also does not run the analysis step again.

## Pack and unpack

`Result.pack()` returns `(arrays, scalars)`.
The arrays mapping contains NumPy arrays.
The scalars mapping contains values for the YAML record.
`Result.unpack(arrays, scalars)` reconstructs the result.
These methods do not read or write files.

The default methods use the dataclass field annotations:

| Field type | Arrays | Scalars |
|---|---|---|
| A concrete `CurveSet` subclass | `<field>.<array name>` | None. |
| `CurveSet` | `<field>.<array name>` | `<field>_type` gives the concrete class name. |
| `list[ConcreteCurveSet]` | `<field>.<index>.<array name>` | None. |
| `list[CurveSet]` | `<field>.<index>.<array name>` | `<field>_type` gives the class names. |
| A concrete `Result` subclass | Arrays with the prefix `<field>.`. | The nested scalar mapping under `<field>`. |
| `np.ndarray` | `<field>` | None. |
| Other annotations | None. | The field name and its normalized value. |

An optional field follows the rule for its non-`None` type.
The pack method omits arrays for a `None` value.
The unpack method uses dataclass defaults for absent optional fields when defaults exist.
It ignores unknown scalar names.

`CurveSet.to_arrays()` supplies the x array, y arrays and present optional arrays.
`CurveSet.from_arrays()` reconstructs the concrete curve set.
The default list decoder reads consecutive indices from zero.
An index gap stops that list.

For `MCResult`, the NPZ keys include `mc.omega`, `mc.G_prime` and `mc.G_double_prime`.
Optional shift factors use keys such as `shift.T` and `shift.aT`.
The YAML outputs include `err_scale` and `n_points`.
For `DSCResult`, the cycles use keys such as `cycles.0.T` and `cycles.0.H`.

The store normalizes scalar values before it writes them.
Normalization converts NumPy scalar values, arrays, tuples and paths into plain Python values.
Normalization also converts dictionary keys into strings.
It does not serialize arbitrary Python objects.

Use an override of `pack()` and `unpack()` for a different layout.
For example, `ScalarResult` puts its array mapping directly into the NPZ file.
It puts its named numbers into `outputs.values`.

## Type registration

Each `Result` subclass registers its class name in `RESULT_TYPES` when Python defines it.
Each `CurveSet` subclass registers its class name in `CURVE_TYPES`.
The YAML field `outputs.type` selects the result class during loading.
Generic curve fields use their stored class names to select curve classes.
Concrete field annotations select their classes directly.

The type lookup loads package plugins on demand.
An unknown result or curve type raises `KeyError`.
Custom result classes need their plugin definitions in the loading session.
The record does not contain Python class code.

The registry permits replacement from the same module and class name.
A conflicting registration from a different origin raises `UserError`.
The [extension guide](extending.md) gives the plugin procedure.

## Direct Store API

`proj.store` is a `Store` with `proj.analysis_root` as its root.
The direct API does not load project settings or manage a run.

| Method | Effect |
|---|---|
| `step_dir(step, subdir=None)` | Returns the folder for the step. |
| `base(step, id, version, subdir=None)` | Returns the path without an extension. |
| `record_path(step, id, version, subdir=None)` | Returns the YAML path. |
| `files_dir(step, id, version, subdir=None)` | Returns the final extra-files folder path. |
| `read(step, id, version, subdir=None)` | Returns a `Record`, or `None` when its file does not exist. |
| `load(record, subdir=None)` | Reconstructs the result from the record and arrays file. |
| `iter_records(step=None)` | Yields sorted `(path, record)` pairs, optionally for one step. |
| `new_files_dir(step, id, version, subdir=None)` | Replaces the temporary extra-files folder with an empty folder. |
| `save(record, result, files_tmp=None)` | Writes the files and returns the YAML path. |
| `rebuild_index(step, subdir=None)` | Regenerates the index for records directly in one folder. |
| `write_readme(spec)` | Regenerates help in the step folder. |
| `remove_record(record_path)` | Moves the record, arrays and extra files to the trash. |
| `trash(paths)` | Moves the given paths to the dated trash folder. |
| `empty_trash(older_than_days)` | Deletes older dated trash folders and returns their paths. |

The following example writes a result in a temporary folder:

```python
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from poly_package.api import ScalarResult
from poly_package.core.record import Record
from poly_package.core.store import Store

with TemporaryDirectory() as folder:
    store = Store(Path(folder) / "analysis")
    result = ScalarResult(values={"peak": 2.0}, arrays={"x": np.arange(3.0)})
    record = Record(
        step="demo.peak", version="main", id="M-1",
        kind="measurement", material="M", status="ok",
        fingerprint="0123456789abcdef",
    )
    path = store.save(record, result)
    saved = store.read("demo.peak", "M-1", "main")
    loaded = store.load(saved)
    print(loaded.values["peak"])
```

The example fingerprint is a placeholder.
`Store.save()` does not calculate fingerprints, creation times or parameter sources.
The runner supplies these values during a normal run.
`Store.save()` updates `record.outputs` when it receives a result.
It does not rebuild the index or write a run log.

## Write and replacement procedure

The store saves one result in this order:

1. Pack the result into arrays and scalars.
2. Write the compressed arrays to `.npz.tmp`.
3. Write the record to `.yaml.tmp`.
4. Move existing final files to the trash.
5. Rename the new arrays file to `.npz`.
6. Rename the extra-files folder, when present.
7. Rename the record to `.yaml` last.

The store writes an NPZ file even when the arrays mapping is empty.
A failed calculation saves a failed record without a new arrays file.
Replacement also moves any old arrays and extra files to the trash.

The record becomes visible after its associated files receive their final names.
An interrupted replacement can leave no final record, with the previous result in the trash.
The next run then calculates the missing result again.
The store does not provide a transaction rollback or a lock for concurrent writers.

The trash preserves paths relative to `analysis/` under `_trash/YYYY-MM-DD/`.
If a destination exists, the store adds a numeric suffix.
The trash date follows the system date of the Python process.

## Tables and cleanup

The inspection tables read YAML records directly.
They do not read `_index.csv` or load result arrays.

| Project method | Returned data |
|---|---|
| `results(step, material=None, version=None)` | One row per record, with `param.*` and `out.*` columns. |
| `status(step=None, version="main")` | Target states: `ok`, `failed`, `out of date` or `missing`. |
| `explain(step, id, version="main", of=None)` | Reasons that a record is out of date. |
| `table(step, version="main", per="measurement", materials=None)` | Named numbers from successful measurement records. |
| `versions()` | Version counts, last creation times and downstream use. |
| `history()` | Run log entries as a table. |

`status()` and `explain()` refresh settings and reconstruct the call that made each record.
They use the runner plan to compare fingerprints.
They also examine upstream records for changes.
For material steps, the status table lists existing records; it does not create missing material rows.

`table()` uses the result type method `numbers()` to select scalar outputs.
With `per="measurement"`, it includes inactive measurements and gives their `active` flag.
With `per="material"`, it uses active measurements to calculate means, sample standard deviations and counts.
It does not read stored average records.
These tables can include results that are out of date.

Use `proj.drop_version(step, version)` to move a version to the trash.
The method stops if another record uses that step and version as an input.
`force=True` bypasses this dependency check.
Use `proj.clean_orphans()` to move records with absent sheet targets to the trash.
Use `proj.empty_trash(older_than_days=30)` to delete trash folders older than 30 days.
Without an argument, `empty_trash()` uses `trash_days` from the settings; its default is 30.
Cleanup does not regenerate the CSV indexes.

## Read errors and limits

`Store.load()` opens NPZ files with `allow_pickle=False`.
Use arrays with dtypes that do not need Python object pickle data.
A missing, damaged or incompatible arrays file raises its NumPy or file exception.
The store does not convert these exceptions into `UserError`.

`Store.read()` propagates YAML errors and record construction errors.
`iter_records()` skips damaged records during listing.
It also excludes trash and extra-files folders.
Consequently, a table can omit a damaged record.

The status check does not verify NPZ integrity or recalculate an output checksum.
An `ok` state does not guarantee that loading the arrays will succeed.
The fingerprint identifies calculation inputs; it does not checksum the stored output files.

The package supports some older result layouts through plugin-specific unpack methods.
For example, rheology `FitResult.unpack()` recognizes old fit arrays.
The store provides no general migration for arbitrary record or result changes.

## Sources and tests

- [Store and table rows](../src/poly_package/core/store.py)
- [Record serialization](../src/poly_package/core/record.py)
- [Project methods](../src/poly_package/core/project.py)
- [Result serialization and type lookup](../src/poly_package/core/result_types.py)
- [Curve serialization and type lookup](../src/poly_package/core/data.py)
- [Inspection tables](../src/poly_package/core/tables.py)
- [Registry rules](../src/poly_package/core/registry.py)
- [Scalar normalization](../src/poly_package/core/params.py)
- [Runner, replacement and average tests](../tests/core/test_runner.py)
- [Round-trip and old-layout tests](../tests/core/test_extension.py)
