"""
CSS Animations (@keyframes, animation*) and Transitions (transition*) preprocessor for BlendCSS.

Translates standard W3C CSS animation & transition syntax (including timing keywords like
`ease`, `ease-in-out`, `cubic-bezier(...)`, `ms` durations, standard CSS `animation:` token
ordering, and `animation-*` / `transition-*` longhands) into RmlUi 6.4 native RCSS syntax,
and reports animation/transition metadata so UICssDocument & GpuManager can tick frames smoothly
at 60 FPS only when needed.
"""

import re

_TIME_RE = re.compile(r'^(-?(?:\d+(?:\.\d+)?|\.\d+))(ms|s)$', re.IGNORECASE)
_NUMBER_RE = re.compile(r'^\d+(?:\.\d+)?$')
_CUBIC_BEZIER_RE = re.compile(
    r'^cubic-bezier\(\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)$',
    re.IGNORECASE,
)

# Standard CSS timing function -> RmlUi native tween function
_CSS_TO_RML_TWEEN = {
    "linear": "linear",
    "ease": "cubic-in-out",
    "ease-in": "quadratic-in",
    "ease-out": "quadratic-out",
    "ease-in-out": "quadratic-in-out",
    "step-start": "linear",
    "step-end": "linear",
}

# Native RmlUi tween names (passed through directly)
_RML_NATIVE_TWEENS = frozenset({
    "linear",
    "quadratic-in", "quadratic-out", "quadratic-in-out",
    "cubic-in", "cubic-out", "cubic-in-out",
    "quartic-in", "quartic-out", "quartic-in-out",
    "quintic-in", "quintic-out", "quintic-in-out",
    "sine-in", "sine-out", "sine-in-out",
    "circular-in", "circular-out", "circular-in-out",
    "exponential-in", "exponential-out", "exponential-in-out",
    "elastic-in", "elastic-out", "elastic-in-out",
    "back-in", "back-out", "back-in-out",
    "bounce-in", "bounce-out", "bounce-in-out",
})

_ANIM_DIRECTIONS = frozenset({"normal", "reverse", "alternate", "alternate-reverse"})
_ANIM_FILL_MODES = frozenset({"none", "forwards", "backwards", "both"})
_ANIM_PLAY_STATES = frozenset({"running", "paused"})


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


def parse_time_seconds(token: str):
    """Parses a CSS time literal ('250ms', '0.4s') into float seconds, or None."""
    m = _TIME_RE.match(token.strip())
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    return val / 1000.0 if unit == "ms" else val


def format_seconds(sec: float) -> str:
    if abs(sec) < 1e-6:
        return "0s"
    s = f"{sec:.4f}".rstrip("0").rstrip(".")
    return f"{s}s"


def map_timing_function(token: str):
    """Maps a CSS timing-function token to an RmlUi tween name, or None if not a timing function."""
    low = token.strip().lower()
    if low in _RML_NATIVE_TWEENS:
        return low
    if low in _CSS_TO_RML_TWEEN:
        return _CSS_TO_RML_TWEEN[low]
    if low.startswith("steps("):
        return "linear"
    m = _CUBIC_BEZIER_RE.match(low)
    if m:
        try:
            x1, y1, x2, y2 = (float(m.group(i)) for i in range(1, 5))
            if y2 > 1.02 or y1 > 1.02:
                return "back-out"
            if y1 < -0.02 or y2 < -0.02:
                return "back-in"
            if x1 < 0.25 and x2 < 0.65:
                return "cubic-out"
            if x1 > 0.35 and x2 > 0.75:
                return "cubic-in"
            if abs(x1 - y1) < 0.08 and abs(x2 - y2) < 0.08:
                return "linear"
            return "cubic-in-out"
        except ValueError:
            return "cubic-in-out"
    return None


def normalize_transition_value(raw_val: str) -> tuple:
    """
    Translates a standard CSS `transition` shorthand value into RmlUi RCSS syntax.
    Returns `(normalized_value, max_duration_seconds)`.
    """
    val = raw_val.strip()
    if not val or val.lower() == "none":
        return ("none", 0.0)

    out_items = []
    max_dur = 0.0

    for item in _split_top_level(val, ","):
        tokens = _tokenize_ws(item)
        if not tokens:
            continue
        if len(tokens) == 1 and tokens[0].lower() == "none":
            out_items.append("none")
            continue

        prop_name = None
        times = []
        tween = None

        for tok in tokens:
            sec = parse_time_seconds(tok)
            if sec is not None:
                times.append(sec)
                continue
            mapped_tween = map_timing_function(tok)
            if mapped_tween is not None and tween is None:
                tween = mapped_tween
                continue
            if prop_name is None:
                prop_name = tok

        if prop_name is None:
            prop_name = "all"
        duration = times[0] if len(times) >= 1 else 0.25
        delay = times[1] if len(times) >= 2 else 0.0
        tween = tween or "cubic-in-out"

        total = max(0.0, duration) + max(0.0, delay)
        if total > max_dur:
            max_dur = total

        parts = [prop_name, format_seconds(max(0.0, duration)), tween]
        if delay > 1e-6:
            parts.append(format_seconds(delay))
        out_items.append(" ".join(parts))

    return (", ".join(out_items) if out_items else "none", max_dur)


def normalize_animation_value(raw_val: str) -> tuple:
    """
    Translates a standard CSS `animation` shorthand value into RmlUi RCSS syntax:
    `<duration> [<tween>] [<iterations>] [alternate] [<delay>] <keyframe-name>`
    Returns `(normalized_value, has_active_anim, max_duration_seconds)`.
    """
    val = raw_val.strip()
    if not val or val.lower() == "none":
        return ("none", False, 0.0)

    out_items = []
    has_anim = False
    max_dur = 0.0

    for item in _split_top_level(val, ","):
        tokens = _tokenize_ws(item)
        if not tokens:
            continue
        if len(tokens) == 1 and tokens[0].lower() == "none":
            out_items.append("none")
            continue

        times = []
        tween = None
        iterations = None
        direction = None
        keyframe_name = None

        for tok in tokens:
            low = tok.lower()
            sec = parse_time_seconds(tok)
            if sec is not None:
                times.append(sec)
                continue
            if low == "infinite" or _NUMBER_RE.match(low):
                if iterations is None:
                    iterations = low
                    continue
            mapped_tween = map_timing_function(tok)
            if mapped_tween is not None and tween is None:
                tween = mapped_tween
                continue
            if low in _ANIM_DIRECTIONS:
                direction = low
                continue
            if low in _ANIM_FILL_MODES or low in _ANIM_PLAY_STATES:
                continue
            # Otherwise, this is the keyframe name
            if keyframe_name is None:
                keyframe_name = tok

        if not keyframe_name:
            continue

        has_anim = True
        duration = times[0] if len(times) >= 1 else 1.0
        delay = times[1] if len(times) >= 2 else 0.0
        tween = tween or "linear"

        if iterations == "infinite":
            max_dur = max(max_dur, 1e9)
        else:
            count = float(iterations) if iterations else 1.0
            max_dur = max(max_dur, max(0.0, duration) * count + max(0.0, delay))

        # RmlUi RCSS syntax: <duration> <tween> [<iterations>] [alternate] [<delay>] <keyframe-name>
        parts = [format_seconds(max(0.001, duration)), tween]
        if iterations is not None:
            parts.append(iterations)
        if direction in ("alternate", "alternate-reverse"):
            parts.append("alternate")
        if delay > 1e-6:
            parts.append(format_seconds(delay))
        parts.append(keyframe_name)
        out_items.append(" ".join(parts))

    return (", ".join(out_items) if out_items else "none", has_anim, max_dur)


def _rewrite_rule_declarations(decls_text: str, info: dict) -> str:
    """Rewrites animation/transition shorthand & longhand declarations inside one CSS rule block."""
    raw_decls = _split_top_level(decls_text, ";")
    kept = []
    anim_lh = {}
    trans_lh = {}

    for raw in raw_decls:
        stripped = raw.strip()
        if not stripped:
            continue
        if ":" not in stripped:
            kept.append(raw)
            continue

        prop, val = stripped.split(":", 1)
        prop_l = prop.strip().lower()
        val_s = val.strip()
        important = ""
        if val_s.lower().endswith("!important"):
            important = " !important"
            val_s = val_s[:-len("!important")].strip()

        if prop_l == "animation":
            norm, has_a, dur = normalize_animation_value(val_s)
            if has_a:
                info["has_animations"] = True
                info["max_anim_duration"] = max(info["max_anim_duration"], dur)
            kept.append(f"    animation: {norm}{important}")
        elif prop_l.startswith("animation-"):
            anim_lh[prop_l] = (val_s, important)
        elif prop_l == "transition":
            norm, dur = normalize_transition_value(val_s)
            if norm != "none":
                info["has_transitions"] = True
                info["max_transition_duration"] = max(info["max_transition_duration"], dur)
            kept.append(f"    transition: {norm}{important}")
        elif prop_l.startswith("transition-"):
            trans_lh[prop_l] = (val_s, important)
        else:
            kept.append(raw)

    # Synthesize animation shorthand from animation-* longhands
    if anim_lh and "animation-name" in anim_lh:
        names = [s.strip() for s in _split_top_level(anim_lh["animation-name"][0], ",") if s.strip()]
        durs = [s.strip() for s in _split_top_level(anim_lh.get("animation-duration", ("1s", ""))[0], ",")]
        timings = [s.strip() for s in _split_top_level(anim_lh.get("animation-timing-function", ("ease", ""))[0], ",")]
        delays = [s.strip() for s in _split_top_level(anim_lh.get("animation-delay", ("0s", ""))[0], ",")]
        iters = [s.strip() for s in _split_top_level(anim_lh.get("animation-iteration-count", ("1", ""))[0], ",")]
        dirs = [s.strip() for s in _split_top_level(anim_lh.get("animation-direction", ("normal", ""))[0], ",")]
        imp = anim_lh["animation-name"][1]

        combined_items = []
        for idx, name in enumerate(names):
            d = durs[idx % len(durs)] if durs else "1s"
            t = timings[idx % len(timings)] if timings else "ease"
            dl = delays[idx % len(delays)] if delays else "0s"
            it = iters[idx % len(iters)] if iters else "1"
            dr = dirs[idx % len(dirs)] if dirs else "normal"
            combined_items.append(f"{name} {d} {t} {dl} {it} {dr}")

        norm, has_a, dur = normalize_animation_value(", ".join(combined_items))
        if has_a:
            info["has_animations"] = True
            info["max_anim_duration"] = max(info["max_anim_duration"], dur)
        kept.append(f"    animation: {norm}{imp}")

    # Synthesize transition shorthand from transition-* longhands
    if trans_lh and ("transition-property" in trans_lh or "transition-duration" in trans_lh):
        props = [s.strip() for s in _split_top_level(trans_lh.get("transition-property", ("all", ""))[0], ",") if s.strip()]
        durs = [s.strip() for s in _split_top_level(trans_lh.get("transition-duration", ("0.25s", ""))[0], ",")]
        timings = [s.strip() for s in _split_top_level(trans_lh.get("transition-timing-function", ("ease", ""))[0], ",")]
        delays = [s.strip() for s in _split_top_level(trans_lh.get("transition-delay", ("0s", ""))[0], ",")]
        imp = trans_lh.get("transition-property", trans_lh.get("transition-duration", ("", "")))[1]

        combined_items = []
        for idx, pr in enumerate(props):
            d = durs[idx % len(durs)] if durs else "0.25s"
            t = timings[idx % len(timings)] if timings else "ease"
            dl = delays[idx % len(delays)] if delays else "0s"
            combined_items.append(f"{pr} {d} {t} {dl}")

        norm, dur = normalize_transition_value(", ".join(combined_items))
        if norm != "none":
            info["has_transitions"] = True
            info["max_transition_duration"] = max(info["max_transition_duration"], dur)
        kept.append(f"    transition: {norm}{imp}")

    if not kept:
        return ""
    return ";\n".join(k.rstrip(";") for k in kept) + ";"


def preprocess_animations_and_transitions(css_text: str) -> tuple:
    """
    Preprocesses standard CSS `@keyframes`, `animation*`, and `transition*` rules into RmlUi RCSS.
    Works on both full stylesheets and inline style strings.
    Returns `(processed_css, info_dict)`.
    """
    info = {
        "has_keyframes": False,
        "has_animations": False,
        "has_transitions": False,
        "max_transition_duration": 0.0,
        "max_anim_duration": 0.0,
    }
    if not css_text:
        return (css_text, info)

    low_all = css_text.lower()
    if (
        "@keyframes" not in low_all
        and "animation" not in low_all
        and "transition" not in low_all
    ):
        return (css_text, info)

    if "@keyframes" in low_all:
        info["has_keyframes"] = True

    # Fast path for inline style attributes (no '{' / '}')
    if "{" not in css_text:
        rewritten = _rewrite_rule_declarations(css_text, info)
        return (rewritten, info)

    # Walk CSS top-level blocks, skipping @keyframes bodies (their inner keyframes stay intact)
    # and recursing into @media blocks.
    out = []
    n = len(css_text)
    i = 0

    while i < n:
        # Preserve comments verbatim
        if css_text[i:i + 2] == "/*":
            end = css_text.find("*/", i + 2)
            if end == -1:
                out.append(css_text[i:])
                break
            out.append(css_text[i:end + 2])
            i = end + 2
            continue

        # Find next '{'
        brace_open = css_text.find("{", i)
        if brace_open == -1:
            out.append(css_text[i:])
            break

        header = css_text[i:brace_open]
        # Find matching '}' respecting nested braces and comments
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
        header_low = header.strip().lower()

        if header_low.startswith("@keyframes") or header_low.startswith("@-webkit-keyframes"):
            info["has_keyframes"] = True
            clean_header = re.sub(r'@-webkit-keyframes\b', '@keyframes', header, flags=re.IGNORECASE)
            out.append(clean_header + "{" + body + "}")
        elif header_low.startswith("@media") or header_low.startswith("@supports"):
            inner_css, inner_info = preprocess_animations_and_transitions(body)
            info["has_keyframes"] = info["has_keyframes"] or inner_info["has_keyframes"]
            info["has_animations"] = info["has_animations"] or inner_info["has_animations"]
            info["has_transitions"] = info["has_transitions"] or inner_info["has_transitions"]
            info["max_transition_duration"] = max(
                info["max_transition_duration"], inner_info["max_transition_duration"]
            )
            info["max_anim_duration"] = max(
                info["max_anim_duration"], inner_info["max_anim_duration"]
            )
            out.append(header + "{" + inner_css + "}")
        elif header_low.startswith("@font-face"):
            out.append(header + "{" + body + "}")
        else:
            body_low = body.lower()
            if "animation" in body_low or "transition" in body_low:
                new_body = "\n" + _rewrite_rule_declarations(body, info) + "\n"
                out.append(header + "{" + new_body + "}")
            else:
                out.append(header + "{" + body + "}")

        i = j

    return ("".join(out), info)
