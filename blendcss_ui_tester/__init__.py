bl_info = {
    "name": "BlendCSS UI Elements Tester",
    "author": "SkdSam",
    "version": (1, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D / Node Editor / Image Editor / Text Editor / Properties > UI Tester",
    "description": "Complete interactive test addon showcasing all BlendCSS UI elements, CSS Grid, animations & transitions, multiline textareas, dropdowns, specialty widgets, multi-editor panels, and floating popovers",
    "category": "3D View",
}

import bpy
from . import blendcss
from .blendcss import evaluate_curve

CSS = """
@keyframes pulse-live {
    0% { opacity: 0.35; }
    50% { opacity: 1.0; }
    100% { opacity: 0.35; }
}

@keyframes color-shift {
    0% { background-color: #3b82f6; }
    33% { background-color: #8b5cf6; }
    66% { background-color: #ec4899; }
    100% { background-color: #3b82f6; }
}

@keyframes breathe-bar {
    0% { width: 22%; }
    50% { width: 96%; }
    100% { width: 22%; }
}

.tester-stack {
    gap: 8px;
}

.tester-card {
    border-top: 3px var(--bl-accent);
    padding: 10px;
    gap: 8px;
}

.tester-subtitle {
    font-size: 10px;
    color: var(--bl-text-muted);
}

.tester-mono {
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 10px;
    color: var(--bl-text-muted);
}

.pulse-badge {
    animation: pulse-live 1.4s ease-in-out infinite;
}

.anim-bar-track {
    width: 100%;
    height: 8px;
    border-radius: 4px;
    background-color: var(--bl-bg-inset);
    overflow: hidden;
}

.anim-bar-fill {
    height: 100%;
    border-radius: 4px;
    animation: breathe-bar 2.2s ease-in-out infinite, color-shift 3.6s linear infinite;
}

.transition-box {
    width: 65%;
    padding: 8px 10px;
    border-radius: 6px;
    background-color: var(--bl-bg-button);
    border: 1px var(--bl-border-subtle);
    color: var(--bl-text);
    font-size: 10px;
    font-weight: 600;
    text-align: center;
    cursor: pointer;
    transition: width 0.32s ease-in-out, background-color 0.28s ease-out, border-radius 0.28s ease-out;
}

.transition-box:hover {
    background-color: var(--bl-bg-button-hover);
}

.transition-box.is-lit {
    width: 100%;
    border-radius: 14px;
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}

.grid-tile {
    padding: 8px 6px;
    border-radius: 6px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    text-align: center;
    font-size: 10px;
    font-weight: 600;
    color: var(--bl-text);
    transition: background-color 0.2s ease-out;
}

.grid-tile:hover {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}

.grid-tile-accent {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
    border: 1px var(--bl-accent);
}

.demo-grid-span {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    width: 100%;
}

.demo-span-2 {
    grid-column: span 2;
}

.demo-span-all {
    grid-column: 1 / -1;
}

.demo-grid-autofit {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(64px, 1fr));
    gap: 6px;
    width: 100%;
}

.demo-grid-mixed {
    display: grid;
    grid-template-columns: 52px 1fr 2fr;
    gap: 6px;
    width: 100%;
}

.demo-grid-bento {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
    width: 100%;
}

.demo-bento-tall {
    grid-row: span 2;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
}

.editor-row {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    padding: 5px 8px;
    border-radius: 5px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
}
"""


# =============================================================================
# Floating Popovers (open over any Blender editor!)
# =============================================================================

class QuickToolsPopover(blendcss.Popover):
    title = "BlendCSS Quick Popover"
    width = 280
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "preset": "studio",
            "note": "Floating popovers render in WINDOW POST_PIXEL.\nDrag the title bar or press Esc to close.",
            "color": [0.28, 0.56, 0.94, 1.0],
        }

    def draw(self, ui, context):
        with ui.col(gap=8):
            ui.label("Works over 3D View, Node Editor, Image Editor, Properties & Text Editor.", cls="tester-subtitle")
            ui.dropdown(
                [
                    ("studio", "Studio Lighting"),
                    ("outdoor", "Outdoor Sun"),
                    ("clay", "Clay Turntable"),
                    ("wire", "Wireframe Inspect"),
                ],
                label="Preset",
                bind=(self.state, "preset"),
            )
            ui.textarea("Scratchpad", bind=(self.state, "note"), rows=3)
            ui.color_picker("Quick Color", bind=(self.state, "color"), height=104)
            with ui.row(gap=6):
                ui.operator("mesh.primitive_monkey_add", "Add Suzanne", variant="primary", style={"flex": "1"})
                ui.button("Close", on_click=self.close, style={"flex": "1"})


class CurveInspectPopover(blendcss.Popover):
    title = "Floating Curve & Ramp"
    width = 290
    anchor = "center"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "curve": [(0.0, 0.05), (0.35, 0.72), (0.72, 0.35), (1.0, 0.95)],
            "ramp": [
                (0.0, (0.06, 0.12, 0.26, 1.0)),
                (0.5, (0.26, 0.62, 0.95, 1.0)),
                (1.0, (0.98, 0.76, 0.28, 1.0)),
            ],
        }

    def draw(self, ui, context):
        with ui.col(gap=8):
            ui.curve_editor("Floating Spline", bind=(self.state, "curve"), height=120)
            ui.color_ramp("Floating Ramp", bind=(self.state, "ramp"), height=42)
            ui.button("Done", variant="primary", on_click=self.close)


# =============================================================================
# 1. Main 3D Viewport N-Panel — All Features Interactive Showcase
# =============================================================================

class UIElementsTesterPanel(blendcss.Panel):
    addon_id = "blendcss_ui_tester"
    category = "UI Tester"
    label = "BlendCSS Showcase"
    idname = "BLENDCSS_PT_ui_elements_tester"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "tab": "inputs",
            # Inputs & Dropdowns
            "single_text": "Hero_Robot_Rig",
            "multiline_text": "Line 1: Click to edit multiline text\nLine 2: Enter = newline, Ctrl+Enter = commit\nLine 3: Supports Shift+Arrows & Ctrl+C/V/A",
            "dropdown_basic": "SOLID",
            "dropdown_search": "principled",
            "progress": 0.68,
            "toggle_wire": True,
            "choice_mode": "Medium",
            "clicks": 0,
            # Specialty Widgets
            "accent_color": [0.28, 0.54, 0.90, 1.0],
            "curve_mode": "SMOOTH",
            "curve_pts": [(0.0, 0.05), (0.32, 0.24), (0.68, 0.80), (1.0, 0.96)],
            "ramp_interp": "LINEAR",
            "ramp_stops": [
                (0.0, (0.08, 0.12, 0.28, 1.0)),
                (0.45, (0.24, 0.58, 0.92, 1.0)),
                (1.0, (0.98, 0.78, 0.30, 1.0)),
            ],
            "ramp_stop_color": [0.08, 0.12, 0.28, 1.0],
            "ramp_sel_idx": 0,
            "reorder_items": ["01. Base Mesh", "02. Bevel Pass", "03. Subsurf", "04. Trim UV", "05. Decals"],
            "reorder_sel": 0,
            "next_layer_num": 6,
            # CSS Grid & Animations
            "transition_lit": False,
        }
        self._ramp_node = None

    def _on_click_counter(self):
        self.state["clicks"] += 1

    def _on_toggle_transition(self):
        self.state["transition_lit"] = not self.state["transition_lit"]

    def _apply_color_to_object(self):
        obj = getattr(bpy.context, "active_object", None)
        if obj is not None:
            c = self.state["accent_color"]
            try:
                obj.color = (c[0], c[1], c[2], c[3] if len(c) >= 4 else 1.0)
            except Exception:
                pass
            mat = getattr(obj, "active_material", None)
            if mat is not None:
                try:
                    mat.diffuse_color = (c[0], c[1], c[2], c[3] if len(c) >= 4 else 1.0)
                except Exception:
                    pass

    def _on_ramp_select(self, idx):
        self.state["ramp_sel_idx"] = idx
        stops = self.state["ramp_stops"]
        if 0 <= idx < len(stops):
            self.state["ramp_stop_color"] = list(stops[idx][1])

    def _on_ramp_stop_color_change(self, rgba):
        idx = self.state["ramp_sel_idx"]
        stops = self.state["ramp_stops"]
        if 0 <= idx < len(stops):
            pos, _ = stops[idx]
            c = (rgba[0], rgba[1], rgba[2], rgba[3] if len(rgba) >= 4 else 1.0)
            stops[idx] = (pos, c)

    def _add_reorder_item(self):
        n = self.state["next_layer_num"]
        self.state["next_layer_num"] = n + 1
        self.state["reorder_items"].append(f"{n:02d}. Custom Layer")

    def _remove_reorder_item(self):
        items = self.state["reorder_items"]
        if len(items) > 1:
            idx = max(0, min(self.state["reorder_sel"], len(items) - 1))
            items.pop(idx)
            self.state["reorder_sel"] = max(0, idx - 1)

    def draw(self, ui, context):
        obj = context.active_object

        with ui.col(cls="tester-stack"):
            # Top Header Card with live @keyframes pulse badge
            with ui.card(cls="tester-card"):
                hdr = ui.row(justify="space-between", align="center")
                hdr.heading("BlendCSS All-In-One")
                hdr.badge("ANIMATED", variant="accent", cls="pulse-badge")
                ui.label(
                    f"Active: {obj.name}" if obj else "No active object selected",
                    cls="tester-subtitle",
                )
                ui.tabs(
                    [
                        ("inputs", "Inputs"),
                        ("specialty", "Widgets"),
                        ("grid", "Grid/Anim"),
                        ("editors", "Editors"),
                    ],
                    bind=(self.state, "tab"),
                )

            # -----------------------------------------------------------------
            # TAB 1: Text Inputs, Multiline Textarea, Dropdowns, Core Controls
            # -----------------------------------------------------------------
            if self.state["tab"] == "inputs":
                with ui.card(title="Text Input & Multiline Textarea"):
                    ui.text_input(
                        "Single-line Name",
                        bind=(self.state, "single_text"),
                        placeholder="Type asset name...",
                    )
                    ui.textarea(
                        "Multiline Notes",
                        bind=(self.state, "multiline_text"),
                        rows=3,
                        placeholder="Enter multiline notes...",
                    )
                    lines_n = self.state["multiline_text"].count("\n") + 1
                    ui.label(
                        f"Live state: {len(self.state['single_text'])} chars | Notes: {lines_n} lines, {len(self.state['multiline_text'])} chars",
                        cls="tester-mono",
                    )

                with ui.card(title="Floating Dropdown Menus"):
                    ui.dropdown(
                        [
                            ("WIREFRAME", "Wireframe"),
                            ("SOLID", "Solid Shading"),
                            ("MATERIAL", "Material Preview"),
                            ("RENDERED", "Rendered View"),
                        ],
                        label="Shading",
                        bind=(self.state, "dropdown_basic"),
                    )
                    ui.dropdown(
                        [
                            ("principled", "Principled BSDF"),
                            ("diffuse", "Diffuse BSDF"),
                            ("glossy", "Glossy BSDF"),
                            ("glass", "Glass BSDF"),
                            ("emission", "Emission"),
                            ("transparent", "Transparent BSDF"),
                            ("translucent", "Translucent BSDF"),
                            ("subsurface", "Subsurface Scattering"),
                            ("sheen", "Sheen BSDF"),
                            ("volume", "Principled Volume"),
                            ("toon", "Toon BSDF"),
                            ("hair", "Principled Hair BSDF"),
                        ],
                        label="Shader (Search)",
                        bind=(self.state, "dropdown_search"),
                        searchable=True,
                        max_visible=6,
                    )
                    ui.label(
                        f"Selected: {self.state['dropdown_basic']} / {self.state['dropdown_search']}",
                        cls="tester-mono",
                    )

                with ui.card(title="Numbers, Toggles, Choices & Operators"):
                    ui.number("Progress", bind=(self.state, "progress"), min=0.0, max=1.0, step=0.05)
                    ui.progress(self.state["progress"], max_val=1.0)
                    ui.toggle("Wireframe Flag", subtitle="Two-way switch", bind=(self.state, "toggle_wire"))
                    ui.choice(["Low", "Medium", "High", "Ultra"], bind=(self.state, "choice_mode"))
                    ui.divider()
                    with ui.row(gap=6):
                        ui.button(
                            f"Clicks: {self.state['clicks']}",
                            variant="primary",
                            on_click=self._on_click_counter,
                            style={"flex": "1"},
                        )
                        ui.operator("mesh.primitive_cube_add", "Add Cube", style={"flex": "1"})

            # -----------------------------------------------------------------
            # TAB 2: Blender Specialty Widgets
            # -----------------------------------------------------------------
            elif self.state["tab"] == "specialty":
                # 1. Color Wheel / Picker
                with ui.accordion("1. HSV Color Wheel Picker", open=True, icon="palette"):
                    ui.color_picker("Accent RGBA", bind=(self.state, "accent_color"), alpha=True, height=122)
                    c = self.state["accent_color"]
                    ui.label(
                        f"RGBA: ({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f}, {c[3]:.2f})",
                        cls="tester-mono",
                    )
                    ui.button(
                        "Apply to Active Object / Material",
                        variant="primary",
                        on_click=self._apply_color_to_object,
                    )

                # 2. Curve Editor
                with ui.accordion("2. 2D Spline Curve Editor", open=True, icon="sliders"):
                    ui.choice(["SMOOTH", "LINEAR", "STEP"], bind=(self.state, "curve_mode"))
                    ui.curve_editor(
                        "Falloff Curve",
                        bind=(self.state, "curve_pts"),
                        mode=self.state["curve_mode"],
                        height=124,
                    )
                    pts = self.state["curve_pts"]
                    m = self.state["curve_mode"]
                    ui.label(
                        f"Samples: f(.25)={evaluate_curve(pts, 0.25, m):.2f}  f(.5)={evaluate_curve(pts, 0.5, m):.2f}  f(.75)={evaluate_curve(pts, 0.75, m):.2f}",
                        cls="tester-mono",
                    )

                # 3. Gradient / Color Ramp Editor
                with ui.accordion("3. Gradient / Color Ramp", open=True, icon="sparkles"):
                    ui.choice(["LINEAR", "EASE", "CONSTANT"], bind=(self.state, "ramp_interp"))
                    ui.color_ramp(
                        "Color Ramp",
                        bind=(self.state, "ramp_stops"),
                        interpolation=self.state["ramp_interp"],
                        on_select=self._on_ramp_select,
                        height=44,
                    )
                    ui.color_picker(
                        f"Selected Stop #{self.state['ramp_sel_idx'] + 1} Color",
                        bind=(self.state, "ramp_stop_color"),
                        on_change=self._on_ramp_stop_color_change,
                        alpha=True,
                        expanded=False,
                        height=104,
                    )

                # 4. Exclusive Accordion Group
                with ui.card(title="4. Exclusive Accordion Group"):
                    with ui.accordion("Group Panel A", open=True, group="demo_excl"):
                        ui.label("Opening Panel B automatically collapses Panel A.", cls="tester-subtitle")
                    with ui.accordion("Group Panel B", open=False, group="demo_excl"):
                        ui.label("Opening Panel A automatically collapses Panel B.", cls="tester-subtitle")

                # 5. Drag-and-Drop Reorderable List
                with ui.card(title="5. Drag-and-Drop Reorder List"):
                    ui.label("Drag any row up or down to reorder:", cls="tester-subtitle")
                    ui.reorder_list(
                        bind=(self.state, "reorder_items"),
                        selected_bind=(self.state, "reorder_sel"),
                    )
                    with ui.row(gap=6):
                        ui.button("+ Add Item", on_click=self._add_reorder_item, style={"flex": "1"})
                        ui.button("- Remove", on_click=self._remove_reorder_item, style={"flex": "1"})

            # -----------------------------------------------------------------
            # TAB 3: CSS Grid & Animations / Transitions
            # -----------------------------------------------------------------
            elif self.state["tab"] == "grid":
                with ui.card(title="CSS @keyframes & Transitions (60 FPS)"):
                    ui.label("Continuous @keyframes width + color cycle:", cls="tester-subtitle")
                    with ui.div(cls="anim-bar-track"):
                        ui.div(cls="anim-bar-fill")
                    ui.label("Click button below to test smooth CSS transition:", cls="tester-subtitle")
                    ui.div(
                        "Active Transition State!" if self.state["transition_lit"] else "Idle State (Click Toggle)",
                        cls="transition-box is-lit" if self.state["transition_lit"] else "transition-box",
                        on_click=self._on_toggle_transition,
                    )
                    ui.button("Toggle Transition State", variant="primary", on_click=self._on_toggle_transition)

                with ui.card(title="Grid 1: Responsive auto-fit (Resize N-Panel!)"):
                    with ui.div(cls="demo-grid-autofit"):
                        for i in range(1, 7):
                            ui.div(f"Tile {i}", cls="grid-tile")

                with ui.card(title="Grid 2: Column Spans (3 cols, span 2, 1/-1)"):
                    with ui.div(cls="demo-grid-span"):
                        ui.div("grid-column: span 2", cls="grid-tile grid-tile-accent demo-span-2")
                        ui.div("1fr", cls="grid-tile")
                        ui.div("Col 1", cls="grid-tile")
                        ui.div("Col 2", cls="grid-tile")
                        ui.div("Col 3", cls="grid-tile")
                        ui.div("Full Width (1 / -1)", cls="grid-tile demo-span-all")

                with ui.card(title="Grid 3: 2D Bento Grid (grid-row: span 2)"):
                    with ui.div(cls="demo-grid-bento"):
                        ui.div("Row Span 2", cls="grid-tile grid-tile-accent demo-bento-tall")
                        ui.div("Top Right", cls="grid-tile")
                        ui.div("Bottom Right", cls="grid-tile")

                with ui.card(title="Grid 4: Mixed Tracks (52px 1fr 2fr)"):
                    with ui.div(cls="demo-grid-mixed"):
                        ui.div("52px", cls="grid-tile")
                        ui.div("1fr", cls="grid-tile")
                        ui.div("2fr (Double)", cls="grid-tile grid-tile-accent")

            # -----------------------------------------------------------------
            # TAB 4: Multi-Editor Panels & Floating Popovers
            # -----------------------------------------------------------------
            else:
                with ui.card(title="Floating Popovers"):
                    ui.label("Launch hardware-accelerated floating popovers over any editor:", cls="tester-subtitle")
                    with ui.row(gap=6):
                        ui.button(
                            "Quick Popover",
                            variant="primary",
                            on_click=lambda: QuickToolsPopover.toggle(),
                            style={"flex": "1"},
                        )
                        ui.button(
                            "Curve Popover",
                            on_click=lambda: CurveInspectPopover.toggle(),
                            style={"flex": "1"},
                        )

                with ui.card(title="Registered Multi-Editor Panels"):
                    ui.label("Switch to these Blender editors to see BlendCSS running natively outside View3D:", cls="tester-subtitle")
                    for ed_name, loc in (
                        ("Shader / Geo Node Editor", "N-Panel > UI Tester"),
                        ("Image / UV Editor", "N-Panel > UI Tester"),
                        ("Properties Editor", "Scene Tab (Main Window)"),
                        ("Text Editor", "N-Panel > UI Tester"),
                    ):
                        r = ui.div(cls="editor-row")
                        r.span(ed_name, cls="bl-num-label")
                        r.badge(loc, variant="accent")

                with ui.card(title="Live Active Object Transform"):
                    if obj:
                        ui.number("Scale X", bind=(obj, "scale", 0), step=0.02, precision=3)
                        ui.number("Scale Y", bind=(obj, "scale", 1), step=0.02, precision=3)
                        ui.number("Scale Z", bind=(obj, "scale", 2), step=0.02, precision=3)
                        ui.toggle("Wireframe", bind=(obj, "show_wire"))
                    else:
                        ui.operator("mesh.primitive_cube_add", "Add Cube to Inspect", variant="primary")


# =============================================================================
# 2. Companion Panels in Other Blender Editors
# =============================================================================

class NodeEditorTesterPanel(blendcss.Panel):
    """BlendCSS running natively inside Blender's Node Editor N-Panel."""
    addon_id = "blendcss_ui_tester"
    space_type = "NODE_EDITOR"
    region_type = "UI"
    category = "UI Tester"
    label = "BlendCSS Nodes"
    idname = "BLENDCSS_PT_node_editor_tester"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "tint": [0.92, 0.44, 0.22, 1.0],
            "ramp": [(0.0, (0.05, 0.08, 0.14, 1.0)), (1.0, (0.95, 0.55, 0.18, 1.0))],
        }

    def draw(self, ui, context):
        with ui.card(title="Node Editor Panel"):
            ui.label("Running in SpaceNodeEditor UI region!", cls="tester-subtitle")
            ui.color_picker("Node Tint", bind=(self.state, "tint"), height=112)
            ui.color_ramp("Node Gradient", bind=(self.state, "ramp"), height=42)
            ui.button(
                "Open Floating Popover",
                variant="primary",
                on_click=lambda: QuickToolsPopover.toggle(space_type="NODE_EDITOR"),
            )


class ImageEditorTesterPanel(blendcss.Panel):
    """BlendCSS running natively inside Blender's Image / UV Editor N-Panel."""
    addon_id = "blendcss_ui_tester"
    space_type = "IMAGE_EDITOR"
    region_type = "UI"
    category = "UI Tester"
    label = "BlendCSS Image"
    idname = "BLENDCSS_PT_image_editor_tester"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "curve": [(0.0, 0.0), (0.35, 0.28), (0.7, 0.82), (1.0, 1.0)],
            "channel": "RGB",
        }

    def draw(self, ui, context):
        with ui.card(title="Image Editor Tone Curve"):
            ui.label("Running in SpaceImageEditor UI region!", cls="tester-subtitle")
            ui.choice(["RGB", "R", "G", "B"], bind=(self.state, "channel"))
            ui.curve_editor(f"{self.state['channel']} Curve", bind=(self.state, "curve"), height=120)
            ui.button(
                "Open Curve Popover",
                variant="primary",
                on_click=lambda: CurveInspectPopover.toggle(space_type="IMAGE_EDITOR"),
            )


class PropertiesSceneTesterPanel(blendcss.Panel):
    """BlendCSS running natively inside Blender's Properties Editor (Scene tab WINDOW region)."""
    addon_id = "blendcss_ui_tester"
    space_type = "PROPERTIES"
    context = "scene"
    label = "BlendCSS Properties"
    idname = "BLENDCSS_PT_properties_tester"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "ramp": [(0.0, (0.10, 0.12, 0.20, 1.0)), (0.5, (0.28, 0.62, 0.96, 1.0)), (1.0, (0.95, 0.95, 1.0, 1.0))],
            "preset": "ACES",
        }

    def draw(self, ui, context):
        with ui.card(title="Properties Editor (Scene Tab)"):
            ui.label("Running in SpaceProperties WINDOW region!", cls="tester-subtitle")
            ui.dropdown(["AgX", "Filmic", "ACES", "Standard"], label="Look", bind=(self.state, "preset"))
            ui.color_ramp("Grade Ramp", bind=(self.state, "ramp"), height=42)
            ui.button(
                "Open Floating Popover",
                variant="primary",
                on_click=lambda: QuickToolsPopover.toggle(space_type="PROPERTIES"),
            )


class TextEditorTesterPanel(blendcss.Panel):
    """BlendCSS running natively inside Blender's Text Editor N-Panel."""
    addon_id = "blendcss_ui_tester"
    space_type = "TEXT_EDITOR"
    region_type = "UI"
    category = "UI Tester"
    label = "BlendCSS Text"
    idname = "BLENDCSS_PT_text_editor_tester"
    css = CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "snippet": "import bpy\nprint('Hello from BlendCSS!')",
        }

    def draw(self, ui, context):
        with ui.card(title="Text Editor Snippet Pad"):
            ui.label("Running in SpaceTextEditor UI region!", cls="tester-subtitle")
            ui.textarea("Snippet", bind=(self.state, "snippet"), rows=4)


_PANELS = (
    UIElementsTesterPanel,
    NodeEditorTesterPanel,
    ImageEditorTesterPanel,
    PropertiesSceneTesterPanel,
    TextEditorTesterPanel,
)


def register():
    blendcss.register(_PANELS)


def unregister():
    blendcss.close_all_popovers()
    blendcss.unregister(_PANELS)


if __name__ == "__main__":
    register()
