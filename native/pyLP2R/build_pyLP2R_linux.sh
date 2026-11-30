#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Build pyLP2R on Linux without CMake (one g++ command).
#
# The usual build is CMake (see tests/BUILD.md). Use this script only if CMake
# is not available, for example on a cluster.
#
# Requirements (Ubuntu/Debian example):
#   sudo apt install build-essential python3-dev      # g++ >= 11, Python.h
#   python -m pip install pybind11                    # pybind11 headers
#
# Usage (from any folder, with the Python environment of the package active):
#   native/pyLP2R/build_pyLP2R_linux.sh
#   MARCH=x86-64-v2 native/pyLP2R/build_pyLP2R_linux.sh     # portable code
#   PYTHON=/path/to/python native/pyLP2R/build_pyLP2R_linux.sh
#
# The script writes src/poly_package/plugins/rheology/models/pyLP2R.so.
#
# Notes:
#   * kww.c is not compiled alone: Rheology/GStarGlass.cpp includes it.
#   * -march=native tunes the code for the processor of this computer. If the
#     build node and the compute node are different, set MARCH (see above).
# -----------------------------------------------------------------------------
set -euo pipefail

cd "$(dirname "$0")"                                        # native/pyLP2R
MODELS_DIR="$(cd ../../src/poly_package/plugins/rheology/models && pwd)"
PYTHON="${PYTHON:-python}"
MARCH="${MARCH:-native}"
OUT="${MODELS_DIR}/pyLP2R.so"

PYINC="$("${PYTHON}" -m pybind11 --includes)"

echo "[build] g++ $(g++ -dumpversion) | $("${PYTHON}" -V 2>&1) | -march=${MARCH}"
echo "[build] compiling -> ${OUT}"

# shellcheck disable=SC2086
g++ -O3 -march="${MARCH}" -ffast-math -fopenmp -shared -std=c++23 -fPIC -DNDEBUG \
    ${PYINC} \
    -Isrc -Isrc/include \
    src/main/*.cpp src/prep/*.cpp src/Relax/*.cpp src/Rheology/*.cpp \
    -o "${OUT}"

echo "[build] done. Test with:"
echo "  ${PYTHON} -c 'from poly_package.plugins.rheology.models import pyLP2R'"
