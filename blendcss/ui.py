import html as _html_mod
import inspect
from collections.abc import Mapping

from .widgets.binding import _read_prop, _write_prop, _default_operator_label, _merge_operator_props
from .widgets.icons import svg_icon
from .widgets.specialty import DEFAULT_ACCORDION_STORE

_UNSET = object()
_VOID_TAGS = frozenset({"img", "br", "hr", "input"})


DEFAULT_UI_CSS = """
.bl-row {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 6px;
}

.bl-col {
    display: flex;
    flex-direction: column;
    gap: 6px;
}

.bl-card {
    display: flex;
    flex-direction: column;
    gap: 6px;
    width: 100%;
    padding: 8px;
    margin-bottom: 6px;
    border-radius: var(--bl-radius-panel);
    background-color: var(--bl-bg-card);
    background: linear-gradient(180deg, var(--bl-bg-card-top) 0%, var(--bl-bg-card-bottom) 100%);
    border: 1px var(--bl-border-subtle);
    box-sizing: border-box;
}

.bl-card-header {
    display: flex;
    flex-direction: column;
    gap: 2px;
    margin-bottom: 2px;
}

.bl-card-title {
    font-size: 12px;
    font-weight: 700;
    color: var(--bl-text-title);
}

.bl-card-subtitle {
    font-size: 10px;
    color: var(--bl-text-muted);
}

.bl-section {
    display: flex;
    flex-direction: column;
    gap: 6px;
    width: 100%;
    margin-bottom: 6px;
    box-sizing: border-box;
}

.bl-section-title {
    font-size: 10px;
    font-weight: 700;
    color: var(--bl-text-muted);
}

.bl-heading {
    display: block;
    font-weight: 700;
    color: var(--bl-text-title);
    margin: 2px 0px;
}

.bl-h1 { font-size: 15px; }
.bl-h2 { font-size: 13px; }
.bl-h3 { font-size: 11px; }

.bl-divider {
    display: block;
    width: 100%;
    height: 1px;
    background-color: var(--bl-border-subtle);
    margin: 4px 0px;
}

.bl-btn {
    display: block;
    padding: 6px 10px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-button);
    border: 1px var(--bl-border-subtle);
    color: var(--bl-text-widget);
    font-size: 11px;
    font-weight: 600;
    text-align: center;
    cursor: default;
    box-sizing: border-box;
}

.bl-btn-flex {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: center;
    gap: 5px;
}

.bl-btn:hover {
    background-color: var(--bl-bg-button-hover);
    color: var(--bl-text-title);
}

.bl-btn-primary {
    background-color: var(--bl-accent);
    background: linear-gradient(135deg, var(--bl-accent-hover) 0%, var(--bl-accent) 100%);
    color: var(--bl-accent-text);
    border: 1px var(--bl-accent);
}

.bl-btn-primary:hover {
    background-color: var(--bl-accent-hover);
    color: var(--bl-accent-text);
}

.bl-btn-ghost {
    background-color: var(--bl-bg-sub);
    color: var(--bl-text);
}

.bl-btn-danger {
    background-color: var(--bl-error);
    color: #ffffff;
    border: 1px var(--bl-error);
}

.bl-btn-icon {
    image-color: var(--bl-text-widget);
}

.bl-btn-primary .bl-btn-icon,
.bl-btn-danger .bl-btn-icon {
    image-color: var(--bl-accent-text);
}

.bl-badge {
    display: inline-block;
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 9px;
    font-weight: 700;
    background-color: var(--bl-bg-sub);
    color: var(--bl-text-muted);
}

.bl-badge-accent { background-color: var(--bl-accent); color: var(--bl-accent-text); }
.bl-badge-success { background-color: var(--bl-success); color: #ffffff; }
.bl-badge-warning { background-color: var(--bl-warning); color: #ffffff; }
.bl-badge-error { background-color: var(--bl-error); color: #ffffff; }

.bl-progress {
    display: flex;
    flex-direction: row;
    width: 100%;
    height: 6px;
    border-radius: 3px;
    background-color: var(--bl-bg-inset);
    overflow: hidden;
    box-sizing: border-box;
}

.bl-progress-fill {
    display: block;
    height: 100%;
    border-radius: 3px;
    background-color: var(--bl-progress);
}

.bl-num-row {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    box-sizing: border-box;
}

.bl-num-label {
    font-size: 11px;
    color: var(--bl-text);
}

.bl-num-box {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: flex-end;
    min-width: 64px;
    padding: 4px 8px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-inset);
    border: 1px var(--bl-border-subtle);
    cursor: ew-resize;
    box-sizing: border-box;
}

.bl-num-box:hover {
    background-color: var(--bl-bg-inset-focus);
}

.bl-num-val {
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: var(--bl-text-title);
}

.bl-toggle-row {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    box-sizing: border-box;
}

.bl-toggle-info {
    display: flex;
    flex-direction: column;
    gap: 1px;
}

.bl-toggle-label {
    font-size: 11px;
    color: var(--bl-text);
}

.bl-toggle-sub {
    font-size: 9px;
    color: var(--bl-text-muted);
}

.bl-switch {
    width: 32px;
    height: 18px;
    padding: 2px;
    border-radius: 9px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: flex-start;
    cursor: default;
    box-sizing: border-box;
}

.bl-switch.is-on {
    background-color: var(--bl-accent);
    background: linear-gradient(90deg, var(--bl-accent) 0%, var(--bl-accent-hover) 100%);
    border: 1px var(--bl-accent);
    justify-content: flex-end;
}

.bl-switch-thumb {
    width: 12px;
    height: 12px;
    border-radius: 6px;
    background-color: #ffffff;
}

.bl-tabs {
    display: flex;
    flex-direction: row;
    gap: 4px;
    width: 100%;
    padding: 3px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    box-sizing: border-box;
}

.bl-tab {
    flex: 1;
    padding: 4px 6px;
    border-radius: 4px;
    font-size: 10px;
    font-weight: 600;
    text-align: center;
    color: var(--bl-text-muted);
    background-color: var(--bl-bg-tab);
    cursor: default;
    box-sizing: border-box;
}

.bl-tab:hover {
    color: var(--bl-text-title);
}

.bl-tab.is-active {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}

.bl-choice-group {
    display: flex;
    flex-direction: row;
    flex-wrap: wrap;
    gap: 4px;
    width: 100%;
    box-sizing: border-box;
}

.bl-choice-item {
    padding: 4px 8px;
    border-radius: var(--bl-radius);
    font-size: 10px;
    font-weight: 600;
    color: var(--bl-text);
    background-color: var(--bl-bg-button);
    border: 1px var(--bl-border-subtle);
    cursor: default;
    box-sizing: border-box;
}

.bl-choice-item:hover {
    background-color: var(--bl-bg-button-hover);
}

.bl-choice-item.is-active {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
    border: 1px var(--bl-accent);
}

.bl-icon {
    image-color: var(--bl-text);
}

.is-disabled {
    opacity: 0.45;
    cursor: not-allowed;
}

/* Text Inputs & Multiline Textareas */
.bl-input-col {
    display: flex;
    flex-direction: column;
    gap: 4px;
    width: 100%;
    box-sizing: border-box;
}

.bl-input-label {
    font-size: 11px;
    color: var(--bl-text);
}

.bl-input-box {
    display: block;
    width: 100%;
    min-height: 24px;
    padding: 4px 8px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-inset);
    border: 1px var(--bl-border-subtle);
    color: var(--bl-text-title);
    font-size: 11px;
    cursor: text;
    box-sizing: border-box;
    overflow: hidden;
}

.bl-input-box:hover {
    background-color: var(--bl-bg-inset-focus);
}

.bl-input-box.is-focused {
    border: 1px var(--bl-accent);
    background-color: var(--bl-bg-inset-focus);
}

.bl-textarea-box {
    min-height: 62px;
    line-height: 15px;
    padding: 6px 8px;
    overflow-y: auto;
    white-space: pre-wrap;
}

.bl-input-placeholder {
    color: var(--bl-text-muted);
}

.bl-caret {
    color: var(--bl-accent);
    font-weight: 700;
}

.bl-caret-off {
    color: transparent;
}

.bl-text-sel {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}

/* Dropdown / Select Trigger */
.bl-dropdown-row {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    width: 100%;
    box-sizing: border-box;
}

.bl-dropdown-trigger {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    flex: 1;
    min-width: 90px;
    padding: 5px 8px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-button);
    border: 1px var(--bl-border-subtle);
    color: var(--bl-text-widget);
    font-size: 11px;
    cursor: pointer;
    box-sizing: border-box;
}

.bl-dropdown-trigger:hover {
    background-color: var(--bl-bg-button-hover);
    color: var(--bl-text-title);
}

.bl-dropdown-trigger.is-open {
    border: 1px var(--bl-accent);
}

.bl-dropdown-val {
    font-size: 11px;
    color: var(--bl-text-title);
}

/* Collapsible Accordion */
.bl-accordion {
    display: flex;
    flex-direction: column;
    width: 100%;
    border-radius: var(--bl-radius-panel);
    background-color: var(--bl-bg-card);
    border: 1px var(--bl-border-subtle);
    margin-bottom: 6px;
    box-sizing: border-box;
    overflow: hidden;
}

.bl-accordion-header {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    width: 100%;
    padding: 7px 9px;
    background-color: var(--bl-bg-sub);
    cursor: pointer;
    box-sizing: border-box;
}

.bl-accordion-header:hover {
    background-color: var(--bl-bg-button-hover);
}

.bl-accordion-left {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 6px;
}

.bl-accordion-title {
    font-size: 11px;
    font-weight: 700;
    color: var(--bl-text-title);
}

.bl-accordion-body {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 8px;
    width: 100%;
    box-sizing: border-box;
}

/* Color Picker, Curve Editor, Color Ramp */
.bl-specialty-wrap {
    display: flex;
    flex-direction: column;
    gap: 6px;
    width: 100%;
    box-sizing: border-box;
}

.bl-specialty-hdr {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    width: 100%;
    box-sizing: border-box;
}

.bl-color-swatch {
    width: 24px;
    height: 16px;
    border-radius: 3px;
    border: 1px var(--bl-border-subtle);
    cursor: pointer;
    box-sizing: border-box;
}

.bl-color-hex {
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 10px;
    color: var(--bl-text-muted);
}

.bl-gpu-slot {
    display: block;
    width: 100%;
    box-sizing: border-box;
    cursor: crosshair;
}

.bl-mini-btn {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: center;
    padding: 3px 6px;
    border-radius: 4px;
    font-size: 9px;
    font-weight: 600;
    background-color: var(--bl-bg-button);
    border: 1px var(--bl-border-subtle);
    color: var(--bl-text-widget);
    cursor: pointer;
    box-sizing: border-box;
}

.bl-mini-btn:hover {
    background-color: var(--bl-bg-button-hover);
    color: var(--bl-text-title);
}

.bl-mini-btn.is-active {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
    border: 1px var(--bl-accent);
}

/* Drag-and-Drop Reorder List */
.bl-reorder-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    width: 100%;
    box-sizing: border-box;
}

.bl-reorder-item {
    display: flex;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    width: 100%;
    padding: 5px 8px;
    border-radius: var(--bl-radius);
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    cursor: grab;
    box-sizing: border-box;
}

.bl-reorder-item:hover {
    background-color: var(--bl-bg-button-hover);
}

.bl-reorder-item.is-selected {
    border: 1px var(--bl-accent);
    background-color: var(--bl-bg-button);
}

.bl-reorder-item-left {
    display: flex;
    flex-direction: row;
    align-items: center;
    gap: 6px;
}

.bl-reorder-label {
    font-size: 11px;
    color: var(--bl-text-title);
}
"""


def _merge_classes(*parts) -> str:
    tokens = []
    seen = set()
    for part in parts:
        if not part:
            continue
        if isinstance(part, str):
            items = part.split()
        else:
            items = []
            for sub in part:
                if sub:
                    items.extend(str(sub).split())
        for tok in items:
            if tok and tok not in seen:
                seen.add(tok)
                tokens.append(tok)
    return " ".join(tokens)


def _format_style(style, **extra) -> str:
    chunks = []
    if isinstance(style, Mapping):
        for k, v in style.items():
            if v is not None:
                prop = str(k).strip().replace("_", "-")
                chunks.append(f"{prop}: {str(v).strip()};")
    elif isinstance(style, str) and style.strip():
        s = style.strip()
        if not s.endswith(";"):
            s += ";"
        chunks.append(s)

    for k, v in extra.items():
        if v is not None:
            prop = str(k).strip().replace("_", "-")
            chunks.append(f"{prop}: {str(v).strip()};")
    return " ".join(chunks)


def _normalize_attr_name(key: str) -> str:
    clean = str(key).strip()
    if clean.endswith("_"):
        clean = clean[:-1]
    if clean.startswith(("data_", "aria_")):
        clean = clean.replace("_", "-")
    return clean


def _unpack_bind(bind, target=None, prop=None, index=None):
    if bind is not None:
        if isinstance(bind, (tuple, list)):
            b_target = bind[0] if len(bind) >= 1 else target
            b_prop = bind[1] if len(bind) >= 2 else prop
            b_index = bind[2] if len(bind) >= 3 else index
            return b_target, b_prop, b_index
        if callable(bind):
            return bind, prop, index
        raise TypeError(f"`bind` must be (target, prop[, index]) or a callable, got {bind!r}")
    return target, prop, index


def _normalize_choice_items(items) -> list:
    if isinstance(items, Mapping):
        return [(val, str(lbl)) for val, lbl in items.items()]
    out = []
    for entry in items:
        if isinstance(entry, (tuple, list)) and len(entry) >= 2:
            out.append((entry[0], str(entry[1])))
        else:
            out.append((entry, str(entry)))
    return out


class ElementHandle:
    """Live runtime proxy for a mounted DOM element identified by id."""

    def __init__(self, doc, elem_id: str):
        self._doc = doc
        self.id = str(elem_id)

    @property
    def doc(self):
        return self._doc

    @property
    def rml_element(self):
        return self._doc.get_element_by_id(self.id) if self._doc else None

    @property
    def exists(self) -> bool:
        return self.rml_element is not None

    @property
    def text(self) -> str:
        return self._doc.get_text(self.id, "") if self._doc else ""

    @text.setter
    def text(self, value):
        if self._doc:
            self._doc.set_text(self.id, value)

    @property
    def html(self) -> str:
        return self._doc.get_html(self.id, "") if self._doc else ""

    @html.setter
    def html(self, value):
        if self._doc:
            self._doc.set_html(self.id, value)

    @property
    def visible(self) -> bool:
        if not self._doc:
            return False
        el = self.rml_element
        if el is None:
            return False
        if self._doc.is_class_set(self.id, "bl-hidden"):
            return False
        return (el.get_property("display") or "").strip().lower() != "none"

    @visible.setter
    def visible(self, value: bool):
        if self._doc:
            self._doc.set_visible(self.id, bool(value))

    @property
    def width(self) -> float:
        el = self.rml_element
        return float(el.get_offset_width()) if el else 0.0

    @property
    def height(self) -> float:
        el = self.rml_element
        return float(el.get_offset_height()) if el else 0.0

    @property
    def left(self) -> float:
        el = self.rml_element
        return float(el.get_absolute_left()) if el else 0.0

    @property
    def top(self) -> float:
        el = self.rml_element
        return float(el.get_absolute_top()) if el else 0.0

    def show(self, display: str = None):
        if self._doc:
            self._doc.show(self.id, display=display)
        return self

    def hide(self):
        if self._doc:
            self._doc.hide(self.id)
        return self

    def style(self, prop=None, value=None, **styles):
        if self._doc:
            self._doc.set_style(self.id, prop=prop, value=value, **styles)
        return self

    def attr(self, name: str, value=_UNSET):
        clean_name = _normalize_attr_name(name)
        if value is _UNSET:
            return self._doc.get_attr(self.id, clean_name, "") if self._doc else ""
        if self._doc:
            self._doc.set_attr(self.id, clean_name, value)
        return self

    def add_class(self, *names):
        if self._doc:
            for item in names:
                for cls_name in str(item).split():
                    self._doc.add_class(self.id, cls_name)
        return self

    def remove_class(self, *names):
        if self._doc:
            for item in names:
                for cls_name in str(item).split():
                    self._doc.remove_class(self.id, cls_name)
        return self

    def set_class(self, class_name: str, activate: bool):
        if self._doc:
            self._doc.set_class(self.id, class_name, bool(activate))
        return self

    def toggle_class(self, class_name: str) -> bool:
        return self._doc.toggle_class(self.id, class_name) if self._doc else False

    def has_class(self, class_name: str) -> bool:
        return self._doc.is_class_set(self.id, class_name) if self._doc else False

    def on(self, event_type: str, callback):
        if self._doc:
            self._doc.on(self.id, event_type, callback)
        return self

    def bind_operator(
        self,
        operator,
        *,
        props=None,
        exec_ctx: str = "INVOKE_DEFAULT",
        undo: bool = True,
        event: str = "click",
        disabled_class: str = "is-disabled",
        sync_poll: bool = True,
        context_override="AUTO",
        on_done=None,
        on_error=None,
        **op_kwargs,
    ):
        """Binds a Blender operator to this mounted DOM element."""
        if self._doc is not None:
            self._doc.bind_operator(
                self.id,
                operator,
                props=_merge_operator_props(props, op_kwargs),
                exec_ctx=exec_ctx,
                undo=undo,
                event=event,
                disabled_class=disabled_class,
                sync_poll=sync_poll,
                context_override=context_override,
                on_done=on_done,
                on_error=on_error,
            )
        return self


class RawNode:
    """Emits raw HTML/RML markup verbatim inside a built tree."""

    def __init__(self, html_str: str):
        self.html = "" if html_str is None else str(html_str)

    def render_html(self) -> str:
        return self.html


class _ContainerMixin:
    """Shared container builder methods supporting both `with` blocks and `container.child()` calls."""

    def _get_builder(self) -> "UIBuilder":
        raise NotImplementedError

    def _target_parent(self) -> "UINode":
        raise NotImplementedError

    def _create_node(
        self,
        tag: str,
        text: str = None,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        extra_styles: dict = None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        attrs: dict = None,
        node_cls=None,
        raw_inner: bool = False,
        renderer=None,
    ):
        builder = self._get_builder()
        parent = self._target_parent()
        elem_id = str(id) if id else builder._next_id()
        merged_cls = _merge_classes(cls)
        style_str = _format_style(style, **(extra_styles or {}))
        clean_attrs = {}
        if attrs:
            for k, v in attrs.items():
                if v is not None:
                    clean_attrs[_normalize_attr_name(k)] = str(v)

        klass = node_cls if node_cls is not None else UINode
        node = klass(
            builder=builder,
            tag=tag,
            elem_id=elem_id,
            cls=merged_cls,
            style_str=style_str,
            attrs=clean_attrs,
            text=text,
            raw_inner=raw_inner,
            renderer=renderer,
        )
        parent.children.append(node)
        builder._all_nodes.append(node)

        if not visible:
            builder._pending_hidden.append(elem_id)
        if on_click is not None:
            builder._pending_events.append((elem_id, "click", on_click))
        if on:
            for ev_type, cb in on.items():
                if cb is not None:
                    builder._pending_events.append((elem_id, str(ev_type), cb))

        return node

    def el(
        self,
        tag: str,
        text: str = None,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Creates an arbitrary HTML element (e.g. `ui.el('section', cls='box')`)."""
        return self._create_node(
            tag=tag,
            text=text,
            id=id,
            cls=cls,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=attrs,
        )

    def div(
        self,
        text: str = None,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        return self.el(
            "div",
            text=text,
            id=id,
            cls=cls,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            **attrs,
        )

    def span(
        self,
        text: str = None,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        return self.el(
            "span",
            text=text,
            id=id,
            cls=cls,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            **attrs,
        )

    def _flex(
        self,
        base_cls: str,
        *,
        id: str = None,
        cls: str = "",
        gap=None,
        align: str = None,
        justify: str = None,
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        gap_str = f"{gap}px" if isinstance(gap, (int, float)) else gap
        extra_style = _format_style(
            style,
            gap=gap_str,
            align_items=align,
            justify_content=justify,
        )
        return self._create_node(
            "div",
            id=id,
            cls=_merge_classes(base_cls, cls),
            style=extra_style or None,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=attrs,
        )

    def row(
        self,
        *,
        id: str = None,
        cls: str = "",
        gap=None,
        align: str = None,
        justify: str = None,
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Horizontal flex container (`.bl-row`)."""
        return self._flex(
            "bl-row",
            id=id,
            cls=cls,
            gap=gap,
            align=align,
            justify=justify,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            **attrs,
        )

    def col(
        self,
        *,
        id: str = None,
        cls: str = "",
        gap=None,
        align: str = None,
        justify: str = None,
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Vertical flex container (`.bl-col`)."""
        return self._flex(
            "bl-col",
            id=id,
            cls=cls,
            gap=gap,
            align=align,
            justify=justify,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            **attrs,
        )

    def label(
        self,
        content: str = "",
        *,
        bind=None,
        target=None,
        prop: str = None,
        default: str = "",
        format_fn=None,
        as_html: bool = False,
        tag: str = "span",
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Static or reactive text/HTML label element."""
        b_target, b_prop, _ = _unpack_bind(bind, target=target, prop=prop)
        init_content = default if (b_target is not None and content == "") else content
        node = self._create_node(
            tag=tag,
            text=init_content,
            id=id,
            cls=cls,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=attrs,
            raw_inner=bool(as_html),
        )
        if b_target is not None:
            self._get_builder()._pending_bindings.append(
                ("text", (node.id, b_target, b_prop, default, format_fn, as_html), node)
            )
        return node

    def heading(
        self,
        content: str = "",
        *,
        level: int = 2,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Section heading (`.bl-heading.bl-h{level}`)."""
        lvl = max(1, min(3, int(level)))
        return self.el(
            "div",
            text=content,
            id=id,
            cls=_merge_classes("bl-heading", f"bl-h{lvl}", cls),
            style=style,
            visible=visible,
            **attrs,
        )

    def button(
        self,
        label: str = "",
        *,
        icon: str = None,
        icon_size: float = 14,
        variant: str = "",
        on_click=None,
        on: dict = None,
        operator=None,
        op_props=None,
        exec_ctx: str = "INVOKE_DEFAULT",
        undo: bool = True,
        disabled_class: str = "is-disabled",
        sync_poll: bool = True,
        context_override="AUTO",
        on_done=None,
        on_error=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Interactive `<button>` with optional SVG icon, CSS variant (`primary`, `ghost`, `danger`), and operator binding."""
        var_cls = f"bl-btn-{variant}" if variant else ""
        flex_cls = "bl-btn-flex" if icon else ""
        btn = self._create_node(
            "button",
            text=None if icon else label,
            id=id,
            cls=_merge_classes("bl-btn", flex_cls, var_cls, cls),
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=attrs,
        )
        if icon:
            btn.icon(icon, size=icon_size, cls="bl-btn-icon")
            if label:
                btn.span(label)
        if operator is not None:
            btn.bind_operator(
                operator,
                props=op_props,
                exec_ctx=exec_ctx,
                undo=undo,
                disabled_class=disabled_class,
                sync_poll=sync_poll,
                context_override=context_override,
                on_done=on_done,
                on_error=on_error,
            )
        return btn

    def operator(
        self,
        operator,
        label: str = None,
        *,
        icon: str = None,
        icon_size: float = 14,
        variant: str = "",
        props=None,
        exec_ctx: str = "INVOKE_DEFAULT",
        undo: bool = True,
        event: str = "click",
        disabled_class: str = "is-disabled",
        sync_poll: bool = True,
        context_override="AUTO",
        on_done=None,
        on_error=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        attrs: dict = None,
        **op_kwargs,
    ) -> "OperatorNode":
        """Button bound directly to a Blender operator with automatic RNA label, `poll()` disabling, and `op_kwargs`."""
        btn_label = _default_operator_label(operator) if label is None else label
        var_cls = f"bl-btn-{variant}" if variant else ""
        flex_cls = "bl-btn-flex" if icon else ""
        btn = self._create_node(
            "button",
            text=None if icon else btn_label,
            id=id,
            cls=_merge_classes("bl-btn", flex_cls, var_cls, cls),
            style=style,
            visible=visible,
            attrs=attrs,
            node_cls=OperatorNode,
        )
        if icon:
            btn.icon(icon, size=icon_size, cls="bl-btn-icon")
            if btn_label:
                btn.span(btn_label)
        btn.bind_operator(
            operator,
            props=props,
            exec_ctx=exec_ctx,
            undo=undo,
            event=event,
            disabled_class=disabled_class,
            sync_poll=sync_poll,
            context_override=context_override,
            on_done=on_done,
            on_error=on_error,
            **op_kwargs,
        )
        return btn

    def img(
        self,
        src: str,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Image element (`<img src="..."/>`, supports local paths and `blendcss://` live images)."""
        merged_attrs = dict(attrs)
        merged_attrs["src"] = src
        return self._create_node(
            "img",
            id=id,
            cls=cls,
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=merged_attrs,
        )

    def icon(
        self,
        name: str,
        *,
        size: float = 16,
        color: str = None,
        stroke_width: float = None,
        tintable: bool = True,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Inline vector `<svg>` icon via `blendcss.svg_icon`, returning a live node handle."""
        merged_cls = _merge_classes("bl-icon", cls)
        style_str = _format_style(style)
        extra_attrs = {}
        for k, v in attrs.items():
            if v is not None:
                extra_attrs[_normalize_attr_name(k)] = str(v)

        def _render_svg(node_obj):
            markup = svg_icon(
                name,
                size=size,
                color=color,
                stroke_width=stroke_width,
                tintable=tintable,
                elem_id=node_obj.id,
                css_class=node_obj._cls,
                style=node_obj._style_str,
            )
            if node_obj._attrs:
                serialized = " ".join(
                    f'{k}="{_html_mod.escape(v, quote=True)}"' for k, v in node_obj._attrs.items()
                )
                gt_idx = markup.find(">")
                if gt_idx != -1:
                    markup = markup[:gt_idx] + " " + serialized + markup[gt_idx:]
            return markup

        return self._create_node(
            "svg",
            id=id,
            cls=merged_cls,
            style=style_str or None,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=extra_attrs,
            renderer=_render_svg,
        )

    def raw(self, html_str: str) -> RawNode:
        """Inserts raw HTML/RML markup verbatim inside the current container."""
        node = RawNode(html_str)
        self._target_parent().children.append(node)
        return node

    def card(
        self,
        *,
        title: str = None,
        subtitle: str = None,
        id: str = None,
        cls: str = "",
        style=None,
        on_click=None,
        on: dict = None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Blender-themed card container (`.bl-card`) usable with `with` or method chaining."""
        node = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-card", cls),
            style=style,
            on_click=on_click,
            on=on,
            visible=visible,
            attrs=attrs,
        )
        if title or subtitle:
            hdr = node.div(cls="bl-card-header")
            if title:
                hdr.span(title, cls="bl-card-title")
            if subtitle:
                hdr.span(subtitle, cls="bl-card-subtitle")
        return node

    def section(
        self,
        title: str,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Titled section group (`.bl-section`) usable with `with` or method chaining."""
        sec = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-section", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        sec.span(title, cls="bl-section-title")
        return sec

    def divider(
        self,
        *,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Horizontal rule divider (`.bl-divider`)."""
        return self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-divider", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )

    def badge(
        self,
        label: str = "",
        *,
        variant: str = "",
        bind=None,
        target=None,
        prop: str = None,
        default: str = "",
        format_fn=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Compact pill badge (`.bl-badge`) with optional reactive text binding."""
        var_cls = f"bl-badge-{variant}" if variant else ""
        return self.label(
            label,
            bind=bind,
            target=target,
            prop=prop,
            default=default,
            format_fn=format_fn,
            tag="span",
            id=id,
            cls=_merge_classes("bl-badge", var_cls, cls),
            style=style,
            visible=visible,
            **attrs,
        )

    def progress(
        self,
        value: float = 0.0,
        *,
        max_val: float = 1.0,
        id: str = None,
        cls: str = "",
        fill_cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "ProgressNode":
        """Progress bar (`.bl-progress` + inner `.bl-progress-fill`) with live `.value` property."""
        builder = self._get_builder()
        outer = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-progress", cls),
            style=style,
            visible=visible,
            attrs=attrs,
            node_cls=ProgressNode,
        )
        outer._max_val = max(1e-6, float(max_val))
        outer._value = float(value)
        pct = max(0.0, min(100.0, (outer._value / outer._max_val) * 100.0))
        fill = outer.div(
            id=builder._next_id(),
            cls=_merge_classes("bl-progress-fill", fill_cls),
            style=f"width: {pct:.2f}%;",
        )
        outer._fill_id = fill.id
        return outer

    def number(
        self,
        label: str = None,
        *,
        value: float = 0.0,
        bind=None,
        target=None,
        prop: str = None,
        index: int = None,
        step: float = 0.01,
        min_val: float = None,
        max_val: float = None,
        precision: int = 2,
        unit: str = "",
        is_rotation: bool = False,
        on_change=None,
        formatter=None,
        id: str = None,
        cls: str = "",
        box_cls: str = "",
        val_cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "NumberNode":
        """Drag-scrubbable numeric field with AST math input; binds to Blender RNA, dicts, or standalone value."""
        builder = self._get_builder()
        b_target, b_prop, b_index = _unpack_bind(bind, target=target, prop=prop, index=index)
        if b_target is None:
            b_target = {"value": float(value)}
            b_prop = "value"
            b_index = None

        row_node = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-num-row", cls),
            style=style,
            visible=visible,
            attrs=attrs,
            node_cls=NumberNode,
        )
        if label is not None:
            row_node.span(label, cls="bl-num-label")
        box_node = row_node.div(id=builder._next_id(), cls=_merge_classes("bl-num-box", box_cls))
        val_node = box_node.span("0", id=builder._next_id(), cls=_merge_classes("bl-num-val", val_cls))

        row_node.box_id = box_node.id
        row_node.val_id = val_node.id
        builder._pending_bindings.append((
            "number",
            (
                val_node.id,
                b_target,
                b_prop,
                b_index,
                box_node.id,
                unit,
                step,
                min_val,
                max_val,
                precision,
                is_rotation,
                on_change,
                formatter,
            ),
            row_node,
        ))
        return row_node

    def toggle(
        self,
        label: str = None,
        *,
        subtitle: str = None,
        value: bool = False,
        bind=None,
        target=None,
        prop: str = None,
        active_class: str = "is-on",
        inactive_class: str = None,
        on_change=None,
        id: str = None,
        cls: str = "",
        switch_cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "ToggleNode":
        """Boolean sliding switch bound to an object/RNA/dict property or standalone state."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target=target, prop=prop)
        if b_target is None:
            b_target = {"value": bool(value)}
            b_prop = "value"

        if label is not None:
            row_node = self._create_node(
                "div",
                id=id,
                cls=_merge_classes("bl-toggle-row", cls),
                style=style,
                visible=visible,
                attrs=attrs,
                node_cls=ToggleNode,
            )
            info = row_node.div(cls="bl-toggle-info")
            info.span(label, cls="bl-toggle-label")
            if subtitle:
                info.span(subtitle, cls="bl-toggle-sub")
            sw_node = row_node.div(id=builder._next_id(), cls=_merge_classes("bl-switch", switch_cls))
            sw_node.div(cls="bl-switch-thumb")
            row_node.switch_id = sw_node.id
            outer = row_node
        else:
            sw_node = self._create_node(
                "div",
                id=id,
                cls=_merge_classes("bl-switch", cls, switch_cls),
                style=style,
                visible=visible,
                attrs=attrs,
                node_cls=ToggleNode,
            )
            sw_node.div(cls="bl-switch-thumb")
            sw_node.switch_id = sw_node.id
            outer = sw_node

        builder._pending_bindings.append((
            "toggle",
            (outer.switch_id, b_target, b_prop, active_class, inactive_class, outer.switch_id, on_change),
            outer,
        ))
        return outer

    def _build_choice(
        self,
        items,
        *,
        group_cls: str,
        default_item_cls: str,
        value=None,
        bind=None,
        target=None,
        prop: str = None,
        active_class: str = "is-active",
        on_change=None,
        id: str = None,
        cls: str = "",
        item_cls: str = "",
        style=None,
        visible: bool = True,
        attrs: dict = None,
    ) -> "ChoiceNode":
        builder = self._get_builder()
        pairs = _normalize_choice_items(items)
        b_target, b_prop, _ = _unpack_bind(bind, target=target, prop=prop)
        if b_target is None:
            init_val = value if value is not None else (pairs[0][0] if pairs else None)
            b_target = {"value": init_val}
            b_prop = "value"

        group_node = self._create_node(
            "div",
            id=id,
            cls=_merge_classes(group_cls, cls),
            style=style,
            visible=visible,
            attrs=attrs,
            node_cls=ChoiceNode,
        )

        elem_to_val = []
        merged_item_cls = _merge_classes(default_item_cls, item_cls)
        for item_val, item_label in pairs:
            btn_node = group_node.div(item_label, id=builder._next_id(), cls=merged_item_cls)
            elem_to_val.append((btn_node.id, item_val))
            group_node.item_nodes[item_val] = btn_node

        builder._pending_bindings.append((
            "choice",
            (elem_to_val, b_target, b_prop, active_class, on_change),
            group_node,
        ))
        return group_node

    def tabs(
        self,
        items,
        *,
        value=None,
        bind=None,
        target=None,
        prop: str = None,
        active_class: str = "is-active",
        on_change=None,
        id: str = None,
        cls: str = "",
        item_cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "ChoiceNode":
        """Segmented horizontal tab bar bound to a choice value (`.bl-tabs` / `.bl-tab`)."""
        return self._build_choice(
            items,
            group_cls="bl-tabs",
            default_item_cls="bl-tab",
            value=value,
            bind=bind,
            target=target,
            prop=prop,
            active_class=active_class,
            on_change=on_change,
            id=id,
            cls=cls,
            item_cls=item_cls,
            style=style,
            visible=visible,
            attrs=attrs,
        )

    def choice(
        self,
        items,
        *,
        value=None,
        bind=None,
        target=None,
        prop: str = None,
        active_class: str = "is-active",
        on_change=None,
        id: str = None,
        cls: str = "",
        item_cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "ChoiceNode":
        """Selectable option buttons/chips bound to a choice value (`.bl-choice-group` / `.bl-choice-item`)."""
        return self._build_choice(
            items,
            group_cls="bl-choice-group",
            default_item_cls="bl-choice-item",
            value=value,
            bind=bind,
            target=target,
            prop=prop,
            active_class=active_class,
            on_change=on_change,
            id=id,
            cls=cls,
            item_cls=item_cls,
            style=style,
            visible=visible,
            attrs=attrs,
        )

    def grid(
        self,
        columns: str = "1fr 1fr",
        *,
        rows: str = None,
        gap=6,
        row_gap=None,
        col_gap=None,
        auto_rows: str = None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """CSS Grid container (`display: grid`) supporting `fr`, `px`, `%`, `repeat()`, `auto-fit`/`auto-fill`, and spans."""
        extra = {
            "display": "grid",
            "grid-template-columns": str(columns),
            "width": "100%",
        }
        if rows:
            extra["grid-template-rows"] = str(rows)
        if auto_rows:
            extra["grid-auto-rows"] = str(auto_rows)
        if gap is not None:
            extra["gap"] = f"{gap}px" if isinstance(gap, (int, float)) else str(gap)
        if row_gap is not None:
            extra["row-gap"] = f"{row_gap}px" if isinstance(row_gap, (int, float)) else str(row_gap)
        if col_gap is not None:
            extra["column-gap"] = f"{col_gap}px" if isinstance(col_gap, (int, float)) else str(col_gap)
        return self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-grid", cls),
            style=style,
            extra_styles=extra,
            visible=visible,
            attrs=attrs,
        )

    def text_input(
        self,
        label: str = None,
        *,
        value: str = None,
        bind=None,
        target=None,
        prop: str = None,
        placeholder: str = "",
        multiline: bool = False,
        rows: int = 3,
        max_length: int = None,
        read_only: bool = False,
        on_change=None,
        on_commit=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Editable single-line or multiline text input with cursor, selection, clipboard, and two-way binding."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        if b_target is None and b_prop is None:
            b_target = {"_v": "" if value is None else str(value)}
            b_prop = "_v"

        cur_val = _read_prop(b_target, b_prop, default="" if value is None else str(value))
        cur_str = "" if cur_val is None else str(cur_val)

        wrapper = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-input-col", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        if label:
            wrapper.label(label, cls="bl-input-label")

        box_extra = {}
        if multiline:
            min_h = max(36, int(rows) * 16 + 12)
            box_extra["min-height"] = f"{min_h}px"

        box = wrapper._create_node(
            "div",
            id=builder._next_id(),
            cls=_merge_classes("bl-input-box", "bl-textarea-box" if multiline else ""),
            extra_styles=box_extra if box_extra else None,
            text=cur_str if cur_str else placeholder,
        )
        builder._pending_bindings.append((
            "text_input",
            (
                box.id,
                b_target,
                b_prop,
                {
                    "hit_id": box.id,
                    "multiline": bool(multiline),
                    "placeholder": str(placeholder or ""),
                    "max_length": max_length,
                    "read_only": bool(read_only),
                    "on_change": on_change,
                    "on_commit": on_commit,
                },
            ),
            wrapper,
        ))
        return wrapper

    def textarea(
        self,
        label: str = None,
        *,
        value: str = None,
        bind=None,
        target=None,
        prop: str = None,
        rows: int = 3,
        placeholder: str = "",
        max_length: int = None,
        read_only: bool = False,
        on_change=None,
        on_commit=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Multiline editable textarea (`Enter` inserts newline, `Ctrl+Enter` commits, `Ctrl+C/X/V/A` supported)."""
        return self.text_input(
            label=label,
            value=value,
            bind=bind,
            target=target,
            prop=prop,
            placeholder=placeholder,
            multiline=True,
            rows=rows,
            max_length=max_length,
            read_only=read_only,
            on_change=on_change,
            on_commit=on_commit,
            id=id,
            cls=cls,
            style=style,
            visible=visible,
            **attrs,
        )

    def dropdown(
        self,
        items,
        label: str = None,
        *,
        value=None,
        bind=None,
        target=None,
        prop: str = None,
        placeholder: str = "Select...",
        searchable: bool = False,
        max_visible: int = 8,
        on_change=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Dropdown / select menu rendered as an unclipped floating overlay with keyboard & optional search."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        if b_target is None and b_prop is None:
            b_target = {"_v": value}
            b_prop = "_v"

        row_node = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-dropdown-row", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        if label:
            row_node.label(label, cls="bl-num-label")

        trig = row_node._create_node(
            "div",
            id=builder._next_id(),
            cls="bl-dropdown-trigger",
        )
        val_span = trig.span(placeholder, id=builder._next_id(), cls="bl-dropdown-val")
        trig.icon("chevron-down", size=12)

        builder._pending_bindings.append((
            "dropdown",
            (
                trig.id,
                list(items) if not isinstance(items, Mapping) else dict(items),
                b_target,
                b_prop,
                {
                    "value_el_id": val_span.id,
                    "placeholder": placeholder,
                    "searchable": bool(searchable),
                    "max_visible": int(max_visible),
                    "on_change": on_change,
                },
            ),
            row_node,
        ))
        return row_node

    select = dropdown

    def accordion(
        self,
        title: str,
        *,
        open: bool = False,
        bind=None,
        target=None,
        prop: str = None,
        group: str = None,
        subtitle: str = None,
        icon: str = None,
        badge: str = None,
        badge_variant: str = "default",
        key: str = None,
        on_toggle=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Collapsible accordion container usable as a `with ui.accordion(...):` context manager."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        acc_key = str(key or id or f"{group or ''}:{title}")

        if b_target is not None and b_prop is not None:
            is_open = bool(_read_prop(b_target, b_prop, default=open))
        else:
            is_open = DEFAULT_ACCORDION_STORE.get(acc_key, default=bool(open), group=group)

        wrap = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-accordion", "is-open" if is_open else "", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        hdr = wrap._create_node("div", id=builder._next_id(), cls="bl-accordion-header")
        left = hdr._create_node("div", id=builder._next_id(), cls="bl-accordion-left")
        left.icon("chevron-down" if is_open else "chevron-right", size=12)
        if icon:
            left.icon(icon, size=13)
        left.span(str(title), cls="bl-accordion-title")
        if subtitle:
            left.span(str(subtitle), cls="bl-card-subtitle")
        if badge:
            hdr.badge(str(badge), variant=badge_variant)

        body = wrap._create_node(
            "div",
            id=builder._next_id(),
            cls="bl-accordion-body",
            visible=is_open,
        )

        def _on_hdr_click():
            if b_target is not None and b_prop is not None:
                cur = bool(_read_prop(b_target, b_prop, default=is_open))
                nxt = not cur
                _write_prop(b_target, b_prop, nxt)
            else:
                nxt = DEFAULT_ACCORDION_STORE.toggle(acc_key, group=group)
            if body._doc is not None:
                body._doc.set_visible(body.id, nxt, display="flex")
                body._doc.set_class(wrap.id, "is-open", nxt)
                body._doc.tag_update()
            if on_toggle is not None:
                try:
                    on_toggle(nxt)
                except TypeError:
                    on_toggle()

        builder._pending_events.append((hdr.id, "click", _on_hdr_click))
        return body

    def color_picker(
        self,
        label: str = None,
        *,
        bind=None,
        target=None,
        prop: str = None,
        alpha: bool = True,
        height: int = 128,
        expanded: bool = True,
        on_change=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Interactive Blender-style GPU HSV Color Wheel + Value/Alpha bars with swatch & Hex readout."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        if b_target is None and b_prop is None:
            b_target = {"_c": (0.28, 0.45, 0.70, 1.0)}
            b_prop = "_c"

        wrap = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-specialty-wrap", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        hdr = wrap._create_node("div", id=builder._next_id(), cls="bl-specialty-hdr")
        hdr.span(str(label or "Color"), cls="bl-num-label")
        right = hdr.row(gap=6, align="center")
        hex_el = right.span("#4772B3", id=builder._next_id(), cls="bl-color-hex")
        swatch = right._create_node("div", id=builder._next_id(), cls="bl-color-swatch")

        slot = wrap._create_node(
            "div",
            id=builder._next_id(),
            cls="bl-gpu-slot",
            extra_styles={"height": f"{int(height)}px"},
            visible=bool(expanded),
        )

        # Clicking swatch toggles wheel visibility when compact
        def _toggle_wheel():
            if slot._doc is not None:
                is_vis = not slot._doc.is_class_set(slot.id, "bl-hidden")
                slot._doc.set_visible(slot.id, not is_vis, display="block")

        builder._pending_events.append((swatch.id, "click", _toggle_wheel))
        builder._pending_bindings.append((
            "color_picker",
            (
                slot.id,
                b_target,
                b_prop,
                {
                    "swatch_id": swatch.id,
                    "hex_id": hex_el.id,
                    "alpha": bool(alpha),
                    "on_change": on_change,
                },
            ),
            wrap,
        ))
        return wrap

    def curve_editor(
        self,
        label: str = None,
        *,
        bind=None,
        target=None,
        prop: str = None,
        curve_index: int = 0,
        height: int = 136,
        mode: str = "SMOOTH",
        show_toolbar: bool = True,
        on_change=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Interactive GPU 2D spline curve editor (click to add, drag to move, right-click to remove)."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        if b_target is None and b_prop is None:
            b_target = {"_pts": [(0.0, 0.0), (0.5, 0.5), (1.0, 1.0)]}
            b_prop = "_pts"

        wrap = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-specialty-wrap", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        if label or show_toolbar:
            hdr = wrap._create_node("div", id=builder._next_id(), cls="bl-specialty-hdr")
            hdr.span(str(label or "Curve"), cls="bl-num-label")
            if show_toolbar:
                tb = hdr.row(gap=4, align="center")
                btn_del = tb._create_node("div", id=builder._next_id(), cls="bl-mini-btn", text="Del")
                btn_rst = tb._create_node("div", id=builder._next_id(), cls="bl-mini-btn", text="Reset")
                builder._pending_events.append((
                    btn_del.id, "click",
                    lambda: wrap._binding.delete_selected(wrap._doc) if wrap._binding else None,
                ))
                builder._pending_events.append((
                    btn_rst.id, "click",
                    lambda: wrap._binding.reset(wrap._doc) if wrap._binding else None,
                ))

        slot = wrap._create_node(
            "div",
            id=builder._next_id(),
            cls="bl-gpu-slot",
            extra_styles={"height": f"{int(height)}px"},
        )
        builder._pending_bindings.append((
            "curve_editor",
            (
                slot.id,
                b_target,
                b_prop,
                {
                    "curve_index": int(curve_index),
                    "mode": str(mode or "SMOOTH"),
                    "on_change": on_change,
                },
            ),
            wrap,
        ))
        return wrap

    def color_ramp(
        self,
        label: str = None,
        *,
        bind=None,
        target=None,
        prop: str = None,
        height: int = 44,
        interpolation: str = "LINEAR",
        show_toolbar: bool = True,
        on_change=None,
        on_select=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Interactive GPU multi-stop Gradient / Color Ramp editor (click bar to add, drag stops)."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        if b_target is None and b_prop is None:
            b_target = {"_stops": [(0.0, (0.08, 0.12, 0.22, 1.0)), (1.0, (0.28, 0.65, 0.98, 1.0))]}
            b_prop = "_stops"

        wrap = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-specialty-wrap", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        swatch_id = None
        pos_id = None
        if label or show_toolbar:
            hdr = wrap._create_node("div", id=builder._next_id(), cls="bl-specialty-hdr")
            hdr.span(str(label or "Color Ramp"), cls="bl-num-label")
            if show_toolbar:
                tb = hdr.row(gap=4, align="center")
                pos_el = tb.span("0.00", id=builder._next_id(), cls="bl-color-hex")
                sw_el = tb._create_node("div", id=builder._next_id(), cls="bl-color-swatch")
                swatch_id = sw_el.id
                pos_id = pos_el.id
                btn_add = tb._create_node("div", id=builder._next_id(), cls="bl-mini-btn", text="+")
                btn_rem = tb._create_node("div", id=builder._next_id(), cls="bl-mini-btn", text="-")
                btn_flip = tb._create_node("div", id=builder._next_id(), cls="bl-mini-btn", text="Flip")
                builder._pending_events.append((
                    btn_add.id, "click",
                    lambda: wrap._binding.add_stop(doc=wrap._doc) if wrap._binding else None,
                ))
                builder._pending_events.append((
                    btn_rem.id, "click",
                    lambda: wrap._binding.remove_selected(doc=wrap._doc) if wrap._binding else None,
                ))
                builder._pending_events.append((
                    btn_flip.id, "click",
                    lambda: wrap._binding.flip(doc=wrap._doc) if wrap._binding else None,
                ))

        slot = wrap._create_node(
            "div",
            id=builder._next_id(),
            cls="bl-gpu-slot",
            extra_styles={"height": f"{int(height)}px"},
        )
        builder._pending_bindings.append((
            "color_ramp",
            (
                slot.id,
                b_target,
                b_prop,
                {
                    "interpolation": str(interpolation or "LINEAR"),
                    "swatch_id": swatch_id,
                    "pos_id": pos_id,
                    "on_change": on_change,
                    "on_select": on_select,
                },
            ),
            wrap,
        ))
        return wrap

    def reorder_list(
        self,
        items=None,
        *,
        bind=None,
        target=None,
        prop: str = None,
        selected_bind=None,
        label_fn=None,
        badge_fn=None,
        on_reorder=None,
        on_select=None,
        id: str = None,
        cls: str = "",
        style=None,
        visible: bool = True,
        **attrs,
    ) -> "UINode":
        """Drag-and-drop reorderable vertical list bound to a Python list or Blender CollectionProperty."""
        builder = self._get_builder()
        b_target, b_prop, _ = _unpack_bind(bind, target, prop, None)
        sel_target, sel_prop, _ = _unpack_bind(selected_bind, None, None, None)

        if items is None and b_target is not None and b_prop is not None:
            items = _read_prop(b_target, b_prop, default=[]) or []
        elif items is None:
            items = []

        if b_target is None and b_prop is None:
            b_target = {"_items": list(items)}
            b_prop = "_items"

        sel_idx = _read_prop(sel_target, sel_prop, default=None) if (sel_target is not None and sel_prop) else None

        container = self._create_node(
            "div",
            id=id,
            cls=_merge_classes("bl-reorder-list", cls),
            style=style,
            visible=visible,
            attrs=attrs,
        )
        item_ids = []
        for idx, item in enumerate(items):
            if label_fn is not None:
                lbl = str(label_fn(item))
            elif isinstance(item, Mapping):
                lbl = str(item.get("label", item.get("name", item)))
            elif hasattr(item, "name"):
                lbl = str(item.name)
            else:
                lbl = str(item)

            row_el = container._create_node(
                "div",
                id=builder._next_id(),
                cls=_merge_classes("bl-reorder-item", "is-selected" if idx == sel_idx else ""),
            )
            left = row_el._create_node("div", id=builder._next_id(), cls="bl-reorder-item-left")
            left.icon("grip", size=12)
            left.span(lbl, cls="bl-reorder-label")
            if badge_fn is not None:
                b_txt = badge_fn(item)
                if b_txt:
                    row_el.badge(str(b_txt))
            item_ids.append(row_el.id)

        builder._pending_bindings.append((
            "reorder_list",
            (
                container.id,
                item_ids,
                b_target,
                b_prop,
                {
                    "selected_target": sel_target,
                    "selected_prop": sel_prop,
                    "on_reorder": on_reorder,
                    "on_select": on_select,
                },
            ),
            container,
        ))
        return container


class UINode(ElementHandle, _ContainerMixin):
    """HTML element node usable as a `with` context manager, chained container, and live DOM handle."""

    def __init__(
        self,
        builder: "UIBuilder",
        tag: str,
        elem_id: str,
        cls: str = "",
        style_str: str = "",
        attrs: dict = None,
        text: str = None,
        raw_inner: bool = False,
        renderer=None,
    ):
        super().__init__(None, elem_id)
        self._builder = builder
        self._tag = str(tag)
        self._cls = cls
        self._style_str = style_str
        self._attrs = dict(attrs or {})
        self._text = text
        self._raw_inner = bool(raw_inner)
        self._renderer = renderer
        self.children = []
        self._binding = None

    def _get_builder(self) -> "UIBuilder":
        return self._builder

    def _target_parent(self) -> "UINode":
        return self

    @property
    def binding(self):
        return self._binding

    def bind_operator(
        self,
        operator,
        *,
        props=None,
        exec_ctx: str = "INVOKE_DEFAULT",
        undo: bool = True,
        event: str = "click",
        disabled_class: str = "is-disabled",
        sync_poll: bool = True,
        context_override="AUTO",
        on_done=None,
        on_error=None,
        **op_kwargs,
    ):
        """Queues (during build) or attaches (at runtime) a Blender operator binding to this node."""
        op_kw = {
            "props": _merge_operator_props(props, op_kwargs),
            "exec_ctx": exec_ctx,
            "undo": undo,
            "event": event,
            "disabled_class": disabled_class,
            "sync_poll": sync_poll,
            "context_override": context_override,
            "on_done": on_done,
            "on_error": on_error,
        }
        if self._doc is not None:
            self._binding = self._doc.bind_operator(self.id, operator, **op_kw)
        elif self._builder is not None:
            self._builder._pending_bindings.append(("operator", (self.id, operator, op_kw), self))
        return self

    def __enter__(self):
        if self._builder is not None:
            self._builder._stack.append(self)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._builder is not None and self._builder._stack and self._builder._stack[-1] is self:
            self._builder._stack.pop()
        return False

    def render_html(self) -> str:
        if self._renderer is not None:
            return self._renderer(self)

        attr_parts = [f'id="{_html_mod.escape(self.id, quote=True)}"'] if self.id else []
        if self._cls:
            attr_parts.append(f'class="{_html_mod.escape(self._cls, quote=True)}"')
        if self._style_str:
            attr_parts.append(f'style="{_html_mod.escape(self._style_str, quote=True)}"')
        for k, v in self._attrs.items():
            attr_parts.append(f'{k}="{_html_mod.escape(str(v), quote=True)}"')

        attr_sql = (" " + " ".join(attr_parts)) if attr_parts else ""
        has_content = (self._text is not None and str(self._text) != "") or bool(self.children)
        if self._tag in _VOID_TAGS and not has_content:
            return f"<{self._tag}{attr_sql}/>"

        inner_parts = []
        if self._text is not None:
            t_str = str(self._text)
            inner_parts.append(t_str if self._raw_inner else _html_mod.escape(t_str, quote=False))
        for child in self.children:
            inner_parts.append(child.render_html())
        return f"<{self._tag}{attr_sql}>{''.join(inner_parts)}</{self._tag}>"


class OperatorNode(UINode):
    """UINode specialization exposing live `.enabled` poll state and `.invoke(...)` on operator buttons."""

    @property
    def enabled(self) -> bool:
        return self._binding.poll() if self._binding else False

    def invoke(self, **extra_props):
        return self._binding.invoke(self._doc, **extra_props) if self._binding else None


class ProgressNode(UINode):
    """UINode specialization exposing a live `.value` getter/setter on progress bars."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fill_id = ""
        self._max_val = 1.0
        self._value = 0.0

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, val: float):
        self._value = float(val)
        pct = max(0.0, min(100.0, (self._value / max(1e-6, self._max_val)) * 100.0))
        if self._doc and self._fill_id:
            self._doc.set_style(self._fill_id, width=f"{pct:.2f}%")


class NumberNode(UINode):
    """UINode specialization exposing `.box`, `.value_el`, and live `.value` for numeric fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.box_id = ""
        self.val_id = ""

    @property
    def binding(self):
        return self._binding

    @property
    def box(self) -> ElementHandle:
        return ElementHandle(self._doc, self.box_id)

    @property
    def value_el(self) -> ElementHandle:
        return ElementHandle(self._doc, self.val_id)

    @property
    def value(self) -> float:
        return self._binding.get_value() if self._binding else 0.0

    @value.setter
    def value(self, val: float):
        if not self._binding:
            return
        clamped = self._binding.set_value(float(val))
        self._binding._cached_val = clamped
        if self._doc:
            self._doc.set_html(self.val_id, self._binding.format_value(clamped))


class ToggleNode(UINode):
    """UINode specialization exposing `.switch` and live `.value` for toggle switches."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.switch_id = ""

    @property
    def binding(self):
        return self._binding

    @property
    def switch(self) -> ElementHandle:
        return ElementHandle(self._doc, self.switch_id)

    @property
    def value(self) -> bool:
        if not self._binding:
            return False
        return bool(_read_prop(self._binding.target, self._binding.prop_name, default=False))

    @value.setter
    def value(self, val: bool):
        if not self._binding:
            return
        new_val = bool(val)
        if _write_prop(self._binding.target, self._binding.prop_name, new_val):
            self._binding._cached_val = new_val
            if self._doc:
                self._binding.apply_to_doc(self._doc, new_val)
            if self._binding.on_change:
                self._binding.on_change(new_val)


class ChoiceNode(UINode):
    """UINode specialization exposing `.value` and `.item_nodes` for tab/choice bars."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.item_nodes = {}

    @property
    def binding(self):
        return self._binding

    @property
    def value(self):
        if not self._binding:
            return None
        return _read_prop(self._binding.target, self._binding.prop_name, default=None)

    @value.setter
    def value(self, val):
        if not self._binding:
            return
        if _write_prop(self._binding.target, self._binding.prop_name, val):
            self._binding._cached_val = val
            if self._doc:
                self._binding.apply_to_doc(self._doc, val)
            if self._binding.on_change:
                self._binding.on_change(val)


def _parse_inline_style_dict(style_str: str) -> dict:
    """Parses a CSS inline style string into a `{prop: val}` dict for in-place patching."""
    out = {}
    if not style_str:
        return out
    for part in str(style_str).split(";"):
        part = part.strip()
        if ":" not in part:
            continue
        prop, val = part.split(":", 1)
        prop = prop.strip()
        val = val.strip()
        if prop:
            out[prop] = val
    return out


def _invoke_event_slot(slot, event_type):
    cb = slot[0]
    if cb is None:
        return
    try:
        sig = inspect.signature(cb)
        params = [
            p for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
        if has_varargs or len(params) >= 1:
            cb(event_type)
        else:
            cb()
    except (TypeError, ValueError):
        cb(event_type)


class UIBuilder(_ContainerMixin):
    """
    Python HTML tree builder supporting both `with` blocks and container chaining.
    Compiles to clean HTML and attaches live element handles, events, and bindings to UICssDocument.
    """

    text = _ContainerMixin.label

    def __init__(self, id_prefix: str = "_bl"):
        self._id_prefix = str(id_prefix)
        self._id_counter = 0
        self._root = UINode(self, "div", "")
        self._stack = [self._root]
        self._all_nodes = []
        self._pending_events = []
        self._event_slots = []
        self._pending_bindings = []
        self._pending_hidden = []

    def _get_builder(self) -> "UIBuilder":
        return self

    def _target_parent(self) -> UINode:
        return self._stack[-1] if self._stack else self._root

    def _next_id(self) -> str:
        self._id_counter += 1
        return f"{self._id_prefix}_{self._id_counter}"

    def render_html(self) -> str:
        return "\n".join(child.render_html() for child in self._root.children)

    def structure_signature(self) -> tuple:
        """Returns a hashable signature of DOM structure, bindings, and events for immediate-mode diffing."""
        node_sig = []
        for n in self._all_nodes:
            if isinstance(n, RawNode):
                node_sig.append(("raw", n._html))
            elif n._renderer is not None:
                node_sig.append(("rendered", n.id, n.render_html()))
            else:
                node_sig.append((n._tag, n.id, len(n.children), bool(n._raw_inner)))

        bind_sig = []
        for kind, args, _ in self._pending_bindings:
            if kind == "choice":
                elem_to_val = args[0]
                if isinstance(elem_to_val, Mapping):
                    bind_sig.append((kind, tuple(elem_to_val.items())))
                else:
                    bind_sig.append((kind, tuple(elem_to_val)))
            elif kind == "operator":
                elem_id, op_ref, op_kw = args
                bind_sig.append((
                    kind,
                    elem_id,
                    op_ref,
                    op_kw.get("event", "click"),
                    op_kw.get("disabled_class", "is-disabled"),
                    op_kw.get("sync_poll", True),
                ))
            elif kind == "reorder_list":
                bind_sig.append((kind, args[0], tuple(args[1])))
            else:
                bind_sig.append((kind, args[0]))

        ev_sig = tuple((elem_id, ev_type) for elem_id, ev_type, _ in self._pending_events)
        return (tuple(node_sig), tuple(bind_sig), ev_sig)

    def patch_from(self, new_builder: "UIBuilder", doc) -> None:
        """Patches changed text, classes, inline styles, attrs, visibility, bindings, and events in-place."""
        bound_text_ids = set()
        for kind, args, _ in self._pending_bindings:
            if kind in ("number", "text", "text_input"):
                bound_text_ids.add(args[0])
            elif kind == "dropdown":
                bound_text_ids.add(args[4].get("value_el_id", args[0]))
            elif kind == "color_picker":
                if args[3].get("hex_id"):
                    bound_text_ids.add(args[3]["hex_id"])
            elif kind == "color_ramp":
                if args[3].get("pos_id"):
                    bound_text_ids.add(args[3]["pos_id"])

        for old_n, new_n in zip(self._all_nodes, new_builder._all_nodes):
            if isinstance(old_n, RawNode) or old_n._renderer is not None:
                continue

            if old_n.id not in bound_text_ids and old_n._text != new_n._text:
                if old_n._raw_inner:
                    doc.set_html(old_n.id, "" if new_n._text is None else str(new_n._text))
                else:
                    doc.set_text(old_n.id, "" if new_n._text is None else str(new_n._text))
                old_n._text = new_n._text

            if old_n._cls != new_n._cls:
                old_classes = set(old_n._cls.split())
                new_classes = set(new_n._cls.split())
                for removed in old_classes - new_classes:
                    doc.remove_class(old_n.id, removed)
                for added in new_classes - old_classes:
                    doc.add_class(old_n.id, added)
                old_n._cls = new_n._cls

            if old_n._style_str != new_n._style_str:
                old_styles = _parse_inline_style_dict(old_n._style_str)
                new_styles = _parse_inline_style_dict(new_n._style_str)
                for prop, val in new_styles.items():
                    if old_styles.get(prop) != val:
                        doc.set_style(old_n.id, prop, val)
                for prop in old_styles:
                    if prop not in new_styles:
                        doc.set_style(old_n.id, prop, "")
                old_n._style_str = new_n._style_str

            if old_n._attrs != new_n._attrs:
                for k, v in new_n._attrs.items():
                    if old_n._attrs.get(k) != v:
                        doc.set_attr(old_n.id, k, v)
                for k in old_n._attrs:
                    if k not in new_n._attrs:
                        doc.set_attr(old_n.id, k, "")
                old_n._attrs = dict(new_n._attrs)

        old_hidden = set(self._pending_hidden)
        new_hidden = set(new_builder._pending_hidden)
        for eid in new_hidden - old_hidden:
            doc.hide(eid)
        for eid in old_hidden - new_hidden:
            doc.show(eid)
        self._pending_hidden = list(new_builder._pending_hidden)

        # Patch live binding targets/config in-place so plain Python `obj` works without `lambda:`
        for (kind, _old_args, old_node), (_new_kind, new_args, _new_node) in zip(
            self._pending_bindings, new_builder._pending_bindings
        ):
            b = old_node._binding if old_node is not None else None
            if b is None:
                continue
            if kind == "number":
                (
                    _eid, target, prop_name, index, _hit_id,
                    unit, step, min_val, max_val, precision,
                    is_rotation, on_change, formatter,
                ) = new_args
                b.target = target
                b.prop_name = prop_name
                b.index = index
                b.unit = unit
                b.step = step
                b.min_val = min_val
                b.max_val = max_val
                b.precision = precision
                b.is_rotation = is_rotation
                b.on_change = on_change
                b.formatter = formatter
            elif kind == "toggle":
                _eid, target, prop_name, active_cls, inactive_cls, _hit_id, on_change = new_args
                b.target = target
                b.prop_name = prop_name
                b.active_class = active_cls
                b.inactive_class = inactive_cls
                b.on_change = on_change
            elif kind == "choice":
                _map, target, prop_name, active_cls, on_change = new_args
                b.target = target
                b.prop_name = prop_name
                b.active_class = active_cls
                b.on_change = on_change
            elif kind == "text":
                _eid, target, prop_name, default, format_fn, as_html = new_args
                b.target = target
                b.prop_name = prop_name
                b.default = default
                b.format_fn = format_fn
                b.as_html = as_html
            elif kind == "operator":
                _eid, _op_ref, op_kw = new_args
                b.props = op_kw.get("props")
                b.exec_ctx = op_kw.get("exec_ctx", "INVOKE_DEFAULT")
                b.undo = bool(op_kw.get("undo", True))
                b.context_override = op_kw.get("context_override", "AUTO")
                b.on_done = op_kw.get("on_done")
                b.on_error = op_kw.get("on_error")
            elif kind == "text_input":
                _eid, target, prop_name, ti_kw = new_args
                b.target = target
                b.prop_name = prop_name
                b.placeholder = ti_kw.get("placeholder", "")
                b.read_only = bool(ti_kw.get("read_only", False))
                b.on_change = ti_kw.get("on_change")
                b.on_commit = ti_kw.get("on_commit")
            elif kind == "dropdown":
                from .widgets.binding import _normalize_dropdown_items
                _eid, dd_items, target, prop_name, dd_kw = new_args
                b.items = _normalize_dropdown_items(dd_items)
                b.target = target
                b.prop_name = prop_name
                b.placeholder = dd_kw.get("placeholder", "Select...")
                b.searchable = bool(dd_kw.get("searchable", False))
                b.on_change = dd_kw.get("on_change")
            elif kind == "color_picker":
                _cid, target, prop_name, cp_kw = new_args
                b.target = target
                b.prop_name = prop_name
                b.alpha = bool(cp_kw.get("alpha", True))
                b.on_change = cp_kw.get("on_change")
            elif kind == "curve_editor":
                _cid, target, prop_name, ce_kw = new_args
                b.target = target
                b.prop_name = prop_name
                b.mode = str(ce_kw.get("mode", "SMOOTH")).upper()
                b.on_change = ce_kw.get("on_change")
            elif kind == "color_ramp":
                _cid, target, prop_name, cr_kw = new_args
                b.target = target
                b.prop_name = prop_name
                b.interpolation = str(cr_kw.get("interpolation", "LINEAR")).upper()
                b.on_change = cr_kw.get("on_change")
                b.on_select = cr_kw.get("on_select")
            elif kind == "reorder_list":
                _cid, item_ids, target, prop_name, rl_kw = new_args
                b.item_ids = list(item_ids)
                b.target = target
                b.prop_name = prop_name
                b.selected_target = rl_kw.get("selected_target")
                b.selected_prop = rl_kw.get("selected_prop")
                b.on_reorder = rl_kw.get("on_reorder")
                b.on_select = rl_kw.get("on_select")

        # Refresh event callback closures in-place without registering duplicate listeners
        for slot, (_eid, _ev_type, new_cb) in zip(self._event_slots, new_builder._pending_events):
            slot[0] = new_cb

    def attach(self, doc):
        """Attaches live DOM document, initial visibility states, bindings, and events."""
        for node in self._all_nodes:
            node._doc = doc

        for elem_id in self._pending_hidden:
            doc.hide(elem_id)

        for kind, args, target_node in self._pending_bindings:
            if kind == "number":
                b = doc.bind_number(*args)
            elif kind == "toggle":
                b = doc.bind_toggle(*args)
            elif kind == "choice":
                b = doc.bind_choice(*args)
            elif kind == "text":
                b = doc.bind_text(*args)
            elif kind == "operator":
                elem_id, op_ref, op_kw = args
                b = doc.bind_operator(elem_id, op_ref, **op_kw)
            elif kind == "text_input":
                elem_id, target, prop_name, ti_kw = args
                b = doc.bind_text_input(elem_id, target, prop_name, **ti_kw)
            elif kind == "dropdown":
                elem_id, dd_items, target, prop_name, dd_kw = args
                b = doc.bind_dropdown(elem_id, dd_items, target, prop_name, **dd_kw)
            elif kind == "color_picker":
                canvas_id, target, prop_name, cp_kw = args
                b = doc.bind_color_picker(canvas_id, target, prop_name, **cp_kw)
            elif kind == "curve_editor":
                canvas_id, target, prop_name, ce_kw = args
                b = doc.bind_curve_editor(canvas_id, target, prop_name, **ce_kw)
            elif kind == "color_ramp":
                canvas_id, target, prop_name, cr_kw = args
                b = doc.bind_color_ramp(canvas_id, target, prop_name, **cr_kw)
            elif kind == "reorder_list":
                container_id, item_ids, target, prop_name, rl_kw = args
                b = doc.bind_reorder_list(container_id, item_ids, target, prop_name, **rl_kw)
            else:
                continue
            if target_node is not None:
                target_node._binding = b

        self._event_slots = []
        for elem_id, event_type, callback in self._pending_events:
            slot = [callback]
            self._event_slots.append(slot)
            doc.on(elem_id, event_type, lambda ev_type, _s=slot: _invoke_event_slot(_s, ev_type))

    def release(self):
        """Breaks internal builder/node/binding cycles on panel teardown or reload."""
        for node in self._all_nodes:
            node._builder = None
            node._doc = None
            node._binding = None
            node._renderer = None
            node.children.clear()
        self._root._builder = None
        self._root._doc = None
        self._root.children.clear()
        self._all_nodes.clear()
        self._stack.clear()
        self._pending_events.clear()
        self._event_slots.clear()
        self._pending_bindings.clear()
        self._pending_hidden.clear()
