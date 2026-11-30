# Build of the Python module pyLP2R.
#
# The build uses the Python of the active environment (conda or venv) and its pybind11.
# Install pybind11 first:  python -m pip install pybind11
#
#   cmake -S native/pyLP2R -B native/pyLP2R/build
#   cmake --build native/pyLP2R/build --config Release
#
# After the build, CMake copies the module into src/poly_package/plugins/rheology/models/
# as pyLP2R.pyd (Windows) or pyLP2R.so (Linux, macOS). See tests/BUILD.md.
#
# Options (give them with -D<name>=<value> at the configure step):
#   Python_EXECUTABLE  Python of a different environment.
#   POLY_NATIVE_ARCH   ON: tune the code for the processor of this computer (default).
#                      OFF: portable code, for example for a cluster or a different computer.
#   POLY_MODELS_DIR    The folder for the copy of the module.

cmake_minimum_required(VERSION 3.18)
project(pyLP2R LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED True)

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

option(POLY_NATIVE_ARCH "Tune the code for the processor of this computer" ON)
set(POLY_MODELS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../src/poly_package/plugins/rheology/models"
    CACHE PATH "Folder for the copy of the built module")

# Python and pybind11 of the active environment
set(Python_FIND_VIRTUALENV FIRST)
set(PYBIND11_FINDPYTHON ON)
find_package(Python COMPONENTS Interpreter Development.Module REQUIRED)
if(NOT pybind11_DIR)
    execute_process(
        COMMAND "${Python_EXECUTABLE}" -m pybind11 --cmakedir
        OUTPUT_VARIABLE pybind11_DIR
        OUTPUT_STRIP_TRAILING_WHITESPACE
        RESULT_VARIABLE _pybind11_result)
    if(NOT _pybind11_result EQUAL 0)
        message(FATAL_ERROR "pybind11 is not installed in ${Python_EXECUTABLE}. "
                            "Install it with: python -m pip install pybind11")
    endif()
endif()
find_package(pybind11 CONFIG REQUIRED)
find_package(OpenMP REQUIRED)
message(STATUS "Python: ${Python_EXECUTABLE} (${Python_VERSION})")

# Compiler options. pybind11_add_module adds link-time optimization in Release builds.
if(MSVC)
    add_compile_options(/O2 /fp:fast /DNDEBUG /openmp:experimental)
    if(POLY_NATIVE_ARCH)
        add_compile_options(/arch:AVX2)
    endif()
else()
    # GCC, MinGW, Clang
    add_compile_options(-O3 -ffast-math -DNDEBUG)
    if(POLY_NATIVE_ARCH)
        add_compile_options(-march=native)
    endif()
endif()

# The C++ sources. The .c files are not compiled alone: a .cpp file includes them.
file(GLOB_RECURSE SOURCE_FILES "${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp")
pybind11_add_module(pyLP2R ${SOURCE_FILES})
target_include_directories(pyLP2R PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/src
    ${CMAKE_CURRENT_SOURCE_DIR}/src/include)
target_link_libraries(pyLP2R PRIVATE OpenMP::OpenMP_CXX)

# Copy the module into the package. Python imports it with the name pyLP2R.
if(WIN32)
    set(_module_file "pyLP2R.pyd")
else()
    set(_module_file "pyLP2R.so")
endif()
add_custom_command(TARGET pyLP2R POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy "$<TARGET_FILE:pyLP2R>" "${POLY_MODELS_DIR}/${_module_file}"
    COMMENT "Copy pyLP2R to ${POLY_MODELS_DIR}/${_module_file}")
