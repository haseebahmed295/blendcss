"""
Floating HTML/CSS Popovers (`blendcss.Popover`) for any Blender editor window.

A `Popover` uses the exact same declarative API as `blendcss.Panel` (`draw(self, ui, context)`,
`build(self, ui)`, `html`, `css`, `@blendcss.on`, two-way bindings, CSS Grid, animations,
and specialty widgets), and opens as a floating hardware-accelerated window inside any Blender
editor (`VIEW_3D`, `NODE_EDITOR`, `IMAGE_EDITOR`, `PROPERTIES`, `TEXT_EDITOR`, etc.).
"""

import inspect
import os
import traceback
import weakref
import bpy
import gpu

from .core.draw_utils import GpuDrawManager
from .ui import UIBuilder, DEFAULT_UI_CSS
from .widgets.css_document import UICssDocument
from .widgets.shapes import GpuShapes
from .widgets.theme import BlenderTheme


_ACTIVE_POPOVERS = {}  # Popover subclass -> Popover instance
_POPOVER_OP_CLS = None


def _ensure_popover_operator():
    global _POPOVER_OP_CLS
    if _POPOVER_OP_CLS is not None:
        return _POPOVER_OP_CLS

    class BLENDCSS_OT_popover_modal(bpy.types.Operator):
        bl_idname = "blendcss.popover_modal"
        bl_label = "BlendCSS Floating Popover Controller"
        bl_options = {'INTERNAL'}

        _timer = None

        def modal(self, context, event):
            if not _ACTIVE_POPOVERS:
                self.cancel(context)
                return {'FINISHED'}

            # Dispatch to topmost (most recently opened) popover first
            popovers = list(reversed(list(_ACTIVE_POPOVERS.values())))
            consumed = False
            for pop in popovers:
                if not pop._is_open:
                    continue
                res = pop._handle_modal_event(context, event)
                if res == "CONSUMED":
                    consumed = True
                    break

            if not _ACTIVE_POPOVERS:
                self.cancel(context)
                return {'FINISHED'}

            return {'RUNNING_MODAL'} if consumed else {'PASS_THROUGH'}

        def execute(self, context):
            wm = getattr(context, "window_manager", None)
            win = getattr(context, "window", None)
            if wm is None or win is None:
                return {'CANCELLED'}
            self._timer = wm.event_timer_add(1.0 / 60.0, window=win)
            wm.modal_handler_add(self)
            return {'RUNNING_MODAL'}

        def invoke(self, context, event):
            return self.execute(context)

        def cancel(self, context):
            if self._timer is not None:
                try:
                    context.window_manager.event_timer_remove(self._timer)
                except Exception:
                    pass
                self._timer = None

    try:
        bpy.utils.register_class(BLENDCSS_OT_popover_modal)
    except Exception:
        pass
    _POPOVER_OP_CLS = BLENDCSS_OT_popover_modal
    return _POPOVER_OP_CLS


class Popover:
    """
    Declarative floating HTML/CSS popover window that can open over any Blender editor.

    Usage:
        class QuickPopover(blendcss.Popover):
            title = "Quick Tools"
            width = 280
            def draw(self, ui, context):
                with ui.card():
                    ui.heading("Hello from a Floating Popover!")
                    ui.button("Close", on_click=self.close)

        QuickPopover.open()
    """

    title = ""
    width = 280
    height = 240
    max_height = 560
    space_type = None  # None = auto-detect active area under mouse / context
    region_type = "WINDOW"
    anchor = "mouse"   # "mouse" or "center"
    draggable = True
    show_header = True
    close_on_outside_click = True
    close_on_escape = True
    default_styles = True

    html = ""
    css = ""
    html_file = None
    css_file = None
    base_dir = None
    anti_aliasing = True
    scale = 4.0
    hi_dpi = True
    sync_theme = True
    theme_overrides = None

    def __init__(self):
        self._doc = None
        self._ui_builder = None
        self._ui_structure_sig = None
        self._draw_handle = None
        self._target_space_type = "VIEW_3D"
        self._target_area_ptr = 0
        self._target_region_ptr = 0
        self._pos_x = 120.0
        self._pos_y = 120.0
        self._win_w = float(self.width)
        self._win_h = float(self.height)
        self._header_h = 28.0
        self._is_open = False
        self._dragging_window = False
        self._drag_offset = (0.0, 0.0)
        self._needs_initial_place = True
        self._explicit_pos = None

    @property
    def doc(self) -> UICssDocument:
        return self._doc

    @property
    def is_open(self) -> bool:
        return self._is_open

    def draw(self, ui: UIBuilder, context):
        pass

    def build(self, ui: UIBuilder):
        pass

    def build_html(self) -> str:
        return self.html or ""

    def build_css(self) -> str:
        return self.css or ""

    def on_mount(self, doc: UICssDocument):
        pass

    def on_sync(self, context):
        pass

    def on_close(self):
        pass

    @classmethod
    def _has_custom_draw(cls) -> bool:
        return getattr(cls, "draw", Popover.draw) is not Popover.draw

    @classmethod
    def _has_custom_build(cls) -> bool:
        return getattr(cls, "build", Popover.build) is not Popover.build

    @classmethod
    def _resolve_base_dir(cls) -> str:
        if cls.base_dir:
            return os.path.abspath(os.fspath(cls.base_dir))
        try:
            src_file = inspect.getfile(cls)
            if src_file and os.path.isfile(src_file):
                return os.path.dirname(os.path.abspath(src_file))
        except (TypeError, OSError):
            pass
        return ""

    @classmethod
    def _collect_event_handlers(cls):
        handlers = {}
        for base in reversed(cls.__mro__):
            if base is object or base is Popover:
                continue
            for attr_name, attr_val in base.__dict__.items():
                if hasattr(attr_val, "_blendcss_events"):
                    handlers[attr_name] = tuple(attr_val._blendcss_events)
        return handlers

    def _bind_decorated_events(self):
        if not self._doc:
            return
        for attr_name, pairs in type(self)._collect_event_handlers().items():
            bound = getattr(self, attr_name, None)
            if not callable(bound):
                continue
            for elem_id, event_type in pairs:
                self._doc.on(elem_id, event_type, bound)

    def _create_document(self, context=None):
        base_dir = type(self)._resolve_base_dir()
        user_css = self.build_css() or ""
        css_content = (DEFAULT_UI_CSS + "\n" + user_css) if self.default_styles else user_css
        rml_content = ""

        if type(self)._has_custom_draw():
            ctx = context if context is not None else getattr(bpy, "context", None)
            if ctx is not None and type(ctx).__name__ != "_RestrictContext":
                builder = UIBuilder()
                self.draw(builder, ctx)
                self._ui_builder = builder
                self._ui_structure_sig = builder.structure_signature()
                rml_content = builder.render_html()
        elif type(self)._has_custom_build():
            builder = UIBuilder()
            self.build(builder)
            self._ui_builder = builder
            self._ui_structure_sig = builder.structure_signature()
            rml_content = builder.render_html()
        else:
            rml_content = self.build_html()

        doc = UICssDocument(
            rml=rml_content,
            rml_file=self.html_file,
            css=css_content,
            css_file=self.css_file,
            width=int(self.width),
            height=int(self.height),
            auto_width=True,
            auto_height=True,
            anti_aliasing=self.anti_aliasing,
            scale=self.scale,
            hi_dpi=self.hi_dpi,
            base_dir=base_dir or None,
            sync_theme=self.sync_theme,
            space_type=self._target_space_type,
        )
        if self.theme_overrides:
            doc.set_theme_override(self.theme_overrides)
        self._doc = doc
        if self._ui_builder is not None:
            self._ui_builder.attach(doc)
        self.on_mount(doc)
        self._bind_decorated_events()
        doc.sync_bindings()
        doc.tag_update()

    def _sync_immediate_draw(self, context):
        if not type(self)._has_custom_draw() or self._doc is None:
            return
        if (
            self._doc._scrub_binding is not None
            or self._doc._edit_binding is not None
            or getattr(self._doc, "_text_edit_binding", None) is not None
            or getattr(self._doc, "_active_dropdown", None) is not None
            or getattr(self._doc, "_active_specialty_drag", None) is not None
        ):
            return
        new_builder = UIBuilder()
        self.draw(new_builder, context)
        new_sig = new_builder.structure_signature()
        if self._ui_builder is not None and new_sig == self._ui_structure_sig:
            self._ui_builder.patch_from(new_builder, self._doc)
            new_builder.release()
            return
        old_b = self._ui_builder
        self._ui_builder = new_builder
        self._ui_structure_sig = new_sig
        if old_b is not None:
            old_b.release()
        user_css = self.build_css() or ""
        css_content = (DEFAULT_UI_CSS + "\n" + user_css) if self.default_styles else user_css
        self._doc.load_content(rml=new_builder.render_html(), css=css_content)
        if self.theme_overrides:
            self._doc.set_theme_override(self.theme_overrides)
        new_builder.attach(self._doc)
        self._bind_decorated_events()
        self._doc.tag_update()

    def _resolve_target_region(self, space_type=None):
        sp = str(space_type or self.space_type or "").strip().upper()
        ctx = getattr(bpy, "context", None)
        if not sp and ctx is not None and getattr(ctx, "area", None) is not None:
            sp = ctx.area.type
        if not sp:
            sp = "VIEW_3D"
        reg = GpuDrawManager.get_region(sp, self.region_type)
        if reg is None:
            sp = "VIEW_3D"
            reg = GpuDrawManager.get_region("VIEW_3D", "WINDOW")
        return (sp, reg)

    def _draw_callback(self):
        if not self._is_open or self._doc is None:
            return
        cur_region = getattr(bpy.context, "region", None)
        if cur_region is None or cur_region.width <= 1 or cur_region.height <= 1:
            return
        if self._target_region_ptr and cur_region.as_pointer() != self._target_region_ptr:
            return

        try:
            ctx = getattr(bpy, "context", None)
            if ctx is not None:
                self._sync_immediate_draw(ctx)
                self.on_sync(ctx)
                self._doc.sync_bindings()

            dp = max(0.5, float(BlenderTheme.get_ui_scale()))
            pad = 8.0 * dp
            hdr_h = (28.0 * dp) if self.show_header else 0.0
            self._header_h = hdr_h

            doc_w = max(120, int(round(self.width * dp)))
            self._doc.update_layout(doc_w, int(round(self.max_height * dp)))
            doc_h = min(int(round(self.max_height * dp)), max(40, int(round(self._doc.get_total_height()))))

            win_w = doc_w + pad * 2.0
            win_h = doc_h + pad * 2.0 + hdr_h
            self._win_w = win_w
            self._win_h = win_h

            if self._needs_initial_place:
                if self._explicit_pos is not None:
                    self._pos_x = float(self._explicit_pos[0])
                    self._pos_y = float(self._explicit_pos[1])
                else:
                    self._pos_x = (cur_region.width - win_w) * 0.5
                    self._pos_y = (cur_region.height - win_h) * 0.5
                self._needs_initial_place = False

            # Clamp within region
            self._pos_x = max(8.0, min(self._pos_x, max(8.0, cur_region.width - win_w - 8.0)))
            self._pos_y = max(8.0, min(self._pos_y, max(8.0, cur_region.height - win_h - 8.0)))

            x, y = self._pos_x, self._pos_y
            theme = BlenderTheme.read_live_theme()
            bg = theme.get("bg_panel", (0.18, 0.18, 0.18, 1.0))
            bg_hdr = theme.get("bg_sub", (0.14, 0.14, 0.14, 1.0))
            border = theme.get("border", (0.34, 0.34, 0.34, 1.0))
            text_col = theme.get("text_title", (0.94, 0.94, 0.94, 1.0))

            gpu.state.blend_set('ALPHA')

            # Outer drop shadow
            GpuShapes.draw_smooth_rounded_box(
                x + 3.0 * dp, y - 5.0 * dp, win_w, win_h,
                radius=8.0 * dp,
                fill_color=(0.0, 0.0, 0.0, 0.42),
            )
            # Window frame
            GpuShapes.draw_smooth_rounded_box(
                x, y, win_w, win_h,
                radius=8.0 * dp,
                fill_color=(bg[0], bg[1], bg[2], 0.98),
                border_color=border,
                border_width=1.0 * dp,
            )

            # Optional header bar + close button
            if self.show_header:
                hy = y + win_h - hdr_h
                GpuShapes.draw_smooth_rounded_box(
                    x + 1.0, hy, win_w - 2.0, hdr_h - 1.0,
                    radius=(7.0 * dp, 7.0 * dp, 0.0, 0.0),
                    fill_color=(bg_hdr[0], bg_hdr[1], bg_hdr[2], 0.98),
                )
                import blf
                blf.size(0, 12.0 * dp)
                blf.color(0, text_col[0], text_col[1], text_col[2], 1.0)
                blf.position(0, x + 10.0 * dp, hy + hdr_h * 0.30, 0.0)
                blf.draw(0, str(self.title or type(self).__name__))

                # Close X button
                cx = x + win_w - 15.0 * dp
                cy = hy + hdr_h * 0.5
                s = 4.0 * dp
                GpuShapes.draw_smooth_line(cx - s, cy - s, cx + s, cy + s, (0.85, 0.85, 0.85, 0.85), line_width=1.5 * dp)
                GpuShapes.draw_smooth_line(cx - s, cy + s, cx + s, cy - s, (0.85, 0.85, 0.85, 0.85), line_width=1.5 * dp)

            # Draw BlendCSS document inside popover content box
            content_x = int(round(x + pad))
            content_y = int(round(y + pad))
            self._doc.parent_height = doc_h

            gpu.state.scissor_test_set(True)
            gpu.state.scissor_set(content_x, content_y, doc_w, doc_h)
            self._doc.draw(origin_x=content_x, origin_y=content_y)
            gpu.state.scissor_test_set(False)
            if hasattr(self._doc, "draw_overlay"):
                self._doc.draw_overlay(origin_x=content_x, origin_y=content_y)
        except Exception:
            traceback.print_exc()
        finally:
            try:
                gpu.state.scissor_test_set(False)
                gpu.state.blend_set('NONE')
            except Exception:
                pass

    def _find_my_region(self):
        wm = getattr(bpy.context, "window_manager", None)
        if not wm:
            return None
        for win in wm.windows:
            scr = getattr(win, "screen", None)
            if not scr:
                continue
            for area in scr.areas:
                for reg in area.regions:
                    if reg.as_pointer() == self._target_region_ptr:
                        return reg
        return GpuDrawManager.get_region(self._target_space_type, self.region_type)

    def _handle_modal_event(self, context, event) -> str:
        if not self._is_open or self._doc is None:
            return "PASS"

        if event.type == 'TIMER':
            if hasattr(self._doc, "has_active_animation") and self._doc.has_active_animation() and self._doc.tick_animation():
                GpuDrawManager.tag_redraw_space(self._target_space_type)
            return "PASS"

        # Escape closes popover unless a sub-editor/dropdown handles it first
        if event.type == 'ESC' and event.value == 'PRESS':
            if (
                getattr(self._doc, "_active_dropdown", None) is not None
                or self._doc._edit_binding is not None
                or getattr(self._doc, "_text_edit_binding", None) is not None
            ):
                self._doc.handle_keyboard_event(event)
                GpuDrawManager.tag_redraw_space(self._target_space_type)
                return "CONSUMED"
            if self.close_on_escape:
                self.close()
                return "CONSUMED"

        # Keyboard events when focused
        is_mouse = event.type in {
            'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE',
            'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
        }
        if not is_mouse and (self._doc.is_focused or getattr(self._doc, "_active_dropdown", None) is not None):
            if self._doc.handle_keyboard_event(event):
                GpuDrawManager.tag_redraw_space(self._target_space_type)
                return "CONSUMED"

        reg = self._find_my_region()
        if reg is None:
            return "PASS"

        rx = event.mouse_x - reg.x
        ry = event.mouse_y - reg.y
        dp = max(0.5, float(BlenderTheme.get_ui_scale()))
        pad = 8.0 * dp

        # Place near mouse on first mouse event if anchor == "mouse"
        if self._needs_initial_place and self._explicit_pos is None and self.anchor == "mouse":
            self._pos_x = rx - self._win_w * 0.5
            self._pos_y = ry - self._win_h - 12.0 * dp
            if self._pos_y < 12.0:
                self._pos_y = ry + 12.0 * dp
            self._needs_initial_place = False
            GpuDrawManager.tag_redraw_space(self._target_space_type)

        # Window dragging via header bar
        if self._dragging_window:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                self._pos_x = rx - self._drag_offset[0]
                self._pos_y = ry - self._drag_offset[1]
                GpuDrawManager.tag_redraw_space(self._target_space_type)
                return "CONSUMED"
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._dragging_window = False
                return "CONSUMED"
            return "CONSUMED"

        x, y, w, h = self._pos_x, self._pos_y, self._win_w, self._win_h
        inside_win = (x <= rx <= x + w and y <= ry <= y + h)

        # Header close button & drag start
        if self.show_header and event.type == 'LEFTMOUSE' and event.value == 'PRESS' and inside_win:
            hy = y + h - self._header_h
            if ry >= hy:
                # Close X hit box
                if rx >= x + w - 26.0 * dp:
                    self.close()
                    return "CONSUMED"
                if self.draggable:
                    self._dragging_window = True
                    self._drag_offset = (rx - x, ry - y)
                    return "CONSUMED"

        content_x = int(round(x + pad))
        content_y = int(round(y + pad))

        # Route to document if inside or actively dragging/dropdown open
        if (
            inside_win
            or self._doc.is_dragging
            or getattr(self._doc, "_active_dropdown", None) is not None
        ):
            consumed = self._doc.handle_event(event, rx, ry, content_x, content_y)
            if not self._is_open or self._doc is None:
                return "CONSUMED"
            if consumed or inside_win:
                GpuDrawManager.tag_redraw_space(self._target_space_type)
                if event.type in {'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
                    return "CONSUMED"
                return "CONSUMED" if self._doc.is_dragging else "PASS"

        # Outside click closes popover
        if event.type in ('LEFTMOUSE', 'RIGHTMOUSE') and event.value == 'PRESS' and not inside_win:
            if self.close_on_outside_click:
                self.close()
                return "CONSUMED"

        return "PASS"

    @classmethod
    def open(cls, x=None, y=None, anchor: str = None, space_type: str = None) -> "Popover":
        """Opens (or focuses) this Popover class as a floating HTML/CSS window."""
        if cls in _ACTIVE_POPOVERS:
            _ACTIVE_POPOVERS[cls].close()

        inst = cls()
        if anchor is not None:
            inst.anchor = str(anchor)
        if x is not None and y is not None:
            inst._explicit_pos = (float(x), float(y))

        sp, reg = inst._resolve_target_region(space_type)
        inst._target_space_type = sp
        inst._target_region_ptr = reg.as_pointer() if reg is not None else 0
        inst._create_document(getattr(bpy, "context", None))

        space_cls = GpuDrawManager.get_space_class(sp)
        if space_cls is not None and hasattr(space_cls, "draw_handler_add"):
            inst._draw_handle = space_cls.draw_handler_add(
                inst._draw_callback, (), inst.region_type, 'POST_PIXEL'
            )

        was_empty = len(_ACTIVE_POPOVERS) == 0
        inst._is_open = True
        _ACTIVE_POPOVERS[cls] = inst

        if was_empty and not getattr(getattr(bpy, "app", None), "background", False):
            _ensure_popover_operator()
            try:
                bpy.ops.blendcss.popover_modal('INVOKE_DEFAULT')
            except Exception:
                pass

        GpuDrawManager.tag_redraw_space(sp)
        return inst

    def close(self):
        """Closes this popover and releases its RmlUi/GPU resources."""
        if not self._is_open:
            return
        self._is_open = False
        _ACTIVE_POPOVERS.pop(type(self), None)
        try:
            self.on_close()
        except Exception:
            traceback.print_exc()

        if self._draw_handle is not None:
            space_cls = GpuDrawManager.get_space_class(self._target_space_type)
            if space_cls is not None and hasattr(space_cls, "draw_handler_remove"):
                try:
                    space_cls.draw_handler_remove(self._draw_handle, self.region_type)
                except Exception:
                    pass
            self._draw_handle = None

        if self._ui_builder is not None:
            self._ui_builder.release()
            self._ui_builder = None
        if self._doc is not None:
            self._doc.destroy()
            self._doc = None

        GpuDrawManager.tag_redraw_space(self._target_space_type)

    @classmethod
    def close_active(cls):
        inst = _ACTIVE_POPOVERS.get(cls)
        if inst is not None:
            inst.close()

    @classmethod
    def toggle(cls, x=None, y=None, anchor: str = None, space_type: str = None):
        """Toggles this popover open or closed."""
        if cls in _ACTIVE_POPOVERS:
            _ACTIVE_POPOVERS[cls].close()
            return None
        return cls.open(x=x, y=y, anchor=anchor, space_type=space_type)

    @classmethod
    def instance(cls):
        return _ACTIVE_POPOVERS.get(cls)


def close_all_popovers():
    """Closes every currently open BlendCSS floating popover."""
    for inst in list(_ACTIVE_POPOVERS.values()):
        inst.close()
