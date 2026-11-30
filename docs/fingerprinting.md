# Fingerprinting

A fingerprint identifies the declared origin of one result.
The runner uses it to find results that need a new calculation.
The function returns 16 hexadecimal characters from a SHA-1 digest.
It does not hash the output arrays or scalar results.

See [Basic classes](basic_classes.md), [Runner](runner.md), and [Store and load](store_load.md) for related operations.

## Functions

The module `poly_package.core.fingerprint` contains these functions and the file hash cache.
These functions form part of the core implementation.
`Project.run()` calculates fingerprints for normal use.

```python
def canonical_json(obj: Any) -> str:
    ...

def fingerprint(
    step: str,
    code_version: int,
    param_values: dict[str, Any],
    input_fingerprints: dict[str, Any],
) -> str:
    ...

def sha1_file(path: Path) -> str:
    ...

class FileHashCache:
    def __init__(self, analysis_root: Path):
        ...

    def hash(self, path: Path) -> str:
        ...

    def save(self) -> None:
        ...
```

## Fingerprint inputs

`fingerprint()` makes a JSON object with four keys.

| Key | Value |
|---|---|
| `step` | The full analysis step name, for example `rheology.crs`. |
| `code_version` | The analysis step code version, after conversion to `int`. |
| `params` | All resolved parameter values. |
| `inputs` | The input names and their fingerprint values. |

The runner resolves parameters before it calls `fingerprint()`.
Parameter sources do not enter the fingerprint.
A saved parameter set name does not enter it separately.
The resolved values from that set enter it.

`params.normalize()` converts arrays and tuples to lists, NumPy scalars to Python scalars, and paths to strings.
It also converts dictionary keys to strings.
Parameter resolution applies this conversion to parameter values.
The runner applies it to material property inputs.
`fingerprint()` itself does not apply this conversion.

The output version name does not enter the fingerprint.
The package version, Git commit, and plugin file digest do not enter it.
The record keeps these code details separately.

## Input source values

| Input source | Value in the fingerprint | Details in the record |
|---|---|---|
| `DataFile` | The full SHA-1 digest of the file contents. | `raw_files` keeps the input key, path, and digest. |
| `MaterialProperty` | The normalized property value. | `properties` keeps the property name and value. |
| `Upstream` | The fingerprint from the selected upstream record. | `inputs` keeps the step, target id, version, and fingerprint. |
| Missing optional input | `None`. | The runner omits missing file and upstream entries. |

A missing required input stops the target before the step function starts.
An optional material property also has an entry in `properties`, with value `None`.

An upstream version selects a record.
Its version name does not enter the fingerprint separately.
Two selected records with equal fingerprints give the same input fingerprint.

The average step uses a different input mapping.
Each member id maps to the fingerprint of its record.
A change to the member ids or their fingerprints changes the average fingerprint.
The average parameters include `of` and `of_version`.
A change to either parameter changes the average fingerprint.

## Canonical JSON

`canonical_json()` sorts dictionary keys and removes spaces between JSON elements.
It uses ASCII escapes for non-ASCII text.
It converts unsupported objects to strings through `default=str`.
`fingerprint()` encodes this text as UTF-8.
It calculates SHA-1 and returns the first 16 hexadecimal characters.

Equal dictionary data gives equal text, regardless of key order.
List order remains significant.
JSON distinguishes integer `3` from floating-point `3.0`.

Use plain Python values for direct calls.
Normalize NumPy values before a direct call.

```python
from poly_package.core.fingerprint import canonical_json, fingerprint

assert canonical_json({"b": 2, "a": 1}) == '{"a":1,"b":2}'

first = fingerprint("demo.calculate", 1, {"scale": 2, "offset": 0}, {"data": "abc"})
second = fingerprint("demo.calculate", 1, {"offset": 0, "scale": 2}, {"data": "abc"})
changed = fingerprint("demo.calculate", 2, {"scale": 2, "offset": 0}, {"data": "abc"})

assert first == second
assert len(first) == 16
assert changed != first
```

This example calculates fingerprints only.
It does not register or run an analysis step.

## File digests and cache

`sha1_file()` reads a file as bytes in blocks of 1 MiB.
It returns the full SHA-1 digest of 40 hexadecimal characters.
The digest depends on the file contents.
The file path and modification time do not enter the digest.

`FileHashCache` keeps digests in `analysis/.filehash_cache.json`.
Each cache key contains the absolute, resolved file path.
Each entry contains the file size, modification time in nanoseconds, and digest.
`hash()` returns the cached digest when the size and modification time match.
Otherwise, it reads the file again and updates the entry.

`save()` writes the cache only after an update.
It writes a temporary file, then replaces the cache file.
The runner saves the cache at the end of a run.

A change to the modification time alone causes a new file read.
Equal file contents still give the same digest.
A different path with equal contents also gives the same digest.

The cache cannot detect changed contents when both file size and modification time stay equal.
`sha1_file()` always reads the file and bypasses the cache.

Use a temporary folder to test the file functions.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from poly_package.core.fingerprint import FileHashCache, sha1_file

with TemporaryDirectory() as folder:
    root = Path(folder)
    data = root / "measurement.txt"
    data.write_bytes(b"1 2\n3 4\n")
    cache = FileHashCache(root / "analysis")
    digest = cache.hash(data)
    cache.save()

    assert digest == sha1_file(data)
    assert len(digest) == 40
    assert FileHashCache(root / "analysis").hash(data) == digest
```

## Runs and out-of-date results

The runner calculates a plan for each target.
The plan contains the fingerprint for the current parameters and selected inputs.
The runner checks the record for that target, step, output version, and subfolder.

| Existing record | `force` | Target outcome |
|---|---|---|
| Status `ok`, equal fingerprint. | `False` | `skipped` |
| Status `ok`, different fingerprint. | `False` | The runner calls the step function. |
| Status `failed`. | `False` | The runner calls the step function again. |
| No record. | `False` | The runner calls the step function. |
| Any record state. | `True` | The runner calls the step function after successful planning and input loading. |

A skipped target keeps its record and arrays file.
The runner does not load or check its arrays file before this decision.
Equal fingerprints across output versions do not copy results between those versions.

`Project.status()` and `Project.explain()` calculate the current plan from the recorded call.
They read current file-based parameter values, including saved parameter sets.
They also check upstream records for changes to their origins.

The runner uses each stored upstream fingerprint during planning.
It does not run upstream steps or replace their fingerprints with new plans.
Thus, status can show an out-of-date downstream result while a direct downstream run skips it.
This occurs when its stored upstream record has an unchanged fingerprint but an out-of-date origin.

Run analysis steps in upstream order after an input change.
Inspect `Project.explain()` for the reasons that a result is out of date.

## Limits

Increase `code_version` when the calculation changes.
The fingerprint does not detect a source code edit by itself.
`force=True` runs the calculation again without changing the fingerprint inputs.

Equal fingerprints identify equal declared origins.
They do not prove equal numerical outputs or intact result files.
Random values, external state, and undeclared inputs can change outputs without changing the fingerprint.
Include all calculation inputs in the analysis step definition.

The 16-character fingerprint is a truncated digest.
Different origins can have the same digest.
The fingerprint serves calculation tracking, not security verification.

## Source files

- [Fingerprint functions](../src/poly_package/core/fingerprint.py).
- [Parameter normalization](../src/poly_package/core/params.py).
- [Runner planning and input collection](../src/poly_package/core/runner.py).
- [Average members](../src/poly_package/core/average.py).
- [Status and explanations](../src/poly_package/core/tables.py).
- [Runner and fingerprint tests](../tests/core/test_runner.py).
- [Status tests](../tests/core/test_status.py).
