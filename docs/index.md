---
layout: home

hero:
  name: blendcss
  text: HTML & CSS UI for Blender N-Panels
  tagline: Build hardware-accelerated Blender sidebar panels using Python and CSS — with live theme sync, two-way bindings, vector SVG icons, and zero boilerplate.
  image:
    src: /hero.png
    alt: BlendCSS — HTML & CSS UI Framework for Blender
  actions:
    - theme: brand
      text: Build Your First Panel
      link: /tutorials/first-panel
    - theme: alt
      text: API Reference
      link: /reference/panel

features:
  - title: Tutorials
    details: Step-by-step lessons to build your first blendcss N-Panel and create a multi-tab interactive tool from scratch.
    link: /tutorials/first-panel
    linkText: Start learning
  - title: How-to Guides
    details: Focused recipes for vendoring blendcss, binding Blender data and operators, styling themes, loading assets, and troubleshooting.
    link: /how-to/vendor-and-package
    linkText: Browse guides
  - title: Explanation
    details: Understand how blendcss renders HTML/CSS onto Blender's GPU, how draw() compares to build() and HTML templates, and how RmlUi CSS works.
    link: /explanation/how-blendcss-works
    linkText: Read concepts
  - title: Reference
    details: Complete technical lookup for Panel, UIBuilder, reactive bindings, UICssDocument, --bl-* theme variables, and asset helpers.
    link: /reference/panel
    linkText: Explore API
---

## UI Showcase (Simple → Complex)

Every screenshot below is rendered directly by **Blender 5.2's GPU** using `blendcss` (source in `demo/showcase_panels.py`):

<div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin: 20px 0 32px;">
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/01_quick_object.png" alt="1. Quick Object Inspector" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>1. Quick Object</strong> — Simple card, scrubbers &amp; toggle</figcaption>
  </figure>
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/02_material_studio.png" alt="2. Material Studio" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>2. Material Studio</strong> — Swatches, tabs &amp; PBR meters</figcaption>
  </figure>
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/03_lighting_rig.png" alt="3. Lighting Rig" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>3. Lighting Rig</strong> — Live HDRI preview &amp; presets</figcaption>
  </figure>
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/04_render_queue.png" alt="4. Render Queue" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>4. Render Queue</strong> — Telemetry banner &amp; job statuses</figcaption>
  </figure>
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/05_asset_shelf.png" alt="5. Asset Shelf" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>5. Asset Shelf</strong> — Flexbox grid &amp; 6 GPU textures</figcaption>
  </figure>
  <figure style="margin: 0; text-align: center;">
    <img src="/showcase/06_color_grade.png" alt="6. Color Grade Console" style="width: 100%; border-radius: 10px; border: 1px solid var(--vp-c-divider);" />
    <figcaption style="margin-top: 8px; font-size: 13px; color: var(--vp-c-text-2);"><strong>6. Color Grade Console</strong> — Live RGB scope &amp; custom gradients</figcaption>
  </figure>
</div>

## Quick Example

Subclass `blendcss.Panel` and implement `draw(self, ui, context)` just like a native Blender panel, with full CSS control:

```python
import blendcss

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

class QuickToolPanel(blendcss.Panel):
    addon_id = "quick_tool"
    category = "Quick Tool"
    label = "Object Tools"
    css = CSS

    def draw(self, ui, context):
        obj = context.active_object
        with ui.card(title=obj.name if obj else "No Selection"):
            if obj:
                ui.number("Scale X", bind=(obj, "scale", 0), step=0.02)
                ui.toggle("Wireframe", bind=(obj, "show_wire"))
            ui.operator("object.duplicate", "Duplicate", cls="action-btn", linked=False)

def register():
    blendcss.register(QuickToolPanel)

def unregister():
    blendcss.unregister(QuickToolPanel)
```

::: info Platform & Version Support
`blendcss` targets **Blender 4.2, 5.0, and 5.2+** (Python 3.11 and 3.13) on **Windows x64** and **Linux x64**.
:::
