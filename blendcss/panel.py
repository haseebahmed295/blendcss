import inspect
import os
import re
import traceback
import bpy

from .core.canvas import GpuCanvas
from .core.manager import GpuManager
from .ui import UIBuilder, DEFAULT_UI_CSS
from .widgets.css_document import UICssDocument


_REGISTERED_PANELS = {}
_SHARED_MANAGERS = {}


def on(elem_id: str, event: str = "click"):
    """Decorator binding a Panel method to a DOM element event on mount and reload."""
    def _decorator(func):
        events = list(getattr(func, "_blendcss_events", ()))
        events.append((str(elem_id), str(event)))
        func._blendcss_events = events
        return func

    return _decorator


def _sanitize_addon_key(addon_id: str) -> str:
    clean = re.sub(r'[^a-zA-Z0-9_]', '_', str(addon_id or "blendcss")).lower().strip('_')
    return clean if clean else "blendcss"


def _make_bpy_idname(cls) -> str:
    """Synthesizes a Blender-compliant <PREFIX>_PT_<suffix> bl_idname when none is specified."""
    if getattr(cls, "idname", ""):
        return str(cls.idname)
    prefix = re.sub(r'[^A-Za-z0-9_]', '_', str(getattr(cls, "addon_id", "BLENDCSS") or "BLENDCSS")).upper().strip('_')
    if not prefix:
        prefix = "BLENDCSS"
    if prefix[0].isdigit():
        prefix = f"A_{prefix}"
    suffix = re.sub(r'[^A-Za-z0-9_]', '_', str(cls.__name__)).lower().strip('_') or "panel"
    return f"{prefix[:24]}_PT_{suffix[:35]}"


def _resolve_asset_path(base_dir: str, path) -> str:
    if not path:
        return None
    path_str = os.fspath(path)
    if os.path.isabs(path_str) or not base_dir:
        return path_str
    return os.path.join(base_dir, path_str)


class Panel:
    """
    Declarative base class for blendcss N-Panels.

    Subclasses declare HTML/CSS (inline or via html_file/css_file), Blender panel metadata,
    lifecycle hooks (`on_mount`, `on_sync`, `on_destroy`), and `@blendcss.on` event handlers.
    Register with `blendcss.register(MyPanel)` or `MyPanel.register()`.
    """

    # Identity & Blender Panel Metadata
    addon_id = "blendcss"
    category = "blendcss"
    label = ""
    idname = ""
    space_type = 'VIEW_3D'
    region_type = 'UI'
    context = ""
    parent_id = ""
    options = set()
    order = None

    # UI Content
    html = ""
    css = ""
    html_file = None
    css_file = None
    base_dir = None
    default_styles = True

    # Document Rendering & Sizing Options
    min_height = 100.0
    width = 240
    height = 300
    auto_width = True
    auto_height = True
    anti_aliasing = True
    scale = 4.0
    hi_dpi = True
    dp_ratio = None
    sync_theme = True
    theme_overrides = None

    def __init__(self):
        self._doc = None
        self._canvas = None
        self._manager = None
        self._bpy_cls = None
        self._ui_builder = None
        self._ui_structure_sig = None

    @property
    def doc(self) -> UICssDocument:
        """The mounted UICssDocument instance for this panel."""
        return self._doc

    @property
    def canvas(self) -> GpuCanvas:
        """The GpuCanvas owning this panel's widgets."""
        return self._canvas

    @property
    def manager(self) -> GpuManager:
        """The shared GpuManager handling draw and modal events for this addon_id."""
        return self._manager

    @classmethod
    def poll(cls, context) -> bool:
        """Optional Blender poll check; override in subclasses to conditionally show the panel."""
        return True

    def sync_key(self, context):
        """Optional fast-path key for immediate-mode `draw(ui, context)` panels.

        Return any hashable value (e.g. a tuple of state affecting labels/structure).
        When the returned key equals the previous frame's key (and is not `None`),
        BlendCSS skips rebuilding `UIBuilder` while reactive bindings (`ui.number`,
        `ui.toggle`, `ui.choice`, `ui.tabs`) continue updating at native speed.
        """
        return None

    def draw(self, ui: UIBuilder, context):
        """Immediate-mode UI builder called on redraws (like `bpy.types.Panel.draw`).

        Patches changed text, classes, inline styles, attributes, visibility, and binding targets
        in-place when layout structure is unchanged, and updates the RmlUi document automatically
        only when the layout structure changes (e.g. tab switch or selection change).
        """
        pass

    def build(self, ui: UIBuilder):
        """Optional Python UI builder hook supporting both `with` blocks and `container.child()` calls."""
        pass

    def build_html(self) -> str:
        """Returns inline HTML markup (override for dynamic template generation)."""
        return self.html or ""

    def build_css(self) -> str:
        """Returns inline CSS rules (override for dynamic stylesheet generation)."""
        return self.css or ""

    def on_mount(self, doc: UICssDocument):
        """Called once after the document is loaded (and again after `reload()`)."""
        pass

    def on_sync(self, context):
        """Called during Blender panel draw before layout reservation to sync dynamic UI state."""
        pass

    def on_destroy(self):
        """Called right before this panel's document and canvas are torn down."""
        pass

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
            if base is object or base is Panel:
                continue
            for attr_name, attr_val in base.__dict__.items():
                if hasattr(attr_val, "_blendcss_events"):
                    handlers[attr_name] = tuple(attr_val._blendcss_events)
        return handlers

    def _bind_decorated_events(self):
        if not self._doc:
            return
        handlers = type(self)._collect_event_handlers()
        for attr_name, pairs in handlers.items():
            bound = getattr(self, attr_name, None)
            if not callable(bound):
                continue
            for elem_id, event_type in pairs:
                if not self._doc.on(elem_id, event_type, bound):
                    print(
                        f"[{type(self).__name__}] Warning: @blendcss.on('{elem_id}', '{event_type}') "
                        f"could not find element #{elem_id}"
                    )

    @classmethod
    def _has_custom_draw(cls) -> bool:
        return getattr(cls, "draw", Panel.draw) is not Panel.draw

    @classmethod
    def _has_custom_build(cls) -> bool:
        return getattr(cls, "build", Panel.build) is not Panel.build

    def _prepare_content(self, context=None):
        base_dir = type(self)._resolve_base_dir()
        html_path = _resolve_asset_path(base_dir, self.html_file)
        css_path = _resolve_asset_path(base_dir, self.css_file)

        old_builder = self._ui_builder
        if type(self)._has_custom_draw() and not html_path:
            ctx = context if context is not None else getattr(bpy, "context", None)
            user_css = self.build_css() or ""
            css_content = (DEFAULT_UI_CSS + "\n" + user_css) if self.default_styles else user_css
            if ctx is not None and type(ctx).__name__ != "_RestrictContext":
                builder = UIBuilder()
                self.draw(builder, ctx)
                self._ui_builder = builder
                self._ui_structure_sig = builder.structure_signature()
                rml_content = builder.render_html()
            else:
                # During addon register(), bpy.context is _RestrictContext (no scene/active_object).
                # Defer the first draw(ui, context) call until Blender's first real Panel.draw().
                self._ui_builder = None
                self._ui_structure_sig = None
                rml_content = ""
        elif type(self)._has_custom_build() and not html_path:
            builder = UIBuilder()
            self.build(builder)
            self._ui_builder = builder
            self._ui_structure_sig = builder.structure_signature()
            rml_content = builder.render_html()
            user_css = self.build_css() or ""
            css_content = (DEFAULT_UI_CSS + "\n" + user_css) if self.default_styles else user_css
        else:
            self._ui_builder = None
            self._ui_structure_sig = None
            rml_content = self.build_html()
            css_content = self.build_css()

        if old_builder is not None and old_builder is not self._ui_builder:
            old_builder.release()

        return base_dir, html_path, css_path, rml_content, css_content

    def _sync_immediate_draw(self, context):
        """Reconciles `draw(self, ui, context)` on Blender redraws without breaking active drags."""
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

        # Optional fast-path: skip rebuilding UIBuilder when subclass sync_key(context) is unchanged
        cur_sync_key = self.sync_key(context)
        if cur_sync_key is not None and self._ui_builder is not None and cur_sync_key == getattr(self, "_last_sync_key", None):
            return
        self._last_sync_key = cur_sync_key

        new_builder = UIBuilder()
        self.draw(new_builder, context)
        new_sig = new_builder.structure_signature()

        if self._ui_builder is not None and new_sig == self._ui_structure_sig:
            self._ui_builder.patch_from(new_builder, self._doc)
            new_builder.release()
            return

        old_builder = self._ui_builder
        self._ui_builder = new_builder
        self._ui_structure_sig = new_sig
        if old_builder is not None:
            old_builder.release()

        base_dir = type(self)._resolve_base_dir()
        css_path = _resolve_asset_path(base_dir, self.css_file)
        rml_content = new_builder.render_html()
        user_css = self.build_css() or ""
        css_content = (DEFAULT_UI_CSS + "\n" + user_css) if self.default_styles else user_css

        self._doc.load_content(
            rml=rml_content,
            rml_file=None,
            css=css_content,
            css_file=css_path,
            base_dir=base_dir or None,
        )
        if self.theme_overrides:
            self._doc.set_theme_override(self.theme_overrides)
        new_builder.attach(self._doc)
        self._bind_decorated_events()
        self._doc.tag_update()

    def _create_document(self) -> UICssDocument:
        base_dir, html_path, css_path, rml_content, css_content = self._prepare_content()

        doc = UICssDocument(
            rml=rml_content,
            rml_file=html_path,
            css=css_content,
            css_file=css_path,
            width=self.width,
            height=self.height,
            auto_width=self.auto_width,
            auto_height=self.auto_height,
            anti_aliasing=self.anti_aliasing,
            scale=self.scale,
            hi_dpi=self.hi_dpi,
            dp_ratio=self.dp_ratio,
            base_dir=base_dir or None,
            sync_theme=self.sync_theme,
            space_type=str(self.space_type or "VIEW_3D"),
        )
        if self.theme_overrides:
            doc.set_theme_override(self.theme_overrides)
        return doc

    def reload(self):
        """Hot-reloads HTML/CSS (from files or build methods) and re-mounts bindings and event handlers."""
        if not self._doc:
            return
        base_dir, html_path, css_path, rml_content, css_content = self._prepare_content()

        self._doc.load_content(
            rml=rml_content,
            rml_file=html_path,
            css=css_content,
            css_file=css_path,
            base_dir=base_dir or None,
        )
        if self.theme_overrides:
            self._doc.set_theme_override(self.theme_overrides)
        if self._ui_builder is not None:
            self._ui_builder.attach(self._doc)
        self.on_mount(self._doc)
        self._bind_decorated_events()
        self._doc.sync_bindings()
        self._doc.tag_update()

    @classmethod
    def mount_to_canvas(cls, canvas: GpuCanvas, manager: GpuManager = None) -> "Panel":
        """Instantiates this Panel, creates its UICssDocument, adds it to `canvas`, and binds events."""
        instance = cls()
        instance._canvas = canvas
        instance._manager = manager
        doc = instance._create_document()
        instance._doc = doc
        canvas.add_widget(doc)
        try:
            if instance._ui_builder is not None:
                instance._ui_builder.attach(doc)
            instance.on_mount(doc)
            instance._bind_decorated_events()
            doc.sync_bindings()
            doc.tag_update()
        except Exception:
            canvas.clear(destroy=True)
            instance._doc = None
            instance._ui_builder = None
            raise
        return instance

    @classmethod
    def register(cls):
        """Registers this Panel class with Blender and mounts its GPU canvas."""
        return register(cls)

    @classmethod
    def unregister(cls):
        """Unregisters this Panel class and releases its GPU resources."""
        return unregister(cls)

    @classmethod
    def instance(cls):
        """Returns the active registered Panel instance, or None."""
        return get_panel(cls)

    @classmethod
    def bpy_panel(cls):
        """Returns the generated bpy.types.Panel subclass for this Panel, or None."""
        entry = _REGISTERED_PANELS.get(cls)
        return entry["bpy_cls"] if entry else None


def _resolve_panel_space_region(cls):
    from .core.draw_utils import GpuDrawManager, SPACE_TYPE_TO_CLASS_NAME

    sp = str(getattr(cls, "space_type", "VIEW_3D") or "VIEW_3D").strip().upper()
    if sp not in SPACE_TYPE_TO_CLASS_NAME:
        supported = ", ".join(sorted(SPACE_TYPE_TO_CLASS_NAME.keys()))
        raise ValueError(f"Unsupported space_type {sp!r} on {cls.__name__}. Supported: {supported}")
    has_explicit_region = "region_type" in cls.__dict__
    if has_explicit_region and getattr(cls, "region_type", None):
        rg = str(cls.region_type).strip().upper()
    else:
        rg = GpuDrawManager.get_default_region_type(sp)
    return (sp, rg)


def _build_bpy_panel_class(cls: type, instance: Panel, canvas: GpuCanvas, bl_idname: str):
    panel_label = str(cls.label or cls.__name__)
    sp, rg = _resolve_panel_space_region(cls)
    holder = {"cls": cls, "instance": instance, "canvas": canvas}
    attrs = {
        "bl_label": panel_label,
        "bl_idname": bl_idname,
        "bl_space_type": sp,
        "bl_region_type": rg,
        "_blendcss_holder": holder,
        "canvas": canvas,
    }
    if rg != "WINDOW":
        attrs["bl_category"] = str(cls.category or cls.addon_id or "blendcss")
    if getattr(cls, "context", ""):
        attrs["bl_context"] = str(cls.context)
    elif sp == "PROPERTIES":
        attrs["bl_context"] = "scene"
    if getattr(cls, "parent_id", ""):
        attrs["bl_parent_id"] = str(cls.parent_id)
    if getattr(cls, "options", None):
        attrs["bl_options"] = set(cls.options)
    if getattr(cls, "order", None) is not None:
        attrs["bl_order"] = int(cls.order)

    if getattr(cls.poll, "__func__", cls.poll) is not getattr(Panel.poll, "__func__", Panel.poll):
        @classmethod
        def poll(_bpy_cls, context):
            target_cls = holder.get("cls")
            return bool(target_cls.poll(context)) if target_cls is not None else False

        attrs["poll"] = poll

    def draw(self, context):
        inst = holder.get("instance")
        cvs = holder.get("canvas")
        if inst is not None:
            try:
                inst._sync_immediate_draw(context)
                inst.on_sync(context)
                if inst._doc is not None:
                    inst._doc.sync_bindings()
            except Exception:
                traceback.print_exc()
        if cvs is not None:
            cvs.draw_placeholder(self.layout)

    attrs["draw"] = draw
    return type(bl_idname, (bpy.types.Panel,), attrs)


def _clear_bpy_panel_refs(bpy_cls):
    if bpy_cls is None:
        return
    holder = getattr(bpy_cls, "_blendcss_holder", None)
    if holder is not None:
        holder.clear()
    try:
        bpy_cls.canvas = None
    except Exception:
        pass


def _flatten_panel_classes(panel_classes):
    result = []
    for item in panel_classes:
        if isinstance(item, (list, tuple, set)):
            result.extend(_flatten_panel_classes(item))
        else:
            if not (isinstance(item, type) and issubclass(item, Panel)) or item is Panel:
                raise TypeError(f"Expected a blendcss.Panel subclass, got {item!r}")
            result.append(item)
    return result


def register(*panel_classes):
    """Registers one or more blendcss.Panel subclasses, sharing one GpuManager per addon_id."""
    classes = _flatten_panel_classes(panel_classes)
    registered_instances = []

    for cls in classes:
        if cls in _REGISTERED_PANELS:
            unregister(cls)

        addon_key = _sanitize_addon_key(getattr(cls, "addon_id", "blendcss"))
        created_mgr = addon_key not in _SHARED_MANAGERS
        if created_mgr:
            mgr = GpuManager(addon_id=addon_key)
            _SHARED_MANAGERS[addon_key] = {"manager": mgr, "panels": set()}
        else:
            mgr = _SHARED_MANAGERS[addon_key]["manager"]

        panel_label = str(cls.label or cls.__name__)
        bl_idname = _make_bpy_idname(cls)
        canvas = None
        instance = None
        bpy_cls = None

        try:
            sp, rg = _resolve_panel_space_region(cls)
            canvas = mgr.create_canvas(
                category="" if rg == "WINDOW" else str(cls.category or addon_key),
                panel_label=panel_label,
                panel_idname=bl_idname,
                min_height=float(getattr(cls, "min_height", 100.0)),
                space_type=sp,
                region_type=rg,
            )
            instance = cls.mount_to_canvas(canvas, manager=mgr)
            bpy_cls = _build_bpy_panel_class(cls, instance, canvas, bl_idname)
            instance._bpy_cls = bpy_cls

            bpy.utils.register_class(bpy_cls)

            _SHARED_MANAGERS[addon_key]["panels"].add(cls)
            if created_mgr:
                mgr.register()

            _REGISTERED_PANELS[cls] = {
                "instance": instance,
                "bpy_cls": bpy_cls,
                "canvas": canvas,
                "manager": mgr,
                "addon_key": addon_key,
            }
            registered_instances.append(instance)
        except Exception:
            if bpy_cls is not None:
                _clear_bpy_panel_refs(bpy_cls)
                try:
                    bpy.utils.unregister_class(bpy_cls)
                except Exception:
                    pass
            if instance is not None:
                try:
                    instance.on_destroy()
                except Exception:
                    pass
                if instance._ui_builder is not None:
                    instance._ui_builder.release()
                instance._doc = None
                instance._canvas = None
                instance._manager = None
                instance._bpy_cls = None
                instance._ui_builder = None
            if canvas is not None:
                try:
                    canvas.clear(destroy=True)
                except Exception:
                    pass
                mgr.remove_canvas(canvas)
            if created_mgr:
                try:
                    mgr.unregister()
                except Exception:
                    pass
                _SHARED_MANAGERS.pop(addon_key, None)
            raise

    return registered_instances[0] if len(registered_instances) == 1 else registered_instances


def unregister(*panel_classes):
    """Unregisters specified blendcss.Panel subclasses (or all registered panels when called with no args)."""
    if not panel_classes:
        classes = list(reversed(list(_REGISTERED_PANELS.keys())))
    else:
        classes = _flatten_panel_classes(panel_classes)

    for cls in classes:
        entry = _REGISTERED_PANELS.pop(cls, None)
        if not entry:
            continue

        instance = entry["instance"]
        bpy_cls = entry["bpy_cls"]
        canvas = entry["canvas"]
        mgr = entry["manager"]
        addon_key = entry["addon_key"]

        try:
            instance.on_destroy()
        except Exception:
            traceback.print_exc()

        try:
            canvas.clear(destroy=True)
        except Exception:
            traceback.print_exc()

        mgr.remove_canvas(canvas)
        if instance._ui_builder is not None:
            instance._ui_builder.release()
        instance._doc = None
        instance._canvas = None
        instance._manager = None
        instance._bpy_cls = None
        instance._ui_builder = None

        _clear_bpy_panel_refs(bpy_cls)
        try:
            bpy.utils.unregister_class(bpy_cls)
        except Exception:
            pass

        mgr_entry = _SHARED_MANAGERS.get(addon_key)
        if mgr_entry is not None:
            mgr_entry["panels"].discard(cls)
            if not mgr_entry["panels"]:
                try:
                    mgr.unregister()
                except Exception:
                    traceback.print_exc()
                _SHARED_MANAGERS.pop(addon_key, None)


def get_panel(panel_cls):
    """Returns the mounted Panel instance for a registered Panel subclass, or None."""
    entry = _REGISTERED_PANELS.get(panel_cls)
    return entry["instance"] if entry else None
