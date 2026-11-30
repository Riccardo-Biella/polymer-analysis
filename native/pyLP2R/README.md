# pyLP2R

`pyLP2R` is a Python module (pybind11) for `poly_package`.
It calculates G' and G'' of linear polydisperse polymers with a modified copy of the LP2R program.

## Origin and licence

- Original program: LP2R version 1.1 (3 November 2023), <https://github.com/chinmaydaslds/LP2R>.
- Copyright of LP2R: (c) 2022, 2023 Chinmay Das and Daniel J. Read.
- Licence: GNU General Public License, version 3 or later (GPL-3.0-or-later). The licence text is in [LICENSE](../../LICENSE).
- The file `src/Rheology/kww.c` comes from libkww of Joachim Wuttke (GPL-3.0-or-later). See [../pyKWW/README.md](../pyKWW/README.md).
- This folder is a modified version of LP2R. The modified version has the same licence.

## Changes to LP2R

This copy of LP2R is changed for `poly_package` (November 2025 to November 2026).

- `src/main/LP2R.cpp` and `src/include/struct.hpp` are new. They make the pybind11 module.
- The module gets the inputs from Python and returns the results to Python. Thus these parts are removed:
  - the command-line program: `main/LinPoly2Rheo.cpp`, `main/parse_arg.cpp` and the TCLAP library;
  - the input files: `prep/ReadInput.cpp`, `prep/ReadRCFL.cpp`, `prep/ModelParams.cpp`, `prep/assign_FNMs.cpp`, `util/safeGetLine.cpp`;
  - the distributions other than log-normal: `prep/GenLinGPC.cpp`, `prep/GenLinWt.cpp`, `prep/genPolyLin.cpp`;
  - G(t), the viscosity and the output files: `Rheology/Calc_goft.cpp`, `Rheology/Goft*.cpp`, `Rheology/CalcVisc.cpp`, `Rheology/RepTateOut.cpp`, `Rheology/add_*_headers.cpp`;
  - the global headers: `include/LP2R_NS.h`, `include/LP2R_global.h`, `include/routines.h`.
- These files are changed: `include/LP2R.h`, `prep/GenLinLogNormal.cpp`, all files in `src/Relax/` and the remaining files in `src/Rheology/`.
- `src/Rheology/kww.c` is changed. [../pyKWW/README.md](../pyKWW/README.md) gives the changes.
- The build uses CMake (`CMakeLists.txt`).

The rest of this file is the README of LP2R 1.1, without changes.

---

## Linear rheology of linear polydisperse polymers

Version 1.1

03 Nov 2023

\(c\) 2022, 2023 Chinmay Das and Daniel J. Read

*GNU GPLv3 (or at your option any later version)*

###Availability

The source code is available here. For detailed documentation use an web browser to open [index.html](https://chinmaydaslds.github.io/LP2R/) in LP2R/doc/doxygen/html/ subdirectory of the source.


A precompiled windows executable is available at [google drive](https://drive.google.com/file/d/1gO2Z3UWPi1zeLnvmpjs5II3OA2hJrPla/view?usp=sharing)


###Usage

LP2R  [-L] [-d] [-i inputfile] [-r resourcefile] [-h] [- -version]

+ **-L**  : Output debugging and extra information in a file named _LP2Rlog.txt_

+ **-d** : Calculate dielectric response assuming type-A dipoles 

+ **-i inputfile** : material and output frequency information supplied via a named file. Default inputfile name is _inp.dat_ 

+ **-r** resourcefile : Presumably chemistry independent parameters, and output options can be set via a resource file. Default resourcefile name is _LP2R.rc_

+ **-h** : help

+ **- -version** : version information

