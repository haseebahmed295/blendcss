# `my_engine` C++ Native Module Build

This directory contains the C++ source and build setup for the `my_engine` native extension module used by `blendcss` to read Blender's N-Panel bounds.

## Files

- **`my_engine.cpp`**: C++ source implementing pybind11 module bindings and safe memory reading routines against Blender's DNA memory structures.
- **`setup.py`**: Python `setuptools` build configuration targeting C++17.

## External Dependencies (Not Committed to Git)

- **Blender Source Tree**: Clone the matching Blender version from the official repository:
  ```powershell
  git clone --depth 1 https://projects.blender.org/blender/blender.git blender-main
  ```
  Or set the `BLENDER_SOURCE_DIR` environment variable to your existing Blender checkout. Only these header directories are used:
  - `source/blender/makesdna`
  - `intern/guardedalloc`
  - `source/blender/blenlib`

## Prerequisites

- **Python 3.13** (matching Blender 5.x's embedded Python runtime) or **Python 3.11** (Blender 4.2–4.5).
- **Microsoft Visual C++ Build Tools** (MSVC 2019/2022 supporting C++17).
- **pybind11**: `pip install pybind11 setuptools`

## Building

```powershell
python setup.py build_ext --inplace
```

Copy the resulting `.pyd` (e.g. `my_engine.cp313-win_amd64.pyd`) into [`../../blendcss/binaries/`](../../blendcss/binaries/).
