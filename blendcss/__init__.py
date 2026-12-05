"""
blendcss - High-Performance GPU UI Framework for Blender N-Panels

A modern, hardware-accelerated UI framework allowing Blender addon
developers to embed rich, interactive HTML & CSS controls directly into sidebar panels.
"""

# Core framework engine
from .core import (
    GpuManager,
    GpuCanvas,
    GpuDrawManager,
    HAS_ENGINE,
    my_engine,
    HAS_RMLUI,
    rmlui_engine,
    ensure_rmlui_initialised,
    load_font,
    load_font_bytes,
    load_font_dir,
    get_loaded_font_families,
    get_default_ui_font,
    register_image,
    unregister_image,
    shutdown_rmlui,
)

# Declarative Panel, Popover & UI Builder API
from .panel import (
    Panel,
    on,
    register,
    unregister,
    get_panel,
)
from .popover import (
    Popover,
    close_all_popovers,
)
from .ui import (
    UIBuilder,
    UINode,
    OperatorNode,
    ElementHandle,
    DEFAULT_UI_CSS,
)

# GPU widgets
from .widgets import (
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
    SvgIconLibrary,
    BUILTIN_ICONS,
    ICONS,
    svg_icon,
    load_svg_file,
    register_svg_icon,
    register_svg_dir,
    normalize_svg,
)

__version__ = "2.1.0"
__all__ = [
    # High-Level Panel, Popover & UI Builder API
    "Panel",
    "Popover",
    "close_all_popovers",
    "on",
    "register",
    "unregister",
    "get_panel",
    "UIBuilder",
    "UINode",
    "OperatorNode",
    "ElementHandle",
    "DEFAULT_UI_CSS",
    # Core
    "GpuManager",
    "GpuCanvas",
    "GpuDrawManager",
    "HAS_ENGINE",
    "my_engine",
    "HAS_RMLUI",
    "rmlui_engine",
    "ensure_rmlui_initialised",
    "load_font",
    "load_font_bytes",
    "load_font_dir",
    "get_loaded_font_families",
    "get_default_ui_font",
    "register_image",
    "unregister_image",
    "shutdown_rmlui",
    # Widgets
    "UIElement",
    "UICssDocument",
    "GpuShapes",
    "BlenderTheme",
    "PropBinding",
    "ToggleBinding",
    "ChoiceBinding",
    "TextBinding",
    "TextInputBinding",
    "DropdownBinding",
    "OperatorBinding",
    "ColorBinding",
    "CurveBinding",
    "ColorRampBinding",
    "ReorderListBinding",
    "evaluate_curve",
    "evaluate_ramp",
    "parse_hex_color",
    "resolve_operator",
    "get_operator_info",
    "safe_eval_math",
    "SvgIconLibrary",
    "BUILTIN_ICONS",
    "ICONS",
    "svg_icon",
    "load_svg_file",
    "register_svg_icon",
    "register_svg_dir",
    "normalize_svg",
]
