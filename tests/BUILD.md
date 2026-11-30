# Build of the compiled modules

The KWW and LP2R models of `poly_package` use two compiled Python modules: `pyKWW` and `pyLP2R`.
The test suite `tests/native` also uses the reference program LP2R of Das and Read.

| File | Where | Sources |
|---|---|---|
| `pyKWW.pyd` (Windows) or `pyKWW.so` (Linux, macOS) | `src/poly_package/plugins/rheology/models/` | `native/pyKWW/` |
| `pyLP2R.pyd` (Windows) or `pyLP2R.so` (Linux, macOS) | `src/poly_package/plugins/rheology/models/` | `native/pyLP2R/` |
| `LP2R` or `LP2R.exe` | anywhere (environment variable `LP2R_EXE`) | <https://github.com/chinmaydaslds/LP2R> |

The compiled files are not in git. Build them on each computer.
The repository does not contain the sources of the LP2R program. Get them from its repository.
A compiled module operates only with the operating system and the Python version of its build.

All commands start in the root folder of the repository (`Rheology_library/`).

---

## 1. Build `pyKWW` and `pyLP2R`

### 1.1 Tools

- CMake 3.18 or later.
- A C++23 compiler with OpenMP: MSVC (Visual Studio 2022), MinGW-w64, GCC 11 or later, or Clang.
  On macOS, install OpenMP for Clang: `brew install libomp`.
- `pybind11` in the Python environment of the package:

  ```bash
  python -m pip install pybind11
  ```

### 1.2 Procedure

1. Activate the Python environment of the package (for example `conda activate Rheology`).
2. Configure the two builds:

   ```bash
   cmake -S native/pyKWW -B native/pyKWW/build
   cmake -S native/pyLP2R -B native/pyLP2R/build
   ```

3. Make sure that the line `Python: …` in the output shows the Python of your environment.
4. Build the two modules:

   ```bash
   cmake --build native/pyKWW/build --config Release
   cmake --build native/pyLP2R/build --config Release
   ```

5. Make sure that the output shows `Copy pyKWW to …` and `Copy pyLP2R to …`.
   CMake copies each module into `src/poly_package/plugins/rheology/models/`. It replaces the old file.
6. Do a test of the import:

   ```bash
   python -c "from poly_package.plugins.rheology.models import pyKWW, pyLP2R"
   ```

To build again after a change of the sources, do step 4 again.
To start with a clean build, remove the `build` folder and do steps 2 to 4 again.

### 1.3 Options

Give the options at the configure step (step 2), for example `cmake -S native/pyKWW -B native/pyKWW/build -DPOLY_NATIVE_ARCH=OFF`.

| Option | Default | Effect |
|---|---|---|
| `Python_EXECUTABLE` | the Python of the active environment | Builds for a different Python. Give the full path of `python` or `python.exe`. |
| `POLY_NATIVE_ARCH` | `ON` | `ON` tunes the code for the processor of this computer (`-march=native`, or `/arch:AVX2` with MSVC). Use `OFF` for a module that operates on a different computer, for example a cluster node. |
| `POLY_MODELS_DIR` | `src/poly_package/plugins/rheology/models` | The folder for the copy of the module. |

### 1.4 Problems

| Problem | Cause | Correction |
|---|---|---|
| `pybind11 is not installed in …` | The environment has no `pybind11`. | Install it with `python -m pip install pybind11`. |
| The line `Python: …` shows a different Python. | CMake found a different Python. | Give `-DPython_EXECUTABLE=<path>`, or remove the `build` folder and activate the correct environment. |
| `Could NOT find OpenMP` | The compiler has no OpenMP, or CMake cannot find it. | Install OpenMP. On macOS, also give `-DOpenMP_ROOT=$(brew --prefix libomp)`. |
| `ImportError` or `DLL load failed` at the import | The module comes from a different Python or a different computer. | Build the module again in this environment. |
| `Illegal instruction` | The module has instructions for a different processor. | Build again with `-DPOLY_NATIVE_ARCH=OFF`. |

---

## 2. Get the reference program LP2R

Only `tests/native` uses LP2R. The package does not use it.

1. Get the sources from <https://github.com/chinmaydaslds/LP2R>.
2. Build the program with the makefile of the LP2R repository.
   On Windows, use MinGW-w64 (`g++`, `mingw32-make`).
3. Set the environment variable `LP2R_EXE` to the path of the program:

   ```powershell
   $env:LP2R_EXE = "C:/path/to/LP2R.exe"     # PowerShell
   ```

   ```bash
   export LP2R_EXE=/path/to/LP2R             # Linux, macOS
   ```

   If the folder of the program is on the `PATH`, you do not need `LP2R_EXE`.

---

## 3. Tests

```bash
python -m pytest tests/native                 # all cases
python -m pytest tests/native -m "not slow"   # without the cases on a wide grid
```

- Without LP2R, only `test_pyLP2R_runs` runs. The comparison cases skip, with a reference to this file.
- Without `pyLP2R`, or with a `pyLP2R` from a different Python, all tests fail at `import pyLP2R`.
  Build the module again (section 1).
