"""SVG icon library and RmlUi normalization helpers for blendcss."""

from html import escape as _html_escape
import os
import re
from typing import Optional

_XML_PROLOG_RE = re.compile(r"^\s*<\?xml[^?]*\?>\s*", re.IGNORECASE)
_DOCTYPE_RE = re.compile(r"<!DOCTYPE[^>]*>\s*", re.IGNORECASE)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SVG_TAG_RE = re.compile(r"<svg\b([^>]*)>(.*?)</svg>", re.IGNORECASE | re.DOTALL)
_SELF_CLOSING_SVG_RE = re.compile(r"<svg\b([^>]*)/>", re.IGNORECASE | re.DOTALL)
_ATTR_RE = re.compile(r'([A-Za-z_:][A-Za-z0-9_.:-]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
_CURRENT_COLOR_RE = re.compile(r"currentColor", re.IGNORECASE)

_SVG_FILE_CACHE: dict[tuple[str, float], str] = {}

_LUCIDE_ATTRS = (
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
)

BUILTIN_ICONS: dict[str, str] = {
    "cube": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/>'
        '<path d="M3.3 7l8.7 5 8.7-5"/>'
        '<path d="M12 22V12"/>'
        "</svg>"
    ),
    "sun": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2"/><path d="M12 20v2"/>'
        '<path d="M4.93 4.93l1.41 1.41"/><path d="M17.66 17.66l1.41 1.41"/>'
        '<path d="M2 12h2"/><path d="M20 12h2"/>'
        '<path d="M6.34 17.66l-1.41 1.41"/><path d="M19.07 4.93l-1.41 1.41"/>'
        "</svg>"
    ),
    "camera": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/>'
        '<circle cx="12" cy="13" r="3"/>'
        "</svg>"
    ),
    "sparkles": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/>'
        '<path d="M19 3v4"/><path d="M21 5h-4"/>'
        '<path d="M5 17v4"/><path d="M7 19H3"/>'
        "</svg>"
    ),
    "layers": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
        '<polyline points="2 12 12 17 22 12"/>'
        '<polyline points="2 17 12 22 22 17"/>'
        "</svg>"
    ),
    "sliders": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/>'
        '<line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/>'
        '<line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/>'
        '<line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/>'
        '<line x1="17" y1="16" x2="23" y2="16"/>'
        "</svg>"
    ),
    "eye": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7z"/>'
        '<circle cx="12" cy="12" r="3"/>'
        "</svg>"
    ),
    "star": (
        '<svg viewBox="0 0 24 24" fill="currentColor">'
        '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>'
        "</svg>"
    ),
    "star-outline": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>'
        "</svg>"
    ),
    "dots": (
        '<svg viewBox="0 0 24 24" fill="currentColor">'
        '<circle cx="5" cy="12" r="2.2"/>'
        '<circle cx="12" cy="12" r="2.2"/>'
        '<circle cx="19" cy="12" r="2.2"/>'
        "</svg>"
    ),
    "zap": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>'
        "</svg>"
    ),
    "palette": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<circle cx="13.5" cy="6.5" r="0.8" fill="currentColor"/>'
        '<circle cx="17.5" cy="10.5" r="0.8" fill="currentColor"/>'
        '<circle cx="8.5" cy="7.5" r="0.8" fill="currentColor"/>'
        '<circle cx="6.5" cy="12.5" r="0.8" fill="currentColor"/>'
        '<path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/>'
        "</svg>"
    ),
    "check": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="20 6 9 17 4 12"/>'
        "</svg>"
    ),
    "refresh": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/>'
        '<polyline points="3 3 3 8 8 8"/>'
        "</svg>"
    ),
    "folder": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<path d="M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.93a2 2 0 0 1-1.66-.9l-.82-1.2A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13c0 1.1.9 2 2 2z"/>'
        "</svg>"
    ),
    "image": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<rect x="3" y="3" width="18" height="18" rx="2" ry="2"/>'
        '<circle cx="8.5" cy="8.5" r="1.5"/>'
        '<polyline points="21 15 16 10 5 21"/>'
        "</svg>"
    ),
    "chevron-down": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="6 9 12 15 18 9"/>'
        "</svg>"
    ),
    "chevron-right": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="9 18 15 12 9 6"/>'
        "</svg>"
    ),
    "chevron-up": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="18 15 12 9 6 15"/>'
        "</svg>"
    ),
    "grip": (
        '<svg viewBox="0 0 24 24" fill="currentColor">'
        '<circle cx="9" cy="6" r="1.6"/>'
        '<circle cx="15" cy="6" r="1.6"/>'
        '<circle cx="9" cy="12" r="1.6"/>'
        '<circle cx="15" cy="12" r="1.6"/>'
        '<circle cx="9" cy="18" r="1.6"/>'
        '<circle cx="15" cy="18" r="1.6"/>'
        "</svg>"
    ),
    "plus": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<line x1="12" y1="5" x2="12" y2="19"/>'
        '<line x1="5" y1="12" x2="19" y2="12"/>'
        "</svg>"
    ),
    "minus": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<line x1="5" y1="12" x2="19" y2="12"/>'
        "</svg>"
    ),
    "x": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<line x1="18" y1="6" x2="6" y2="18"/>'
        '<line x1="6" y1="6" x2="18" y2="18"/>'
        "</svg>"
    ),
    "trash": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6"/><path d="M14 11v6"/>'
        "</svg>"
    ),
    "search": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<circle cx="11" cy="11" r="7"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
        "</svg>"
    ),
    "flip": (
        f"<svg {_LUCIDE_ATTRS}>"
        '<polyline points="17 1 21 5 17 9"/>'
        '<path d="M3 11V9a4 4 0 0 1 4-4h14"/>'
        '<polyline points="7 23 3 19 7 15"/>'
        '<path d="M21 13v2a4 4 0 0 1-4 4H3"/>'
        "</svg>"
    ),
}


def _format_numeric_attr(value) -> str:
    """Formats numeric SVG width/height without px units (ElementSVG multiplies by dp_ratio)."""
    if isinstance(value, (int, float)):
        fval = float(value)
        return str(int(round(fval))) if abs(fval - round(fval)) < 1e-6 else f"{fval:g}"
    text = str(value).strip()
    if text.lower().endswith("px"):
        text = text[:-2].strip()
    return text


def _parse_attrs(attr_text: str) -> dict[str, str]:
    """Parses XML/HTML attributes cleanly without preserving duplicate keys."""
    attrs: dict[str, str] = {}
    for match in _ATTR_RE.finditer(attr_text):
        key = match.group(1)
        val = match.group(2) if match.group(2) is not None else (match.group(3) or "")
        existing_key = next((k for k in attrs if k.lower() == key.lower()), None)
        if existing_key is not None:
            del attrs[existing_key]
        attrs[key] = val
    return attrs


def normalize_svg(
    svg_markup: str,
    *,
    size: Optional[float] = None,
    width: Optional[float] = None,
    height: Optional[float] = None,
    color: Optional[str] = None,
    css_class: str = "",
    elem_id: str = "",
    style: str = "",
    stroke_width: Optional[float] = None,
    tintable: bool = True,
) -> str:
    """Normalizes inline SVG markup for RmlUi + LunaSVG and CSS image-color tinting."""
    cleaned = _XML_PROLOG_RE.sub("", svg_markup or "")
    cleaned = _DOCTYPE_RE.sub("", cleaned)
    cleaned = _COMMENT_RE.sub("", cleaned).strip()

    match = _SVG_TAG_RE.search(cleaned)
    if match:
        attr_text = match.group(1)
        inner = match.group(2).strip()
    else:
        sc_match = _SELF_CLOSING_SVG_RE.search(cleaned)
        if not sc_match:
            raise ValueError("Expected an <svg>...</svg> root element in SVG markup")
        attr_text = sc_match.group(1)
        inner = ""

    attrs = _parse_attrs(attr_text)

    if tintable:
        for k, v in list(attrs.items()):
            attrs[k] = _CURRENT_COLOR_RE.sub("#ffffff", v)
        inner = _CURRENT_COLOR_RE.sub("#ffffff", inner)

        color_key = next((k for k in attrs if k.lower() == "color"), "color")
        attrs[color_key] = "#ffffff"

        if not any(k.lower() == "fill" for k in attrs):
            attrs["fill"] = "#ffffff"

    if stroke_width is not None:
        sw_key = next((k for k in attrs if k.lower() == "stroke-width"), "stroke-width")
        attrs[sw_key] = f"{float(stroke_width):g}"

    target_w = width if width is not None else size
    target_h = height if height is not None else size
    if target_w is not None:
        w_key = next((k for k in attrs if k.lower() == "width"), "width")
        attrs[w_key] = _format_numeric_attr(target_w)
    if target_h is not None:
        h_key = next((k for k in attrs if k.lower() == "height"), "height")
        attrs[h_key] = _format_numeric_attr(target_h)

    if elem_id:
        id_key = next((k for k in attrs if k.lower() == "id"), "id")
        attrs[id_key] = str(elem_id)

    if css_class:
        cls_key = next((k for k in attrs if k.lower() == "class"), "class")
        existing_cls = attrs.get(cls_key, "").split()
        for token in str(css_class).split():
            if token not in existing_cls:
                existing_cls.append(token)
        attrs[cls_key] = " ".join(existing_cls)

    style_parts = []
    style_key = next((k for k in attrs if k.lower() == "style"), "style")
    if style_key in attrs and attrs[style_key].strip():
        style_parts.append(attrs[style_key].strip().rstrip(";"))
    if style and style.strip():
        style_parts.append(style.strip().rstrip(";"))
    if color and color.strip():
        style_parts.append(f"image-color: {color.strip()}")
    if style_parts:
        attrs[style_key] = "; ".join(style_parts) + ";"

    serialized_attrs = " ".join(f'{k}="{_html_escape(v, quote=True)}"' for k, v in attrs.items())
    return f"<svg {serialized_attrs}>{inner}</svg>" if serialized_attrs else f"<svg>{inner}</svg>"


def _read_svg_cached(file_path: str) -> str:
    """Reads UTF-8 SVG text from disk with mtime-based caching."""
    abs_path = os.path.abspath(file_path)
    mtime = os.path.getmtime(abs_path)
    cache_key = (abs_path, mtime)
    raw = _SVG_FILE_CACHE.get(cache_key)
    if raw is None:
        with open(abs_path, "r", encoding="utf-8") as f:
            raw = f.read()
        _SVG_FILE_CACHE[cache_key] = raw
    return raw


def load_svg_file(file_path: str, **kwargs) -> str:
    """Loads an .svg file from disk (cached by path and mtime) and normalizes it for RmlUi."""
    return normalize_svg(_read_svg_cached(file_path), **kwargs)


class SvgIconLibrary:
    """Registry for built-in and third-party SVG icon sets (Lucide, Tabler, Heroicons, etc.)."""

    def __init__(self, initial_icons: Optional[dict[str, str]] = None):
        self._inline_icons: dict[str, str] = dict(initial_icons or {})
        self._file_icons: dict[str, str] = {}

    def register(self, name: str, svg_markup: str):
        """Registers or overrides an icon using raw inline SVG markup."""
        clean_name = str(name).strip()
        if not clean_name:
            raise ValueError("Icon name cannot be empty")
        self._inline_icons[clean_name] = str(svg_markup)
        self._file_icons.pop(clean_name, None)

    def register_file(self, name: str, file_path: str):
        """Registers an external .svg file under a logical icon name."""
        clean_name = str(name).strip()
        if not clean_name:
            raise ValueError("Icon name cannot be empty")
        self._file_icons[clean_name] = os.path.abspath(file_path)
        self._inline_icons.pop(clean_name, None)

    def register_dir(self, directory: str, prefix: str = "") -> int:
        """Indexes all .svg files in a folder recursively under stem or prefix/stem names."""
        abs_dir = os.path.abspath(directory)
        if not os.path.isdir(abs_dir):
            raise FileNotFoundError(f"SVG icon directory not found: {directory}")

        clean_prefix = prefix.strip().strip("/")
        count = 0
        for root, _, files in os.walk(abs_dir):
            for fname in files:
                if not fname.lower().endswith(".svg"):
                    continue
                full_path = os.path.join(root, fname)
                rel_no_ext = os.path.splitext(os.path.relpath(full_path, abs_dir))[0].replace("\\", "/")
                icon_name = f"{clean_prefix}/{rel_no_ext}" if clean_prefix else rel_no_ext
                self.register_file(icon_name, full_path)
                count += 1
        return count

    def has(self, name: str) -> bool:
        """Returns True if the named icon is registered or points to an existing .svg file."""
        return (
            name in self._inline_icons
            or name in self._file_icons
            or (str(name).lower().endswith(".svg") and os.path.isfile(name))
        )

    def list_icons(self) -> list[str]:
        """Returns a sorted list of all registered icon names."""
        return sorted(set(self._inline_icons.keys()) | set(self._file_icons.keys()))

    def get_raw(self, name: str) -> str:
        """Returns raw SVG markup for a registered icon or direct .svg path."""
        if name in self._inline_icons:
            return self._inline_icons[name]
        if name in self._file_icons:
            return _read_svg_cached(self._file_icons[name])
        if str(name).lower().endswith(".svg") and os.path.isfile(name):
            return _read_svg_cached(name)
        raise KeyError(f"Unknown SVG icon '{name}'")

    def render(
        self,
        name: str,
        *,
        size: Optional[float] = None,
        width: Optional[float] = None,
        height: Optional[float] = None,
        color: Optional[str] = None,
        css_class: str = "",
        elem_id: str = "",
        style: str = "",
        stroke_width: Optional[float] = None,
        tintable: bool = True,
    ) -> str:
        """Renders a named or file-based SVG icon normalized for RmlUi."""
        return normalize_svg(
            self.get_raw(name),
            size=size,
            width=width,
            height=height,
            color=color,
            css_class=css_class,
            elem_id=elem_id,
            style=style,
            stroke_width=stroke_width,
            tintable=tintable,
        )


ICONS = SvgIconLibrary(BUILTIN_ICONS)


def svg_icon(
    name: str,
    *,
    size: Optional[float] = None,
    width: Optional[float] = None,
    height: Optional[float] = None,
    color: Optional[str] = None,
    css_class: str = "",
    elem_id: str = "",
    style: str = "",
    stroke_width: Optional[float] = None,
    tintable: bool = True,
) -> str:
    """Renders an icon from the default blendcss SvgIconLibrary (built-in, registered, or .svg path)."""
    return ICONS.render(
        name,
        size=size,
        width=width,
        height=height,
        color=color,
        css_class=css_class,
        elem_id=elem_id,
        style=style,
        stroke_width=stroke_width,
        tintable=tintable,
    )


def register_svg_icon(name: str, svg_markup: str):
    """Registers a custom inline SVG icon on the default global SvgIconLibrary."""
    ICONS.register(name, svg_markup)


def register_svg_dir(directory: str, prefix: str = "") -> int:
    """Indexes a folder of third-party .svg icons (Lucide, Tabler, Heroicons, etc.) globally."""
    return ICONS.register_dir(directory, prefix=prefix)
