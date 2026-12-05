import ast
import contextlib
import inspect
import math
import operator
import weakref
from collections.abc import Mapping, MutableMapping

_MATH_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_MATH_CONSTS = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def safe_eval_math(expr: str, default: float = 0.0) -> float:
    """Evaluates mathematical expressions safely using Python's AST (e.g. '1.5 * 2 + 0.1')."""
    if not expr:
        return default
    clean = str(expr).strip()
    for u in ("mm", "cm", "km", "m", "deg", "rad", "px", "%", "°"):
        if clean.endswith(u):
            clean = clean[:-len(u)].strip()
            break
    try:
        node = ast.parse(clean, mode='eval').body

        def _eval(n):
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
                return float(n.value)
            elif isinstance(n, ast.Name) and n.id in _MATH_CONSTS:
                return float(_MATH_CONSTS[n.id])
            elif isinstance(n, ast.BinOp) and type(n.op) in _MATH_OPS:
                left = _eval(n.left)
                right = _eval(n.right)
                return _MATH_OPS[type(n.op)](left, right)
            elif isinstance(n, ast.UnaryOp) and type(n.op) in _MATH_OPS:
                return _MATH_OPS[type(n.op)](_eval(n.operand))
            raise ValueError(f"Unsupported syntax: {clean}")

        return float(_eval(node))
    except Exception:
        try:
            return float(clean)
        except Exception:
            return default


def _resolve_target(target):
    """Resolves a target object or callable provider, returning None on error."""
    try:
        return target() if callable(target) else target
    except Exception:
        return None


def _read_prop(target, prop_name: str, index: int = None, default=None):
    """Reads a property or mapping key (optionally indexed) from an object or dict."""
    obj = _resolve_target(target)
    if obj is None or prop_name is None:
        return default
    try:
        if isinstance(obj, Mapping):
            val = obj.get(prop_name, default)
        else:
            val = getattr(obj, prop_name, default)
        if val is None:
            return default
        if index is not None:
            val = val[index]
        return val if val is not None else default
    except Exception:
        return default


def _write_prop(target, prop_name: str, value, index: int = None) -> bool:
    """Writes a property or mapping key (optionally indexed) to an object or dict."""
    obj = _resolve_target(target)
    if obj is None or prop_name is None:
        return False
    try:
        if index is not None:
            seq = obj[prop_name] if isinstance(obj, Mapping) else getattr(obj, prop_name)
            seq[index] = value
        elif isinstance(obj, MutableMapping):
            obj[prop_name] = value
        else:
            setattr(obj, prop_name, value)
        return True
    except Exception:
        return False


class PropBinding:
    """Reactive numeric property binding linking a Blender RNA/object/dict value to a DOM element."""
    def __init__(
        self,
        element_id: str,
        target,
        prop_name: str,
        index: int = None,
        hit_id: str = None,
        unit: str = "",
        step: float = 0.01,
        min_val: float = None,
        max_val: float = None,
        precision: int = 2,
        is_rotation: bool = False,
        on_change=None,
        formatter=None,
    ):
        self.element_id = element_id
        self.target = target
        self.prop_name = prop_name
        self.index = index
        self.hit_id = hit_id if hit_id else element_id
        self.unit = unit
        self.step = step
        self.min_val = min_val
        self.max_val = max_val
        self.precision = precision
        self.is_rotation = is_rotation
        self.on_change = on_change
        self.formatter = formatter

        self._cached_val = None

    def get_target_obj(self):
        return _resolve_target(self.target)

    def get_value(self) -> float:
        val = _read_prop(self.target, self.prop_name, index=self.index, default=None)
        if val is None:
            return 0.0
        try:
            num = float(val)
            return math.degrees(num) if self.is_rotation else num
        except Exception:
            return 0.0

    def set_value(self, new_val: float) -> float:
        clamped = float(new_val)
        if self.min_val is not None:
            clamped = max(self.min_val, clamped)
        if self.max_val is not None:
            clamped = min(self.max_val, clamped)

        raw_val = math.radians(clamped) if self.is_rotation else clamped
        wrote = _write_prop(self.target, self.prop_name, raw_val, index=self.index)
        if wrote and self.on_change:
            self.on_change(clamped)
        return clamped

    def format_value(self, val: float) -> str:
        if val is None:
            return "-"
        if self.formatter is not None:
            return str(self.formatter(val))
        if self.unit:
            return f"{val:.{self.precision}f} {self.unit}"
        return f"{val:.{self.precision}f}"


class ToggleBinding:
    """Two-way boolean binding syncing a CSS class (e.g. switch/checkbox) with an object or dict."""
    def __init__(
        self,
        element_id: str,
        target,
        prop_name: str,
        active_class: str = "active",
        inactive_class: str = None,
        hit_id: str = None,
        on_change=None,
    ):
        self.element_id = element_id
        self.target = target
        self.prop_name = prop_name
        self.active_class = active_class
        self.inactive_class = inactive_class
        self.hit_id = hit_id if hit_id else element_id
        self.on_change = on_change
        self._cached_val = None

    def apply_to_doc(self, doc, val: bool):
        state = bool(val)
        if self.active_class:
            doc.set_class(self.element_id, self.active_class, state)
        if self.inactive_class:
            doc.set_class(self.element_id, self.inactive_class, not state)

    def _on_click(self, doc):
        cur = bool(_read_prop(self.target, self.prop_name, default=False))
        new_val = not cur
        if _write_prop(self.target, self.prop_name, new_val):
            self._cached_val = new_val
            self.apply_to_doc(doc, new_val)
            if self.on_change:
                self.on_change(new_val)

    def attach(self, doc):
        raw = _read_prop(self.target, self.prop_name, default=None)
        if raw is not None:
            cur = bool(raw)
            self._cached_val = cur
            self.apply_to_doc(doc, cur)
        doc.on(self.hit_id, "click", lambda _ev, d=doc: self._on_click(d))

    def sync(self, doc):
        raw = _read_prop(self.target, self.prop_name, default=None)
        if raw is None:
            return
        cur = bool(raw)
        if self._cached_val is None or cur != self._cached_val:
            self._cached_val = cur
            self.apply_to_doc(doc, cur)


class ChoiceBinding:
    """Two-way enum/tab/swatch selector binding syncing active CSS class across multiple DOM elements."""
    def __init__(
        self,
        items,
        target,
        prop_name: str,
        active_class: str = "active",
        on_change=None,
    ):
        if isinstance(items, Mapping):
            self.items = [(str(elem_id), val) for elem_id, val in items.items()]
        else:
            self.items = [(str(elem_id), val) for elem_id, val in items]
        self.target = target
        self.prop_name = prop_name
        self.active_class = active_class
        self.on_change = on_change
        self._cached_val = None

    def apply_to_doc(self, doc, val):
        if not self.active_class:
            return
        for elem_id, item_val in self.items:
            doc.set_class(elem_id, self.active_class, item_val == val)

    def _on_select(self, doc, val):
        if _write_prop(self.target, self.prop_name, val):
            self._cached_val = val
            self.apply_to_doc(doc, val)
            if self.on_change:
                self.on_change(val)

    def attach(self, doc):
        cur = _read_prop(self.target, self.prop_name, default=None)
        if cur is not None:
            self._cached_val = cur
            self.apply_to_doc(doc, cur)
        for elem_id, item_val in self.items:
            doc.on(elem_id, "click", (lambda v=item_val: lambda _ev, d=doc: self._on_select(d, v))())

    def sync(self, doc):
        cur = _read_prop(self.target, self.prop_name, default=None)
        if cur is None:
            return
        if cur != self._cached_val:
            self._cached_val = cur
            self.apply_to_doc(doc, cur)


class TextBinding:
    """One-way reactive text/HTML binding from an object, dict, or callable to a DOM element."""
    def __init__(
        self,
        element_id: str,
        target,
        prop_name: str = None,
        default: str = "",
        format_fn=None,
        as_html: bool = False,
    ):
        self.element_id = element_id
        self.target = target
        self.prop_name = prop_name
        self.default = default
        self.format_fn = format_fn
        self.as_html = bool(as_html)
        self._cached_text = None

    def _eval_text(self) -> str:
        if self.prop_name is None and callable(self.target):
            val = _resolve_target(self.target)
        else:
            val = _read_prop(self.target, self.prop_name, default=None)
        if val is None:
            return str(self.default)
        if self.format_fn is not None:
            return str(self.format_fn(val))
        return str(val)

    def attach(self, doc):
        self.sync(doc)

    def sync(self, doc):
        text = self._eval_text()
        if text != self._cached_text:
            self._cached_text = text
            if self.as_html:
                doc.set_html(self.element_id, text)
            else:
                doc.set_text(self.element_id, text)


def _invoke_hook(fn, arg):
    """Calls a hook with one argument only if its signature accepts a required positional parameter or *args."""
    try:
        sig = inspect.signature(fn)
        takes_arg = any(
            p.kind == inspect.Parameter.VAR_POSITIONAL
            or (
                p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                and p.default is inspect.Parameter.empty
            )
            for p in sig.parameters.values()
        )
        return fn(arg) if takes_arg else fn()
    except (ValueError, TypeError):
        return fn(arg)


def resolve_operator(op_ref) -> tuple:
    """Resolves `'mod.op'`, `'MOD_OT_op'`, or a `bpy.ops.*` callable into `(op_callable, idname_py)`."""
    import bpy

    if callable(op_ref) and hasattr(op_ref, "poll") and hasattr(op_ref, "idname_py"):
        return (op_ref, str(op_ref.idname_py()))

    if isinstance(op_ref, str):
        s = op_ref.strip()
        parts = None
        if "." in s:
            parts = s.split(".")
        elif "_OT_" in s:
            mod_part, op_part = s.split("_OT_", 1)
            parts = [mod_part.lower(), op_part]
        if parts is not None and len(parts) == 2 and parts[0].isidentifier() and parts[1].isidentifier():
            sub = getattr(bpy.ops, parts[0], None)
            if sub is not None:
                op = getattr(sub, parts[1], None)
                if op is not None:
                    return (op, f"{parts[0]}.{parts[1]}")

    return (None, str(op_ref or ""))


def get_operator_info(op_ref) -> dict:
    """Returns Blender RNA metadata (`idname`, `name`, `description`, `exists`) for an operator reference."""
    op, idname = resolve_operator(op_ref)
    if op is not None:
        try:
            rna = op.get_rna_type()
            return {
                "idname": idname,
                "name": getattr(rna, "name", "") or "",
                "description": getattr(rna, "description", "") or "",
                "exists": True,
            }
        except (KeyError, AttributeError, RuntimeError):
            pass
    return {
        "idname": idname,
        "name": "",
        "description": "",
        "exists": False,
    }


def _default_operator_label(op_ref) -> str:
    """Computes a human-readable fallback button label from RNA metadata or operator idname."""
    info = get_operator_info(op_ref)
    if info["name"]:
        return info["name"]
    raw_name = info["idname"].split(".")[-1] if "." in info["idname"] else info["idname"]
    return raw_name.replace("_", " ").title()


def _merge_operator_props(props=None, extra_kwargs=None):
    """Combines static/callable operator `props` dict with keyword arguments."""
    if not extra_kwargs:
        return props
    static = dict(extra_kwargs)
    if props is None:
        return static
    if callable(props):
        return lambda: {**static, **(res if isinstance((res := props()), Mapping) else {})}
    if isinstance(props, Mapping):
        return {**dict(props), **static}
    return static


def _find_area_override(space_type: str, prefer_current: bool = True) -> dict:
    """Finds `(window, area, WINDOW region)` context override matching `space_type`."""
    import bpy

    ctx = getattr(bpy, "context", None)
    if ctx is None:
        return {}
    cur_win = getattr(ctx, "window", None)
    space = str(space_type or "").strip().upper()

    if prefer_current:
        cur_area = getattr(ctx, "area", None)
        if cur_area is not None and (not space or getattr(cur_area, "type", "") == space):
            win_reg = next((r for r in getattr(cur_area, "regions", ()) if r.type == 'WINDOW'), None)
            if win_reg is not None:
                ov = {"area": cur_area, "region": win_reg}
                if cur_win is not None:
                    ov["window"] = cur_win
                return ov

    screen = getattr(ctx, "screen", None)
    if screen is not None:
        for area in getattr(screen, "areas", ()):
            if not space or getattr(area, "type", "") == space:
                win_reg = next((r for r in getattr(area, "regions", ()) if r.type == 'WINDOW'), None)
                if win_reg is not None:
                    ov = {"area": area, "region": win_reg}
                    if cur_win is not None:
                        ov["window"] = cur_win
                    return ov

    wm = getattr(ctx, "window_manager", None)
    if wm is not None:
        for win in getattr(wm, "windows", ()):
            scr = getattr(win, "screen", None)
            if scr is None:
                continue
            for area in getattr(scr, "areas", ()):
                if not space or getattr(area, "type", "") == space:
                    win_reg = next((r for r in getattr(area, "regions", ()) if r.type == 'WINDOW'), None)
                    if win_reg is not None:
                        ov = {"area": area, "region": win_reg}
                        if win is not None:
                            ov["window"] = win
                        return ov

    return {}


class OperatorBinding:
    """Binds a Blender operator to a DOM element with live `poll()` disabling and region context override."""

    def __init__(
        self,
        element_id: str,
        operator,
        *,
        props=None,
        exec_ctx: str = "INVOKE_DEFAULT",
        undo: bool = True,
        hit_id: str = None,
        event: str = "click",
        disabled_class: str = "is-disabled",
        sync_poll: bool = True,
        context_override="AUTO",
        on_done=None,
        on_error=None,
        default_space_type: str = "VIEW_3D",
    ):
        self.element_id = str(element_id)
        self.operator = operator
        self.props = props
        self.exec_ctx = exec_ctx
        self.undo = undo
        self.hit_id = str(hit_id) if hit_id else self.element_id
        self.event = str(event or "click")
        self.disabled_class = disabled_class
        self.sync_poll = bool(sync_poll)
        self.context_override = context_override
        self.on_done = on_done
        self.on_error = on_error
        self.default_space_type = str(default_space_type or "VIEW_3D")

        self._cached_enabled = None
        self._last_result = None
        self._last_error = None

    def resolve(self) -> tuple:
        return resolve_operator(self.operator)

    def _eval_props(self, extra_props=None) -> dict:
        raw = self.props() if callable(self.props) else self.props
        out = dict(raw) if isinstance(raw, Mapping) else {}
        if extra_props:
            out.update(extra_props)
        return out

    def _get_override_cm(self):
        import bpy

        spec = self.context_override() if callable(self.context_override) else self.context_override
        if spec is None or spec is False:
            return contextlib.nullcontext()
        ctx = getattr(bpy, "context", None)
        if ctx is None:
            return contextlib.nullcontext()
        if isinstance(spec, Mapping):
            return ctx.temp_override(**dict(spec))
        if isinstance(spec, str):
            s = spec.strip().upper()
            if s in ("", "AUTO"):
                ov = _find_area_override(self.default_space_type, prefer_current=True)
            else:
                cur_type = getattr(getattr(ctx, "area", None), "type", "")
                ov = _find_area_override(s, prefer_current=(s == cur_type))
            return ctx.temp_override(**ov) if ov else contextlib.nullcontext()
        return contextlib.nullcontext()

    def poll(self) -> bool:
        """Evaluates `op.poll()` under the configured context override."""
        op, _ = self.resolve()
        if op is None:
            return False
        try:
            with self._get_override_cm():
                return bool(op.poll())
        except Exception:
            return False

    @property
    def enabled(self) -> bool:
        return self.poll()

    def apply_to_doc(self, doc, enabled: bool):
        if self.disabled_class:
            doc.set_class(self.element_id, self.disabled_class, not bool(enabled))

    def invoke(self, doc=None, **extra_props):
        """Runs `poll()` (when `sync_poll=True`) and executes the operator under `context_override`."""
        import bpy

        op, idname = self.resolve()
        if op is None:
            exc = LookupError(f"Operator '{idname}' could not be resolved")
            self._last_error = exc
            self._last_result = None
            if doc is not None and self.sync_poll:
                self._cached_enabled = False
                self.apply_to_doc(doc, False)
            if self.on_error is not None:
                _invoke_hook(self.on_error, exc)
            else:
                print(f"[blendcss] Operator '{idname}' failed: {exc}")
            return None

        try:
            call_props = self._eval_props(extra_props)
            poll_blocked = False
            result = None
            with self._get_override_cm():
                if self.sync_poll:
                    try:
                        can_run = bool(op.poll())
                    except (AttributeError, KeyError):
                        can_run = False
                    if not can_run:
                        poll_blocked = True
                if not poll_blocked:
                    is_bg = bool(getattr(getattr(bpy, "app", None), "background", False))
                    if self.exec_ctx is not None:
                        if self.undo is not None and not (bool(self.undo) and is_bg):
                            result = op(str(self.exec_ctx), bool(self.undo), **call_props)
                        else:
                            result = op(str(self.exec_ctx), **call_props)
                    else:
                        result = op(**call_props)

            if poll_blocked:
                if doc is not None:
                    self._cached_enabled = False
                    self.apply_to_doc(doc, False)
                return None

            self._last_result = result
            self._last_error = None
            if doc is not None and isinstance(result, set) and (result & {'RUNNING_MODAL', 'INTERFACE'}):
                doc.restore_cursor()
            if self.on_done is not None:
                _invoke_hook(self.on_done, result)
            if doc is not None:
                doc.sync_bindings()
                doc.tag_update()
            return result
        except Exception as exc:
            self._last_error = exc
            self._last_result = None
            if doc is not None and self.sync_poll:
                enabled_now = self.poll()
                self._cached_enabled = enabled_now
                self.apply_to_doc(doc, enabled_now)
            if self.on_error is not None:
                _invoke_hook(self.on_error, exc)
            else:
                print(f"[blendcss] Operator '{idname}' failed: {exc}")
            return None

    def attach(self, doc):
        if self.sync_poll:
            enabled = self.poll()
            self._cached_enabled = enabled
            self.apply_to_doc(doc, enabled)
        doc_ref = weakref.ref(doc)

        def _on_trigger(_ev):
            self.invoke(doc_ref())

        doc.on(self.hit_id, self.event, _on_trigger)

    def sync(self, doc):
        if not self.sync_poll:
            return
        enabled = self.poll()
        if self._cached_enabled is None or enabled != self._cached_enabled:
            self._cached_enabled = enabled
            self.apply_to_doc(doc, enabled)


class TextInputBinding:
    """Two-way editable single-line or multiline text input binding for Blender RNA/dict/object properties."""

    def __init__(
        self,
        element_id: str,
        target,
        prop_name: str,
        *,
        hit_id: str = None,
        multiline: bool = False,
        placeholder: str = "",
        max_length: int = None,
        read_only: bool = False,
        on_change=None,
        on_commit=None,
    ):
        self.element_id = str(element_id)
        self.target = target
        self.prop_name = prop_name
        self.hit_id = str(hit_id) if hit_id else self.element_id
        self.multiline = bool(multiline)
        self.placeholder = str(placeholder or "")
        self.max_length = int(max_length) if max_length is not None else None
        self.read_only = bool(read_only)
        self.on_change = on_change
        self.on_commit = on_commit
        self._cached_val = None

    def get_value(self) -> str:
        val = _read_prop(self.target, self.prop_name, default="")
        return "" if val is None else str(val)

    def set_value(self, new_val: str, fire_commit: bool = False) -> str:
        text = "" if new_val is None else str(new_val)
        if not self.multiline:
            text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        else:
            text = text.replace("\r\n", "\n").replace("\r", "\n")
        if self.max_length is not None and len(text) > self.max_length:
            text = text[: self.max_length]
        if not self.read_only:
            wrote = _write_prop(self.target, self.prop_name, text)
            if wrote and self.on_change is not None:
                _invoke_hook(self.on_change, text)
            if wrote and fire_commit and self.on_commit is not None:
                _invoke_hook(self.on_commit, text)
        return text


def _normalize_dropdown_items(items) -> list:
    """Normalizes dropdown options into a list of `(value, label, icon)` tuples."""
    out = []
    if isinstance(items, Mapping):
        for val, label in items.items():
            out.append((val, str(label), None))
        return out
    for item in items:
        if isinstance(item, (tuple, list)):
            if len(item) >= 3:
                out.append((item[0], str(item[1]), item[2]))
            elif len(item) == 2:
                out.append((item[0], str(item[1]), None))
            elif len(item) == 1:
                out.append((item[0], str(item[0]), None))
        else:
            out.append((item, str(item), None))
    return out


class DropdownBinding:
    """Two-way dropdown/select menu binding syncing a selected value with an object, dict, or Blender enum."""

    def __init__(
        self,
        element_id: str,
        items,
        target,
        prop_name: str,
        *,
        value_el_id: str = None,
        placeholder: str = "Select...",
        searchable: bool = False,
        max_visible: int = 8,
        on_change=None,
    ):
        self.element_id = str(element_id)
        self.value_el_id = str(value_el_id) if value_el_id else self.element_id
        self.items = _normalize_dropdown_items(items)
        self.target = target
        self.prop_name = prop_name
        self.placeholder = str(placeholder or "Select...")
        self.searchable = bool(searchable)
        self.max_visible = max(2, int(max_visible))
        self.on_change = on_change
        self._cached_val = None

    def get_value(self):
        return _read_prop(self.target, self.prop_name, default=None)

    def set_value(self, new_val):
        wrote = _write_prop(self.target, self.prop_name, new_val)
        if wrote or self.target is None:
            self._cached_val = new_val
            if self.on_change is not None:
                _invoke_hook(self.on_change, new_val)
        return new_val

    def get_display_label(self, val=None) -> str:
        cur = self.get_value() if val is None else val
        for item_val, item_label, _icon in self.items:
            if item_val == cur:
                return item_label
        if cur is not None and str(cur) != "":
            return str(cur)
        return self.placeholder

    def sync(self, doc):
        cur = self.get_value()
        if cur != self._cached_val:
            self._cached_val = cur
            doc.set_text(self.value_el_id, self.get_display_label(cur))

