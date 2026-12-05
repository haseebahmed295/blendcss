"""
Blender-specific interactive GPU specialty widgets and overlays for BlendCSS:
- DropdownOverlay: Unclipped floating dropdown/select menu with search & keyboard navigation
- ColorBinding: HSV Color Wheel + Value/Alpha bars + RGB/HSV/Hex two-way color picker
- CurveBinding: Interactive 2D spline curve editor (Catmull-Rom/Linear/Step + Blender CurveMap sync)
- ColorRampBinding: Interactive multi-stop gradient ramp editor (+ Blender ColorRamp sync)
- ReorderListBinding: Drag-and-drop list reordering (+ Blender CollectionProperty.move sync)
"""

import colorsys
import math
import bpy
import blf
import gpu
from gpu_extras.batch import batch_for_shader

from .shapes import GpuShapes
from .theme import BlenderTheme
from .binding import _read_prop, _write_prop, _resolve_target, _invoke_hook


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else float(v))


def _rgba_to_hex(rgba, include_alpha: bool = False) -> str:
    r = int(round(_clamp(rgba[0]) * 255.0))
    g = int(round(_clamp(rgba[1]) * 255.0))
    b = int(round(_clamp(rgba[2]) * 255.0))
    if include_alpha and len(rgba) >= 4:
        a = int(round(_clamp(rgba[3]) * 255.0))
        return f"#{r:02X}{g:02X}{b:02X}{a:02X}"
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_hex_color(hex_str: str, fallback=(1.0, 1.0, 1.0, 1.0)):
    s = str(hex_str or "").strip().lstrip("#")
    try:
        if len(s) == 3:
            r = int(s[0] * 2, 16) / 255.0
            g = int(s[1] * 2, 16) / 255.0
            b = int(s[2] * 2, 16) / 255.0
            return (r, g, b, float(fallback[3]) if len(fallback) >= 4 else 1.0)
        if len(s) == 6:
            r = int(s[0:2], 16) / 255.0
            g = int(s[2:4], 16) / 255.0
            b = int(s[4:6], 16) / 255.0
            return (r, g, b, float(fallback[3]) if len(fallback) >= 4 else 1.0)
        if len(s) == 8:
            r = int(s[0:2], 16) / 255.0
            g = int(s[2:4], 16) / 255.0
            b = int(s[4:6], 16) / 255.0
            a = int(s[6:8], 16) / 255.0
            return (r, g, b, a)
    except ValueError:
        pass
    return fallback


def _elem_screen_rect(doc, elem_id: str, origin_x: float, origin_y: float):
    """Returns `(x0, y0, w, h)` in Blender Y-up region coordinates for a DOM element, or None."""
    if doc.is_class_set(elem_id, "bl-hidden"):
        return None
    elem = doc.get_element_by_id(elem_id)
    if not elem or not elem.is_valid():
        return None
    if (elem.get_property("display") or "").strip().lower() == "none":
        return None
    w = float(elem.get_offset_width())
    h = float(elem.get_offset_height())
    if w <= 1.0 or h <= 1.0:
        return None
    panel_left = int(round(origin_x + doc.x))
    panel_top = int(round(origin_y + getattr(doc, "parent_height", doc.height) - doc.y))
    x0 = panel_left + float(elem.get_absolute_left())
    y1 = panel_top - float(elem.get_absolute_top())
    y0 = y1 - h
    return (x0, y0, w, h)


def _draw_quad_gradient(x0, y0, x1, y1, c_bl, c_br, c_tr, c_tl):
    """Draws an RGBA vertex-interpolated quad using Blender's built-in SMOOTH_COLOR shader."""
    shader = gpu.shader.from_builtin('SMOOTH_COLOR')
    verts = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    cols = (c_bl, c_br, c_tr, c_tl)
    indices = ((0, 1, 2), (0, 2, 3))
    batch = batch_for_shader(shader, 'TRIS', {"pos": verts, "color": cols}, indices=indices)
    gpu.state.blend_set('ALPHA')
    shader.bind()
    batch.draw(shader)
    gpu.state.blend_set('NONE')


def _draw_checkerboard(x0, y0, w, h, cell=6.0):
    """Draws a crisp two-tone alpha checkerboard inside `(x0, y0, w, h)`."""
    if w <= 0 or h <= 0:
        return
    shader = gpu.shader.from_builtin('SMOOTH_COLOR')
    verts = []
    cols = []
    indices = []
    c1 = (0.28, 0.28, 0.28, 1.0)
    c2 = (0.42, 0.42, 0.42, 1.0)
    cols_n = max(1, int(math.ceil(w / cell)))
    rows_n = max(1, int(math.ceil(h / cell)))
    for r in range(rows_n):
        ry0 = y0 + r * cell
        ry1 = min(y0 + h, ry0 + cell)
        for c in range(cols_n):
            rx0 = x0 + c * cell
            rx1 = min(x0 + w, rx0 + cell)
            col = c1 if ((r + c) % 2 == 0) else c2
            b = len(verts)
            verts.extend(((rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)))
            cols.extend((col, col, col, col))
            indices.extend(((b, b + 1, b + 2), (b, b + 2, b + 3)))
    if not verts:
        return
    batch = batch_for_shader(shader, 'TRIS', {"pos": verts, "color": cols}, indices=indices)
    gpu.state.blend_set('ALPHA')
    shader.bind()
    batch.draw(shader)
    gpu.state.blend_set('NONE')


def _draw_blf_text(text: str, x: float, y: float, size: float, color=(0.92, 0.92, 0.92, 1.0)):
    font_id = 0
    blf.size(font_id, max(8.0, float(size)))
    blf.color(font_id, color[0], color[1], color[2], color[3])
    blf.position(font_id, float(x), float(y), 0.0)
    blf.draw(font_id, str(text))


# =============================================================================
# 1. Floating Dropdown Overlay Controller
# =============================================================================

class DropdownOverlay:
    """Renders an unclipped floating dropdown menu above cards/panel boundaries with keyboard & search."""

    def __init__(self, doc, binding):
        self.doc = doc
        self.binding = binding
        self.hover_index = -1
        self.scroll_offset = 0
        self.search_text = ""
        self._last_rect = None  # (x0, y0, w, h) of open popup
        self._item_rects = []   # list of (y0, y1, item_val)

    def filtered_items(self) -> list:
        if not self.binding.searchable or not self.search_text.strip():
            return list(self.binding.items)
        q = self.search_text.strip().lower()
        return [it for it in self.binding.items if q in it[1].lower() or q in str(it[0]).lower()]

    def _compute_layout(self, origin_x: float, origin_y: float):
        trig = _elem_screen_rect(self.doc, self.binding.element_id, origin_x, origin_y)
        if trig is None:
            return None
        tx, ty, tw, th = trig
        dp = max(0.5, float(getattr(self.doc, "_dp_ratio", 1.0)))
        items = self.filtered_items()
        row_h = 26.0 * dp
        search_h = (28.0 * dp) if self.binding.searchable else 0.0
        pad = 4.0 * dp
        vis_count = min(max(1, len(items)), self.binding.max_visible)
        max_scroll = max(0, len(items) - vis_count)
        self.scroll_offset = max(0, min(self.scroll_offset, max_scroll))

        menu_w = max(tw, 130.0 * dp)
        menu_h = pad * 2 + search_h + vis_count * row_h

        # Flip upward if below region bottom (y < 8)
        menu_x = tx
        menu_y = ty - menu_h - 3.0 * dp
        if menu_y < 8.0:
            menu_y = ty + th + 3.0 * dp

        return {
            "x": menu_x,
            "y": menu_y,
            "w": menu_w,
            "h": menu_h,
            "row_h": row_h,
            "search_h": search_h,
            "pad": pad,
            "vis_count": vis_count,
            "items": items,
            "dp": dp,
        }

    def draw(self, origin_x: float, origin_y: float):
        lay = self._compute_layout(origin_x, origin_y)
        if lay is None:
            return
        x, y, w, h = lay["x"], lay["y"], lay["w"], lay["h"]
        dp = lay["dp"]
        pad = lay["pad"]
        row_h = lay["row_h"]
        search_h = lay["search_h"]
        items = lay["items"]
        vis_count = lay["vis_count"]
        self._last_rect = (x, y, w, h)

        theme = BlenderTheme.read_live_theme()
        bg = theme.get("bg_panel", (0.18, 0.18, 0.18, 0.98))
        bg = (bg[0], bg[1], bg[2], 0.98)
        border = theme.get("border", (0.32, 0.32, 0.32, 1.0))
        accent = theme.get("accent", (0.28, 0.45, 0.70, 1.0))
        hover_bg = theme.get("bg_button_hover", (0.32, 0.34, 0.38, 1.0))
        text_col = theme.get("text_title", (0.93, 0.93, 0.93, 1.0))
        muted_col = theme.get("text_muted", (0.62, 0.62, 0.62, 1.0))
        inset_bg = theme.get("bg_inset", (0.12, 0.12, 0.12, 1.0))

        # Soft drop shadow
        GpuShapes.draw_smooth_rounded_box(
            x + 2.0 * dp, y - 4.0 * dp, w, h,
            radius=6.0 * dp,
            fill_color=(0.0, 0.0, 0.0, 0.35),
        )
        # Menu card
        GpuShapes.draw_smooth_rounded_box(
            x, y, w, h,
            radius=6.0 * dp,
            fill_color=bg,
            border_color=border,
            border_width=1.0 * dp,
        )

        cursor_top = y + h - pad
        # Optional search bar
        if self.binding.searchable:
            sb_y = cursor_top - search_h + 2.0 * dp
            sb_h = search_h - 4.0 * dp
            GpuShapes.draw_smooth_rounded_box(
                x + pad, sb_y, w - pad * 2, sb_h,
                radius=4.0 * dp,
                fill_color=inset_bg,
                border_color=border,
                border_width=1.0,
            )
            label = f"{self.search_text}|" if self.search_text else "Type to filter..."
            col = text_col if self.search_text else muted_col
            _draw_blf_text(label, x + pad + 8.0 * dp, sb_y + sb_h * 0.28, 11.0 * dp, col)
            cursor_top -= search_h

        # Items
        cur_val = self.binding.get_value()
        self._item_rects = []
        if not items:
            _draw_blf_text("No matches", x + pad + 8.0 * dp, cursor_top - row_h * 0.68, 11.0 * dp, muted_col)
            return

        slice_items = items[self.scroll_offset : self.scroll_offset + vis_count]
        for local_i, (item_val, item_label, _icon) in enumerate(slice_items):
            global_i = self.scroll_offset + local_i
            iy1 = cursor_top - local_i * row_h
            iy0 = iy1 - row_h
            self._item_rects.append((iy0, iy1, item_val, global_i))

            is_selected = (item_val == cur_val)
            is_hovered = (global_i == self.hover_index)

            if is_selected:
                GpuShapes.draw_smooth_rounded_box(
                    x + pad, iy0 + 1.0 * dp, w - pad * 2, row_h - 2.0 * dp,
                    radius=4.0 * dp,
                    fill_color=(accent[0], accent[1], accent[2], 0.90),
                )
            elif is_hovered:
                GpuShapes.draw_smooth_rounded_box(
                    x + pad, iy0 + 1.0 * dp, w - pad * 2, row_h - 2.0 * dp,
                    radius=4.0 * dp,
                    fill_color=hover_bg,
                )

            txt_c = (1.0, 1.0, 1.0, 1.0) if is_selected else text_col
            _draw_blf_text(item_label, x + pad + 10.0 * dp, iy0 + row_h * 0.30, 11.0 * dp, txt_c)

            if is_selected:
                GpuShapes.draw_smooth_circle(x + w - pad - 10.0 * dp, (iy0 + iy1) * 0.5, 3.0 * dp, (1.0, 1.0, 1.0, 0.95))

        # Scrollbar indicator if overflow
        if len(items) > vis_count:
            track_h = vis_count * row_h
            thumb_h = max(14.0 * dp, track_h * (vis_count / float(len(items))))
            frac = self.scroll_offset / float(max(1, len(items) - vis_count))
            thumb_y = (cursor_top - track_h) + (track_h - thumb_h) * (1.0 - frac)
            GpuShapes.draw_smooth_rounded_box(
                x + w - 4.0 * dp, thumb_y, 2.5 * dp, thumb_h,
                radius=1.5 * dp,
                fill_color=(muted_col[0], muted_col[1], muted_col[2], 0.6),
            )

    def handle_mouse(self, event, mouse_x: float, mouse_y: float, origin_x: float, origin_y: float) -> str:
        """Returns `'CONSUMED'`, `'CLOSE'`, or `'PASS'`."""
        if self._last_rect is None:
            lay = self._compute_layout(origin_x, origin_y)
            if lay:
                self._last_rect = (lay["x"], lay["y"], lay["w"], lay["h"])
        if self._last_rect is None:
            return "CLOSE"

        x, y, w, h = self._last_rect
        inside = (x <= mouse_x <= x + w and y <= mouse_y <= y + h)

        if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
            if inside:
                new_hover = -1
                for iy0, iy1, _val, g_idx in self._item_rects:
                    if iy0 <= mouse_y <= iy1:
                        new_hover = g_idx
                        break
                if new_hover != self.hover_index:
                    self.hover_index = new_hover
                    self.doc.tag_update()
                return "CONSUMED"
            return "CONSUMED" if self.hover_index != -1 else "PASS"

        if event.type in ('WHEELUPMOUSE', 'WHEELDOWNMOUSE') and inside:
            items = self.filtered_items()
            max_scroll = max(0, len(items) - self.binding.max_visible)
            step = -1 if event.type == 'WHEELUPMOUSE' else 1
            self.scroll_offset = max(0, min(max_scroll, self.scroll_offset + step))
            self.doc.tag_update()
            return "CONSUMED"

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            if not inside:
                return "CLOSE"
            for iy0, iy1, item_val, _g_idx in self._item_rects:
                if iy0 <= mouse_y <= iy1:
                    self.binding.set_value(item_val)
                    self.doc.set_text(self.binding.value_el_id, self.binding.get_display_label(item_val))
                    self.doc.tag_update()
                    return "CLOSE"
            return "CONSUMED"

        if event.type == 'RIGHTMOUSE' and event.value == 'PRESS':
            return "CLOSE"

        return "PASS"

    def handle_key(self, event) -> str:
        """Returns `'CONSUMED'` or `'CLOSE'`."""
        if event.value != 'PRESS':
            return "CONSUMED"
        items = self.filtered_items()
        if event.type == 'ESC':
            return "CLOSE"
        if event.type == 'DOWN_ARROW' and items:
            self.hover_index = (self.hover_index + 1) % len(items)
            if self.hover_index >= self.scroll_offset + self.binding.max_visible:
                self.scroll_offset = self.hover_index - self.binding.max_visible + 1
            elif self.hover_index < self.scroll_offset:
                self.scroll_offset = self.hover_index
            self.doc.tag_update()
            return "CONSUMED"
        if event.type == 'UP_ARROW' and items:
            self.hover_index = (self.hover_index - 1) % len(items)
            if self.hover_index < self.scroll_offset:
                self.scroll_offset = self.hover_index
            elif self.hover_index >= self.scroll_offset + self.binding.max_visible:
                self.scroll_offset = max(0, self.hover_index - self.binding.max_visible + 1)
            self.doc.tag_update()
            return "CONSUMED"
        if event.type in ('RET', 'NUMPAD_ENTER'):
            if items:
                idx = self.hover_index if 0 <= self.hover_index < len(items) else 0
                item_val = items[idx][0]
                self.binding.set_value(item_val)
                self.doc.set_text(self.binding.value_el_id, self.binding.get_display_label(item_val))
                self.doc.tag_update()
            return "CLOSE"
        if self.binding.searchable:
            if event.type == 'BACK_SPACE':
                self.search_text = self.search_text[:-1]
                self.scroll_offset = 0
                self.hover_index = 0
                self.doc.tag_update()
                return "CONSUMED"
            if event.unicode and ord(event.unicode) >= 32:
                self.search_text += event.unicode
                self.scroll_offset = 0
                self.hover_index = 0
                self.doc.tag_update()
                return "CONSUMED"
        return "CONSUMED"


# =============================================================================
# 2. Color Wheel / Picker Binding & GPU Renderer
# =============================================================================

class ColorBinding:
    """
    Two-way RGBA/RGB color picker binding with GPU HSV Wheel, Value slider, optional Alpha slider,
    swatch preview, and live hex readout.
    """

    def __init__(
        self,
        canvas_id: str,
        target,
        prop_name: str,
        *,
        swatch_id: str = None,
        hex_id: str = None,
        alpha: bool = True,
        on_change=None,
    ):
        self.canvas_id = str(canvas_id)
        self.swatch_id = str(swatch_id) if swatch_id else None
        self.hex_id = str(hex_id) if hex_id else None
        self.target = target
        self.prop_name = prop_name
        self.alpha = bool(alpha)
        self.on_change = on_change

        self._h = 0.0
        self._s = 0.0
        self._v = 1.0
        self._a = 1.0
        self._cached_rgba = None
        self._drag_part = None  # 'wheel', 'val', 'alpha'
        self._geom = None

    def get_rgba(self) -> tuple:
        raw = _read_prop(self.target, self.prop_name, default=None)
        if raw is None:
            return (0.4, 0.6, 0.9, 1.0)
        try:
            n = len(raw)
            if n >= 4:
                return (_clamp(raw[0]), _clamp(raw[1]), _clamp(raw[2]), _clamp(raw[3]))
            if n == 3:
                return (_clamp(raw[0]), _clamp(raw[1]), _clamp(raw[2]), 1.0)
        except Exception:
            pass
        return (0.4, 0.6, 0.9, 1.0)

    def _sync_hsv_from_rgba(self, rgba):
        h, s, v = colorsys.rgb_to_hsv(rgba[0], rgba[1], rgba[2])
        # Preserve previous hue when color is desaturated/black so wheel thumb doesn't jump
        if s > 1e-4 and v > 1e-4:
            self._h = h
        if v > 1e-4:
            self._s = s
        self._v = v
        self._a = rgba[3]

    def set_rgba(self, rgba, doc=None):
        r, g, b = _clamp(rgba[0]), _clamp(rgba[1]), _clamp(rgba[2])
        a = _clamp(rgba[3]) if len(rgba) >= 4 else 1.0
        cur_raw = _read_prop(self.target, self.prop_name, default=None)
        is_3 = False
        try:
            if cur_raw is not None and len(cur_raw) == 3:
                is_3 = True
        except Exception:
            pass
        out_val = (r, g, b) if (is_3 or not self.alpha) else (r, g, b, a)
        wrote = _write_prop(self.target, self.prop_name, out_val)
        if not wrote:
            # Blender Color/FloatVectorProperty often needs element-wise assignment if sequence
            obj = _resolve_target(self.target)
            if obj is not None:
                try:
                    seq = obj[self.prop_name] if isinstance(obj, dict) else getattr(obj, self.prop_name)
                    seq[0], seq[1], seq[2] = r, g, b
                    if len(seq) >= 4:
                        seq[3] = a
                    wrote = True
                except Exception:
                    pass
        self._cached_rgba = (r, g, b, a)
        self._update_dom_preview(doc, (r, g, b, a))
        if self.on_change is not None:
            _invoke_hook(self.on_change, out_val)
        return (r, g, b, a)

    def _update_dom_preview(self, doc, rgba):
        if doc is None:
            return
        hx = _rgba_to_hex(rgba, include_alpha=False)
        if self.swatch_id:
            doc.set_style(self.swatch_id, "background-color", hx)
        if self.hex_id:
            doc.set_text(self.hex_id, _rgba_to_hex(rgba, include_alpha=self.alpha and rgba[3] < 0.999))

    def sync(self, doc):
        rgba = self.get_rgba()
        if self._cached_rgba is None or any(abs(rgba[i] - self._cached_rgba[i]) > 1e-4 for i in range(4)):
            self._cached_rgba = rgba
            self._sync_hsv_from_rgba(rgba)
            self._update_dom_preview(doc, rgba)

    def _compute_geom(self, doc, origin_x, origin_y):
        rect = _elem_screen_rect(doc, self.canvas_id, origin_x, origin_y)
        if rect is None:
            return None
        x0, y0, w, h = rect
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        bar_w = 14.0 * dp
        gap = 8.0 * dp
        bars_total = bar_w + gap + ((bar_w + gap) if self.alpha else 0.0)
        wheel_area_w = max(24.0, w - bars_total - 4.0 * dp)
        radius = max(12.0, min(wheel_area_w * 0.5, h * 0.5) - 4.0 * dp)
        cx = x0 + wheel_area_w * 0.5
        cy = y0 + h * 0.5

        val_x = x0 + wheel_area_w + gap
        bar_y0 = cy - radius
        bar_h = radius * 2.0
        alpha_x = (val_x + bar_w + gap) if self.alpha else None

        self._geom = {
            "rect": rect,
            "cx": cx, "cy": cy, "r": radius,
            "val_rect": (val_x, bar_y0, bar_w, bar_h),
            "alpha_rect": (alpha_x, bar_y0, bar_w, bar_h) if self.alpha else None,
            "dp": dp,
        }
        return self._geom

    def draw(self, doc, origin_x, origin_y):
        g = self._compute_geom(doc, origin_x, origin_y)
        if g is None:
            return
        dp = g["dp"]
        cx, cy, r = g["cx"], g["cy"], g["r"]

        # 1. HSV Wheel
        GpuShapes.draw_hsv_wheel(cx, cy, r, value=self._v, alpha=1.0)
        GpuShapes.draw_smooth_ring(cx, cy, r, (0.12, 0.12, 0.12, 0.8), thickness=1.2 * dp)

        # Thumb on wheel
        ang = self._h * (2.0 * math.pi)
        tx = cx + math.cos(ang) * (self._s * r)
        ty = cy + math.sin(ang) * (self._s * r)
        GpuShapes.draw_smooth_circle(tx, ty, 5.5 * dp, (0.0, 0.0, 0.0, 0.65))
        GpuShapes.draw_smooth_ring(tx, ty, 4.5 * dp, (1.0, 1.0, 1.0, 0.98), thickness=1.8 * dp)

        # 2. Value bar
        vx, vy, vw, vh = g["val_rect"]
        full_rgb = colorsys.hsv_to_rgb(self._h, self._s, 1.0)
        _draw_quad_gradient(
            vx, vy, vx + vw, vy + vh,
            (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0, 1.0),
            (full_rgb[0], full_rgb[1], full_rgb[2], 1.0), (full_rgb[0], full_rgb[1], full_rgb[2], 1.0),
        )
        GpuShapes.draw_smooth_rounded_box(
            vx, vy, vw, vh, radius=2.0 * dp,
            border_color=(0.14, 0.14, 0.14, 0.9), border_width=1.0 * dp,
        )
        vy_ind = vy + self._v * vh
        GpuShapes.draw_smooth_rounded_box(
            vx - 2.0 * dp, vy_ind - 2.5 * dp, vw + 4.0 * dp, 5.0 * dp,
            radius=2.0 * dp,
            fill_color=(1.0, 1.0, 1.0, 0.95),
            border_color=(0.08, 0.08, 0.08, 0.9),
            border_width=1.0 * dp,
        )

        # 3. Alpha bar (optional)
        if g["alpha_rect"] is not None:
            ax, ay, aw, ah = g["alpha_rect"]
            _draw_checkerboard(ax, ay, aw, ah, cell=max(4.0, 5.0 * dp))
            cur_rgb = colorsys.hsv_to_rgb(self._h, self._s, self._v)
            _draw_quad_gradient(
                ax, ay, ax + aw, ay + ah,
                (cur_rgb[0], cur_rgb[1], cur_rgb[2], 0.0), (cur_rgb[0], cur_rgb[1], cur_rgb[2], 0.0),
                (cur_rgb[0], cur_rgb[1], cur_rgb[2], 1.0), (cur_rgb[0], cur_rgb[1], cur_rgb[2], 1.0),
            )
            GpuShapes.draw_smooth_rounded_box(
                ax, ay, aw, ah, radius=2.0 * dp,
                border_color=(0.14, 0.14, 0.14, 0.9), border_width=1.0 * dp,
            )
            ay_ind = ay + self._a * ah
            GpuShapes.draw_smooth_rounded_box(
                ax - 2.0 * dp, ay_ind - 2.5 * dp, aw + 4.0 * dp, 5.0 * dp,
                radius=2.0 * dp,
                fill_color=(1.0, 1.0, 1.0, 0.95),
                border_color=(0.08, 0.08, 0.08, 0.9),
                border_width=1.0 * dp,
            )

    def _apply_pointer(self, doc, mouse_x: float, mouse_y: float):
        g = self._geom
        if not g:
            return
        if self._drag_part == "wheel":
            dx = mouse_x - g["cx"]
            dy = mouse_y - g["cy"]
            dist = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)
            self._h = (ang / (2.0 * math.pi)) % 1.0
            self._s = _clamp(dist / max(1.0, g["r"]))
        elif self._drag_part == "val":
            _, vy, _, vh = g["val_rect"]
            self._v = _clamp((mouse_y - vy) / max(1.0, vh))
        elif self._drag_part == "alpha" and g["alpha_rect"] is not None:
            _, ay, _, ah = g["alpha_rect"]
            self._a = _clamp((mouse_y - ay) / max(1.0, ah))
        r, gr, b = colorsys.hsv_to_rgb(self._h, self._s, self._v)
        self.set_rgba((r, gr, b, self._a), doc=doc)
        doc.tag_update()

    def handle_event(self, doc, event, mouse_x, mouse_y, origin_x, origin_y) -> bool:
        g = self._compute_geom(doc, origin_x, origin_y)
        if g is None:
            return False

        if self._drag_part is not None:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                self._apply_pointer(doc, mouse_x, mouse_y)
                return True
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._drag_part = None
                try:
                    bpy.ops.ed.undo_push(message=f"Pick Color {self.prop_name}")
                except Exception:
                    pass
                return True
            return True

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            # Wheel hit
            if math.hypot(mouse_x - g["cx"], mouse_y - g["cy"]) <= g["r"] + 4.0:
                self._drag_part = "wheel"
                self._apply_pointer(doc, mouse_x, mouse_y)
                return True
            vx, vy, vw, vh = g["val_rect"]
            if vx - 3.0 <= mouse_x <= vx + vw + 3.0 and vy - 3.0 <= mouse_y <= vy + vh + 3.0:
                self._drag_part = "val"
                self._apply_pointer(doc, mouse_x, mouse_y)
                return True
            if g["alpha_rect"] is not None:
                ax, ay, aw, ah = g["alpha_rect"]
                if ax - 3.0 <= mouse_x <= ax + aw + 3.0 and ay - 3.0 <= mouse_y <= ay + ah + 3.0:
                    self._drag_part = "alpha"
                    self._apply_pointer(doc, mouse_x, mouse_y)
                    return True
        return False

    @property
    def is_dragging(self) -> bool:
        return self._drag_part is not None


# =============================================================================
# 3. Curve Editor Binding & Spline Evaluator
# =============================================================================

def evaluate_curve(points: list, x: float, mode: str = "SMOOTH") -> float:
    """Evaluates a normalized 2D curve `[(x, y), ...]` at `x in [0, 1]`."""
    if not points:
        return _clamp(x)
    pts = sorted([(float(p[0]), float(p[1])) for p in points], key=lambda p: p[0])
    if x <= pts[0][0]:
        return _clamp(pts[0][1])
    if x >= pts[-1][0]:
        return _clamp(pts[-1][1])

    # Find segment i where pts[i].x <= x <= pts[i+1].x
    idx = 0
    for i in range(len(pts) - 1):
        if pts[i][0] <= x <= pts[i + 1][0]:
            idx = i
            break

    x0, y0 = pts[idx]
    x1, y1 = pts[idx + 1]
    dx = max(1e-6, x1 - x0)
    t = (x - x0) / dx
    m = str(mode or "SMOOTH").upper()

    if m == "STEP":
        return _clamp(y0)
    if m == "LINEAR" or len(pts) < 3:
        return _clamp(y0 + (y1 - y0) * t)

    # Smooth monotone Fritsch-Carlson Hermite spline (no overshoot!)
    n = len(pts)
    secants = []
    for i in range(n - 1):
        d = max(1e-6, pts[i + 1][0] - pts[i][0])
        secants.append((pts[i + 1][1] - pts[i][1]) / d)

    tangents = [0.0] * n
    tangents[0] = secants[0]
    tangents[-1] = secants[-1]
    for i in range(1, n - 1):
        if secants[i - 1] * secants[i] <= 0.0:
            tangents[i] = 0.0
        else:
            tangents[i] = 0.5 * (secants[i - 1] + secants[i])

    # Monotonicity clamp
    for i in range(n - 1):
        if abs(secants[i]) < 1e-6:
            tangents[i] = 0.0
            tangents[i + 1] = 0.0
        else:
            a = tangents[i] / secants[i]
            b = tangents[i + 1] / secants[i]
            h = math.hypot(a, b)
            if h > 3.0:
                scale = 3.0 / h
                tangents[i] = scale * a * secants[i]
                tangents[i + 1] = scale * b * secants[i]

    t2 = t * t
    t3 = t2 * t
    h00 = 2 * t3 - 3 * t2 + 1
    h10 = t3 - 2 * t2 + t
    h01 = -2 * t3 + 3 * t2
    h11 = t3 - t2
    val = h00 * y0 + h10 * dx * tangents[idx] + h01 * y1 + h11 * dx * tangents[idx + 1]
    return _clamp(val)


class CurveBinding:
    """
    Two-way interactive 2D spline curve editor widget binding.
    Binds to a Python list of `(x, y)` points or directly to a Blender `CurveMap` / `CurveMapping`.
    """

    def __init__(
        self,
        canvas_id: str,
        target,
        prop_name: str = None,
        *,
        curve_index: int = 0,
        mode: str = "SMOOTH",
        on_change=None,
    ):
        self.canvas_id = str(canvas_id)
        self.target = target
        self.prop_name = prop_name
        self.curve_index = int(curve_index)
        self.mode = str(mode or "SMOOTH").upper()
        self.on_change = on_change

        self.selected_index = 0
        self._dragging_index = None
        self._last_rect = None

    def _get_blender_curvemap(self):
        obj = _resolve_target(self.target)
        if obj is None:
            return None
        val = _read_prop(obj, self.prop_name) if self.prop_name else obj
        if val is None:
            return None
        if hasattr(val, "curves") and hasattr(val, "update"):
            curves = val.curves
            if 0 <= self.curve_index < len(curves):
                return (val, curves[self.curve_index])
        if hasattr(val, "points") and hasattr(val.points, "new"):
            return (None, val)
        return None

    def get_points(self) -> list:
        bm = self._get_blender_curvemap()
        if bm is not None:
            _, cmap = bm
            return [(float(p.location[0]), float(p.location[1])) for p in cmap.points]
        raw = _read_prop(self.target, self.prop_name, default=None)
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            return [(float(p[0]), float(p[1])) for p in raw]
        return [(0.0, 0.0), (1.0, 1.0)]

    def set_points(self, points: list, doc=None):
        pts = sorted([(_clamp(p[0]), _clamp(p[1])) for p in points], key=lambda p: p[0])
        if len(pts) < 2:
            pts = [(0.0, 0.0), (1.0, 1.0)]

        bm = self._get_blender_curvemap()
        if bm is not None:
            mapping, cmap = bm
            try:
                while len(cmap.points) > len(pts) and len(cmap.points) > 2:
                    cmap.points.remove(cmap.points[-1])
                while len(cmap.points) < len(pts):
                    cmap.points.new(0.5, 0.5)
                for i, (px, py) in enumerate(pts):
                    cmap.points[i].location = (px, py)
                if mapping is not None:
                    mapping.update()
            except Exception:
                pass
        else:
            _write_prop(self.target, self.prop_name, pts)

        if self.on_change is not None:
            _invoke_hook(self.on_change, pts)
        if doc is not None:
            doc.tag_update()
        return pts

    def evaluate(self, x: float) -> float:
        return evaluate_curve(self.get_points(), x, mode=self.mode)

    def reset(self, doc=None):
        self.selected_index = 0
        self.set_points([(0.0, 0.0), (1.0, 1.0)], doc=doc)

    def delete_selected(self, doc=None):
        pts = self.get_points()
        if len(pts) <= 2:
            return
        if 0 < self.selected_index < len(pts) - 1:
            pts.pop(self.selected_index)
            self.selected_index = max(0, self.selected_index - 1)
            self.set_points(pts, doc=doc)

    def sync(self, doc):
        pass

    def draw(self, doc, origin_x, origin_y):
        rect = _elem_screen_rect(doc, self.canvas_id, origin_x, origin_y)
        if rect is None:
            return
        self._last_rect = rect
        x0, y0, w, h = rect
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        pad = 8.0 * dp
        ix0, iy0 = x0 + pad, y0 + pad
        iw, ih = max(8.0, w - pad * 2), max(8.0, h - pad * 2)

        theme = BlenderTheme.read_live_theme()
        bg = theme.get("bg_inset", (0.14, 0.14, 0.14, 1.0))
        border = theme.get("border", (0.30, 0.30, 0.30, 1.0))
        accent = theme.get("accent", (0.28, 0.45, 0.70, 1.0))

        # Background frame
        GpuShapes.draw_smooth_rounded_box(
            x0, y0, w, h, radius=6.0 * dp,
            fill_color=bg, border_color=border, border_width=1.0 * dp,
        )

        # 4x4 grid lines
        grid_pairs = []
        for k in range(5):
            f = k / 4.0
            gx = ix0 + f * iw
            gy = iy0 + f * ih
            grid_pairs.extend([(gx, iy0), (gx, iy0 + ih), (ix0, gy), (ix0 + iw, gy)])
        GpuShapes.draw_smooth_lines(grid_pairs, (1.0, 1.0, 1.0, 0.08), line_width=1.0)
        # Subtle diagonal guide
        GpuShapes.draw_smooth_line(ix0, iy0, ix0 + iw, iy0 + ih, (1.0, 1.0, 1.0, 0.06), line_width=1.0)

        # Sample spline
        pts = self.get_points()
        samples = 64
        curve_pts = []
        for s in range(samples + 1):
            t = s / float(samples)
            vy = evaluate_curve(pts, t, mode=self.mode)
            curve_pts.append((ix0 + t * iw, iy0 + vy * ih))
        GpuShapes.draw_smooth_polyline(curve_pts, (accent[0], accent[1], accent[2], 0.98), line_width=2.0 * dp)

        # Control points
        for i, (px, py) in enumerate(pts):
            sx = ix0 + px * iw
            sy = iy0 + py * ih
            is_sel = (i == self.selected_index)
            r = (5.0 if is_sel else 4.0) * dp
            GpuShapes.draw_smooth_circle(sx, sy, r + 1.2 * dp, (0.08, 0.08, 0.08, 0.9))
            GpuShapes.draw_smooth_circle(
                sx, sy, r,
                (1.0, 1.0, 1.0, 1.0) if is_sel else (0.78, 0.82, 0.88, 0.95),
            )
            if is_sel:
                GpuShapes.draw_smooth_ring(sx, sy, r + 2.2 * dp, accent, thickness=1.5 * dp)

    def handle_event(self, doc, event, mouse_x, mouse_y, origin_x, origin_y) -> bool:
        rect = _elem_screen_rect(doc, self.canvas_id, origin_x, origin_y)
        if rect is None:
            return False
        self._last_rect = rect
        x0, y0, w, h = rect
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        pad = 8.0 * dp
        ix0, iy0 = x0 + pad, y0 + pad
        iw, ih = max(8.0, w - pad * 2), max(8.0, h - pad * 2)

        if self._dragging_index is not None:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                pts = self.get_points()
                if 0 <= self._dragging_index < len(pts):
                    nx = _clamp((mouse_x - ix0) / iw)
                    ny = _clamp((mouse_y - iy0) / ih)
                    # Keep endpoints ordered without crossing neighbors
                    if self._dragging_index > 0:
                        nx = max(pts[self._dragging_index - 1][0] + 0.005, nx)
                    if self._dragging_index < len(pts) - 1:
                        nx = min(pts[self._dragging_index + 1][0] - 0.005, nx)
                    pts[self._dragging_index] = (nx, ny)
                    self.set_points(pts, doc=doc)
                return True
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._dragging_index = None
                try:
                    bpy.ops.ed.undo_push(message="Edit Curve")
                except Exception:
                    pass
                return True
            return True

        inside = (x0 <= mouse_x <= x0 + w and y0 <= mouse_y <= y0 + h)
        if not inside:
            return False

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            pts = self.get_points()
            hit_r = 10.0 * dp
            best_i = None
            best_d = hit_r
            for i, (px, py) in enumerate(pts):
                sx = ix0 + px * iw
                sy = iy0 + py * ih
                d = math.hypot(mouse_x - sx, mouse_y - sy)
                if d <= best_d:
                    best_d = d
                    best_i = i

            if best_i is not None:
                self.selected_index = best_i
                self._dragging_index = best_i
                doc.tag_update()
                return True

            # Click empty area -> add new point
            nx = _clamp((mouse_x - ix0) / iw)
            ny = _clamp((mouse_y - iy0) / ih)
            pts.append((nx, ny))
            pts = self.set_points(pts, doc=doc)
            # Select newly added point
            for i, p in enumerate(pts):
                if abs(p[0] - nx) < 1e-4 and abs(p[1] - ny) < 1e-4:
                    self.selected_index = i
                    self._dragging_index = i
                    break
            return True

        if event.type == 'RIGHTMOUSE' and event.value == 'PRESS':
            # Right-click a non-endpoint point to remove it
            pts = self.get_points()
            hit_r = 10.0 * dp
            for i, (px, py) in enumerate(pts):
                if 0 < i < len(pts) - 1:
                    sx = ix0 + px * iw
                    sy = iy0 + py * ih
                    if math.hypot(mouse_x - sx, mouse_y - sy) <= hit_r:
                        self.selected_index = i
                        self.delete_selected(doc=doc)
                        return True

        return False

    @property
    def is_dragging(self) -> bool:
        return self._dragging_index is not None


# =============================================================================
# 4. Gradient / Color Ramp Editor Binding & GPU Renderer
# =============================================================================

def evaluate_ramp(stops: list, t: float, interpolation: str = "LINEAR") -> tuple:
    """Evaluates a multi-stop RGBA gradient `[(pos, (r,g,b,a)), ...]` at `t in [0, 1]`."""
    if not stops:
        return (t, t, t, 1.0)
    ordered = sorted([(float(p), tuple(c)) for p, c in stops], key=lambda s: s[0])
    if t <= ordered[0][0]:
        c = ordered[0][1]
        return (c[0], c[1], c[2], c[3] if len(c) >= 4 else 1.0)
    if t >= ordered[-1][0]:
        c = ordered[-1][1]
        return (c[0], c[1], c[2], c[3] if len(c) >= 4 else 1.0)

    for i in range(len(ordered) - 1):
        p0, c0 = ordered[i]
        p1, c1 = ordered[i + 1]
        if p0 <= t <= p1:
            mode = str(interpolation or "LINEAR").upper()
            if mode == "CONSTANT":
                return (c0[0], c0[1], c0[2], c0[3] if len(c0) >= 4 else 1.0)
            u = (t - p0) / max(1e-6, p1 - p0)
            if mode == "EASE":
                u = u * u * (3.0 - 2.0 * u)
            a0 = c0[3] if len(c0) >= 4 else 1.0
            a1 = c1[3] if len(c1) >= 4 else 1.0
            return (
                c0[0] + (c1[0] - c0[0]) * u,
                c0[1] + (c1[1] - c0[1]) * u,
                c0[2] + (c1[2] - c0[2]) * u,
                a0 + (a1 - a0) * u,
            )
    c = ordered[-1][1]
    return (c[0], c[1], c[2], c[3] if len(c) >= 4 else 1.0)


class ColorRampBinding:
    """
    Two-way interactive Gradient / Color Ramp Editor binding.
    Binds to a Python list of `(pos, (r, g, b, a))` stops or directly to a Blender `ColorRamp`.
    """

    def __init__(
        self,
        canvas_id: str,
        target,
        prop_name: str = None,
        *,
        interpolation: str = "LINEAR",
        swatch_id: str = None,
        pos_id: str = None,
        on_change=None,
        on_select=None,
    ):
        self.canvas_id = str(canvas_id)
        self.swatch_id = str(swatch_id) if swatch_id else None
        self.pos_id = str(pos_id) if pos_id else None
        self.target = target
        self.prop_name = prop_name
        self.interpolation = str(interpolation or "LINEAR").upper()
        self.on_change = on_change
        self.on_select = on_select

        self.selected_index = 0
        self._dragging_index = None

    def _get_blender_ramp(self):
        obj = _resolve_target(self.target)
        if obj is None:
            return None
        val = _read_prop(obj, self.prop_name) if self.prop_name else obj
        if val is not None and hasattr(val, "elements") and hasattr(val.elements, "new"):
            return val
        return None

    def get_stops(self) -> list:
        br = self._get_blender_ramp()
        if br is not None:
            return [(float(el.position), tuple(float(c) for c in el.color)) for el in br.elements]
        raw = _read_prop(self.target, self.prop_name, default=None)
        if isinstance(raw, (list, tuple)) and len(raw) >= 1:
            out = []
            for item in raw:
                p = _clamp(item[0])
                c = item[1]
                rgba = (_clamp(c[0]), _clamp(c[1]), _clamp(c[2]), _clamp(c[3]) if len(c) >= 4 else 1.0)
                out.append((p, rgba))
            return out
        return [(0.0, (0.0, 0.0, 0.0, 1.0)), (1.0, (1.0, 1.0, 1.0, 1.0))]

    def set_stops(self, stops: list, doc=None):
        ordered = sorted([(_clamp(p), tuple(_clamp(v) for v in c)) for p, c in stops], key=lambda s: s[0])
        if not ordered:
            ordered = [(0.0, (0.0, 0.0, 0.0, 1.0)), (1.0, (1.0, 1.0, 1.0, 1.0))]

        br = self._get_blender_ramp()
        if br is not None:
            try:
                while len(br.elements) > len(ordered) and len(br.elements) > 1:
                    br.elements.remove(br.elements[-1])
                while len(br.elements) < len(ordered):
                    br.elements.new(0.5)
                for i, (pos, col) in enumerate(ordered):
                    br.elements[i].position = pos
                    br.elements[i].color = col if len(col) >= 4 else (col[0], col[1], col[2], 1.0)
            except Exception:
                pass
        else:
            _write_prop(self.target, self.prop_name, ordered)

        self.selected_index = max(0, min(self.selected_index, len(ordered) - 1))
        self._update_readout(doc, ordered)
        if self.on_change is not None:
            _invoke_hook(self.on_change, ordered)
        if doc is not None:
            doc.tag_update()
        return ordered

    def _update_readout(self, doc, stops=None):
        if doc is None:
            return
        st = stops if stops is not None else self.get_stops()
        if not st:
            return
        idx = max(0, min(self.selected_index, len(st) - 1))
        pos, rgba = st[idx]
        if self.swatch_id:
            doc.set_style(self.swatch_id, "background-color", _rgba_to_hex(rgba))
        if self.pos_id:
            doc.set_text(self.pos_id, f"{pos:.2f}")

    def add_stop(self, pos: float = None, doc=None):
        stops = self.get_stops()
        if pos is None:
            idx = max(0, min(self.selected_index, len(stops) - 1))
            if idx + 1 < len(stops):
                pos = 0.5 * (stops[idx][0] + stops[idx + 1][0])
            elif idx > 0:
                pos = 0.5 * (stops[idx - 1][0] + stops[idx][0])
            else:
                pos = 0.5
        col = evaluate_ramp(stops, pos, self.interpolation)
        stops.append((pos, col))
        ordered = self.set_stops(stops, doc=doc)
        for i, (p, _c) in enumerate(ordered):
            if abs(p - pos) < 1e-4:
                self.selected_index = i
                break
        self._update_readout(doc, ordered)

    def remove_selected(self, doc=None):
        stops = self.get_stops()
        if len(stops) <= 1:
            return
        idx = max(0, min(self.selected_index, len(stops) - 1))
        stops.pop(idx)
        self.selected_index = max(0, idx - 1)
        self.set_stops(stops, doc=doc)

    def flip(self, doc=None):
        stops = [(1.0 - p, c) for p, c in self.get_stops()]
        self.set_stops(stops, doc=doc)

    def set_selected_color(self, rgba, doc=None):
        stops = self.get_stops()
        if not stops:
            return
        idx = max(0, min(self.selected_index, len(stops) - 1))
        pos, _ = stops[idx]
        c = (_clamp(rgba[0]), _clamp(rgba[1]), _clamp(rgba[2]), _clamp(rgba[3]) if len(rgba) >= 4 else 1.0)
        stops[idx] = (pos, c)
        self.set_stops(stops, doc=doc)

    def get_selected_color(self) -> tuple:
        stops = self.get_stops()
        if not stops:
            return (1.0, 1.0, 1.0, 1.0)
        idx = max(0, min(self.selected_index, len(stops) - 1))
        return stops[idx][1]

    def sync(self, doc):
        self._update_readout(doc)

    def draw(self, doc, origin_x, origin_y):
        rect = _elem_screen_rect(doc, self.canvas_id, origin_x, origin_y)
        if rect is None:
            return
        x0, y0, w, h = rect
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        pad_x = 6.0 * dp
        bar_x0 = x0 + pad_x
        bar_w = max(12.0, w - pad_x * 2)
        handle_zone_h = 14.0 * dp
        bar_y0 = y0 + handle_zone_h
        bar_h = max(10.0, h - handle_zone_h - 2.0 * dp)

        # Checkerboard behind gradient
        _draw_checkerboard(bar_x0, bar_y0, bar_w, bar_h, cell=max(4.0, 5.0 * dp))

        # Multi-segment smooth gradient strip
        stops = self.get_stops()
        segs = 64
        verts = []
        cols = []
        indices = []
        for i in range(segs):
            t0 = i / float(segs)
            t1 = (i + 1) / float(segs)
            c0 = evaluate_ramp(stops, t0, self.interpolation)
            c1 = evaluate_ramp(stops, t1, self.interpolation)
            sx0 = bar_x0 + t0 * bar_w
            sx1 = bar_x0 + t1 * bar_w
            b = len(verts)
            verts.extend(((sx0, bar_y0), (sx1, bar_y0), (sx1, bar_y0 + bar_h), (sx0, bar_y0 + bar_h)))
            cols.extend((c0, c1, c1, c0))
            indices.extend(((b, b + 1, b + 2), (b, b + 2, b + 3)))

        shader = gpu.shader.from_builtin('SMOOTH_COLOR')
        batch = batch_for_shader(shader, 'TRIS', {"pos": verts, "color": cols}, indices=indices)
        gpu.state.blend_set('ALPHA')
        shader.bind()
        batch.draw(shader)
        gpu.state.blend_set('NONE')

        # Frame around ramp bar
        theme = BlenderTheme.read_live_theme()
        border = theme.get("border", (0.30, 0.30, 0.30, 1.0))
        accent = theme.get("accent", (0.28, 0.45, 0.70, 1.0))
        GpuShapes.draw_smooth_rounded_box(
            bar_x0, bar_y0, bar_w, bar_h, radius=3.0 * dp,
            border_color=border, border_width=1.0 * dp,
        )

        # Draw stop markers along bottom edge
        for i, (pos, rgba) in enumerate(stops):
            sx = bar_x0 + pos * bar_w
            is_sel = (i == self.selected_index)
            mw = 10.0 * dp
            mh = 11.0 * dp
            my = bar_y0 - mh - 1.5 * dp
            # Indicator tick line into bar
            GpuShapes.draw_smooth_line(
                sx, bar_y0 - 1.0, sx, bar_y0 + 4.0 * dp,
                (1.0, 1.0, 1.0, 0.95) if is_sel else (0.1, 0.1, 0.1, 0.8),
                line_width=1.5 * dp,
            )
            GpuShapes.draw_smooth_rounded_box(
                sx - mw * 0.5, my, mw, mh, radius=2.5 * dp,
                fill_color=(rgba[0], rgba[1], rgba[2], 1.0),
                border_color=accent if is_sel else (0.85, 0.85, 0.85, 0.85),
                border_width=(2.0 if is_sel else 1.0) * dp,
            )

    def handle_event(self, doc, event, mouse_x, mouse_y, origin_x, origin_y) -> bool:
        rect = _elem_screen_rect(doc, self.canvas_id, origin_x, origin_y)
        if rect is None:
            return False
        x0, y0, w, h = rect
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        pad_x = 6.0 * dp
        bar_x0 = x0 + pad_x
        bar_w = max(12.0, w - pad_x * 2)
        handle_zone_h = 14.0 * dp
        bar_y0 = y0 + handle_zone_h

        if self._dragging_index is not None:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                stops = self.get_stops()
                if 0 <= self._dragging_index < len(stops):
                    new_pos = _clamp((mouse_x - bar_x0) / bar_w)
                    _, col = stops[self._dragging_index]
                    stops[self._dragging_index] = (new_pos, col)
                    ordered = self.set_stops(stops, doc=doc)
                    # Track moved index after sort
                    for i, (p, c) in enumerate(ordered):
                        if abs(p - new_pos) < 1e-5 and c == col:
                            self._dragging_index = i
                            self.selected_index = i
                            break
                return True
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._dragging_index = None
                try:
                    bpy.ops.ed.undo_push(message="Edit Color Ramp")
                except Exception:
                    pass
                return True
            return True

        if not (x0 <= mouse_x <= x0 + w and y0 <= mouse_y <= y0 + h):
            return False

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            stops = self.get_stops()
            # Check stop marker hit first
            best_i = None
            best_d = 10.0 * dp
            for i, (pos, _c) in enumerate(stops):
                sx = bar_x0 + pos * bar_w
                d = abs(mouse_x - sx)
                if d <= best_d and mouse_y <= bar_y0 + 6.0 * dp:
                    best_d = d
                    best_i = i
            if best_i is not None:
                self.selected_index = best_i
                self._dragging_index = best_i
                self._update_readout(doc, stops)
                if self.on_select is not None:
                    _invoke_hook(self.on_select, best_i)
                doc.tag_update()
                return True

            # Click on gradient bar adds a new stop
            if mouse_y >= bar_y0:
                pos = _clamp((mouse_x - bar_x0) / bar_w)
                self.add_stop(pos=pos, doc=doc)
                self._dragging_index = self.selected_index
                if self.on_select is not None:
                    _invoke_hook(self.on_select, self.selected_index)
                return True

        return False

    @property
    def is_dragging(self) -> bool:
        return self._dragging_index is not None


# =============================================================================
# 5. Drag-and-Drop Reorderable List Binding
# =============================================================================

class ReorderListBinding:
    """
    Drag-and-drop vertical list reordering binding.
    Supports Python lists (`bind=(state, "items")`) and Blender `CollectionProperty` (`.move()`).
    """

    def __init__(
        self,
        container_id: str,
        item_ids: list,
        target,
        prop_name: str,
        *,
        selected_target=None,
        selected_prop: str = None,
        on_reorder=None,
        on_select=None,
    ):
        self.container_id = str(container_id)
        self.item_ids = [str(eid) for eid in item_ids]
        self.target = target
        self.prop_name = prop_name
        self.selected_target = selected_target
        self.selected_prop = selected_prop
        self.on_reorder = on_reorder
        self.on_select = on_select

        self._drag_index = None
        self._drag_start_y = 0.0
        self._drag_cur_y = 0.0
        self._drag_active = False
        self._drop_index = None
        self._item_rects = []  # [(x0, y0, w, h), ...]

    def _refresh_rects(self, doc, origin_x, origin_y):
        rects = []
        for eid in self.item_ids:
            r = _elem_screen_rect(doc, eid, origin_x, origin_y)
            rects.append(r)
        self._item_rects = rects
        return rects

    def _compute_drop_index(self, mouse_y: float) -> int:
        # In Blender Y-up, index 0 is highest Y, last index is lowest Y
        valid = [(i, r) for i, r in enumerate(self._item_rects) if r is not None]
        if not valid:
            return 0
        for i, (_x, y0, _w, h) in valid:
            mid_y = y0 + h * 0.5
            if mouse_y >= mid_y:
                return i
        return len(self.item_ids)

    def _apply_reorder(self, old_idx: int, drop_slot: int):
        new_idx = drop_slot - 1 if drop_slot > old_idx else drop_slot
        new_idx = max(0, min(len(self.item_ids) - 1, new_idx))
        if new_idx == old_idx:
            return False

        seq = _read_prop(self.target, self.prop_name, default=None)
        if seq is not None:
            if hasattr(seq, "move"):
                # Blender CollectionProperty
                try:
                    seq.move(old_idx, new_idx)
                except Exception:
                    pass
            elif isinstance(seq, list) and 0 <= old_idx < len(seq):
                item = seq.pop(old_idx)
                seq.insert(new_idx, item)
                _write_prop(self.target, self.prop_name, seq)

        if self.selected_target is not None and self.selected_prop:
            _write_prop(self.selected_target, self.selected_prop, new_idx)

        if self.on_reorder is not None:
            try:
                self.on_reorder(old_idx, new_idx, seq)
            except TypeError:
                _invoke_hook(self.on_reorder, (old_idx, new_idx))
        return True

    def sync(self, doc):
        if self.selected_target is not None and self.selected_prop:
            sel = _read_prop(self.selected_target, self.selected_prop, default=None)
            for i, eid in enumerate(self.item_ids):
                doc.set_class(eid, "is-selected", i == sel)

    def draw_overlay(self, doc, origin_x, origin_y):
        if not self._drag_active or self._drag_index is None:
            return
        rects = self._refresh_rects(doc, origin_x, origin_y)
        if not (0 <= self._drag_index < len(rects)) or rects[self._drag_index] is None:
            return
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))
        theme = BlenderTheme.read_live_theme()
        accent = theme.get("accent", (0.28, 0.45, 0.70, 1.0))

        # Highlight dragged item ghost following mouse Y
        rx, ry, rw, rh = rects[self._drag_index]
        dy = self._drag_cur_y - self._drag_start_y
        GpuShapes.draw_smooth_rounded_box(
            rx, ry + dy, rw, rh, radius=4.0 * dp,
            fill_color=(accent[0], accent[1], accent[2], 0.25),
            border_color=accent,
            border_width=1.5 * dp,
        )

        # Draw insertion drop line
        if self._drop_index is not None:
            valid = [r for r in rects if r is not None]
            if valid:
                if self._drop_index <= 0:
                    line_y = valid[0][1] + valid[0][3] + 1.0 * dp
                elif self._drop_index >= len(valid):
                    line_y = valid[-1][1] - 1.0 * dp
                else:
                    r_above = valid[self._drop_index - 1]
                    r_below = valid[self._drop_index]
                    line_y = 0.5 * (r_above[1] + (r_below[1] + r_below[3]))
                GpuShapes.draw_smooth_line(
                    rx, line_y, rx + rw, line_y,
                    (accent[0], accent[1], accent[2], 1.0),
                    line_width=2.5 * dp,
                )
                GpuShapes.draw_smooth_circle(rx + 2.0 * dp, line_y, 3.5 * dp, accent)

    def handle_event(self, doc, event, mouse_x, mouse_y, origin_x, origin_y) -> bool:
        rects = self._refresh_rects(doc, origin_x, origin_y)
        dp = max(0.5, float(getattr(doc, "_dp_ratio", 1.0)))

        if self._drag_index is not None:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                self._drag_cur_y = mouse_y
                if not self._drag_active and abs(mouse_y - self._drag_start_y) >= 4.0 * dp:
                    self._drag_active = True
                    doc._set_blender_cursor('HAND_CLOSED', owner=doc)
                if self._drag_active:
                    self._drop_index = self._compute_drop_index(mouse_y)
                    doc.tag_update()
                return True

            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                old_idx = self._drag_index
                was_drag = self._drag_active
                drop_slot = self._drop_index
                self._drag_index = None
                self._drag_active = False
                self._drop_index = None
                doc.restore_cursor(owner=doc)

                if was_drag and drop_slot is not None:
                    self._apply_reorder(old_idx, drop_slot)
                    try:
                        bpy.ops.ed.undo_push(message="Reorder List")
                    except Exception:
                        pass
                else:
                    # Click without drag -> select item
                    if self.selected_target is not None and self.selected_prop:
                        _write_prop(self.selected_target, self.selected_prop, old_idx)
                    if self.on_select is not None:
                        seq = _read_prop(self.target, self.prop_name, default=None)
                        item = seq[old_idx] if (seq is not None and 0 <= old_idx < len(seq)) else None
                        try:
                            self.on_select(old_idx, item)
                        except TypeError:
                            _invoke_hook(self.on_select, old_idx)
                doc.tag_update()
                return True
            return True

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            for i, r in enumerate(rects):
                if r is None:
                    continue
                rx, ry, rw, rh = r
                if rx <= mouse_x <= rx + rw and ry <= mouse_y <= ry + rh:
                    self._drag_index = i
                    self._drag_start_y = mouse_y
                    self._drag_cur_y = mouse_y
                    self._drag_active = False
                    self._drop_index = i
                    return True
        return False

    @property
    def is_dragging(self) -> bool:
        return self._drag_index is not None


# =============================================================================
# 6. Persistent Accordion State Store (for uncontrolled immediate-mode accordions)
# =============================================================================

class AccordionStateStore:
    """Stores uncontrolled accordion open/closed states and exclusive group memberships."""

    def __init__(self):
        self._states = {}   # key -> bool
        self._groups = {}   # group_name -> set(keys)

    def get(self, key: str, default: bool = False, group: str = None) -> bool:
        if group:
            self._groups.setdefault(group, set()).add(key)
        if key not in self._states:
            self._states[key] = bool(default)
        return self._states[key]

    def toggle(self, key: str, group: str = None) -> bool:
        new_val = not self._states.get(key, False)
        if new_val and group:
            for other in self._groups.get(group, ()):
                if other != key:
                    self._states[other] = False
        self._states[key] = new_val
        return new_val

    def set(self, key: str, value: bool, group: str = None):
        val = bool(value)
        if val and group:
            for other in self._groups.get(group, ()):
                if other != key:
                    self._states[other] = False
        self._states[key] = val


DEFAULT_ACCORDION_STORE = AccordionStateStore()
