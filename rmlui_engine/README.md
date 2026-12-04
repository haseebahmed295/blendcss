# `rmlui_engine` - RmlUi GPU HTML/CSS UI Engine for Blender

`rmlui_engine` is a standalone native C++ extension library built with [pybind11](https://github.com/pybind/pybind11) and [RmlUi 6.4](https://github.com/mikke89/RmlUi). It compiles RmlUi Core and FreeType statically into a Python `.pyd` module for high-performance GPU UI rendering inside Blender.

---

## 🚀 Features

- **Standard HTML/CSS Layout**: Real Flexbox, CSS box model (`margin`, `padding`, `border`), `border-radius`, linear gradients, box shadows, and hover states.
- **Direct GPU Triangle Output**: Geometry is batched into flat vertex buffers (`[x, y, u, v, r, g, b, a]`) and index buffers ready for Blender's `gpu` module.
- **Embedded FreeType Font Engine**: Full TrueType / OpenType font rendering directly to dynamic GPU texture atlases.
- **Two-Way Event System**: Dispatches mouse moves, clicks, scrolls, and text input from Blender's modal operator into RmlUi, with Python callbacks via `add_event_listener()`.
- **Zero Runtime Dependencies**: Statically links all C++ runtimes (`-static -static-libgcc -static-libstdc++`) with no missing DLL issues.

---

## 📁 Directory Structure

```
rmlui_engine/
├── CMakeLists.txt              # CMake build configuration (Ninja + Clang)
├── build.ps1                   # One-click build script
├── src/
│   ├── rmlui_module.cpp        # Pybind11 Python bindings
│   ├── blender_render_interface.h / .cpp  # Geometry & texture batching
│   └── blender_system_interface.h / .cpp  # System clock and logging
├── rmlui/                      # RmlUi 6.4 C++ library
└── freetype/                   # FreeType 2.13.2 font rasterizer
```

---

## ⚡ How to Build

### 1. Clone external C++ dependencies (not committed to git)

Inside `rmlui_engine/`, clone [RmlUi](https://github.com/mikke89/RmlUi) (v6.4) and [FreeType](https://gitlab.freedesktop.org/freetype/freetype) (v2.13.2):

```powershell
git clone --depth 1 https://github.com/mikke89/RmlUi.git rmlui_engine/rmlui
git clone --depth 1 https://gitlab.freedesktop.org/freetype/freetype.git rmlui_engine/freetype
```

(`pybind11`, `brotli`, `plutovg`, `lunasvg`, and `stb_image.h` are fetched automatically by CMake.)

### 2. Run the PowerShell build script

```powershell
.\rmlui_engine\build.ps1
```

The output `.pyd` is automatically compiled and placed into `blendcss/binaries/rmlui_engine.cp311-win_amd64.pyd`.

---

## 🧪 Testing the Engine

Run the test suite:

```powershell
python test_rmlui.py
```
