"""
blendcss Widgets Package
Modern GPU-accelerated UI components powered by HTML & CSS (RmlUi).
"""

from .base import UIElement
from .theme import BlenderTheme
from .shapes import GpuShapes
from .css_document import UICssDocument
from .css_anim import (
    preprocess_animations_and_transitions,
    normalize_animation_value,
    normalize_transition_value,
)
from .binding import (
    PropBinding,
    ToggleBinding,
    ChoiceBinding,
    TextBinding,
    OperatorBinding,
    resolve_operator,
    get_operator_info,
    safe_eval_math,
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
    "preprocess_animations_and_transitions",
    "normalize_animation_value",
    "normalize_transition_value",
    "PropBinding",
    "ToggleBinding",
    "ChoiceBinding",
    "TextBinding",
    "OperatorBinding",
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
