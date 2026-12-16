import re
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from .engine_bridge import HAS_ENGINE, my_engine
from .draw_utils import GpuDrawManager
from .canvas import GpuCanvas
from .event_handler import create_event_handler_class

TIMER_INTERVAL = 0.2
ANIM_TIMER_INTERVAL = 1.0 / 60.0


class GpuManager:
    """
    Isolated GPU UI manager for an addon.
    Dynamically binds to any number of GpuCanvas panels across any Blender editor space
    (`VIEW_3D`, `NODE_EDITOR`, `IMAGE_EDITOR`, `PROPERTIES`, etc.) and provides conflict-free
    operator registration, multi-editor drawing, 60fps animation ticking, and event handling.
    """
    def __init__(self, addon_id: str = "blendcss"):
        clean_id = re.sub(r'[^a-zA-Z0-9_]', '_', addon_id).lower().strip('_')
        self.addon_id = clean_id if clean_id else "blendcss"
        self.canvases = []

        # (space_type, region_type) -> draw_handle
        self.draw_handlers = {}
        self.draw_handle = None  # Legacy compatibility alias (first active handle or None)
        self.is_modal_running = False
        self.operator_cls = create_event_handler_class(self)

        # Active interaction states
        self.active_drag_info = None  # (widget, origin_x, origin_y, region_ptr, space_type)
        self._anim_timer_active = False

    @property
    def operator_idname(self) -> str:
        return self.operator_cls.bl_idname if self.operator_cls else ""

    def create_canvas(
        self,
        category: str,
        panel_label: str,
        panel_idname: str = None,
        min_height: float = 100.0,
        space_type: str = "VIEW_3D",
        region_type: str = None,
    ) -> GpuCanvas:
        canvas = GpuCanvas(
            category=category,
            panel_label=panel_label,
            panel_idname=panel_idname,
            min_height=min_height,
            space_type=space_type,
            region_type=region_type,
        )
        self.canvases.append(canvas)
        return canvas

    def add_canvas(self, canvas: GpuCanvas):
        if canvas not in self.canvases:
            self.canvases.append(canvas)
        return canvas

    def register_canvas(self, canvas: GpuCanvas):
        """Convenience alias for add_canvas."""
        return self.add_canvas(canvas)

    def remove_canvas(self, canvas: GpuCanvas):
        if canvas in self.canvases:
            self.canvases.remove(canvas)

    def register(self):
        """Registers the dynamic operator and watchdog timer."""
        if self.operator_cls:
            try:
                bpy.utils.register_class(self.operator_cls)
            except Exception:
                pass

        if not bpy.app.timers.is_registered(self.watchdog_timer_check):
            bpy.app.timers.register(self.watchdog_timer_check)

    def unregister(self):
        """Unregisters timers, tears down draw handlers and operator."""
        if bpy.app.timers.is_registered(self.watchdog_timer_check):
            bpy.app.timers.unregister(self.watchdog_timer_check)
        if bpy.app.timers.is_registered(self._animation_tick):
            bpy.app.timers.unregister(self._animation_tick)
        self._anim_timer_active = False

        self.teardown_draw_handler()

        if self.operator_cls:
            try:
                bpy.utils.unregister_class(self.operator_cls)
            except Exception:
                pass

    def _find_matching_panel_in_region(self, canvas: GpuCanvas, open_by_id: dict, open_by_label: dict):
        if canvas.panel_idname and canvas.panel_idname in open_by_id:
            return open_by_id[canvas.panel_idname]
        p = open_by_label.get(canvas.panel_label)
        if p:
            return p
        c_lbl = canvas.panel_label.lower().strip()
        if c_lbl:
            for lbl, panel_info in open_by_label.items():
                p_lbl = lbl.lower().strip()
                if p_lbl and (c_lbl in p_lbl or p_lbl in c_lbl):
                    return panel_info
        return None

    def _active_space_region_keys(self) -> set:
        """Returns set of `(space_type, region_type)` pairs that currently have an active visible canvas."""
        if not HAS_ENGINE or not my_engine or not self.canvases:
            return set()

        needed_keys = {(c.space_type, c.region_type) for c in self.canvases}
        active_keys = set()

        for sp, rg in needed_keys:
            canvases_for_key = [c for c in self.canvases if c.space_type == sp and c.region_type == rg]
            for _win, _area, region in GpuDrawManager.iter_regions(sp, rg):
                if region.width <= 1 or region.height <= 1:
                    continue
                ptr = region.as_pointer()
                active_cat = my_engine.get_active_category(ptr) or ""

                # Regions with category tabs (N-Panel 'UI' in View3D, Node Editor, Image Editor, etc.)
                if active_cat:
                    if any(c.category == active_cat for c in canvases_for_key):
                        active_keys.add((sp, rg))
                        break
                else:
                    # Regions without category tabs (e.g. Properties 'WINDOW', Tools, etc.)
                    panels = my_engine.get_region_panels(ptr)
                    if not panels:
                        continue
                    open_by_id = {p.get("idname", ""): p for p in panels if p.get("is_open", False)}
                    open_by_label = {p.get("label", ""): p for p in panels if p.get("is_open", False)}
                    if any(
                        self._find_matching_panel_in_region(c, open_by_id, open_by_label) is not None
                        for c in canvases_for_key
                    ):
                        active_keys.add((sp, rg))
                        break

        return active_keys

    def _is_any_canvas_active(self) -> bool:
        return bool(self._active_space_region_keys())

    def _ensure_anim_timer(self):
        if self._anim_timer_active:
            return
        has_anim = False
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                if hasattr(w, "has_active_animation") and w.has_active_animation():
                    has_anim = True
                    break
            if has_anim:
                break
        if has_anim:
            self._anim_timer_active = True
            if not bpy.app.timers.is_registered(self._animation_tick):
                bpy.app.timers.register(self._animation_tick, first_interval=ANIM_TIMER_INTERVAL)

    def _animation_tick(self):
        if not self.draw_handlers:
            self._anim_timer_active = False
            return None

        still_needed = False
        dirty_spaces = set()
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                if hasattr(w, "has_active_animation") and w.has_active_animation():
                    still_needed = True
                    try:
                        if w.tick_animation():
                            dirty_spaces.add(canvas.space_type)
                    except Exception:
                        pass

        for sp in dirty_spaces:
            GpuDrawManager.tag_redraw_space(sp)

        if not still_needed:
            self._anim_timer_active = False
            return None
        return ANIM_TIMER_INTERVAL

    def watchdog_timer_check(self):
        """Runs continuously to mount/unmount per-editor GPU draw handlers and modal operator."""
        active_keys = self._active_space_region_keys()
        changed_spaces = set()

        # Mount newly active (space_type, region_type) handlers
        for key in active_keys:
            if key not in self.draw_handlers:
                sp, rg = key
                space_cls = GpuDrawManager.get_space_class(sp)
                if space_cls is not None and hasattr(space_cls, "draw_handler_add"):
                    handle = space_cls.draw_handler_add(
                        self.draw_panel_boxes, (sp, rg), rg, 'POST_PIXEL'
                    )
                    self.draw_handlers[key] = handle
                    changed_spaces.add(sp)

        # Unmount inactive handlers
        for key in list(self.draw_handlers.keys()):
            if key not in active_keys:
                sp, rg = key
                handle = self.draw_handlers.pop(key)
                space_cls = GpuDrawManager.get_space_class(sp)
                if space_cls is not None and hasattr(space_cls, "draw_handler_remove"):
                    try:
                        space_cls.draw_handler_remove(handle, rg)
                    except Exception:
                        pass
                for c in self.canvases:
                    if c.space_type == sp and c.region_type == rg:
                        c.is_visible = False
                        c.current_rect = None
                        c.region_rects.clear()
                        for w in c.widgets:
                            self._clear_hover(w)
                changed_spaces.add(sp)

        self.draw_handle = next(iter(self.draw_handlers.values()), None)

        if self.draw_handlers:
            if not self.is_modal_running:
                self.is_modal_running = True
                op_idname = self.operator_cls.bl_idname
                mod_name, sub_name = op_idname.split(".")
                try:
                    getattr(getattr(bpy.ops, mod_name), sub_name)('INVOKE_DEFAULT')
                except Exception as e:
                    print(f"[{self.addon_id}] Failed to invoke modal operator {op_idname}: {e}")
            self._ensure_anim_timer()
        else:
            if self.is_modal_running:
                self.is_modal_running = False
                self.active_drag_info = None
                self.restore_cursor()

        for sp in changed_spaces:
            GpuDrawManager.tag_redraw_space(sp)

        if self.draw_handle is not None:
            self._ensure_anim_timer()

        return TIMER_INTERVAL

    def _ensure_anim_timer(self):
        if self._anim_timer_active:
            return
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                if hasattr(w, "has_active_animation") and w.has_active_animation():
                    self._anim_timer_active = True
                    if not bpy.app.timers.is_registered(self._animation_tick):
                        bpy.app.timers.register(self._animation_tick, first_interval=ANIM_TIMER_INTERVAL)
                    return

    def _animation_tick(self):
        if self.draw_handle is None:
            self._anim_timer_active = False
            return None
        still_needed = False
        dirty = False
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                if hasattr(w, "has_active_animation") and w.has_active_animation():
                    still_needed = True
                    try:
                        if w.tick_animation():
                            dirty = True
                    except Exception:
                        pass
        if dirty:
            GpuDrawManager.tag_redraw_all_3d_views()
        if not still_needed:
            self._anim_timer_active = False
            return None
        return ANIM_TIMER_INTERVAL

    def teardown_draw_handler(self):
        self.is_modal_running = False
        self.active_drag_info = None
        for canvas in self.canvases:
            canvas.is_visible = False
            canvas.current_rect = None
            canvas.region_rects.clear()
            for w in canvas.widgets:
                self._clear_hover(w)
        self.restore_cursor()

        for (sp, rg), handle in list(self.draw_handlers.items()):
            space_cls = GpuDrawManager.get_space_class(sp)
            if space_cls is not None and hasattr(space_cls, "draw_handler_remove"):
                try:
                    space_cls.draw_handler_remove(handle, rg)
                except Exception:
                    pass
        self.draw_handlers.clear()
        self.draw_handle = None

    def restore_cursor(self):
        """Restores any active Blender modal cursor owned by panel widgets."""
        try:
            from ..widgets.css_document import UICssDocument
            UICssDocument.restore_cursor()
        except Exception:
            pass

    def draw_panel_boxes(self, space_type: str = "VIEW_3D", region_type: str = "UI"):
        if not HAS_ENGINE or not my_engine:
            return

        sp = str(space_type or "VIEW_3D").strip().upper()
        rg = str(region_type or "UI").strip().upper()

        # Prefer the exact region Blender is currently drawing (supports multiple open editors!)
        ui_region = getattr(bpy.context, "region", None)
        cur_area = getattr(bpy.context, "area", None)
        if (
            ui_region is None
            or cur_area is None
            or cur_area.type != sp
            or ui_region.type != rg
        ):
            ui_region = GpuDrawManager.get_region(sp, rg)

        if not ui_region or ui_region.width <= 1 or ui_region.height <= 1:
            return

        region_ptr = ui_region.as_pointer()

        try:
            active_category = my_engine.get_active_category(region_ptr) or ""
            panels = my_engine.get_region_panels(region_ptr)
            scroll = my_engine.get_region_scroll(region_ptr)
            scroll_ymax = scroll.get('cur_ymax', 0) if scroll else 0

            open_by_id = {}
            open_by_label = {}
            for p in panels:
                if p.get('is_open', False):
                    if p.get('idname'):
                        open_by_id[p['idname']] = p
                    if p.get('label'):
                        open_by_label[p['label']] = p

            gpu.state.blend_set('ALPHA')
            region_w = ui_region.width
            region_h = ui_region.height

            for canvas in self.canvases:
                if canvas.space_type != sp or canvas.region_type != rg:
                    continue

                # 1. For tabbed sidebar regions, check active category tab
                if active_category and canvas.category and canvas.category != active_category:
                    canvas.region_rects.pop(region_ptr, None)
                    if not canvas.region_rects:
                        canvas.is_visible = False
                        canvas.current_rect = None
                    continue

                # 2. Check if panel is present and open in this region
                p = self._find_matching_panel_in_region(canvas, open_by_id, open_by_label)
                if not p:
                    canvas.region_rects.pop(region_ptr, None)
                    if not canvas.region_rects:
                        canvas.is_visible = False
                        canvas.current_rect = None
                    continue

                # 3. Calculate panel screen coordinates clamped strictly to visible region
                x = max(0, int(p['offset_x']))
                y = int(region_h + p['offset_y'] - scroll_ymax)
                w = max(0, min(int(p['size_x']), int(region_w - x)))
                h = int(p['size_y'])

                rect = (x, y, w, h)
                canvas.current_rect = rect
                canvas.current_region_ptr = region_ptr
                canvas.region_rects[region_ptr] = rect
                canvas.is_visible = True

                scissor_x = x
                scissor_y = max(0, y)
                scissor_w = w
                scissor_h = max(0, min(h, int(region_h - scissor_y)))

                if scissor_w <= 0 or scissor_h <= 0:
                    continue

                gpu.state.scissor_test_set(True)
                gpu.state.scissor_set(scissor_x, scissor_y, scissor_w, scissor_h)

                # Solid background to prevent editor content bleed
                from ..widgets.theme import BlenderTheme

                bg_verts = ((x, y), (x + w, y), (x + w, y + h), (x, y + h))
                bg_indices = ((0, 1, 2), (2, 3, 0))
                shader_2d = gpu.shader.from_builtin('UNIFORM_COLOR')
                bg_batch = batch_for_shader(shader_2d, 'TRIS', {"pos": bg_verts}, indices=bg_indices)
                panel_bg = BlenderTheme.get_panel_bg_rgba() if hasattr(BlenderTheme, "get_panel_bg_rgba") else BlenderTheme.BG_PANEL
                shader_2d.uniform_float("color", panel_bg)
                bg_batch.draw(shader_2d)

                # Update layout sizes
                for widget in canvas.widgets:
                    if hasattr(widget, "update_layout"):
                        widget.update_layout(w, h)

                # Draw canvas elements relative to panel origin (x, y)
                for widget in canvas.widgets:
                    if widget.visible:
                        widget.draw(origin_x=x, origin_y=y)

                # Reset scissor for floating popups/overlays (dropdowns, drag ghosts)
                gpu.state.scissor_test_set(False)

                for widget in canvas.widgets:
                    if widget.visible and hasattr(widget, "draw_overlay"):
                        widget.draw_overlay(origin_x=x, origin_y=y)

            self._ensure_anim_timer()
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            try:
                gpu.state.scissor_test_set(False)
                gpu.state.blend_set('NONE')
            except Exception:
                pass

    def _find_region_by_ptr(self, region_ptr: int):
        wm = getattr(bpy.context, "window_manager", None)
        if not wm or not region_ptr:
            return (None, None)
        for win in wm.windows:
            scr = getattr(win, "screen", None)
            if not scr:
                continue
            for area in scr.areas:
                for reg in area.regions:
                    if reg.as_pointer() == region_ptr:
                        return (area, reg)
        return (None, None)

    def handle_event(self, context, event) -> str:
        if not self.draw_handlers:
            return "PASS_THROUGH"

        try:
            # 1. DIRECT ACTIVE DRAG CAPTURE
            if self.active_drag_info is not None:
                drag_widget, drag_ox, drag_oy, drag_reg_ptr, drag_sp = self.active_drag_info
                is_active = getattr(drag_widget, 'is_dragging', False) or getattr(drag_widget, 'is_text_selecting', False)
                if is_active:
                    _area, reg = self._find_region_by_ptr(drag_reg_ptr)
                    if reg is None:
                        reg = GpuDrawManager.get_region(drag_sp, "UI")
                    if reg is not None:
                        rx = event.mouse_x - reg.x
                        ry = event.mouse_y - reg.y
                        drag_widget.handle_event(event, rx, ry, drag_ox, drag_oy)
                        GpuDrawManager.tag_redraw_space(drag_sp)
                    is_still_active = getattr(drag_widget, 'is_dragging', False) or getattr(drag_widget, 'is_text_selecting', False)
                    if not is_still_active:
                        self.active_drag_info = None
                    return "RUNNING_MODAL"
                else:
                    self.active_drag_info = None

            # 2. Check for open dropdown overlay or focused widget
            focused_widget, focused_canvas = self._find_focused_widget_and_canvas()

            # Route mouse events directly to any widget that currently has an open floating dropdown
            # (dropdown popups can extend outside the panel rect or region clip!)
            if focused_widget is not None and getattr(focused_widget, "_active_dropdown", None) is not None:
                is_mouse_ev = event.type in {
                    'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE',
                    'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                }
                if is_mouse_ev and focused_canvas is not None and focused_canvas.current_rect:
                    _area, reg = self._find_region_by_ptr(focused_canvas.current_region_ptr)
                    if reg is not None:
                        rx = event.mouse_x - reg.x
                        ry = event.mouse_y - reg.y
                        cx, cy, _, _ = focused_canvas.current_rect
                        consumed = focused_widget.handle_event(event, rx, ry, cx, cy)
                        if consumed:
                            GpuDrawManager.tag_redraw_space(focused_canvas.space_type)
                            return "RUNNING_MODAL"

            # 2.5 Route mouse events directly to any open floating dropdown overlay
            # (dropdown menus can extend past the panel rect)
            if focused_widget is not None and getattr(focused_widget, "_active_dropdown", None) is not None:
                if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
                    for canvas in self.canvases:
                        if canvas.is_visible and canvas.current_rect and focused_widget in canvas.widgets:
                            cx, cy, _, _ = canvas.current_rect
                            if focused_widget.handle_event(event, rx, ry, cx, cy):
                                GpuDrawManager.tag_redraw_all_3d_views()
                                return "RUNNING_MODAL"
                            break

            # 3. Keyboard routing for focused widget
            is_mouse_or_timer = event.type in {
                'TIMER', 'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE',
                'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
            }
            if focused_widget and not is_mouse_or_timer:
                if focused_widget.handle_keyboard_event(event):
                    if focused_canvas:
                        GpuDrawManager.tag_redraw_space(focused_canvas.space_type)
                    self._ensure_anim_timer()
                    return "RUNNING_MODAL"

            # 4. Find which active (space_type, region_type) region contains the mouse
            targets = set(self.draw_handlers.keys())
            win, area, ui_region = GpuDrawManager.find_region_at_point(
                event.mouse_x, event.mouse_y, targets=targets, window=getattr(context, "window", None)
            )

            # Defocus on click outside focused widget
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and focused_widget is not None:
                clicked_inside = False
                if ui_region is not None and focused_canvas is not None:
                    rptr = ui_region.as_pointer()
                    rect = focused_canvas.region_rects.get(rptr)
                    if rect is not None:
                        rx_t = event.mouse_x - ui_region.x
                        ry_t = event.mouse_y - ui_region.y
                        clicked_inside = self._check_inside_tree(
                            focused_canvas.widgets, focused_widget, rx_t, ry_t, rect[0], rect[1]
                        )
                if not clicked_inside:
                    self._clear_all_focus()
                    focused_widget = None
                    if focused_canvas:
                        GpuDrawManager.tag_redraw_space(focused_canvas.space_type)

            # 5. Mouse outside all active regions -> clear hover
            if ui_region is None or area is None:
                cleared_spaces = set()
                for canvas in self.canvases:
                    for w in canvas.widgets:
                        if self._clear_hover(w):
                            cleared_spaces.add(canvas.space_type)
                for sp in cleared_spaces:
                    GpuDrawManager.tag_redraw_space(sp)
                if cleared_spaces:
                    self._ensure_anim_timer()
                return "PASS_THROUGH"

            rx = event.mouse_x - ui_region.x
            ry = event.mouse_y - ui_region.y
            rptr = ui_region.as_pointer()
            cur_sp = area.type
            cur_rg = ui_region.type

            # 6. Canvas & widget dispatch loop for this region
            needs_redraw = False
            event_consumed = False
            inside_any_canvas = False

            for canvas in self.canvases:
                if canvas.space_type != cur_sp or canvas.region_type != cur_rg:
                    for w in canvas.widgets:
                        if self._clear_hover(w):
                            needs_redraw = True
                    continue

                rect = canvas.region_rects.get(rptr)
                if not canvas.is_visible or rect is None:
                    continue

                cx, cy, cw, ch = rect
                inside_canvas = (cx <= rx <= cx + cw and cy <= ry <= cy + ch)

                if not inside_canvas:
                    for w in canvas.widgets:
                        if self._clear_hover(w):
                            needs_redraw = True
                    continue

                inside_any_canvas = True

                for widget in canvas.widgets:
                    consumed = widget.handle_event(
                        event=event,
                        mouse_x=rx,
                        mouse_y=ry,
                        origin_x=cx,
                        origin_y=cy,
                        window=win,
                    )
                    if consumed:
                        needs_redraw = True
                        event_consumed = True

                    # Check if this widget or a child initiated drag
                    drag_w, drag_ox, drag_oy = self._find_active_dragging(widget, cx, cy)
                    if drag_w:
                        self.active_drag_info = (drag_w, drag_ox, drag_oy, rptr, cur_sp)

            # 7. Enforce single active focus
            new_focused, _ = self._find_focused_widget_and_canvas()
            if new_focused and new_focused is not focused_widget:
                self._clear_all_focus(except_widget=new_focused)
                needs_redraw = True

            if needs_redraw:
                GpuDrawManager.tag_redraw_space(cur_sp)
                self._ensure_anim_timer()

            # 8. Return modal status
            if self.active_drag_info is not None:
                return "RUNNING_MODAL"

            if event_consumed:
                if event.type in {'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE'}:
                    return "RUNNING_MODAL"
                if event.type == 'MOUSEMOVE' and event.value == 'PRESS':
                    return "RUNNING_MODAL"

            if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'} and inside_any_canvas:
                from ..widgets.css_document import UICssDocument
                if UICssDocument._ACTIVE_BLENDER_CURSOR is not None:
                    return "RUNNING_MODAL"

            return "PASS_THROUGH"
        except Exception:
            import traceback
            traceback.print_exc()
            return "PASS_THROUGH"

    def _find_focused_widget_and_canvas(self):
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                f = self._find_focused(w)
                if f:
                    return (f, canvas)
        return (None, None)

    def _find_focused_widget(self):
        w, _ = self._find_focused_widget_and_canvas()
        return w

    def _find_focused(self, widget):
        if getattr(widget, 'is_focused', False) and hasattr(widget, 'handle_keyboard_event'):
            return widget
        if hasattr(widget, 'children'):
            for c in widget.children:
                f = self._find_focused(c)
                if f:
                    return f
        return None

    def _clear_all_focus(self, except_widget=None):
        for canvas in self.canvases:
            for w in canvas.widgets:
                self._clear_widget_focus(w, except_widget)

    def _clear_widget_focus(self, widget, except_widget=None):
        if widget is not except_widget and getattr(widget, 'is_focused', False):
            widget.is_focused = False
            if hasattr(widget, 'commit_edit'):
                widget.commit_edit()
            elif hasattr(widget, 'on_commit') and widget.on_commit and hasattr(widget, 'text'):
                try:
                    widget.on_commit(widget, widget.text)
                except Exception:
                    pass
        if hasattr(widget, 'children'):
            for c in widget.children:
                self._clear_widget_focus(c, except_widget)

    def _check_inside_tree(self, widgets, target_widget, rx, ry, origin_x, origin_y) -> bool:
        for w in widgets:
            if w is target_widget:
                return w.is_point_inside(rx, ry, origin_x, origin_y)
            if hasattr(w, 'children'):
                child_ox = origin_x + getattr(w, 'x', 0)
                child_oy = origin_y + getattr(w, 'y', 0)
                if self._check_inside_tree(w.children, target_widget, rx, ry, child_ox, child_oy):
                    return True
        return False

    def _find_active_dragging(self, widget, origin_x, origin_y):
        if getattr(widget, 'is_dragging', False) or getattr(widget, 'is_text_selecting', False):
            return widget, origin_x, origin_y
        if hasattr(widget, 'children'):
            child_ox = origin_x + getattr(widget, 'x', 0)
            child_oy = origin_y + getattr(widget, 'y', 0)
            for c in widget.children:
                res_w, res_ox, res_oy = self._find_active_dragging(c, child_ox, child_oy)
                if res_w is not None:
                    return res_w, res_ox, res_oy
        return None, 0, 0

    def _clear_hover(self, widget) -> bool:
        cleared = False
        if hasattr(widget, 'on_mouse_leave'):
            try:
                if widget.on_mouse_leave():
                    cleared = True
            except Exception:
                pass
        if getattr(widget, 'hovered', False):
            widget.hovered = False
            cleared = True
        if getattr(widget, 'is_hovered', False):
            widget.is_hovered = False
            cleared = True
        if getattr(widget, 'pressed', False):
            widget.pressed = False
            cleared = True
        if hasattr(widget, 'children'):
            for c in widget.children:
                if self._clear_hover(c):
                    cleared = True
        return cleared


# Default manager for simple single-addon usage
default_manager = GpuManager(addon_id="blendcss")
default_canvas = default_manager.create_canvas(category="My Engine", panel_label="Custom GPU Engine")
panel_widgets = default_canvas.widgets
