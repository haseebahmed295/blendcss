bl_info = {
    "name": "Custom GPU Panel Engine",
    "author": "haseebahmed295",
    "version": (2, 0, 0),
    "blender": (4, 2, 0),
    "location": "View3D > N-Panel > My Engine",
    "description": "High-performance GPU HTML & CSS UI framework for Blender N-Panels",
    "warning": "",
    "category": "3D View",
}

import bpy

# 1. Export framework components and widgets from .blendcss package
from .blendcss import (
    HAS_ENGINE,
    my_engine,
    HAS_RMLUI,
    rmlui_engine,
    ensure_rmlui_initialised,
    shutdown_rmlui,
    Panel,
    Popover,
    close_all_popovers,
    on,
    register as register_panels,
    unregister as unregister_panels,
    get_panel,
    UIBuilder,
    UINode,
    OperatorNode,
    ElementHandle,
    DEFAULT_UI_CSS,
    GpuManager,
    GpuCanvas,
    GpuDrawManager,
    UIElement,
    UICssDocument,
    GpuShapes,
    BlenderTheme,
    PropBinding,
    ToggleBinding,
    ChoiceBinding,
    TextBinding,
    TextInputBinding,
    DropdownBinding,
    OperatorBinding,
    ColorBinding,
    CurveBinding,
    ColorRampBinding,
    ReorderListBinding,
    evaluate_curve,
    evaluate_ramp,
    parse_hex_color,
    resolve_operator,
    get_operator_info,
    safe_eval_math,
    svg_icon,
    load_svg_file,
    register_svg_icon,
    register_svg_dir,
    load_font,
    load_font_bytes,
    load_font_dir,
    get_loaded_font_families,
    get_default_ui_font,
    register_image,
    unregister_image,
)

# 2. Import demo panels
from .demo import StudioHubPanel, SHOWCASE_PANEL_CLASSES

_DEMO_PANELS = (StudioHubPanel, *SHOWCASE_PANEL_CLASSES)


def register():
    register_panels(_DEMO_PANELS)


def unregister():
    unregister_panels(_DEMO_PANELS)


if __name__ == "__main__":
    register()
