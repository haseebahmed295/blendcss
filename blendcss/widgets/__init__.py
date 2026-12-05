"""
blendcss Widgets Package
Modern GPU-accelerated UI components powered by HTML & CSS (RmlUi).
"""

from .base import UIElement
from .theme import BlenderTheme
from .shapes import GpuShapes
from .css_document import UICssDocument
from .binding import (
    PropBinding,
    ToggleBinding,
    ChoiceBinding,
    TextBinding,
    TextInputBinding,
    DropdownBinding,
    OperatorBinding,
    resolve_operator,
    get_operator_info,
    safe_eval_math,
)
from .css_anim import (
    preprocess_animations_and_transitions,
    normalize_animation_value,
    normalize_transition_value,
)
from .css_grid import (
    preprocess_grid_css,
    prepare_grid_html,
    apply_grid_layouts,
)
from .specialty import (
    DropdownOverlay,
    ColorBinding,
    CurveBinding,
    ColorRampBinding,
    ReorderListBinding,
    AccordionStateStore,
    evaluate_curve,
    evaluate_ramp,
    parse_hex_color,
)
from .icons import (
    SvgIconLibrary,
    BUILTIN_ICONS,
    ICONS,
    svg_icon,
    load_svg_file,
    register_svg_icon,
    register_svg_dir,
    normalize_svg,
)

__all__ = [
    "UIElement",
    "BlenderTheme",
    "GpuShapes",
    "UICssDocument",
    "PropBinding",
    "ToggleBinding",
    "ChoiceBinding",
    "TextBinding",
    "TextInputBinding",
    "DropdownBinding",
    "OperatorBinding",
    "resolve_operator",
    "get_operator_info",
    "safe_eval_math",
    "preprocess_animations_and_transitions",
    "normalize_animation_value",
    "normalize_transition_value",
    "preprocess_grid_css",
    "prepare_grid_html",
    "apply_grid_layouts",
    "DropdownOverlay",
    "ColorBinding",
    "CurveBinding",
    "ColorRampBinding",
    "ReorderListBinding",
    "AccordionStateStore",
    "evaluate_curve",
    "evaluate_ramp",
    "parse_hex_color",
    "SvgIconLibrary",
    "BUILTIN_ICONS",
    "ICONS",
    "svg_icon",
    "load_svg_file",
    "register_svg_icon",
    "register_svg_dir",
    "normalize_svg",
]
