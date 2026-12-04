# Contributing to BlendCSS

Thank you for your interest in contributing to **BlendCSS**! This guide covers repository structure, local development in Blender, building the native C++ extensions, and updating the documentation.

## Repository Layout

```text
blendcss/               # Self-contained Python framework package (vendored by addons)
├── panel.py            # Declarative Panel API, @on decorator, register/unregister
├── ui.py               # UIBuilder, UINode, ElementHandle, DEFAULT_UI_CSS
├── core/               # GpuManager, GpuCanvas, modal events, RmlUi & DNA bridges
├── widgets/            # UICssDocument, GLSL shaders, bindings, theme sync, SVG icons
└── binaries/           # Prebuilt native extensions (.pyd for Windows, .so for Linux)

rmlui_engine/           # C++17 RmlUi 6.4 + FreeType + LunaSVG pybind11 extension
cpp_bind/Cpp_compile/   # C++17 my_engine Blender DNA bounds bridge
docker/                 # manylinux_2_28 Docker builder for portable Linux x86_64 .so files
demo/                   # Demo hub panel & 6 progressive showcase panels
docs/                   # VitePress documentation site (Diátaxis framework)
scratch/                # Helper scripts for rendering showcase PNGs & hero banner
```

## 1. Python & Blender Development

1. Clone this repository.
2. Link or install the repo folder as a Blender addon (Blender 4.2–4.5 for Python 3.11, or Blender 5.0+ for Python 3.13).
3. Enable **BlendCSS** in Blender Preferences and open **3D Viewport → N-Panel → My Engine** to test the built-in demo panel.
4. Keep Python code compatible with **both Python 3.11 and Python 3.13** and **both Blender 4.x and 5.x** theme APIs.
5. Before opening a PR, run a syntax check across all Python files:

```powershell
python -m compileall blendcss demo
```

## 2. Building Native C++ Binaries

External C++ source trees (`RmlUi`, `FreeType`, `blender-main`) are intentionally excluded from Git to keep the repository small.

### Linux x86_64 (`.so` for Python 3.11 & 3.13) — via Docker

Uses `quay.io/pypa/manylinux_2_28_x86_64` (glibc 2.28) so binaries run across modern Linux distributions. See [`docker/README.md`](docker/README.md) for details.

```bash
docker build -f docker/Dockerfile.linux -t blendcss-linux-builder .
docker run --rm -v "$(pwd):/workspace" blendcss-linux-builder
```

Outputs `rmlui_engine` and `my_engine` `.so` files directly into `blendcss/binaries/`.

### Windows x64 (`.pyd` for Python 3.11 & 3.13)

- **`rmlui_engine`**: Clone [RmlUi](https://github.com/mikke89/RmlUi) into `rmlui_engine/rmlui` and [FreeType](https://gitlab.freedesktop.org/freetype/freetype) into `rmlui_engine/freetype`, then run `.\rmlui_engine\build.ps1`. See [`rmlui_engine/README.md`](rmlui_engine/README.md).
- **`my_engine`**: Clone [Blender](https://projects.blender.org/blender/blender) into `cpp_bind/Cpp_compile/blender-main` (or set `BLENDER_SOURCE_DIR`), open a Visual Studio 2022 x64 Developer Prompt, and run `python setup.py build_ext --inplace` inside `cpp_bind/Cpp_compile/`. Copy the resulting `.pyd` into `blendcss/binaries/`. See [`cpp_bind/Cpp_compile/README.md`](cpp_bind/Cpp_compile/README.md).

## 3. Documentation & Showcase Assets

The documentation site in `docs/` uses **VitePress** and follows the [Diátaxis](https://diataxis.fr/) framework (Tutorials, How-to Guides, Explanation, Reference).

```powershell
cd docs
npm install
npm run dev      # Live local preview
npm run build    # Verify build & check for dead links
```

If you add or update showcase panels in `demo/showcase_panels.py`, regenerate the screenshots and hero banner with:

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" --factory-startup -P scratch\render_showcase.py
python scratch\generate_hero.py
```

## 4. Pull Request Checklist

- Keep changes focused and minimal; avoid committing build artifacts, `node_modules/`, virtual environments, or external source checkouts.
- Update relevant pages in `docs/` if you add or change public APIs, CSS variables, or widgets.
- Verify `npm --prefix docs run build` passes with zero errors or dead links.
- Test your changes in at least one Blender 4.x or 5.x session and note which version(s) you tested in your PR description.
