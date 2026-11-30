# Sample project

This folder is a small project of `poly_package`. It contains real measurements of three waterborne latexes.
Use it to learn the package. The tests in `tests/pipeline/` also use it.

The notebooks `templates/notebooks/rheology.ipynb` and `templates/notebooks/dsc.ipynb` use this project.
They copy it to the folder `poly_package_sample` in your home folder and show a full analysis, step by step.

## Materials

| Material | Label | Rheology runs | DSC runs |
|---|---|---|---|
| WB100-Mw500 | WB-Mw500-Ps100-Sc40-RT | 3 | 2 |
| WB150-Mw500 | WB-Mw500-Ps150-Sc40-RT | 3 | 2 |
| WB200-Mw400 | WB-Mw400-Ps200-Sc40-RT | 3 | 2 |

The column `aliases` of the materials sheet gives the names of the materials in the rheology paper (`WB100-44`, …).

## Files

| Path | Contents |
|---|---|
| `project.yaml` | The settings of version `main`: file templates, the project plugin, saved parameter sets. |
| `project/*.csv` | The sheets: `materials`, `measurements`, `figure_sets`. |
| `data/rheology/mc/` | Master curves (`.tts`) and shift factors (`.ttsf`) from RepTate. |
| `data/rheology/raw/` | Frequency sweeps at each temperature (RheoWin, UTF-16). |
| `data/dsc/` | DSC runs (TRIOS export): heat, cool, heat at 10 °C/min. |
| `plugins/sample_steps.py` | A project plugin with the step `rheology.crossover`. |
| `pipelines.py` | The analyses as Python functions: `run_main` and `run_v2`. |
| `variants/v2/` | The files of version `v2`. They replace the files of the same name. |

The instrument files are copies of the original files, byte for byte. Do not change them.
The fingerprints of the results contain the SHA-1 of each file, and the tests compare the fingerprints.

Licence of the data: not decided yet.

## Quick start

1. Copy this folder to a different location. The package writes the folders `analysis/` and `figures/` into the project folder.
2. Start Python in the `Rheology` environment.
3. Run this code. Replace `<copy>` with the path of your copy.

```python
import sys
sys.path.insert(0, r"<copy>")          # to import pipelines.py
import pipelines
from poly_package import Project

proj = Project(r"<copy>")
proj.check()                          # no problems
pipelines.run_main(proj)              # about 20 s
proj.status()                         # all "ok"
pipelines.run_main(proj)              # all results are skipped: nothing changed
```

`run_main` runs these steps. All results get the version `main`.

1. `rheology.import_mc`, `rheology.import_raw`, `rheology.split_by_T`
2. `rheology.crs`, `rheology.vgp_plateau`, `rheology.crossover`
3. `rheology.fit` with the saved set `sample-maxwell-2`
4. `dsc.import` (set `sample-import`), `dsc.tg` (set `sample-Tg`)
5. The average of each material for `import_mc`, `crs`, `fit`, `vgp_plateau`, `crossover` and `dsc.tg`

The set `sample-maxwell-2` shows a full chain of steps (import, CRS, fit, average).
Two Maxwell elements do not describe these CRS well. For the method of the paper, use the KWW sets in `examples/latex/`.

## Version v2

Version `v2` shows how the package finds the results that a change affects.

1. Copy the files of `variants/v2/` into your copy of the project. Replace the old files.
2. Run `proj.status()`. Some results of `main` are now "out of date".
3. Run `proj.explain(step, id)` to see the reason for one result.
4. Run `pipelines.run_v2(proj)`. The results of `main` do not change.
5. Run `proj.versions()` to see the two versions.

| File | Change | Results of `main` that become out of date |
|---|---|---|
| `project.yaml` | `rho: 1100.0` in the `rheology` block | `vgp_plateau`: all |
| `project.yaml` | `max_iterations: 4000` in the set `sample-maxwell-2` | `fit`: all |
| `project.yaml` | New saved set `v2-window` for `rheology.crs` | none (only `run_v2` uses it) |
| `project/measurements.csv` | `WB200-Mw400-3` is not active | the averages of WB200-Mw400 |
| `project/measurements.csv` | Column `crs.FreqEnd` with 2.5 for `WB150-Mw500-2` | `crs` and `fit` of WB150-Mw500-2 |
| `project/materials.csv` | Mw and PDI of WB150-Mw500 | `vgp_plateau` of WB150-Mw500 |
| `plugins/sample_steps.py` | Interpolation in log-log, `code_version=2` | `crossover`: all |

A change in a file applies to all versions. The status of `main` compares each result with the files now.
To make the results of `main` agree with the new files, run `pipelines.run_main(proj)` again.
The runner calculates only the results that are out of date.

`run_v2` uses the master curves of `main` (`on={"mc": "main"}`), so version `v2` has no `import_mc` results.
`dsc.tg` of `v2` uses the same settings and inputs as `main`. Thus its fingerprints are equal to the fingerprints of `main`.
