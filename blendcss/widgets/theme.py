"""
Blender native UI color palette, live theme sync, and dimension standards.
Supports Blender 4.x and 5.x runtime themes as well as CSS custom properties (--bl-*).
"""


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else float(v))


def _to_rgba(col, default=(0.2, 0.2, 0.2, 1.0)):
    """Normalizes a Blender 3- or 4-component color into a clamped (r, g, b, a) tuple."""
    if col is None:
        return default
    try:
        n = len(col)
        if n >= 4:
            return (_clamp01(col[0]), _clamp01(col[1]), _clamp01(col[2]), _clamp01(col[3]))
        if n == 3:
            return (_clamp01(col[0]), _clamp01(col[1]), _clamp01(col[2]), 1.0)
    except Exception:
        pass
    return default


def _composite_over(fg, bg):
    """Alpha-composites foreground RGBA over opaque background RGBA."""
    r0, g0, b0, a0 = fg
    r1, g1, b1, _ = bg
    inv = 1.0 - a0
    return (
        _clamp01(r0 * a0 + r1 * inv),
        _clamp01(g0 * a0 + g1 * inv),
        _clamp01(b0 * a0 + b1 * inv),
        1.0,
    )


def _mix_rgba(c1, c2, t: float):
    """Linearly interpolates two RGBA tuples by t in [0, 1]."""
    u = _clamp01(t)
    v = 1.0 - u
    return (
        _clamp01(c1[0] * v + c2[0] * u),
        _clamp01(c1[1] * v + c2[1] * u),
        _clamp01(c1[2] * v + c2[2] * u),
        _clamp01(c1[3] * v + c2[3] * u),
    )


def _shift_brightness(col, delta: float):
    """Shifts RGB brightness by delta while preserving alpha."""
    return (
        _clamp01(col[0] + delta),
        _clamp01(col[1] + delta),
        _clamp01(col[2] + delta),
        _clamp01(col[3]),
    )


def _relative_luminance(col) -> float:
    return 0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2]


def _rgba_to_hex(col, include_alpha: bool = False) -> str:
    r = int(round(_clamp01(col[0]) * 255.0))
    g = int(round(_clamp01(col[1]) * 255.0))
    b = int(round(_clamp01(col[2]) * 255.0))
    a = int(round(_clamp01(col[3]) * 255.0))
    if include_alpha or a < 255:
        return f"#{r:02x}{g:02x}{b:02x}{a:02x}"
    return f"#{r:02x}{g:02x}{b:02x}"


def _read_attr_rgba(obj, attr_name: str, default):
    if obj is None or not hasattr(obj, attr_name):
        return default
    return _to_rgba(getattr(obj, attr_name), default)


class BlenderTheme:
    # Fallback static constants (Blender Dark defaults for backwards compatibility)
    BG_BUTTON = (0.329, 0.329, 0.329, 1.0)
    BG_BUTTON_HOVER = (0.399, 0.399, 0.399, 1.0)
    BG_BUTTON_ACTIVE = (0.15, 0.15, 0.15, 1.0)

    # Inset fields (Text inputs, Number fields, Slider tracks)
    BG_INSET = (0.176, 0.176, 0.176, 1.0)
    BG_INSET_HOVER = (0.215, 0.215, 0.215, 1.0)

    # Blender Signature Primary Blue (Selection / Slider Progress / Active Check)
    PRIMARY_BLUE = (0.278, 0.447, 0.702, 1.0)     # #4772b3
    PRIMARY_BLUE_HOVER = (0.33, 0.52, 0.80, 1.0)
    PRIMARY_BLUE_ACTIVE = (0.22, 0.38, 0.62, 1.0)

    # Panel / Window Background (Matches N-Panel sidebar)
    BG_PANEL = (0.239, 0.239, 0.239, 1.0)         # #3d3d3d

    # Borders & Outlines (Subtle 1px border matching native Blender buttons)
    BORDER_DARK = (0.13, 0.13, 0.13, 1.0)
    BORDER_LIGHT = (0.35, 0.35, 0.35, 1.0)
    BORDER_FOCUS = (0.278, 0.447, 0.702, 1.0)

    # Typography
    TEXT_MAIN = (0.902, 0.902, 0.902, 1.0)        # #e6e6e6
    TEXT_MUTED = (0.58, 0.58, 0.58, 1.0)
    TEXT_HEADER = (0.902, 0.902, 0.902, 1.0)

    # Geometry (Base pixels before UI resolution scaling)
    CORNER_RADIUS = 4.0
    LINE_WIDTH = 1.0

    @classmethod
    def read_live_theme(cls) -> dict:
        """Reads live colors and widget geometry from Blender 4.x or 5.x active theme."""
        ui = None
        sp = None
        pc = None
        try:
            import bpy
            prefs = getattr(bpy.context, "preferences", None)
            themes = getattr(prefs, "themes", None)
            if themes and len(themes) > 0:
                th = themes[0]
                ui = getattr(th, "user_interface", None)
                v3d = getattr(th, "view_3d", None)
                sp = getattr(v3d, "space", None) if v3d is not None else None
                pc = getattr(sp, "panelcolors", None) if sp is not None else None
        except Exception:
            pass

        # Panel background / header / sub-background (Blender 5.x ui.panel_* vs 4.x sp.panelcolors.*)
        raw_bg = cls.BG_PANEL
        raw_header = cls.BG_PANEL
        raw_sub = (0.0, 0.0, 0.0, 0.122)
        if ui is not None and hasattr(ui, "panel_back"):
            raw_bg = _read_attr_rgba(ui, "panel_back", raw_bg)
            raw_header = _read_attr_rgba(ui, "panel_header", raw_bg)
            raw_sub = _read_attr_rgba(ui, "panel_sub_back", raw_sub)
        elif pc is not None:
            raw_bg = _read_attr_rgba(pc, "back", raw_bg)
            raw_header = _read_attr_rgba(pc, "header", raw_bg)
            raw_sub = _read_attr_rgba(pc, "sub_back", raw_sub)

        bg = (raw_bg[0], raw_bg[1], raw_bg[2], 1.0)
        is_dark = (_relative_luminance(bg) < 0.5)
        bg_header = _composite_over(raw_header, bg)
        bg_sub = _composite_over(raw_sub, bg)

        # Panel & generic text (5.x ui.panel_text/title vs 4.x sp.text/title)
        default_text = (0.902, 0.902, 0.902, 1.0) if is_dark else (0.102, 0.102, 0.102, 1.0)
        if ui is not None and hasattr(ui, "panel_text"):
            text = _read_attr_rgba(ui, "panel_text", default_text)
            text_title = _read_attr_rgba(ui, "panel_title", text)
        elif sp is not None and hasattr(sp, "text"):
            text = _read_attr_rgba(sp, "text", default_text)
            text_title = _read_attr_rgba(sp, "title", text)
        else:
            text = default_text
            text_title = default_text
        text = (text[0], text[1], text[2], 1.0)
        text_title = (text_title[0], text_title[1], text_title[2], 1.0)

        wreg = getattr(ui, "wcol_regular", None) if ui is not None else None
        wtog = getattr(ui, "wcol_toggle", None) if ui is not None else None
        wnum = getattr(ui, "wcol_num", None) if ui is not None else None
        wtxt = getattr(ui, "wcol_text", None) if ui is not None else None
        wbox = getattr(ui, "wcol_box", None) if ui is not None else None
        wtab = getattr(ui, "wcol_tab", None) if ui is not None else None
        wprog = getattr(ui, "wcol_progress", None) if ui is not None else None
        wstate = getattr(ui, "wcol_state", None) if ui is not None else None

        bg_card = _shift_brightness(bg, 0.035 if is_dark else 0.08)
        bg_card_top = _shift_brightness(bg_card, 0.025 if is_dark else 0.04)
        bg_card_bottom = _shift_brightness(bg_card, -0.025 if is_dark else -0.03)

        raw_box = _read_attr_rgba(wbox, "inner", (0.114, 0.114, 0.114, 0.502) if is_dark else (0.5, 0.5, 0.5, 0.5))
        bg_box = _composite_over(raw_box, bg)

        num_src = wnum if wnum is not None else wtxt
        raw_inset = _read_attr_rgba(num_src, "inner", bg_sub)
        raw_inset_sel = _read_attr_rgba(num_src, "inner_sel", (0.133, 0.133, 0.133, 1.0) if is_dark else (0.9, 0.9, 0.9, 1.0))
        bg_inset = _composite_over(raw_inset, bg)
        bg_inset_focus = _composite_over(raw_inset_sel, bg)

        raw_btn = _read_attr_rgba(wreg, "inner", cls.BG_BUTTON if is_dark else (0.859, 0.859, 0.859, 1.0))
        bg_button = _composite_over(raw_btn, bg)
        bg_button_hover = _shift_brightness(bg_button, 0.07 if is_dark else -0.07)

        raw_tab = _read_attr_rgba(wtab, "inner", _read_attr_rgba(sp, "tab_inactive", bg_sub))
        raw_tab_active = _read_attr_rgba(wtab, "inner_sel", _read_attr_rgba(sp, "tab_active", bg_card))
        bg_tab = _composite_over(raw_tab, bg)
        bg_tab_active = _composite_over(raw_tab_active, bg)

        raw_accent = _read_attr_rgba(wreg, "inner_sel", _read_attr_rgba(wtog, "inner_sel", cls.PRIMARY_BLUE))
        accent = _composite_over(raw_accent, bg)
        accent_hover = _shift_brightness(accent, 0.08 if is_dark else -0.06)
        accent_text = _read_attr_rgba(wreg, "text_sel", (1.0, 1.0, 1.0, 1.0))
        accent_text = (accent_text[0], accent_text[1], accent_text[2], 1.0)
        accent_alpha = (accent[0], accent[1], accent[2], 0.34)
        progress = _composite_over(_read_attr_rgba(wprog, "item", accent), bg)

        text_widget = _read_attr_rgba(wreg, "text", text)
        text_widget = (text_widget[0], text_widget[1], text_widget[2], 1.0)
        text_muted = _mix_rgba(text, bg, 0.38 if is_dark else 0.42)
        text_muted = (text_muted[0], text_muted[1], text_muted[2], 1.0)

        border = _composite_over(_read_attr_rgba(wreg, "outline", bg), bg)
        border_subtle = _mix_rgba(bg, text, 0.16 if is_dark else 0.18)
        border_subtle = (border_subtle[0], border_subtle[1], border_subtle[2], 1.0)

        raw_outline = _read_attr_rgba(ui, "panel_outline", _read_attr_rgba(ui, "editor_outline", border_subtle))
        outline = _composite_over(raw_outline, bg)

        info = _read_attr_rgba(wstate, "info", accent)
        success = _read_attr_rgba(wstate, "success", (0.094, 0.525, 0.145, 1.0))
        warning = _read_attr_rgba(wstate, "warning", (0.675, 0.529, 0.216, 1.0))
        error = _read_attr_rgba(wstate, "error", (0.6, 0.086, 0.086, 1.0))

        axis_x = _read_attr_rgba(ui, "axis_x", (1.0, 0.2, 0.32, 1.0))
        axis_y = _read_attr_rgba(ui, "axis_y", (0.55, 0.86, 0.0, 1.0))
        axis_z = _read_attr_rgba(ui, "axis_z", (0.16, 0.56, 1.0, 1.0))

        shadow = (0.0, 0.0, 0.0, 0.34 if is_dark else 0.14)

        w_round = float(getattr(wreg, "roundness", 0.4)) if wreg is not None else 0.4
        p_round = float(getattr(ui, "panel_roundness", 0.4)) if ui is not None else 0.4
        radius = max(0.0, min(12.0, round(w_round * 10.0, 2)))
        radius_panel = max(0.0, min(14.0, round(p_round * 10.0, 2)))

        return {
            "is_dark": is_dark,
            "bg": bg,
            "bg_header": bg_header,
            "bg_sub": bg_sub,
            "bg_card": bg_card,
            "bg_card_top": bg_card_top,
            "bg_card_bottom": bg_card_bottom,
            "bg_box": bg_box,
            "bg_inset": bg_inset,
            "bg_inset_focus": bg_inset_focus,
            "bg_button": bg_button,
            "bg_button_hover": bg_button_hover,
            "bg_tab": bg_tab,
            "bg_tab_active": bg_tab_active,
            "accent": accent,
            "accent_hover": accent_hover,
            "accent_text": accent_text,
            "accent_alpha": accent_alpha,
            "progress": progress,
            "text": text,
            "text_title": text_title,
            "text_widget": text_widget,
            "text_muted": text_muted,
            "border": border,
            "border_subtle": border_subtle,
            "outline": outline,
            "info": info,
            "success": success,
            "warning": warning,
            "error": error,
            "axis_x": axis_x,
            "axis_y": axis_y,
            "axis_z": axis_z,
            "shadow": shadow,
            "radius": radius,
            "radius_panel": radius_panel,
        }

    @classmethod
    def get_panel_bg_rgba(cls) -> tuple:
        """Returns the opaque active Blender sidebar panel background color."""
        return cls.read_live_theme()["bg"]

    @classmethod
    def is_dark_theme(cls) -> bool:
        """Returns True if Blender's active UI theme uses a dark sidebar background."""
        return bool(cls.read_live_theme()["is_dark"])

    @classmethod
    def get_css_vars(cls, use_dp: bool = True, overrides: dict = None) -> dict:
        """Returns CSS custom properties (--bl-*) representing Blender's live active theme."""
        t = cls.read_live_theme()
        unit = "dp" if use_dp else "px"
        css_vars = {
            "--bl-bg": _rgba_to_hex(t["bg"]),
            "--bl-bg-header": _rgba_to_hex(t["bg_header"]),
            "--bl-bg-sub": _rgba_to_hex(t["bg_sub"]),
            "--bl-bg-card": _rgba_to_hex(t["bg_card"]),
            "--bl-bg-card-top": _rgba_to_hex(t["bg_card_top"]),
            "--bl-bg-card-bottom": _rgba_to_hex(t["bg_card_bottom"]),
            "--bl-bg-box": _rgba_to_hex(t["bg_box"]),
            "--bl-bg-inset": _rgba_to_hex(t["bg_inset"]),
            "--bl-bg-inset-focus": _rgba_to_hex(t["bg_inset_focus"]),
            "--bl-bg-button": _rgba_to_hex(t["bg_button"]),
            "--bl-bg-button-hover": _rgba_to_hex(t["bg_button_hover"]),
            "--bl-bg-tab": _rgba_to_hex(t["bg_tab"]),
            "--bl-bg-tab-active": _rgba_to_hex(t["bg_tab_active"]),
            "--bl-accent": _rgba_to_hex(t["accent"]),
            "--bl-accent-hover": _rgba_to_hex(t["accent_hover"]),
            "--bl-accent-text": _rgba_to_hex(t["accent_text"]),
            "--bl-accent-alpha": _rgba_to_hex(t["accent_alpha"], include_alpha=True),
            "--bl-progress": _rgba_to_hex(t["progress"]),
            "--bl-text": _rgba_to_hex(t["text"]),
            "--bl-text-title": _rgba_to_hex(t["text_title"]),
            "--bl-text-widget": _rgba_to_hex(t["text_widget"]),
            "--bl-text-muted": _rgba_to_hex(t["text_muted"]),
            "--bl-border": _rgba_to_hex(t["border"]),
            "--bl-border-subtle": _rgba_to_hex(t["border_subtle"]),
            "--bl-outline": _rgba_to_hex(t["outline"]),
            "--bl-info": _rgba_to_hex(t["info"]),
            "--bl-success": _rgba_to_hex(t["success"]),
            "--bl-warning": _rgba_to_hex(t["warning"]),
            "--bl-error": _rgba_to_hex(t["error"]),
            "--bl-axis-x": _rgba_to_hex(t["axis_x"]),
            "--bl-axis-y": _rgba_to_hex(t["axis_y"]),
            "--bl-axis-z": _rgba_to_hex(t["axis_z"]),
            "--bl-shadow": _rgba_to_hex(t["shadow"], include_alpha=True),
            "--bl-radius": f"{t['radius']:g}{unit}",
            "--bl-radius-panel": f"{t['radius_panel']:g}{unit}",
        }
        if overrides:
            for k, v in overrides.items():
                key = str(k).strip()
                if not key:
                    continue
                if not key.startswith("--"):
                    key = f"--{key.lstrip('-')}"
                css_vars[key] = str(v)
        return css_vars

    @classmethod
    def get_theme_signature(cls, use_dp: bool = True, overrides: dict = None) -> tuple:
        """Compact hashable signature for O(1) dirty-checking of Blender theme changes."""
        is_dark = cls.is_dark_theme()
        css_vars = cls.get_css_vars(use_dp=use_dp, overrides=overrides)
        return (is_dark, tuple(sorted(css_vars.items())))

    @staticmethod
    def get_ui_scale():
        """Retrieve Blender's combined UI scale (OS DPI * Resolution Scale)."""
        try:
            import bpy
            prefs = bpy.context.preferences
            sys_scale = float(getattr(prefs.system, "ui_scale", 0.0))
            if sys_scale > 0.0:
                return max(0.5, sys_scale)
            dpi = float(getattr(prefs.system, "dpi", 72))
            pixel_size = float(getattr(prefs.system, "pixel_size", 1.0))
            view_scale = float(getattr(prefs.view, "ui_scale", 1.0))
            return max(0.5, (dpi / 72.0) * pixel_size * view_scale)
        except Exception:
            return 1.0

    @classmethod
    def scale(cls, val):
        """Scales a pixel value according to Blender's active UI resolution scale."""
        return val * cls.get_ui_scale()
