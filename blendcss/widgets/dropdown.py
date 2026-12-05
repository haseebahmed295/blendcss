"""Unclipped floating GPU dropdown menu overlay (`DropdownOverlay`) for BlendCSS."""

import blf
from .shapes import GpuShapes
from .theme import BlenderTheme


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


def _draw_blf_text(text: str, x: float, y: float, size: float, color=(0.92, 0.92, 0.92, 1.0)):
    font_id = 0
    blf.size(font_id, max(8.0, float(size)))
    blf.color(font_id, color[0], color[1], color[2], color[3])
    blf.position(font_id, float(x), float(y), 0.0)
    blf.draw(font_id, str(text))


class DropdownOverlay:
    """Renders an unclipped floating dropdown menu above cards/panel boundaries with keyboard & search."""

    def __init__(self, doc, binding):
        self.doc = doc
        self.binding = binding
        self.hover_index = -1
        self.scroll_offset = 0
        self.search_text = ""
        self._last_rect = None
        self._item_rects = []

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

        GpuShapes.draw_smooth_rounded_box(
            x + 2.0 * dp, y - 4.0 * dp, w, h,
            radius=6.0 * dp,
            fill_color=(0.0, 0.0, 0.0, 0.35),
        )
        GpuShapes.draw_smooth_rounded_box(
            x, y, w, h,
            radius=6.0 * dp,
            fill_color=bg,
            border_color=border,
            border_width=1.0 * dp,
        )

        cursor_top = y + h - pad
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
