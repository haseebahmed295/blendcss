import re
import bpy
import gpu
import blf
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
    Dynamically binds to any number of GpuCanvas panels and provides conflict-free
    operator registration, event handling, and drawing.
    """
    def __init__(self, addon_id: str = "blendcss"):
        clean_id = re.sub(r'[^a-zA-Z0-9_]', '_', addon_id).lower().strip('_')
        self.addon_id = clean_id if clean_id else "blendcss"
        self.canvases = []

        self.draw_handle = None
        self.is_modal_running = False
        self.operator_cls = create_event_handler_class(self)

        # Active interaction states
        self.active_drag_info = None  # (widget, origin_x, origin_y)
        self._anim_timer_active = False

    @property
    def operator_idname(self) -> str:
        return self.operator_cls.bl_idname if self.operator_cls else ""

    def create_canvas(self, category: str, panel_label: str, panel_idname: str = None, min_height: float = 100.0) -> GpuCanvas:
        canvas = GpuCanvas(category=category, panel_label=panel_label, panel_idname=panel_idname, min_height=min_height)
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
        """Unregisters watchdog timer, tears down draw handler and operator."""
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

    def _is_any_canvas_active(self) -> bool:
        if not HAS_ENGINE or not my_engine:
            return False
        ui_region = GpuDrawManager.get_3d_view_ui_region()
        if not ui_region or ui_region.width <= 1:
            return False

        active_cat = my_engine.get_active_category(ui_region.as_pointer())
        if not active_cat:
            return False

        for c in self.canvases:
            if c.category == active_cat:
                return True
        return False

    def watchdog_timer_check(self):
        """Runs continuously to mount/unmount the GPU draw handler and modal operator."""
        active = self._is_any_canvas_active()

        # STATE 1: At least one canvas active -> start up draw handler & modal
        if active and self.draw_handle is None:
            self.draw_handle = bpy.types.SpaceView3D.draw_handler_add(
                self.draw_panel_boxes, (), 'UI', 'POST_PIXEL'
            )

            if not self.is_modal_running:
                self.is_modal_running = True
                op_idname = self.operator_cls.bl_idname
                mod_name, sub_name = op_idname.split(".")
                try:
                    getattr(getattr(bpy.ops, mod_name), sub_name)('INVOKE_DEFAULT')
                except Exception as e:
                    print(f"[{self.addon_id}] Failed to invoke modal operator {op_idname}: {e}")

            GpuDrawManager.tag_redraw_all_3d_views()

        # STATE 2: Inactive -> tear down draw handler & signal modal to exit
        elif not active and self.draw_handle is not None:
            self.teardown_draw_handler()
            GpuDrawManager.tag_redraw_all_3d_views()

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
        if self.draw_handle is not None:
            self.is_modal_running = False
            self.active_drag_info = None
            for canvas in self.canvases:
                for w in canvas.widgets:
                    self._clear_hover(w)
            self.restore_cursor()
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self.draw_handle, 'UI')
            except Exception:
                pass
            self.draw_handle = None
        else:
            self.restore_cursor()

    def restore_cursor(self):
        """Restores any active Blender modal cursor owned by panel widgets."""
        try:
            from ..widgets.css_document import UICssDocument
            UICssDocument.restore_cursor()
        except Exception:
            pass

    def draw_panel_boxes(self):
        if not HAS_ENGINE or not my_engine:
            return

        ui_region = GpuDrawManager.get_3d_view_ui_region()
        if not ui_region or ui_region.width <= 1:
            return

        try:
            active_category = my_engine.get_active_category(ui_region.as_pointer())
            panels = my_engine.get_region_panels(ui_region.as_pointer())
            scroll = my_engine.get_region_scroll(ui_region.as_pointer())
            scroll_ymax = scroll.get('cur_ymax', 0) if scroll else 0

            # Build lookup of open panels
            open_panels_by_label = {}
            for p in panels:
                if p.get('is_open', False):
                    open_panels_by_label[p['label']] = p

            gpu.state.blend_set('ALPHA')
            region_w = ui_region.width
            region_h = ui_region.height

            for canvas in self.canvases:
                # 1. Check if canvas category matches active tab
                if canvas.category != active_category:
                    canvas.is_visible = False
                    canvas.current_rect = None
                    continue

                # 2. Check if panel is present and open
                p = open_panels_by_label.get(canvas.panel_label)
                if not p:
                    # Fallback: case-insensitive or partial label matching
                    c_lbl = canvas.panel_label.lower().strip()
                    for lbl, panel_info in open_panels_by_label.items():
                        p_lbl = lbl.lower().strip()
                        if c_lbl in p_lbl or p_lbl in c_lbl:
                            p = panel_info
                            break
                if not p:
                    canvas.is_visible = False
                    canvas.current_rect = None
                    continue

                # 3. Calculate panel screen coordinates clamped strictly to visible UI region
                x = max(0, int(p['offset_x']))
                y = int(region_h + p['offset_y'] - scroll_ymax)
                w = max(0, min(int(p['size_x']), int(region_w - x)))
                h = int(p['size_y'])

                canvas.current_rect = (x, y, w, h)
                canvas.is_visible = True

                scissor_x = x
                scissor_y = max(0, y)
                scissor_w = w
                scissor_h = max(0, min(h, int(region_h - scissor_y)))

                if scissor_w <= 0 or scissor_h <= 0:
                    continue

                gpu.state.scissor_test_set(True)
                gpu.state.scissor_set(scissor_x, scissor_y, scissor_w, scissor_h)

                # Solid background to prevent 3D viewport bleed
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

                # Reset scissor for floating popups/overlays
                gpu.state.scissor_test_set(False)

                for widget in canvas.widgets:
                    if widget.visible and hasattr(widget, "draw_overlay"):
                        widget.draw_overlay(origin_x=x, origin_y=y)

            self._ensure_anim_timer()

        except Exception as e:
            import traceback
            traceback.print_exc()
        finally:
            try:
                gpu.state.scissor_test_set(False)
                gpu.state.blend_set('NONE')
            except Exception:
                pass

    def handle_event(self, context, event) -> str:
        ui_region = GpuDrawManager.get_3d_view_ui_region()
        if not ui_region:
            return "PASS_THROUGH"

        try:
            rx = event.mouse_x - ui_region.x
            ry = event.mouse_y - ui_region.y

            # 1. DIRECT ACTIVE DRAG CAPTURE:
            # If any widget has active drag or text-selection capture, it receives exclusive mouse routing
            if self.active_drag_info is not None:
                drag_widget, drag_ox, drag_oy = self.active_drag_info
                is_active = getattr(drag_widget, 'is_dragging', False) or getattr(drag_widget, 'is_text_selecting', False)
                if is_active:
                    drag_widget.handle_event(event, rx, ry, drag_ox, drag_oy)
                    GpuDrawManager.tag_redraw_all_3d_views()
                    is_still_active = getattr(drag_widget, 'is_dragging', False) or getattr(drag_widget, 'is_text_selecting', False)
                    if not is_still_active:
                        self.active_drag_info = None
                    return "RUNNING_MODAL"
                else:
                    self.active_drag_info = None

            # 2. Check for focused widget
            focused_widget = self._find_focused_widget()

            # 3. Keyboard routing for focused widget
            is_mouse_or_timer = event.type in {
                'TIMER', 'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'
            }
            if focused_widget and not is_mouse_or_timer:
                focused_widget.handle_keyboard_event(event)
                GpuDrawManager.tag_redraw_all_3d_views()
                return "RUNNING_MODAL"

            # 4. Defocus on click outside focused widget
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                if focused_widget:
                    clicked_inside = self._is_click_inside_widget(focused_widget, rx, ry)
                    if not clicked_inside:
                        self._clear_all_focus()
                        focused_widget = None
                        GpuDrawManager.tag_redraw_all_3d_views()

            # 5. Check if mouse is outside UI region bounds
            if not (0 <= rx <= ui_region.width and 0 <= ry <= ui_region.height):
                cleared = False
                for canvas in self.canvases:
                    for w in canvas.widgets:
                        if self._clear_hover(w):
                            cleared = True
                if cleared:
                    GpuDrawManager.tag_redraw_all_3d_views()
                return "PASS_THROUGH"

            # 6. Canvas & widget dispatch loop
            needs_redraw = False
            event_consumed = False
            inside_any_canvas = False

            for canvas in self.canvases:
                if not canvas.is_visible or not canvas.current_rect:
                    continue

                cx, cy, cw, ch = canvas.current_rect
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
                        origin_y=cy
                    )
                    if consumed:
                        needs_redraw = True
                        event_consumed = True

                    # Check if this widget or a child initiated drag
                    drag_w, drag_ox, drag_oy = self._find_active_dragging(widget, cx, cy)
                    if drag_w:
                        self.active_drag_info = (drag_w, drag_ox, drag_oy)

            # 7. Check if a new widget gained focus on this click (enforce single active focus)
            new_focused = self._find_focused_widget()
            if new_focused and new_focused is not focused_widget:
                self._clear_all_focus(except_widget=new_focused)
                needs_redraw = True

            if needs_redraw:
                GpuDrawManager.tag_redraw_all_3d_views()
                self._ensure_anim_timer()

            # 8. Return modal status
            if self.active_drag_info is not None:
                return "RUNNING_MODAL"

            if event_consumed:
                if event.type in {'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE'}:
                    return "RUNNING_MODAL"
                if event.type == 'MOUSEMOVE' and event.value == 'PRESS':
                    return "RUNNING_MODAL"

            # Prevent Blender's UI region from resetting the OS cursor on mouse movement
            # while a BlendCSS widget inside this canvas owns an active custom cursor.
            if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'} and inside_any_canvas:
                from ..widgets.css_document import UICssDocument
                if UICssDocument._ACTIVE_BLENDER_CURSOR is not None:
                    return "RUNNING_MODAL"

            return "PASS_THROUGH"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return "PASS_THROUGH"

    def _find_focused_widget(self):
        for canvas in self.canvases:
            if not canvas.is_visible:
                continue
            for w in canvas.widgets:
                f = self._find_focused(w)
                if f:
                    return f
        return None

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

    def _is_click_inside_widget(self, target_widget, rx, ry) -> bool:
        for canvas in self.canvases:
            if not canvas.is_visible or not canvas.current_rect:
                continue
            cx, cy, _, _ = canvas.current_rect
            if self._check_inside_tree(canvas.widgets, target_widget, rx, ry, cx, cy):
                return True
        return False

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

    def _check_dragging(self, widget) -> bool:
        if getattr(widget, 'is_dragging', False) or getattr(widget, 'is_text_selecting', False):
            return True
        if hasattr(widget, 'children'):
            for c in widget.children:
                if self._check_dragging(c):
                    return True
        return False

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
