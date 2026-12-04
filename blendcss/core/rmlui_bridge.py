import os
import sys
import atexit
import numpy as np

HAS_RMLUI = False
rmlui_engine = None
_IS_INITIALISED = False
_INIT_GENERATION = 0
_LOADED_FONTS = set()
_LOADED_FAMILIES = set()

_FONT_EXTENSIONS = (".woff2", ".ttf", ".otf", ".ttc")

_FONT_WEIGHT_MAP = {
    "auto": 0,
    "all": 0,
    "thin": 100,
    "hairline": 100,
    "extralight": 200,
    "extra-light": 200,
    "ultralight": 200,
    "ultra-light": 200,
    "light": 300,
    "semilight": 350,
    "normal": 400,
    "regular": 400,
    "medium": 500,
    "semibold": 600,
    "semi-bold": 600,
    "demibold": 600,
    "demi-bold": 600,
    "bold": 700,
    "extrabold": 800,
    "extra-bold": 800,
    "ultrabold": 800,
    "ultra-bold": 800,
    "black": 900,
    "heavy": 900,
}


def _parse_font_weight(weight) -> int:
    if weight is None:
        return 0
    if isinstance(weight, (int, float)):
        w = int(round(weight))
        return 0 if w <= 0 else max(1, min(1000, w))
    key = str(weight).strip().lower()
    if key in _FONT_WEIGHT_MAP:
        return _FONT_WEIGHT_MAP[key]
    try:
        w = int(float(key))
        return 0 if w <= 0 else max(1, min(1000, w))
    except ValueError:
        return 0


def _normalize_font_style(style: str) -> str:
    low = str(style or "normal").strip().lower()
    if low in ("italic", "oblique"):
        return "italic"
    return "normal"


def _sync_families_from_engine():
    if HAS_RMLUI and _IS_INITIALISED and hasattr(rmlui_engine, "get_loaded_font_families"):
        try:
            for fam in rmlui_engine.get_loaded_font_families():
                if fam:
                    _LOADED_FAMILIES.add(fam.lower())
        except Exception:
            pass


def get_init_generation() -> int:
    """Returns the monotonic RmlUi initialization/shutdown generation counter."""
    return _INIT_GENERATION

# Search paths for native binaries
_search_dirs = [
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "binaries"),
    os.path.dirname(__file__),
    os.path.dirname(os.path.dirname(__file__)),
]

for _d in _search_dirs:
    if os.path.isdir(_d) and _d not in sys.path:
        sys.path.insert(0, _d)

try:
    import rmlui_engine as _engine
    rmlui_engine = _engine
    HAS_RMLUI = True
except ImportError:
    try:
        from ..binaries import rmlui_engine as _engine
        rmlui_engine = _engine
        HAS_RMLUI = True
    except ImportError:
        HAS_RMLUI = False


def ensure_rmlui_initialised():
    """Initializes RmlUi and loads standard system fonts once."""
    global _IS_INITIALISED, _INIT_GENERATION
    if not HAS_RMLUI or _IS_INITIALISED:
        return _IS_INITIALISED

    if rmlui_engine.initialize():
        _IS_INITIALISED = True
        _INIT_GENERATION += 1
        _load_default_system_fonts()
    return _IS_INITIALISED


def _get_blender_fonts_dir() -> str:
    """Returns Blender's bundled datafiles/fonts directory if available."""
    try:
        import bpy
        if hasattr(bpy, "utils") and hasattr(bpy.utils, "system_resource"):
            data_dir = bpy.utils.system_resource("DATAFILES")
            if data_dir:
                fonts_dir = os.path.join(data_dir, "fonts")
                if os.path.isdir(fonts_dir):
                    return fonts_dir
    except Exception:
        pass
    return ""


def _get_blender_custom_ui_font() -> str:
    """Returns user-configured Preferences -> Interface UI font path if valid."""
    try:
        import bpy
        prefs = getattr(bpy.context, "preferences", None)
        view = getattr(prefs, "view", None)
        if view is not None:
            for attr in ("font_path_ui", "font_path_ui_mono"):
                p = getattr(view, attr, "")
                if p and os.path.isfile(p):
                    return p
    except Exception:
        pass
    return ""


def _load_default_system_fonts():
    """Loads Blender bundled fonts (WOFF2) + complete OS weight matrices and symbol fallbacks."""
    # 1. User's custom Blender UI font (if set in Preferences)
    custom_ui = _get_blender_custom_ui_font()
    if custom_ui:
        load_font(custom_ui, fallback_face=True)

    # 2. Blender bundled cross-platform WOFF2 fonts (Inter + DejaVu Sans Mono + Symbols)
    blender_fonts_dir = _get_blender_fonts_dir()
    has_blender_sans = False
    has_blender_mono = False

    if blender_fonts_dir:
        inter_woff2 = os.path.join(blender_fonts_dir, "Inter.woff2")
        if os.path.isfile(inter_woff2):
            if load_font(inter_woff2, family="Inter", weight="auto", fallback_face=True):
                has_blender_sans = True
                for alias in ("sans-serif", "system-ui", "ui-sans-serif", "blender"):
                    load_font(inter_woff2, family=alias, weight="auto")

        dejavu_mono_woff2 = os.path.join(blender_fonts_dir, "DejaVuSansMono.woff2")
        if os.path.isfile(dejavu_mono_woff2):
            if load_font(dejavu_mono_woff2, family="DejaVu Sans Mono", weight="auto"):
                has_blender_mono = True
                for alias in ("monospace", "ui-monospace"):
                    load_font(dejavu_mono_woff2, family=alias, weight="auto")

        for sym_file, sym_weight in (
            ("NotoSansSymbols-VariableFont_wght.woff2", 400),
            ("NotoSansSymbols2-Regular.woff2", "auto"),
        ):
            sym_path = os.path.join(blender_fonts_dir, sym_file)
            if os.path.isfile(sym_path):
                load_font(sym_path, fallback_face=True, weight=sym_weight)

    # 3. OS-specific full weight matrices & generic aliases
    win_fonts = "C:/Windows/Fonts"
    if os.path.isdir(win_fonts):
        segoe_faces = (
            ("segoeuil.ttf", "normal", 300, False),
            ("seguili.ttf", "italic", 300, False),
            ("segoeuisl.ttf", "normal", 350, False),
            ("seguisli.ttf", "italic", 350, False),
            ("segoeui.ttf", "normal", 400, True),
            ("segoeuii.ttf", "italic", 400, False),
            ("seguisb.ttf", "normal", 600, False),
            ("seguisbi.ttf", "italic", 600, False),
            ("segoeuib.ttf", "normal", 700, False),
            ("segoeuiz.ttf", "italic", 700, False),
            ("seguibl.ttf", "normal", 900, False),
            ("seguibli.ttf", "italic", 900, False),
        )
        for fname, style, weight, fb in segoe_faces:
            fp = f"{win_fonts}/{fname}"
            if os.path.isfile(fp):
                load_font(fp, family="Segoe UI", style=style, weight=weight, fallback_face=fb)
                if not has_blender_sans and weight in (400, 600, 700):
                    for alias in ("sans-serif", "system-ui", "ui-sans-serif"):
                        load_font(fp, family=alias, style=style, weight=weight)
                elif has_blender_sans and style == "italic" and weight in (300, 400, 600, 700):
                    for alias in ("Inter", "sans-serif", "system-ui", "ui-sans-serif", "blender"):
                        load_font(fp, family=alias, style="italic", weight=weight)

        # Monospace: Cascadia Mono + Consolas
        cascadia_mono = f"{win_fonts}/CascadiaMono.ttf"
        if os.path.isfile(cascadia_mono):
            load_font(cascadia_mono, family="Cascadia Mono", weight="auto")

        consolas_faces = (
            ("consola.ttf", "normal", 400),
            ("consolai.ttf", "italic", 400),
            ("consolab.ttf", "normal", 700),
            ("consolaz.ttf", "italic", 700),
        )
        for fname, style, weight in consolas_faces:
            fp = f"{win_fonts}/{fname}"
            if os.path.isfile(fp):
                load_font(fp, family="Consolas", style=style, weight=weight)
                if not has_blender_mono:
                    for alias in ("monospace", "ui-monospace"):
                        load_font(fp, family=alias, style=style, weight=weight)
                elif style == "italic":
                    for alias in ("DejaVu Sans Mono", "monospace", "ui-monospace"):
                        load_font(fp, family=alias, style="italic", weight=weight)

        # Serif: Georgia
        georgia_faces = (
            ("georgia.ttf", "normal", 400),
            ("georgiai.ttf", "italic", 400),
            ("georgiab.ttf", "normal", 700),
            ("georgiaz.ttf", "italic", 700),
        )
        for fname, style, weight in georgia_faces:
            fp = f"{win_fonts}/{fname}"
            if os.path.isfile(fp):
                load_font(fp, family="Georgia", style=style, weight=weight)
                load_font(fp, family="serif", style=style, weight=weight)

        # Symbol + Arial fallbacks
        for fname, fb in (("seguisym.ttf", True), ("arial.ttf", True)):
            fp = f"{win_fonts}/{fname}"
            if os.path.isfile(fp):
                load_font(fp, fallback_face=fb)

    else:
        # macOS / Linux fallbacks
        unix_faces = [
            ("/System/Library/Fonts/SFNS.ttf", None, "normal", 0, True),
            ("/System/Library/Fonts/Menlo.ttc", "monospace", "normal", 0, False),
            ("/System/Library/Fonts/Supplemental/Georgia.ttf", "serif", "normal", 400, False),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", None, "normal", 400, True),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None, "normal", 700, False),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "monospace", "normal", 400, False),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "serif", "normal", 400, False),
        ]
        for fp, alias, style, weight, fb in unix_faces:
            if os.path.isfile(fp):
                load_font(fp, fallback_face=fb, style=style, weight=weight)
                if alias and alias not in _LOADED_FAMILIES:
                    load_font(fp, family=alias, style=style, weight=weight)
        if not has_blender_sans and "sans-serif" not in _LOADED_FAMILIES:
            for fp in (
                "/System/Library/Fonts/SFNS.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ):
                if os.path.isfile(fp):
                    for alias in ("sans-serif", "system-ui", "ui-sans-serif"):
                        load_font(fp, family=alias, weight="auto")
                    break


def load_font(
    file_path: str,
    fallback_face: bool = False,
    family: str = None,
    style: str = "normal",
    weight="auto",
    face_index: int = 0,
) -> bool:
    """Loads a TTF/OTF/WOFF2/TTC font file into RmlUi with optional family alias, style, and weight."""
    if not ensure_rmlui_initialised():
        return False
    if not file_path or not os.path.isfile(file_path):
        return False

    norm_path = os.path.abspath(file_path).replace("\\", "/")
    norm_style = _normalize_font_style(style)
    parsed_weight = _parse_font_weight(weight)
    clean_family = str(family).strip() if family else ""
    cache_key = (norm_path, clean_family.lower(), norm_style, parsed_weight, bool(fallback_face), int(face_index))
    if cache_key in _LOADED_FONTS:
        return True

    ok = False
    if clean_family and hasattr(rmlui_engine, "load_font_face_as"):
        ok = rmlui_engine.load_font_face_as(
            norm_path,
            clean_family,
            norm_style,
            parsed_weight,
            bool(fallback_face),
            int(face_index),
        )
        if ok:
            _LOADED_FAMILIES.add(clean_family.lower())
    else:
        try:
            ok = rmlui_engine.load_font_face(norm_path, bool(fallback_face), parsed_weight, int(face_index))
        except TypeError:
            ok = rmlui_engine.load_font_face(norm_path, bool(fallback_face))

    if ok:
        _LOADED_FONTS.add(cache_key)
        _sync_families_from_engine()
    return bool(ok)


def load_font_bytes(
    data: bytes,
    family: str,
    style: str = "normal",
    weight="auto",
    fallback_face: bool = False,
    face_index: int = 0,
) -> bool:
    """Loads a TTF/OTF/WOFF2 font directly from raw bytes in memory."""
    if not ensure_rmlui_initialised():
        return False
    clean_family = str(family or "").strip()
    if not clean_family or not data:
        return False
    if not hasattr(rmlui_engine, "load_font_face_from_memory"):
        return False

    raw = bytes(data)
    ok = rmlui_engine.load_font_face_from_memory(
        raw,
        clean_family,
        _normalize_font_style(style),
        _parse_font_weight(weight),
        bool(fallback_face),
        int(face_index),
    )
    if ok:
        _LOADED_FAMILIES.add(clean_family.lower())
        _sync_families_from_engine()
    return bool(ok)


def load_font_dir(
    directory: str,
    family: str = None,
    recursive: bool = False,
    fallback_face: bool = False,
) -> int:
    """Loads all .woff2/.ttf/.otf/.ttc font files in a directory and returns the count loaded."""
    if not directory or not os.path.isdir(directory):
        return 0
    loaded = 0
    if recursive:
        walker = ((root, sorted(files)) for root, _, files in os.walk(directory))
    else:
        walker = [(directory, sorted(os.listdir(directory)))]

    for root, files in walker:
        for fname in files:
            if fname.lower().endswith(_FONT_EXTENSIONS):
                fpath = os.path.join(root, fname)
                if os.path.isfile(fpath) and load_font(fpath, fallback_face=fallback_face, family=family):
                    loaded += 1
    return loaded


def get_loaded_font_families() -> list:
    """Returns sorted list of loaded lowercase CSS font-family names."""
    if HAS_RMLUI:
        ensure_rmlui_initialised()
        _sync_families_from_engine()
    return sorted(_LOADED_FAMILIES)


def register_loaded_font_family(family: str):
    """Records a font family name (e.g. declared via @font-face) for CSS stack resolution."""
    clean = str(family or "").strip().lower()
    if clean:
        _LOADED_FAMILIES.add(clean)


def get_default_ui_font() -> str:
    """Returns the preferred default UI font family name loaded in the current session."""
    if HAS_RMLUI and not _IS_INITIALISED:
        ensure_rmlui_initialised()
    _sync_families_from_engine()
    if "inter" in _LOADED_FAMILIES:
        return "Inter"
    if "segoe ui" in _LOADED_FAMILIES:
        return "Segoe UI"
    if "sans-serif" in _LOADED_FAMILIES:
        return "sans-serif"
    return "Segoe UI"


def _normalize_image_name(name: str) -> str:
    clean = str(name or "").strip()
    if not clean:
        return ""
    if "://" in clean:
        return clean
    return f"blendcss://{clean}"


def register_image(
    name: str,
    source,
    width: int = None,
    height: int = None,
    flip_y: bool = None,
    premultiply: bool = True,
) -> str:
    """
    Registers or updates an in-memory image (bpy.types.Image, NumPy HxWx3/4 array, or raw RGBA bytes)
    for use in RmlUi <img src="blendcss://..."/> or CSS decorator: image(...).
    Returns the normalized 'blendcss://...' URI.
    """
    if not ensure_rmlui_initialised():
        return ""

    raw_name = str(name or "").strip()
    uri = _normalize_image_name(raw_name)
    if not uri:
        return ""

    w = 0
    h = 0
    rgba_bytes = b""

    # 1. Blender bpy.types.Image
    if hasattr(source, "pixels") and hasattr(source, "size"):
        w = int(source.size[0])
        h = int(source.size[1])
        if w <= 0 or h <= 0:
            return ""
        arr = np.empty(w * h * 4, dtype=np.float32)
        source.pixels.foreach_get(arr)
        arr = arr.reshape((h, w, 4))
        do_flip = True if flip_y is None else bool(flip_y)
        if do_flip:
            arr = arr[::-1, :, :]
        rgba = np.round(np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8)
        rgba_bytes = np.ascontiguousarray(rgba).tobytes()

    # 2. NumPy array (HxWx3 or HxWx4)
    elif isinstance(source, np.ndarray):
        if source.ndim != 3 or source.shape[2] not in (3, 4):
            raise ValueError(f"Expected HxWx3 or HxWx4 NumPy image array, got shape {source.shape}")
        h, w, c = int(source.shape[0]), int(source.shape[1]), int(source.shape[2])
        if w <= 0 or h <= 0:
            return ""
        arr = source[::-1, :, :] if bool(flip_y) else source
        if np.issubdtype(arr.dtype, np.floating):
            arr = np.round(np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8)
        else:
            arr = np.asarray(arr, dtype=np.uint8)
        if c == 3:
            alpha = np.full((h, w, 1), 255, dtype=np.uint8)
            arr = np.concatenate((arr, alpha), axis=2)
        rgba_bytes = np.ascontiguousarray(arr).tobytes()

    # 3. Raw RGBA8 bytes / buffer
    elif isinstance(source, (bytes, bytearray, memoryview)):
        if width is None or height is None:
            raise ValueError("width and height are required when passing raw RGBA bytes")
        w, h = int(width), int(height)
        if w <= 0 or h <= 0:
            return ""
        expected = w * h * 4
        if len(source) < expected:
            raise ValueError(f"Expected at least {expected} bytes for {w}x{h} RGBA8 image, got {len(source)}")
        if bool(flip_y):
            arr = np.frombuffer(source, dtype=np.uint8, count=expected).reshape((h, w, 4))[::-1, :, :]
            rgba_bytes = np.ascontiguousarray(arr).tobytes()
        else:
            rgba_bytes = bytes(memoryview(source)[:expected])

    else:
        raise TypeError(f"Unsupported image source type: {type(source).__name__}")

    ok = rmlui_engine.register_memory_texture(uri, w, h, rgba_bytes, bool(premultiply))
    if not ok:
        return ""
    if "://" not in raw_name:
        rmlui_engine.register_memory_texture(raw_name, w, h, rgba_bytes, bool(premultiply))
    return uri


def unregister_image(name: str):
    """Unregisters a previously registered virtual image."""
    if not HAS_RMLUI or not _IS_INITIALISED:
        return
    clean = str(name or "").strip()
    if not clean:
        return
    uri = _normalize_image_name(clean)
    if uri:
        rmlui_engine.unregister_memory_texture(uri)
    if uri != clean:
        rmlui_engine.unregister_memory_texture(clean)


def shutdown_rmlui():
    """Shuts down the RmlUi engine on addon unregister."""
    global _IS_INITIALISED, _INIT_GENERATION
    if _IS_INITIALISED and HAS_RMLUI:
        try:
            rmlui_engine.shutdown()
        except Exception:
            pass
        _IS_INITIALISED = False
        _INIT_GENERATION += 1
        _LOADED_FONTS.clear()
        _LOADED_FAMILIES.clear()

atexit.register(shutdown_rmlui)
