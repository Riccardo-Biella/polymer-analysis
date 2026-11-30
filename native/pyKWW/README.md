# pyKWW

`pyKWW` is a Python module (pybind11) for `poly_package`.
It calculates the KWW (stretched exponential) contribution to G' and G''.

## Origin and licence

- `src/kww.c` comes from libkww of Joachim Wuttke, Forschungszentrum Jülich: <http://apps.jcns.fz-juelich.de/doku/sc/kww>.
- Copyright of `kww.c`: (C) 2009, 2012 Joachim Wuttke.
- Licence of `kww.c`: GNU General Public License, version 3 or later (GPL-3.0-or-later). The licence text is in [LICENSE](../../LICENSE).
- `src/pyKWW.cpp` is the pybind11 module of `poly_package`. It has the licence of `poly_package` (GPL-3.0-or-later).
- `native/pyLP2R/src/Rheology/kww.c` is the same file as `src/kww.c`.

## Changes to kww.c

This copy of `kww.c` is a modified version. The changes are in the first version of this code (13 November 2025).
The list compares this copy with the copy of `kww.c` in LP2R 1.1.

- The precision is less strict: `kww_delta` is 2.2e-14 (original 2.2e-16) and `kww_eps` is 5.5e-18 (original 5.5e-20).
- The maximum number of terms is 10000 (original 200).
- An incorrect input or a failed integration returns NaN. The original code stops the program with `exit()`.

## Reference

If you use the KWW model, cite: J. Wuttke, *Algorithms* 5, 604–628 (2012), doi:10.3390/a5040604.
