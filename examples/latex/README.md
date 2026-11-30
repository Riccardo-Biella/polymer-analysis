# Example: analysis protocols for waterborne acrylic latexes

This folder contains the fit protocols of the rheology paper and the DSC windows of the latexes as saved parameter sets.

> **Warning.** The start values, the bounds and the DSC windows apply to the latexes of the paper only.
> For a different material, let the fit step estimate the start values and bounds from the data.
> Find the DSC windows of a different material on the plots of `plot_dsc` and `plot_tg`.

## Files

| File | Contents |
|---|---|
| `params.yaml` | The saved parameter sets `latex-KWW-3`, `latex-KWW-2`, `latex-glass`, `latex-LP2R` (rheology) and `latex-import`, `latex-Tg`, `latex-surfactant-peak` (DSC). |

## How to use the sets

1. Copy the `params:` block of `params.yaml` into `project.yaml` of your project.
2. Run a step with a set:

   ```python
   proj.run("rheology.fit", params="latex-KWW-3", only=["WB100-44", "D-299"])
   ```

3. A keyword argument replaces one value of the set:

   ```python
   proj.run("rheology.fit", params="latex-KWW-3", niter=10)
   ```

The record of each result shows the source of each value (for example `set:latex-KWW-3`).

## The staged LP2R protocol

The LP2R fit has two stages. Stage 2 uses the result of stage 1.

1. Fit one KWW to the glassy part of the master curve:

   ```python
   proj.run("rheology.fit", params="latex-glass", version="glass")
   ```

2. Fit LP2R. The glass block comes from stage 1 and stays fixed:

   ```python
   proj.run("rheology.lp2r", params="latex-LP2R")
   ```

`rheology.lp2r` reads `Mw` and `PDI` from the materials sheet.
The set gives `M_kuhn`. `M_kuhn` is a parameter (a start value of the fit), not a material property.

## Differences from the legacy procedure

- The legacy engine changed `p0` during the fit. The new engine keeps the start values.
  Thus the recorded `p0` and the start curves are now correct. The fit itself does not change.
- `fix_lamC` replaces `fix_regularization_term_CRS`.
- The material properties (Mw, PDI) come from the materials sheet, not from `lp2r_mwd.yaml`.

## The DSC protocol

The DSC method is heat, cool, heat at 10 °C/min. Cycle 2 is the second heating.

1. Read the runs. The set removes 5 °C at each end of each cycle:

   ```python
   proj.run("dsc.import", params="latex-import")
   ```

2. Find Tg of the second heating by the tangent method:

   ```python
   proj.run("dsc.tg", params="latex-Tg")
   ```

3. Find the enthalpy of the endotherm at approximately 100 °C (surfactant melting):

   ```python
   proj.run("dsc.enthalpy", params="latex-surfactant-peak")
   ```

The set `latex-surfactant-peak` gives ΔH only for a peak with a prominence of at least 3 mW/g.
For the 150 nm and 200 nm latexes (not annealed), the prominence is approximately 2 mW/g. Thus their ΔH is NaN.

### Differences from the legacy DSC procedure

- The reader also reads the files with empty cells at the end of the method. The legacy reader stopped at these files.
- The reader keeps the first data row of each cycle. The legacy reader did not read it. The cut of `T_cutoff` removes it.
- `dsc.enthalpy` gets the heating rate from the time column. The legacy code used 10 °C/min.
  For the paper runs, the two rates are different by less than 0.15 %.
- The average of Tg and ΔH uses the standard deviation with ddof=1. The legacy code used ddof=0.
