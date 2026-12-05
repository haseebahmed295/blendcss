![BlendCSS — HTML & CSS UI Framework for Blender](docs/public/hero.png)

# BlendCSS

> **Stop fighting `UILayout` — build modern, GPU-accelerated Blender N-Panels with real HTML & CSS.**

[![Docs](https://img.shields.io/badge/Docs-Read%20Online-4772b3)](https://blendcss.quicktiptech.workers.dev/)
[![Blender](https://img.shields.io/badge/Blender-4.2%20%7C%205.0%20%7C%205.2+-orange?logo=blender)](https://www.blender.org/)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.13-blue?logo=python)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20%7C%20Linux%20x64-lightgrey?logo=linux)]()
[![License](https://img.shields.io/badge/License-GPLv3-blue)](https://www.gnu.org/licenses/gpl-3.0)

**BlendCSS** is a drop-in UI framework for Blender addon developers. Design responsive N-Panel interfaces with Flexbox, gradients, shadows, vector SVG icons, and live previews all rendered natively on Blender's GPU and automatically synced with the user's Blender Dark or Light theme.

---

## Showcase (Simple → Complex)

Every panel below is rendered live on **Blender's GPU** with BlendCSS (full source in [`demo/showcase_panels.py`](demo/showcase_panels.py)):

| 1. Quick Object *(Simple)* | 2. Material Studio *(Simple–Medium)* | 3. Lighting & HDRI Rig *(Medium)* |
| :---: | :---: | :---: |
| ![Quick Object](docs/public/showcase/01_quick_object.png) | ![Material Studio](docs/public/showcase/02_material_studio.png) | ![Lighting Rig](docs/public/showcase/03_lighting_rig.png) |
| **4. Batch Render Queue *(Medium–Complex)*** | **5. Procedural Asset Shelf *(Complex)*** | **6. Color Grade Console *(Complex Showcase)*** |
| ![Render Queue](docs/public/showcase/04_render_queue.png) | ![Asset Shelf](docs/public/showcase/05_asset_shelf.png) | ![Color Grade](docs/public/showcase/06_color_grade.png) |

---

## Quickstart (2 Minutes)

### 1. Copy `blendcss/` into your addon

No `pip install` or external setup required — just drop the self-contained `blendcss/` folder into your addon:

```text
my_addon/
├── __init__.py
└── blendcss/              <-- Copy this folder into your addon
    ├── __init__.py
    ├── panel.py
    ├── ui.py
    ├── core/
    ├── widgets/
    └── binaries/          <-- Prebuilt Windows x64 & Linux x64 binaries included
```

### 2. Write your panel

Subclass `blendcss.Panel` and implement `draw(self, ui, context)` just like a standard Blender panel — with full CSS styling:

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

Enable your addon in Blender, press **`N`** in the 3D Viewport, and open **My Tab**.

---

## Supported Features

### Authoring & Controls
- **Three ways to build UI**: Immediate-mode `draw(self, ui, context)` (closest to Blender's `Panel.draw`), retained-mode `build(self, ui)` + `on_sync()`, or external `.html` and `.css` files with one-click `self.reload()`.
- **Ready-to-use widgets**: Cards, sections, rows, columns, **CSS Grid (`ui.grid`)**, dividers, headings, labels, badges, progress bars, buttons, operator buttons, scrubbable number fields, toggle switches, segmented tabs, choice chips, **single-line & multiline text inputs (`ui.text_input`, `ui.textarea`)**, **floating dropdown menus (`ui.dropdown` / `ui.select`)**, vector icons, and live images.
- **Blender specialty widgets**: **HSV Color Wheel / Picker (`ui.color_picker`)**, **2D Spline Curve Editor (`ui.curve_editor`)**, **Multi-stop Gradient / Color Ramp Editor (`ui.color_ramp`)**, **Collapsible Accordions (`ui.accordion`)**, and **Drag-and-Drop List Reordering (`ui.reorder_list`)**.
- **Two-way data bindings**: Bind directly to Blender object/scene/node properties (including `ColorRamp`, `CurveMapping`, and `CollectionProperty`), Python dicts, or callables. Number fields support horizontal drag-scrubbing (`Shift` fine, `Ctrl` snap) and click-to-type math (`1.5 * 2`, `pi / 2`).
- **Smart Blender operators**: Buttons wired with `ui.operator(...)` automatically disable when `poll()` returns `False` and run in the right viewport context.
- **Multi-editor & Floating Popovers**: Build panels across **3D Viewport**, **Node Editor**, **Image Editor**, **Properties Editor**, **Text Editor**, **Sequencer**, and more — or open floating **`blendcss.Popover`** windows over any editor.
- **Multi-addon safe**: Setting your own `addon_id` keeps your addon completely isolated from other addons using BlendCSS.

### Styling, Themes & Assets
- **Modern CSS layout & effects**: Flexbox, **CSS Grid** (`display: grid`, `fr`, `repeat()`, `auto-fit`/`auto-fill`, `minmax()`, `grid-column`/`grid-row` spans), **CSS Animations & Transitions** (`@keyframes`, `animation*`, smooth `transition:` timing at 60 FPS), rounded corners, linear/radial/conic gradients, drop shadows, backdrop blur, rounded `overflow: hidden` clipping, and native Blender hover cursors.
- **Automatic Blender theme sync**: Live `--bl-*` CSS variables, `.bl-theme-dark` / `.bl-theme-light` classes, and `@media (theme: dark | light)` queries that update instantly when users switch Blender themes (Blender 4.x and 5.x).
- **Crisp HiDPI visuals**: Automatic UI scaling, sharp text rendering with Blender's bundled **Inter** and monospace fonts, plus custom `.woff2` / `.ttf` / `.otf` font loading.
- **Vector SVG icons & live previews**: Built-in Lucide icons, folder auto-loading for icon packs (Lucide, Tabler, Heroicons), and zero-disk `blendcss://` live textures from `bpy.types.Image` or NumPy arrays.
- **Windows & Linux ready**: Prebuilt binaries included for **Windows x64** and **Linux x64** across Blender **4.2–4.5** (Python 3.11) and **5.0+** (Python 3.13).

---

## Not Yet Implemented (Roadmap)

- **macOS support** (Apple Silicon & Intel binaries)

---

## Documentation

Read the full searchable documentation online at **[blendcss.quicktiptech.workers.dev](https://blendcss.quicktiptech.workers.dev/)**:

| Section | What you'll find | Start here |
|---|---|---|
| **Tutorials** | Step-by-step lessons from scratch | [Build Your First Panel](https://blendcss.quicktiptech.workers.dev/tutorials/first-panel) · [Interactive Tool Panel](https://blendcss.quicktiptech.workers.dev/tutorials/interactive-tool) |
| **How-to Guides** | Practical recipes for common tasks | [Vendor & Package](https://blendcss.quicktiptech.workers.dev/how-to/vendor-and-package) · [Bind Data & Operators](https://blendcss.quicktiptech.workers.dev/how-to/bind-data-and-operators) · [Style & Themes](https://blendcss.quicktiptech.workers.dev/how-to/style-and-themes) · [HTML Templates](https://blendcss.quicktiptech.workers.dev/how-to/html-templates-and-retained-ui) · [Icons, Fonts & Images](https://blendcss.quicktiptech.workers.dev/how-to/assets-icons-fonts-images) · [Troubleshooting](https://blendcss.quicktiptech.workers.dev/how-to/troubleshooting) |
| **Explanation** | Architecture & design choices | [How BlendCSS Works](https://blendcss.quicktiptech.workers.dev/explanation/how-blendcss-works) · [Choosing an Authoring Mode](https://blendcss.quicktiptech.workers.dev/explanation/authoring-modes) · [CSS & GPU Rendering](https://blendcss.quicktiptech.workers.dev/explanation/css-and-rendering) |
| **Reference** | Complete API & CSS lookup | [Panel API](https://blendcss.quicktiptech.workers.dev/reference/panel) · [UIBuilder](https://blendcss.quicktiptech.workers.dev/reference/ui-builder) · [Bindings & Operators](https://blendcss.quicktiptech.workers.dev/reference/bindings-and-operators) · [UICssDocument & CSS](https://blendcss.quicktiptech.workers.dev/reference/css-document) · [Theme & Assets](https://blendcss.quicktiptech.workers.dev/reference/theme-and-assets) |

---

## Contributing & License

Want to contribute, report a bug, or build native binaries from source? See [**CONTRIBUTING.md**](CONTRIBUTING.md).

BlendCSS is released under the **GNU General Public License v3.0 (GPL-3.0-or-later)**.
