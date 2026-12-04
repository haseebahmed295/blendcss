![BlendCSS — HTML & CSS UI Framework for Blender](docs/public/hero.png)

# blendcss

> **Hardware-Accelerated HTML & CSS UI Framework for Blender N-Panels**

[![Blender](https://img.shields.io/badge/Blender-4.2%20%7C%205.0%20%7C%205.2+-orange?logo=blender)](https://www.blender.org/)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-blue?logo=python)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20%7C%20Linux%20x64-lightgrey?logo=linux)]()
[![Rendering](https://img.shields.io/badge/GPU-Hardware%20Accelerated-green)]()
[![License](https://img.shields.io/badge/License-MIT-brightgreen)]()

**blendcss** lets Blender addon developers build hardware-accelerated N-Panel interfaces with Python, HTML, and CSS (powered by RmlUi 6.4 + custom Blender GPU shaders), complete with single-pass SSAA, crisp HiDPI FreeType typography, vector SVG icons, live NumPy/`bpy.types.Image` textures, two-way bindings, and live Blender Dark/Light theme sync.

---

## UI Showcase (Simple → Complex)

All 6 panels below are rendered natively on **Blender 5.2's GPU** with `blendcss` (full source in [`demo/showcase_panels.py`](demo/showcase_panels.py)):

| 1. Quick Object *(Simple)* | 2. Material Studio *(Simple–Medium)* | 3. Lighting & HDRI Rig *(Medium)* |
| :---: | :---: | :---: |
| ![Quick Object](docs/public/showcase/01_quick_object.png) | ![Material Studio](docs/public/showcase/02_material_studio.png) | ![Lighting Rig](docs/public/showcase/03_lighting_rig.png) |
| **4. Batch Render Queue *(Medium–Complex)*** | **5. Procedural Asset Shelf *(Complex)*** | **6. Color Grade Console *(Complex Showcase)*** |
| ![Render Queue](docs/public/showcase/04_render_queue.png) | ![Asset Shelf](docs/public/showcase/05_asset_shelf.png) | ![Color Grade](docs/public/showcase/06_color_grade.png) |

---

## Supported Features

### Panel & Authoring API
- **Three authoring modes**: Immediate-mode `draw(self, ui, context)` with structural diffing & in-place patching, retained-mode `build(self, ui)` + `on_sync(self, context)`, and raw HTML/CSS templates (`html`/`html_file`, `css`/`css_file`, `@blendcss.on`).
- **Built-in `UIBuilder` widgets**: `card`, `section`, `row`, `col`, `divider`, `heading`, `label`, `badge`, `progress`, `button`, `operator`, `number`, `toggle`, `tabs`, `choice`, `icon`, `img`, `raw`, and arbitrary `el(tag)`.
- **Multi-addon isolation**: Panels sharing an `addon_id` share one isolated `GpuManager` (`{addon_id}.gpu_panel_handler`) with zero cross-addon collisions.
- **Hot-reload**: `panel.reload()` reloads external `.html` and `.css` files from disk without restarting Blender.

### Layout, Styling & GPU Rendering
- **RmlUi 6.4 Flexbox & Box Model**: `display: flex`, `flex-direction`, `flex-wrap`, `justify-content`, `align-items`, `gap`, `margin`, `padding`, `border-radius`, `position`, and `overflow: hidden`.
- **Custom GPU Shaders**: Single-pass SSAA anti-aliasing, `linear-gradient` / `radial-gradient` / `conic-gradient` (and `repeating-*`), `box-shadow`, `backdrop-filter: blur(...)`, `text-shadow`, and rounded `border-radius` overflow clipping.
- **Live Blender Theme Sync**: 35 automatic `--bl-*` CSS custom properties, `.bl-theme-dark` / `.bl-theme-light` classes, `@media (theme: dark | light)` queries, and per-panel `theme_overrides` across Blender 4.x and 5.x.
- **HiDPI Typography & Cursors**: Automatic `px` → `dp` scaling, Blender bundled **Inter** (weights 100–900) and **DejaVu Sans Mono**, `@font-face` & custom font loaders (`.woff2`/`.ttf`/`.otf`/`.ttc`), and 25+ CSS-to-Blender native window cursors.

### Data Bindings, Operators & Assets
- **Reactive Bindings**: `PropBinding` (`ui.number` with horizontal drag-scrub, `Shift` fine / `Ctrl` snap, click-to-type AST math expressions, and radian/degree rotation mode), `ToggleBinding`, `ChoiceBinding`, `TextBinding`, and `OperatorBinding` (live `poll()` → `.is-disabled` + automatic region `temp_override`).
- **Vector SVGs & Live GPU Images**: 16 built-in Lucide-style icons, `register_svg_dir` for third-party icon packs, CSS `image-color` tinting, and zero-disk `blendcss://` GPU textures from `bpy.types.Image`, NumPy arrays, or raw RGBA bytes.
- **Cross-Platform Prebuilt Binaries**: Precompiled Windows x64 (`.pyd`) and Linux x86_64 `manylinux_2_28` (`.so`) binaries for Python 3.11 (Blender 4.2–4.5) and Python 3.13 (Blender 5.0+).

---

## Not Yet Implemented / Roadmap

- **macOS native binaries** (`arm64` / `x86_64` `.so` builds for `rmlui_engine` and `my_engine`).
- **CSS Grid layout** (`display: grid` is not supported by RmlUi; use Flexbox instead).
- **CSS `@keyframes` animations & smooth transitions** (beyond instant `:hover` / active class states).
- **Rich text input widgets** (multiline `<textarea>`, text selection/clipboard copy-paste, and native search/dropdown menus — numeric inline editing is supported today).
- **Specialized Blender-style interactive widgets** (color wheel/picker, curve/gradient ramp editor, collapsible accordion component, and drag-and-drop list reordering).
- **Non-`VIEW_3D` region alignment** (full DNA bounds support for Node Editor, Image Editor, Properties, or floating popovers/modal overlays).
- **Automated CI release builds** (GitHub Actions matrix to build and attach Windows/Linux/macOS binaries automatically).

---

## Contributing

Contributions are welcome! See [**CONTRIBUTING.md**](CONTRIBUTING.md) (or the [Contributing Guide](docs/how-to/contributing.md)) for repo architecture, Python testing, building Windows & Linux C++ binaries via Docker, and updating the VitePress docs.

---

## Quickstart

### 1. Copy `blendcss/` into your addon

```text
my_addon/
├── __init__.py
└── blendcss/                 <-- Self-contained framework folder
    ├── __init__.py
    ├── panel.py
    ├── ui.py
    ├── core/
    ├── widgets/
    └── binaries/
```

### 2. Define a `blendcss.Panel`

```python
from . import blendcss

CSS = """
.action-btn {
    border-radius: 6px;
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}
.action-btn:hover {
    background-color: var(--bl-accent-hover);
}
"""

class MyToolPanel(blendcss.Panel):
    addon_id = "my_tool"
    category = "My Tab"
    label = "My Tool"
    css = CSS

    def draw(self, ui, context):
        obj = context.active_object
        with ui.card(title=obj.name if obj else "No Selection"):
            if obj:
                ui.number("Scale X", bind=(obj, "scale", 0), step=0.02)
                ui.toggle("Wireframe", bind=(obj, "show_wire"))
            ui.operator("object.duplicate", "Duplicate", cls="action-btn", linked=False)

def register():
    blendcss.register(MyToolPanel)

def unregister():
    blendcss.unregister(MyToolPanel)
```

---

## Documentation

The documentation is built with **VitePress** and organized using the [Diátaxis](https://diataxis.fr/) framework:

| Section | Purpose | Pages |
|---|---|---|
| **Tutorials** | Step-by-step hands-on lessons | [Build Your First Panel](docs/tutorials/first-panel.md), [Build an Interactive Tool Panel](docs/tutorials/interactive-tool.md) |
| **How-to Guides** | Goal-oriented recipes | [Vendor & Package](docs/how-to/vendor-and-package.md), [Bind Data & Operators](docs/how-to/bind-data-and-operators.md), [Style & Themes](docs/how-to/style-and-themes.md), [HTML Templates & Retained UI](docs/how-to/html-templates-and-retained-ui.md), [Icons, Fonts & Live Images](docs/how-to/assets-icons-fonts-images.md), [Troubleshooting](docs/how-to/troubleshooting.md) |
| **Explanation** | Architecture & design concepts | [How blendcss Works](docs/explanation/how-blendcss-works.md), [Choosing an Authoring Mode](docs/explanation/authoring-modes.md), [CSS & GPU Rendering](docs/explanation/css-and-rendering.md) |
| **Reference** | Technical API lookup | [Panel API](docs/reference/panel.md), [UIBuilder & Default Classes](docs/reference/ui-builder.md), [Bindings & Operators](docs/reference/bindings-and-operators.md), [UICssDocument & CSS](docs/reference/css-document.md), [Theme & Assets](docs/reference/theme-and-assets.md) |

### Preview or build the docs site locally

```powershell
cd docs
npm install
npm run dev      # Local dev server with hot reload
npm run build    # Production static build -> docs/.vitepress/dist
npm run preview  # Preview the production build
```

For building the native C++ RmlUi engine from source, see [`rmlui_engine/README.md`](rmlui_engine/README.md).

---

## License

This project is licensed under the MIT License.
