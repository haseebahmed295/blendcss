"""
CSS Grid (`display: grid`) preprocessor and responsive 2D track layout solver for BlendCSS.

Supports:
- `display: grid` / `display: inline-grid`
- `grid-template-columns` & `grid-template-rows`: `px`, `dp`, `%`, `fr`, `auto`,
  `minmax(min, max)`, `repeat(N, ...)`, `repeat(auto-fit, minmax(...))`,
  `repeat(auto-fill, minmax(...))`
- `grid-auto-rows`
- `gap`, `grid-gap`, `row-gap`, `column-gap`
- `justify-items`, `align-items`, `place-items`, `justify-content`, `align-content`
- Child placement: `grid-column`, `grid-column-start`, `grid-column-end`,
  `grid-row`, `grid-row-start`, `grid-row-end`, `grid-area` (including `span N`,
  `start / end`, negative lines like `1 / -1`)

Works seamlessly with raw HTML + `<style>` CSS, inline `style="..."` attributes,
and `UIBuilder.grid(...)`.
"""

import re
import math
from html.parser import HTMLParser


_GRID_CONTAINER_PROPS = frozenset({
    "grid-template-columns",
    "grid-template-rows",
    "grid-auto-rows",
    "grid-auto-columns",
    "grid-auto-flow",
    "grid-gap",
    "place-items",
    "justify-items",
})

_GRID_ITEM_PROPS = frozenset({
    "grid-column",
    "grid-column-start",
    "grid-column-end",
    "grid-row",
    "grid-row-start",
    "grid-row-end",
    "grid-area",
})

_VOID_HTML_TAGS = frozenset({
    "img", "br", "hr", "input", "meta", "link", "area", "base", "col", "embed",
    "param", "source", "track", "wbr",
})

_LENGTH_RE = re.compile(r'^(-?(?:\d+(?:\.\d+)?|\.\d+))(px|dp|%|fr|em|rem)?$', re.IGNORECASE)
_REPEAT_RE = re.compile(r'^repeat\(\s*([^,]+?)\s*,\s*(.+)\s*\)$', re.IGNORECASE)
_MINMAX_RE = re.compile(r'^minmax\(\s*([^,]+?)\s*,\s*(.+)\s*\)$', re.IGNORECASE)


def _split_top_level(text: str, sep: str = ",") -> list:
    parts = []
    buf = []
    depth = 0
    quote = None
    for ch in text:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == '(':
            depth += 1
            buf.append(ch)
        elif ch == ')' and depth > 0:
            depth -= 1
            buf.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts


def _tokenize_ws(text: str) -> list:
    tokens = []
    buf = []
    depth = 0
    quote = None
    for ch in text.strip():
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == '(':
            depth += 1
            buf.append(ch)
        elif ch == ')' and depth > 0:
            depth -= 1
            buf.append(ch)
        elif ch.isspace() and depth == 0:
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


def _parse_len_dp(token: str, avail: float = 0.0, default: float = 0.0) -> float:
    """Converts a CSS length token (`12px`, `12dp`, `50%`, `1.5em`) to logical dp."""
    if not token:
        return default
    t = str(token).strip().lower()
    m = _LENGTH_RE.match(t)
    if not m:
        return default
    val = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit in ("px", "dp"):
        return val
    if unit == "%":
        return avail * (val / 100.0)
    if unit in ("em", "rem"):
        return val * 13.0
    return val


def _parse_track_token(tok: str) -> dict:
    """Parses a single track token into a normalized dict."""
    t = tok.strip()
    low = t.lower()
    if low == "auto":
        return {"kind": "auto", "min": 0.0, "max": None, "fr": 0.0}
    mm = _MINMAX_RE.match(t)
    if mm:
        lo_tok = mm.group(1).strip()
        hi_tok = mm.group(2).strip()
        lo = _parse_track_token(lo_tok)
        hi = _parse_track_token(hi_tok)
        return {"kind": "minmax", "lo": lo, "hi": hi}
    m = _LENGTH_RE.match(low)
    if m:
        val = float(m.group(1))
        unit = (m.group(2) or "px").lower()
        if unit == "fr":
            return {"kind": "fr", "value": max(0.0, val)}
        if unit == "%":
            return {"kind": "pct", "value": val}
        return {"kind": "fixed", "value": _parse_len_dp(t)}
    return {"kind": "auto", "min": 0.0, "max": None, "fr": 0.0}


def parse_track_list(template: str, avail_size: float, gap: float, item_count: int = 0) -> list:
    """
    Expands a CSS `grid-template-columns` / `grid-template-rows` value into a list of
    track spec dicts, resolving `repeat(N, ...)`, `repeat(auto-fit, ...)`, and `repeat(auto-fill, ...)`.
    """
    if not template or template.strip().lower() == "none":
        return []
    tokens = _tokenize_ws(template)
    tracks = []
    for tok in tokens:
        rep = _REPEAT_RE.match(tok)
        if rep:
            count_raw = rep.group(1).strip().lower()
            inner_tokens = _tokenize_ws(rep.group(2))
            inner_tracks = [_parse_track_token(it) for it in inner_tokens if it]
            if not inner_tracks:
                continue
            if count_raw in ("auto-fit", "auto-fill"):
                # Estimate minimum unit width of pattern
                unit_min = 0.0
                for tr in inner_tracks:
                    if tr["kind"] == "fixed":
                        unit_min += tr["value"]
                    elif tr["kind"] == "pct":
                        unit_min += avail_size * (tr["value"] / 100.0)
                    elif tr["kind"] == "minmax":
                        lo = tr["lo"]
                        if lo["kind"] == "fixed":
                            unit_min += lo["value"]
                        elif lo["kind"] == "pct":
                            unit_min += avail_size * (lo["value"] / 100.0)
                        else:
                            unit_min += 48.0
                    else:
                        unit_min += 48.0
                unit_min = max(16.0, unit_min)
                if len(inner_tracks) > 1:
                    unit_min += gap * (len(inner_tracks) - 1)
                fit_count = max(1, int(math.floor((avail_size + gap + 0.5) / (unit_min + gap))))
                if count_raw == "auto-fit" and item_count > 0:
                    fit_count = max(1, min(fit_count, item_count))
                for _ in range(fit_count):
                    tracks.extend(dict(tr) for tr in inner_tracks)
            else:
                try:
                    n = max(1, min(64, int(count_raw)))
                except ValueError:
                    n = 1
                for _ in range(n):
                    tracks.extend(dict(tr) for tr in inner_tracks)
        else:
            tracks.append(_parse_track_token(tok))
    return tracks


def resolve_track_sizes(tracks: list, avail_size: float, gap: float) -> list:
    """Computes final pixel/dp size for each track in `tracks` given `avail_size` and `gap`."""
    if not tracks:
        return [max(1.0, avail_size)]
    n = len(tracks)
    usable = max(1.0, avail_size - gap * max(0, n - 1))

    sizes = [0.0] * n
    fr_indices = []
    auto_indices = []
    total_fr = 0.0
    used = 0.0

    for i, tr in enumerate(tracks):
        k = tr["kind"]
        if k == "fixed":
            s = max(0.0, tr["value"])
            sizes[i] = s
            used += s
        elif k == "pct":
            s = max(0.0, avail_size * (tr["value"] / 100.0))
            sizes[i] = s
            used += s
        elif k == "fr":
            fr = max(0.001, tr["value"])
            fr_indices.append((i, fr, 0.0, None))
            total_fr += fr
        elif k == "minmax":
            lo = tr["lo"]
            hi = tr["hi"]
            min_sz = 0.0
            if lo["kind"] == "fixed":
                min_sz = lo["value"]
            elif lo["kind"] == "pct":
                min_sz = avail_size * (lo["value"] / 100.0)
            if hi["kind"] == "fr":
                fr = max(0.001, hi["value"])
                fr_indices.append((i, fr, min_sz, None))
                total_fr += fr
            elif hi["kind"] == "fixed":
                s = max(min_sz, hi["value"])
                sizes[i] = s
                used += s
            elif hi["kind"] == "pct":
                s = max(min_sz, avail_size * (hi["value"] / 100.0))
                sizes[i] = s
                used += s
            else:
                fr_indices.append((i, 1.0, min_sz, None))
                total_fr += 1.0
        else:
            auto_indices.append(i)

    rem = max(0.0, usable - used)

    if auto_indices and not fr_indices:
        per_auto = rem / len(auto_indices)
        for i in auto_indices:
            sizes[i] = per_auto
    elif fr_indices:
        # Allocate auto tracks a reasonable share if mixed with fr
        if auto_indices:
            auto_share = rem * (len(auto_indices) / (len(auto_indices) + total_fr))
            per_auto = auto_share / len(auto_indices)
            for i in auto_indices:
                sizes[i] = per_auto
            rem = max(0.0, rem - auto_share)

        # Iterative distribution respecting min constraints
        pending = list(fr_indices)
        rem_fr = total_fr
        for _ in range(len(pending) + 1):
            if not pending or rem_fr <= 0:
                break
            unit = rem / rem_fr
            clamped_any = False
            next_pending = []
            for idx, fr, min_sz, max_sz in pending:
                proposed = unit * fr
                if proposed < min_sz:
                    sizes[idx] = min_sz
                    rem = max(0.0, rem - min_sz)
                    rem_fr -= fr
                    clamped_any = True
                else:
                    next_pending.append((idx, fr, min_sz, max_sz))
            pending = next_pending
            if not clamped_any:
                for idx, fr, _, _ in pending:
                    sizes[idx] = unit * fr
                break

    return [max(1.0, s) for s in sizes]


def _parse_grid_line_spec(val: str, num_tracks: int):
    """
    Parses a CSS `grid-column` / `grid-row` value like:
    - 'span 2' -> (None, 2)
    - '1 / 3' -> (0, 2)
    - '1 / -1' -> (0, num_tracks)
    - '2 / span 2' -> (1, 2)
    - '2' -> (1, 1)
    Returns `(start_0based_or_None, span_int)`.
    """
    if not val:
        return (None, 1)
    raw = str(val).strip().lower()
    if raw in ("auto", ""):
        return (None, 1)

    def _resolve_line(tok: str):
        tok = tok.strip()
        try:
            num = int(tok)
        except ValueError:
            return None
        if num > 0:
            return num - 1
        if num < 0:
            return max(0, num_tracks + 1 + num)
        return 0

    if "/" in raw:
        left, right = [p.strip() for p in raw.split("/", 1)]
        if left.startswith("span "):
            try:
                sp = max(1, int(left.split()[1]))
            except (IndexError, ValueError):
                sp = 1
            end_idx = _resolve_line(right)
            if end_idx is not None:
                return (max(0, end_idx - sp), sp)
            return (None, sp)

        start_idx = _resolve_line(left)
        if right.startswith("span "):
            try:
                sp = max(1, int(right.split()[1]))
            except (IndexError, ValueError):
                sp = 1
            return (start_idx, sp)
        end_idx = _resolve_line(right)
        if start_idx is not None and end_idx is not None:
            return (min(start_idx, end_idx), max(1, abs(end_idx - start_idx)))
        return (start_idx, 1)

    if raw.startswith("span "):
        try:
            sp = max(1, int(raw.split()[1]))
        except (IndexError, ValueError):
            sp = 1
        return (None, sp)

    start_idx = _resolve_line(raw)
    return (start_idx, 1)


def _extract_grid_decls(decls_text: str) -> tuple:
    """
    Splits a CSS declaration block into `(cleaned_rcss_decls, container_spec, item_spec)`.
    """
    raw_decls = _split_top_level(decls_text, ";")
    kept = []
    container = {}
    item = {}
    is_grid = False

    gap_val = None
    row_gap_val = None
    col_gap_val = None
    padding_l = padding_r = 0.0
    border_l = border_r = 0.0

    for raw in raw_decls:
        s = raw.strip()
        if not s:
            continue
        if ":" not in s:
            kept.append(raw)
            continue

        prop, val = s.split(":", 1)
        prop_l = prop.strip().lower()
        val_s = val.strip()
        imp = ""
        if val_s.lower().endswith("!important"):
            imp = " !important"
            val_s = val_s[:-len("!important")].strip()

        if prop_l == "display" and val_s.lower() in ("grid", "inline-grid"):
            is_grid = True
            container["display"] = val_s.lower()
            kept.append(f"display: flex{imp}")
            kept.append("flex-direction: row")
            kept.append("flex-wrap: wrap")
            kept.append("align-content: flex-start")
            kept.append("box-sizing: border-box")
            continue

        if prop_l in _GRID_CONTAINER_PROPS:
            container[prop_l] = val_s
            if prop_l == "grid-gap":
                gap_val = val_s
                kept.append(f"gap: {val_s}{imp}")
            elif prop_l == "place-items":
                parts = _tokenize_ws(val_s)
                if parts:
                    kept.append(f"align-items: {parts[0]}{imp}")
            continue

        if prop_l in _GRID_ITEM_PROPS:
            item[prop_l] = val_s
            continue

        # Track gap/padding/border so solver knows exact inner width
        if prop_l == "gap":
            gap_val = val_s
        elif prop_l in ("row-gap", "grid-row-gap"):
            row_gap_val = val_s
            if prop_l == "grid-row-gap":
                kept.append(f"row-gap: {val_s}{imp}")
                continue
        elif prop_l in ("column-gap", "grid-column-gap"):
            col_gap_val = val_s
            if prop_l == "grid-column-gap":
                kept.append(f"column-gap: {val_s}{imp}")
                continue
        elif prop_l == "padding":
            toks = _tokenize_ws(val_s)
            if len(toks) == 1:
                padding_l = padding_r = _parse_len_dp(toks[0])
            elif len(toks) == 2:
                padding_l = padding_r = _parse_len_dp(toks[1])
            elif len(toks) >= 4:
                padding_r = _parse_len_dp(toks[1])
                padding_l = _parse_len_dp(toks[3])
        elif prop_l == "padding-left":
            padding_l = _parse_len_dp(val_s)
        elif prop_l == "padding-right":
            padding_r = _parse_len_dp(val_s)
        elif prop_l == "border":
            toks = _tokenize_ws(val_s)
            if toks:
                bw = _parse_len_dp(toks[0])
                border_l = border_r = bw
        elif prop_l == "border-width":
            bw = _parse_len_dp(_tokenize_ws(val_s)[0]) if _tokenize_ws(val_s) else 0.0
            border_l = border_r = bw

        kept.append(raw)

    if is_grid or container:
        if gap_val:
            gt = _tokenize_ws(gap_val)
            rg = _parse_len_dp(gt[0]) if len(gt) >= 1 else 0.0
            cg = _parse_len_dp(gt[1]) if len(gt) >= 2 else rg
            container.setdefault("row_gap_dp", rg)
            container.setdefault("col_gap_dp", cg)
        if row_gap_val:
            container["row_gap_dp"] = _parse_len_dp(row_gap_val)
        if col_gap_val:
            container["col_gap_dp"] = _parse_len_dp(col_gap_val)
        container.setdefault("row_gap_dp", 0.0)
        container.setdefault("col_gap_dp", 0.0)
        container["horiz_inset_dp"] = padding_l + padding_r + border_l + border_r

    cleaned = "; ".join(k.strip().rstrip(";") for k in kept if k.strip())
    if cleaned:
        cleaned += ";"
    return (cleaned, container if is_grid else {}, item)


def _selector_matches(selector: str, tag: str, elem_id: str, classes: set) -> bool:
    """Simple CSS selector matcher supporting `#id`, `.class`, `tag`, and compound forms."""
    sel = selector.strip()
    if not sel or ":" in sel or ">" in sel or "+" in sel or "~" in sel:
        # Take the last compound part after descendant/child combinators
        parts = re.split(r'[\s>+~]+', sel)
        sel = parts[-1] if parts else ""
        if not sel:
            return False
        # Strip pseudo-classes
        sel = sel.split(":", 1)[0].strip()
        if not sel:
            return False

    # Parse tag, #id, .classes from compound selector
    m_tag = re.match(r'^([A-Za-z][A-Za-z0-9_-]*)', sel)
    if m_tag and m_tag.group(1).lower() != tag.lower():
        return False
    for m_id in re.finditer(r'#([A-Za-z0-9_-]+)', sel):
        if m_id.group(1) != elem_id:
            return False
    for m_cls in re.finditer(r'\.([A-Za-z0-9_-]+)', sel):
        if m_cls.group(1) not in classes:
            return False
    return bool(m_tag or "#" in sel or "." in sel)


def preprocess_grid_css(css_text: str) -> tuple:
    """
    Scans a stylesheet for CSS Grid rules, translates `display: grid` into RmlUi-safe flex
    rules, strips non-RmlUi `grid-*` properties, and returns `(cleaned_css, rules_dict)`.
    """
    rules = {"containers": [], "items": []}
    if not css_text:
        return (css_text, rules)

    low = css_text.lower()
    if "grid" not in low and "place-items" not in low and "justify-items" not in low:
        return (css_text, rules)

    # Inline style string (no braces)
    if "{" not in css_text:
        cleaned, c_spec, i_spec = _extract_grid_decls(css_text)
        return (cleaned, {"inline_container": c_spec, "inline_item": i_spec})

    out = []
    n = len(css_text)
    i = 0

    while i < n:
        if css_text[i:i + 2] == "/*":
            end = css_text.find("*/", i + 2)
            if end == -1:
                out.append(css_text[i:])
                break
            out.append(css_text[i:end + 2])
            i = end + 2
            continue

        brace_open = css_text.find("{", i)
        if brace_open == -1:
            out.append(css_text[i:])
            break

        header = css_text[i:brace_open]
        depth = 1
        j = brace_open + 1
        while j < n and depth > 0:
            if css_text[j:j + 2] == "/*":
                c_end = css_text.find("*/", j + 2)
                j = n if c_end == -1 else c_end + 2
                continue
            ch = css_text[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1

        body = css_text[brace_open + 1 : j - 1]
        header_s = header.strip()
        header_low = header_s.lower()

        if header_low.startswith("@keyframes") or header_low.startswith("@font-face"):
            out.append(header + "{" + body + "}")
        elif header_low.startswith("@media") or header_low.startswith("@supports"):
            inner_css, inner_rules = preprocess_grid_css(body)
            rules["containers"].extend(inner_rules.get("containers", []))
            rules["items"].extend(inner_rules.get("items", []))
            out.append(header + "{" + inner_css + "}")
        else:
            body_low = body.lower()
            if "grid" in body_low or "place-items" in body_low or "justify-items" in body_low:
                cleaned_body, c_spec, i_spec = _extract_grid_decls(body)
                selectors = [s.strip() for s in _split_top_level(header_s, ",") if s.strip()]
                if c_spec:
                    for sel in selectors:
                        rules["containers"].append((sel, dict(c_spec)))
                if i_spec:
                    for sel in selectors:
                        rules["items"].append((sel, dict(i_spec)))
                out.append(header + "{\n    " + cleaned_body + "\n}")
            else:
                out.append(header + "{" + body + "}")

        i = j

    return ("".join(out), rules)


class _GridHtmlTransformer(HTMLParser):
    """
    Walks HTML/RML markup, identifies CSS Grid containers and direct children,
    ensures each has a DOM id, strips inline grid-* properties, and builds GridPlans.
    """
    def __init__(self, grid_rules: dict):
        super().__init__(convert_charrefs=False)
        self.grid_rules = grid_rules or {"containers": [], "items": []}
        self.out = []
        self.plans = []
        self._stack = []  # list of dicts: {tag, is_grid_container, plan_entry}
        self._auto_counter = 0

    def _next_id(self, prefix: str) -> str:
        self._auto_counter += 1
        return f"__bl_grid_{prefix}_{self._auto_counter}"

    def _match_specs(self, tag: str, elem_id: str, classes: set, inline_style: str):
        c_spec = {}
        i_spec = {}
        for sel, spec in self.grid_rules.get("containers", ()):
            if _selector_matches(sel, tag, elem_id, classes):
                c_spec.update(spec)
        for sel, spec in self.grid_rules.get("items", ()):
            if _selector_matches(sel, tag, elem_id, classes):
                i_spec.update(spec)

        cleaned_style = inline_style
        if inline_style and ("grid" in inline_style.lower() or "place-items" in inline_style.lower() or "justify-items" in inline_style.lower()):
            cleaned_style, in_c, in_i = _extract_grid_decls(inline_style)
            if in_c:
                c_spec.update(in_c)
            if in_i:
                i_spec.update(in_i)

        return (cleaned_style, c_spec, i_spec)

    def _format_start_tag(self, tag: str, attrs: list, self_closing: bool) -> str:
        attr_strs = []
        for k, v in attrs:
            if v is None:
                attr_strs.append(k)
            else:
                escaped = str(v).replace('"', "&quot;")
                attr_strs.append(f'{k}="{escaped}"')
        inner = (" " + " ".join(attr_strs)) if attr_strs else ""
        return f"<{tag}{inner}/>" if self_closing else f"<{tag}{inner}>"

    def _process_tag(self, tag: str, attrs: list, self_closing: bool):
        attr_dict = {k.lower(): v for k, v in attrs}
        elem_id = attr_dict.get("id", "") or ""
        classes = set((attr_dict.get("class", "") or "").split())
        inline_style = attr_dict.get("style", "") or ""

        cleaned_style, c_spec, i_spec = self._match_specs(tag, elem_id, classes, inline_style)
        parent = self._stack[-1] if self._stack else None
        is_grid_child = bool(parent and parent["is_grid_container"])
        is_grid_container = bool(c_spec)

        # Ensure deterministic IDs on grid containers and their direct children
        new_attrs = list(attrs)
        if (is_grid_container or is_grid_child) and not elem_id:
            elem_id = self._next_id("c" if is_grid_container else "i")
            new_attrs.append(("id", elem_id))

        if cleaned_style != inline_style:
            updated = []
            replaced = False
            for k, v in new_attrs:
                if k.lower() == "style":
                    if cleaned_style:
                        updated.append((k, cleaned_style))
                    replaced = True
                else:
                    updated.append((k, v))
            if not replaced and cleaned_style:
                updated.append(("style", cleaned_style))
            new_attrs = updated

        if is_grid_child:
            parent["plan"]["children"].append({
                "id": elem_id,
                "spec": i_spec,
            })

        plan_entry = None
        if is_grid_container:
            plan_entry = {
                "id": elem_id,
                "spec": c_spec,
                "children": [],
            }
            self.plans.append(plan_entry)

        self.out.append(self._format_start_tag(tag, new_attrs, self_closing))

        if not self_closing and tag.lower() not in _VOID_HTML_TAGS:
            self._stack.append({
                "tag": tag.lower(),
                "is_grid_container": is_grid_container,
                "plan": plan_entry,
            })

    def handle_starttag(self, tag, attrs):
        self._process_tag(tag, attrs, self_closing=False)

    def handle_startendtag(self, tag, attrs):
        self._process_tag(tag, attrs, self_closing=True)

    def handle_endtag(self, tag):
        self.out.append(f"</{tag}>")
        t_low = tag.lower()
        while self._stack:
            top = self._stack.pop()
            if top["tag"] == t_low:
                break

    def handle_data(self, data):
        self.out.append(data)

    def handle_entityref(self, name):
        self.out.append(f"&{name};")

    def handle_charref(self, name):
        self.out.append(f"&#{name};")

    def handle_comment(self, data):
        self.out.append(f"<!--{data}-->")


def prepare_grid_html(rml_body: str, grid_rules: dict) -> tuple:
    """
    Transforms `rml_body` to ensure grid containers and direct children have IDs and clean styles.
    Returns `(transformed_rml_body, grid_plans)`.
    """
    if not rml_body:
        return (rml_body, [])
    has_rule_containers = bool(grid_rules and grid_rules.get("containers"))
    has_inline_grid = "grid" in rml_body.lower()
    if not has_rule_containers and not has_inline_grid:
        return (rml_body, [])

    parser = _GridHtmlTransformer(grid_rules)
    try:
        parser.feed(rml_body)
        parser.close()
    except Exception:
        return (rml_body, [])
    return ("".join(parser.out), parser.plans)


def _place_grid_items(children: list, num_cols: int) -> tuple:
    """
    Runs CSS Grid auto-placement algorithm for `children` across `num_cols` columns.
    Returns `(placements, total_rows, needs_2d_positioning)`.
    Each placement is `(child_dict, col_start, col_span, row_start, row_span)`.
    """
    occupied = set()
    placements = []
    needs_2d = False
    cursor_row = 0
    cursor_col = 0
    max_row = 0

    for child in children:
        spec = child.get("spec") or {}
        col_raw = spec.get("grid-column", "")
        if not col_raw and ("grid-column-start" in spec or "grid-column-end" in spec):
            cs = spec.get("grid-column-start", "auto")
            ce = spec.get("grid-column-end", "")
            col_raw = f"{cs} / {ce}" if ce else cs

        row_raw = spec.get("grid-row", "")
        if not row_raw and ("grid-row-start" in spec or "grid-row-end" in spec):
            rs = spec.get("grid-row-start", "auto")
            re_ = spec.get("grid-row-end", "")
            row_raw = f"{rs} / {re_}" if re_ else rs

        if "grid-area" in spec and not col_raw and not row_raw:
            parts = [p.strip() for p in spec["grid-area"].split("/")]
            if len(parts) >= 4:
                row_raw = f"{parts[0]} / {parts[2]}"
                col_raw = f"{parts[1]} / {parts[3]}"
            elif len(parts) >= 2:
                row_raw = parts[0]
                col_raw = parts[1]

        c_start, c_span = _parse_grid_line_spec(col_raw, num_cols)
        r_start, r_span = _parse_grid_line_spec(row_raw, 100)
        c_span = max(1, min(c_span, num_cols))
        r_span = max(1, r_span)

        if r_span > 1 or r_start is not None:
            needs_2d = True

        if c_start is not None:
            c_start = max(0, min(c_start, num_cols - 1))
            c_span = max(1, min(c_span, num_cols - c_start))

        # Place cell
        if r_start is not None and c_start is not None:
            r, c = r_start, c_start
        elif r_start is not None:
            r = r_start
            c = 0
            while c <= num_cols - c_span:
                if all((r + dr, c + dc) not in occupied for dr in range(r_span) for dc in range(c_span)):
                    break
                c += 1
            if c > num_cols - c_span:
                c = 0
        elif c_start is not None:
            c = c_start
            # Find first row where cells are all free
            r = 0
            while any((r + dr, c + dc) in occupied for dr in range(r_span) for dc in range(c_span)):
                r += 1
            if (r, c) != (cursor_row, cursor_col):
                needs_2d = True
        else:
            # Standard dense/sparse auto-flow from cursor
            r, c = cursor_row, cursor_col
            while True:
                if c + c_span > num_cols:
                    r += 1
                    c = 0
                if all((r + dr, c + dc) not in occupied for dr in range(r_span) for dc in range(c_span)):
                    break
                c += 1
            cursor_row = r
            cursor_col = c + c_span
            if cursor_col >= num_cols:
                cursor_row += 1
                cursor_col = 0

        for dr in range(r_span):
            for dc in range(c_span):
                occupied.add((r + dr, c + dc))
        max_row = max(max_row, r + r_span)
        placements.append((child, c, c_span, r, r_span))

    return (placements, max_row, needs_2d)


def apply_grid_layouts(doc, grid_plans: list, dp_ratio: float = 1.0) -> bool:
    """
    Solves all registered CSS Grid containers inside `doc` for the current container widths.
    Applies exact dp track widths (and 2D absolute positioning when row spans are present).
    Returns True if any DOM properties were modified.
    """
    if not grid_plans or not doc or not getattr(doc, "_document", None):
        return False

    dp = max(0.5, float(dp_ratio))
    unit = "dp" if getattr(doc, "hi_dpi", True) else "px"
    changed = False

    # Solve outermost grids first (order in plans is pre-order traversal)
    for plan in grid_plans:
        cid = plan["id"]
        spec = plan["spec"]
        children = plan["children"]
        if not children:
            continue

        c_elem = doc.get_element_by_id(cid)
        if not c_elem or not c_elem.is_valid():
            continue

        raw_w = float(c_elem.get_offset_width())
        if raw_w <= 1.0:
            raw_w = float(getattr(doc, "width", 240))
        container_dp_w = raw_w / dp
        inner_w = max(20.0, container_dp_w - float(spec.get("horiz_inset_dp", 0.0)))

        col_gap = float(spec.get("col_gap_dp", 0.0))
        row_gap = float(spec.get("row_gap_dp", 0.0))
        col_template = spec.get("grid-template-columns", "1fr")
        row_template = spec.get("grid-template-rows", "")
        auto_row_raw = spec.get("grid-auto-rows", "")

        col_tracks = parse_track_list(col_template, inner_w, col_gap, item_count=len(children))
        col_sizes = resolve_track_sizes(col_tracks, inner_w, col_gap)
        num_cols = max(1, len(col_sizes))

        placements, total_rows, needs_2d = _place_grid_items(children, num_cols)

        # Compute column x-offsets
        col_offsets = []
        acc_x = 0.0
        for s in col_sizes:
            col_offsets.append(acc_x)
            acc_x += s + col_gap

        # Parse explicit row heights if provided
        row_tracks = parse_track_list(row_template, 100.0, row_gap, item_count=total_rows) if row_template else []
        auto_row_dp = _parse_len_dp(auto_row_raw, default=0.0) if auto_row_raw else 0.0

        if not needs_2d:
            # Clean Flexbox wrap mode: exact track widths, native dynamic height!
            c_elem.set_property("display", "flex")
            c_elem.set_property("flex-direction", "row")
            c_elem.set_property("flex-wrap", "wrap")
            c_elem.set_property("align-content", "flex-start")
            c_elem.set_property("column-gap", f"{col_gap:.2f}{unit}")
            c_elem.set_property("row-gap", f"{row_gap:.2f}{unit}")

            for child, c_idx, c_span, r_idx, _r_span in placements:
                ch_el = doc.get_element_by_id(child["id"])
                if not ch_el or not ch_el.is_valid():
                    continue
                span_w = sum(col_sizes[c_idx : c_idx + c_span]) + col_gap * (c_span - 1)
                # Guard 0.25dp rounding tolerance so last item in row never accidentally wraps
                safe_w = max(1.0, span_w - 0.35)
                ch_el.set_property("box-sizing", "border-box")
                ch_el.set_property("width", f"{safe_w:.2f}{unit}")
                ch_el.set_property("flex-shrink", "0")
                ch_el.set_property("flex-grow", "0")

                row_h = 0.0
                if r_idx < len(row_tracks) and row_tracks[r_idx]["kind"] == "fixed":
                    row_h = row_tracks[r_idx]["value"]
                elif auto_row_dp > 0.0:
                    row_h = auto_row_dp
                if row_h > 0.0:
                    ch_el.set_property("height", f"{row_h:.2f}{unit}")
                changed = True
        else:
            # Full 2D Grid placement mode (row spans / explicit 2D coordinates)
            # Pass 1: apply widths and measure single-row children to compute auto row heights
            row_heights = [0.0] * max(1, total_rows)
            for r_idx in range(total_rows):
                if r_idx < len(row_tracks) and row_tracks[r_idx]["kind"] == "fixed":
                    row_heights[r_idx] = row_tracks[r_idx]["value"]
                elif auto_row_dp > 0.0:
                    row_heights[r_idx] = auto_row_dp

            for child, c_idx, c_span, r_idx, r_span in placements:
                ch_el = doc.get_element_by_id(child["id"])
                if not ch_el or not ch_el.is_valid():
                    continue
                span_w = sum(col_sizes[c_idx : c_idx + c_span]) + col_gap * (c_span - 1)
                ch_el.set_property("box-sizing", "border-box")
                ch_el.set_property("width", f"{max(1.0, span_w):.2f}{unit}")

            # Refresh layout once so natural heights are accurate
            if doc._context and doc._context.is_valid():
                doc._context.update()

            for child, c_idx, c_span, r_idx, r_span in placements:
                ch_el = doc.get_element_by_id(child["id"])
                if not ch_el or not ch_el.is_valid():
                    continue
                nat_h = max(24.0, float(ch_el.get_offset_height()) / dp)
                if r_span == 1:
                    if row_heights[r_idx] <= 0.0:
                        row_heights[r_idx] = nat_h
                    else:
                        row_heights[r_idx] = max(row_heights[r_idx], nat_h)
                else:
                    # Distribute across spanned rows if auto
                    per = max(24.0, (nat_h - row_gap * (r_span - 1)) / r_span)
                    for dr in range(r_span):
                        if row_heights[r_idx + dr] <= 0.0:
                            row_heights[r_idx + dr] = per

            for r_idx in range(len(row_heights)):
                if row_heights[r_idx] <= 0.0:
                    row_heights[r_idx] = 32.0

            row_offsets = []
            acc_y = 0.0
            for rh in row_heights:
                row_offsets.append(acc_y)
                acc_y += rh + row_gap
            total_h = max(1.0, acc_y - (row_gap if row_heights else 0.0))

            c_elem.set_property("display", "block")
            c_elem.set_property("position", "relative")
            c_elem.set_property("height", f"{total_h:.2f}{unit}")

            for child, c_idx, c_span, r_idx, r_span in placements:
                ch_el = doc.get_element_by_id(child["id"])
                if not ch_el or not ch_el.is_valid():
                    continue
                x = col_offsets[c_idx]
                y = row_offsets[r_idx]
                span_w = sum(col_sizes[c_idx : c_idx + c_span]) + col_gap * (c_span - 1)
                span_h = sum(row_heights[r_idx : r_idx + r_span]) + row_gap * (r_span - 1)
                ch_el.set_property("position", "absolute")
                ch_el.set_property("left", f"{x:.2f}{unit}")
                ch_el.set_property("top", f"{y:.2f}{unit}")
                ch_el.set_property("width", f"{max(1.0, span_w):.2f}{unit}")
                ch_el.set_property("height", f"{max(1.0, span_h):.2f}{unit}")
                changed = True

    return changed
