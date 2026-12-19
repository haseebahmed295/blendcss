import os
import re
import time
import html as _html_mod
import inspect
import math
import bpy
import gpu
import mathutils
import numpy as np
from gpu_extras.batch import batch_for_shader
from .base import UIElement
from .binding import (
    PropBinding,
    ToggleBinding,
    ChoiceBinding,
    TextBinding,
    TextInputBinding,
    DropdownBinding,
    OperatorBinding,
    _merge_operator_props,
    safe_eval_math,
)
from .specialty import (
    ColorBinding,
    CurveBinding,
    ColorRampBinding,
    ReorderListBinding,
)
from .dropdown import DropdownOverlay
from .css_shaders import CssEffectsState
from .css_grid import (
    preprocess_grid_css,
    prepare_grid_html,
    apply_grid_layouts,
)
from .css_anim import preprocess_animations_and_transitions
from .theme import BlenderTheme
from ..core.rmlui_bridge import (
    HAS_RMLUI,
    rmlui_engine,
    ensure_rmlui_initialised,
    load_font,
    get_loaded_font_families,
    get_default_ui_font,
    register_loaded_font_family,
    get_init_generation,
    register_image as _register_rml_image,
    unregister_image as _unregister_rml_image,
)
from ..core.draw_utils import GpuDrawManager


CSS_TO_BLENDER_CURSOR = {
    "auto": None,
    "default": None,
    "pointer": "HAND_POINT",
    "hand": "HAND_POINT",
    "grab": "HAND",
    "grabbing": "HAND_CLOSED",
    "text": "TEXT",
    "vertical-text": "TEXT",
    "ew-resize": "SCROLL_X",
    "col-resize": "SCROLL_X",
    "e-resize": "SCROLL_X",
    "w-resize": "SCROLL_X",
    "ns-resize": "SCROLL_Y",
    "row-resize": "SCROLL_Y",
    "n-resize": "SCROLL_Y",
    "s-resize": "SCROLL_Y",
    "move": "SCROLL_XY",
    "all-scroll": "SCROLL_XY",
    "nesw-resize": "SCROLL_XY",
    "nwse-resize": "SCROLL_XY",
    "crosshair": "CROSSHAIR",
    "cell": "CROSS",
    "wait": "WAIT",
    "progress": "WAIT",
    "not-allowed": "STOP",
    "no-drop": "STOP",
    "copy": "COPY",
    "zoom-in": "ZOOM_IN",
    "zoom-out": "ZOOM_OUT",
    "none": "NONE",
}


def map_css_cursor(css_cursor: str):
    """Maps a CSS cursor string to a Blender window cursor enum, or None for default."""
    if not css_cursor:
        return None
    for part in str(css_cursor).split(","):
        token = part.strip().lower()
        if not token or token.startswith("url("):
            continue
        if token in CSS_TO_BLENDER_CURSOR:
            return CSS_TO_BLENDER_CURSOR[token]
        return None
    return None


def _wrap_event_callback(callback):
    """Adapts zero-required-arg Python callbacks (including `lambda x=i: ...`) to RmlUi listeners."""
    if not callable(callback):
        return callback
    try:
        sig = inspect.signature(callback)
        accepts_required_pos = any(
            p.kind == inspect.Parameter.VAR_POSITIONAL
            or (
                p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                and p.default is inspect.Parameter.empty
            )
            for p in sig.parameters.values()
        )
        if not accepts_required_pos:
            return lambda _ev: callback()
    except (ValueError, TypeError):
        pass
    return callback


class UICssDocument(UIElement):
    """
    Hardware-accelerated HTML/CSS widget powered by RmlUi.
    Renders modern web layouts (Flexbox, rounded corners, box shadows, gradients, hover states, fonts)
    directly into Blender's N-Panel using single-pass SSAA, pixel-exact 1:1 FreeType text, and native HiDPI scaling.
    """

    _SHADER = None
    _BLIT_SHADER = None
    _DUMMY_TEXTURE = None
    _CONTEXT_COUNTER = 0
    _TEXTURES = {}
    _TEXTURES_GEN = -1
    _ACTIVE_BLENDER_CURSOR = None
    _ACTIVE_CURSOR_WINDOW = None
    _ACTIVE_CURSOR_WINDOW_PTR = 0
    _ACTIVE_CURSOR_OWNER = None
    MAX_OFFSCREEN_DIM = 4096

    _PX_UNIT_RE = re.compile(r'(?<=[:\s,(])(-?(?:\d+(?:\.\d+)?|\.\d+))px\b')
    _INLINE_STYLE_RE = re.compile(r'(\bstyle\s*=\s*)(["\'])(.*?)\2', re.IGNORECASE | re.DOTALL)
    _STYLE_TAG_RE = re.compile(r'(<style\b[^>]*>)(.*?)(</style>)', re.IGNORECASE | re.DOTALL)
    _GRADIENT_BG_RE = re.compile(
        r'\bbackground(?:-image)?\s*:\s*(?=(?:repeating-)?(?:linear|radial|conic)-gradient\s*\()',
        re.IGNORECASE,
    )
    _GRADIENT_VALUE_RE = re.compile(
        r'^(?:repeating-)?(?:linear|radial|conic)-gradient\s*\(',
        re.IGNORECASE,
    )
    _EXPLICIT_ROOT_ID_RE = re.compile(r'\bid\s*=\s*["\'](?:native_root|content_root|root|body)["\']')
    _FONT_FACE_BLOCK_RE = re.compile(r'@font-face\s*\{([^}]*)\}', re.IGNORECASE | re.DOTALL)
    _FONT_FAMILY_DECL_RE = re.compile(r'\bfont-family\s*:\s*([^;{}]+?)(?=\s*(?:;|}|$))', re.IGNORECASE)
    _FONT_WEIGHT_DECL_RE = re.compile(r'\bfont-weight\s*:\s*([^;{}]+?)(?=\s*(?:;|}|$))', re.IGNORECASE)
    _TEXT_SHADOW_DECL_RE = re.compile(r'\btext-shadow\s*:\s*([^;{}]+?)(?=\s*(?:;|}|$))', re.IGNORECASE)
    _LENGTH_TOKEN_RE = re.compile(r'^-?(?:\d+(?:\.\d+)?|\.\d+)(?:px|dp|em|rem|%)?$', re.IGNORECASE)
    _ROOT_SELECTOR_RE = re.compile(r'(?<![A-Za-z0-9_-]):root(?=\s*[{,.:#\[])')

    _CSS_FONT_WEIGHT_KEYWORDS = {
        "thin": "100",
        "hairline": "100",
        "extralight": "200",
        "extra-light": "200",
        "ultralight": "200",
        "ultra-light": "200",
        "light": "300",
        "semilight": "350",
        "regular": "400",
        "medium": "500",
        "semibold": "600",
        "semi-bold": "600",
        "demibold": "600",
        "demi-bold": "600",
        "extrabold": "800",
        "extra-bold": "800",
        "ultrabold": "800",
        "ultra-bold": "800",
        "black": "900",
        "heavy": "900",
    }

    def __init__(
        self,
        rml: str = "",
        rml_file: str = None,
        css: str = "",
        css_file: str = None,
        x: int = 0,
        y: int = 0,
        width: int = 240,
        height: int = 300,
        auto_width: bool = True,
        anti_aliasing: bool = True,
        scale: float = 4.0,
        hi_dpi: bool = True,
        dp_ratio: float = None,
        base_dir: str = None,
        sync_theme: bool = True,
        html: str = None,
        html_file: str = None,
        auto_height: bool = None,
        space_type: str = "VIEW_3D",
    ):
        super().__init__(x=x, y=y, width=width, height=height)
        self.auto_width = bool(auto_width)
        self.auto_height = bool(auto_width) if auto_height is None else bool(auto_height)
        self._space_type = str(space_type or "VIEW_3D")
        self.anti_aliasing = anti_aliasing
        self.scale = float(scale) if anti_aliasing else 1.0
        self.hi_dpi = bool(hi_dpi)
        self.dp_ratio = float(dp_ratio) if dp_ratio is not None else None
        self._dp_ratio = 1.0
        self.base_dir = base_dir
        self.sync_theme_enabled = bool(sync_theme)
        self._theme_sig = None
        self._theme_overrides = {}
        self.rml = rml if rml else (html or "")
        self.rml_file = rml_file if rml_file else html_file
        self.css = css
        self.css_file = css_file
        self.content_height = height
        self.parent_height = height

        self._context = None
        self._document = None
        self._is_ready = False
        self._last_mouse_pos = (-1, -1)
        self._needs_update = True
        self._offscreen_fb = None
        self._offscreen_tex = None
        self._effective_scale = 1

        # Reactive Data Bindings & Scrubbing/Editing State
        self.bindings = {}
        self._reactive_bindings = []
        self._hidden_displays = {}
        self._syncing_bindings = False
        self._scrub_binding = None
        self._pending_mousedown_binding = None
        self._scrub_start_mouse = (0, 0)
        self._scrub_last_mouse = (0, 0)
        self._scrub_start_val = 0.0
        self._scrub_has_dragged = False
        self._edit_binding = None
        self._edit_buffer = ""

        # Blender Specialty GPU Widgets (ColorPicker, CurveEditor, ColorRamp, ReorderList)
        self._specialty_widgets = []
        self._active_specialty_drag = None

        # Text Inputs, Dropdowns, CSS Grid & Animations state
        self._text_input_bindings = {}
        self._dropdown_bindings = {}
        self._active_dropdown = None
        self._pending_text_input_binding = None
        self._text_edit_binding = None
        self._text_edit_buffer = ""
        self._text_edit_cursor = 0
        self._text_edit_sel_anchor = None
        self._text_drag_selecting = False
        self._text_last_click_time = 0.0
        self._caret_visible = True
        self._in_rml_event = 0
        self._grid_plans = []
        self._grid_last_width = -1
        self._has_animations = False
        self._has_transitions = False
        self._max_transition_dur = 0.0
        self._anim_active_until = 0.0
        self._last_theme_check = 0.0
        self._bindings_synced_at = 0.0

        self._last_vertex_bytes = b""
        self._last_frame_sig = None
        self._destroyed = False
        self._effects = CssEffectsState()

        UICssDocument._CONTEXT_COUNTER += 1
        self._context_name = f"blendcss_rmlui_ctx_{UICssDocument._CONTEXT_COUNTER}"

        self._init_rmlui()

    def destroy(self):
        """Releases RmlUi context, document, and offscreen buffer."""
        if getattr(self, "_destroyed", False):
            return
        self._destroyed = True
        if self._edit_binding:
            try:
                self._commit_inline_edit()
            except Exception:
                pass
        self._active_specialty_drag = None
        if UICssDocument._ACTIVE_CURSOR_OWNER is self:
            self.restore_cursor(owner=self)
        self.bindings.clear()
        self._reactive_bindings.clear()
        self._specialty_widgets.clear()
        self._hidden_displays.clear()

        doc_ref = self._document
        self._document = None
        ctx_name = self._context_name
        self._context = None
        self._offscreen_fb = None
        self._offscreen_tex = None

        def _finalize_rml_destroy():
            if doc_ref and doc_ref.is_valid():
                try:
                    doc_ref.close()
                except Exception:
                    pass
            if HAS_RMLUI and hasattr(rmlui_engine, "remove_context") and ctx_name:
                try:
                    rmlui_engine.remove_context(ctx_name)
                except Exception:
                    pass
            return None

        # Never delete the C++ Rml::Context while an RmlUi event callback is still on the stack
        if getattr(self, "_in_rml_event", 0) > 0:
            try:
                bpy.app.timers.register(_finalize_rml_destroy, first_interval=0.0)
            except Exception:
                pass
        else:
            _finalize_rml_destroy()

        self._last_vertex_bytes = b""
        self._last_frame_sig = None
        if hasattr(self, "_effects") and self._effects is not None:
            self._effects.reset()
        self._context = None
        self._is_ready = False

    def __del__(self):
        try:
            self.destroy()
        except Exception:
            pass

    @classmethod
    def get_shader(cls):
        """Creates or returns cached GPUShader for RmlUi geometry."""
        if cls._SHADER is None:
            info = gpu.types.GPUShaderCreateInfo()
            info.push_constant('MAT4', 'ModelViewProjectionMatrix')
            info.push_constant('INT', 'useTexture')
            info.sampler(0, 'FLOAT_2D', 'image')

            info.vertex_in(0, 'VEC2', 'pos')
            info.vertex_in(1, 'VEC2', 'texCoord')
            info.vertex_in(2, 'VEC4', 'color')

            stage = gpu.types.GPUStageInterfaceInfo('rmlui_shader_iface')
            stage.smooth('VEC2', 'vTexCoord')
            stage.smooth('VEC4', 'vColor')
            info.vertex_out(stage)

            info.vertex_source('''
            void main() {
                vTexCoord = texCoord;
                vColor = color;
                gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0);
            }
            ''')

            info.fragment_out(0, 'VEC4', 'FragColor')
            info.fragment_source('''
            void main() {
                if (useTexture == 1) {
                    FragColor = vColor * texture(image, vTexCoord);
                } else {
                    FragColor = vColor;
                }
            }
            ''')
            cls._SHADER = gpu.shader.create_from_info(info)
        return cls._SHADER

    @classmethod
    def get_blit_shader(cls):
        """Creates or returns cached GPUShader for exact SSAA box-resolve blitting."""
        if cls._BLIT_SHADER is None:
            info = gpu.types.GPUShaderCreateInfo()
            info.push_constant('MAT4', 'ModelViewProjectionMatrix')
            info.push_constant('VEC2', 'texelSize')
            info.push_constant('INT', 'ssaaScale')
            info.sampler(0, 'FLOAT_2D', 'image')

            info.vertex_in(0, 'VEC2', 'pos')
            info.vertex_in(1, 'VEC2', 'texCoord')

            stage = gpu.types.GPUStageInterfaceInfo('rmlui_blit_iface')
            stage.smooth('VEC2', 'vTexCoord')
            info.vertex_out(stage)

            info.vertex_source('''
            void main() {
                vTexCoord = texCoord;
                gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0);
            }
            ''')

            info.fragment_out(0, 'VEC4', 'FragColor')
            info.fragment_source('''
            void main() {
                if (ssaaScale <= 1 || ssaaScale == 2) {
                    FragColor = texture(image, vTexCoord);
                } else if (ssaaScale == 3) {
                    vec4 c0 = texture(image, vTexCoord + vec2(-1.0, -1.0) * texelSize);
                    vec4 c1 = texture(image, vTexCoord + vec2( 0.5, -1.0) * texelSize);
                    vec4 c2 = texture(image, vTexCoord + vec2(-1.0,  0.5) * texelSize);
                    vec4 c3 = texture(image, vTexCoord + vec2( 0.5,  0.5) * texelSize);
                    FragColor = (c0 + 2.0 * c1 + 2.0 * c2 + 4.0 * c3) / 9.0;
                } else {
                    vec4 c0 = texture(image, vTexCoord + vec2(-1.0, -1.0) * texelSize);
                    vec4 c1 = texture(image, vTexCoord + vec2( 1.0, -1.0) * texelSize);
                    vec4 c2 = texture(image, vTexCoord + vec2(-1.0,  1.0) * texelSize);
                    vec4 c3 = texture(image, vTexCoord + vec2( 1.0,  1.0) * texelSize);
                    FragColor = (c0 + c1 + c2 + c3) * 0.25;
                }
            }
            ''')
            cls._BLIT_SHADER = gpu.shader.create_from_info(info)
        return cls._BLIT_SHADER

    _BLIT_UNIT_BATCH = None
    _RML_VERTEX_DTYPE = np.dtype([('pos', '<f4', 2), ('uv', '<f4', 2), ('col', 'u1', 4)])

    @classmethod
    def get_blit_unit_batch(cls):
        """Cached static 4-vertex unit quad for offscreen blitting (~88 bytes VRAM)."""
        if cls._BLIT_UNIT_BATCH is None:
            cls._BLIT_UNIT_BATCH = batch_for_shader(
                cls.get_blit_shader(),
                'TRIS',
                {
                    "pos": ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
                    "texCoord": ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
                },
                indices=((0, 1, 2), (0, 2, 3)),
            )
        return cls._BLIT_UNIT_BATCH

    @classmethod
    def get_dummy_texture(cls):
        """1x1 white fallback texture for untextured draw passes."""
        if cls._DUMMY_TEXTURE is None:
            buf = gpu.types.Buffer('FLOAT', 4, [1.0, 1.0, 1.0, 1.0])
            cls._DUMMY_TEXTURE = gpu.types.GPUTexture((1, 1), format='RGBA8', data=buf)
        return cls._DUMMY_TEXTURE

    def _get_effective_scale(self) -> int:
        """Returns the integer SSAA factor clamped to MAX_OFFSCREEN_DIM (adaptive 1x during live drags/animations)."""
        if not self.anti_aliasing:
            return 1
        if (
            self._scrub_binding is not None
            or self._active_specialty_drag is not None
            or self.has_active_animation()
        ):
            return 1
        requested = max(1, min(4, int(round(self.scale))))
        w = max(1, int(self.width))
        h = max(1, int(self.height))
        for candidate in (requested, 2, 1):
            if candidate <= requested and w * candidate <= self.MAX_OFFSCREEN_DIM and h * candidate <= self.MAX_OFFSCREEN_DIM:
                return candidate
        return 1

    def _ensure_offscreen(self):
        """Ensures the offscreen texture and framebuffer match widget dimensions and SSAA scale."""
        eff_scale = self._get_effective_scale()
        doc_w = max(1, int(self.width))
        doc_h = max(1, int(self.height))
        target_w = doc_w * eff_scale
        target_h = doc_h * eff_scale

        if (
            self._offscreen_fb is not None
            and self._offscreen_tex is not None
            and self._offscreen_tex.width == target_w
            and self._offscreen_tex.height == target_h
            and self._effective_scale == eff_scale
        ):
            return (self._offscreen_fb, self._offscreen_tex)

        try:
            tex = gpu.types.GPUTexture((target_w, target_h), format='RGBA8')
            tex.filter_mode(eff_scale > 1)
            tex.extend_mode('EXTEND')
            fb = gpu.types.GPUFrameBuffer(color_slots=tex)
            self._offscreen_tex = tex
            self._offscreen_fb = fb
            self._effective_scale = eff_scale
            self._needs_update = True
            return (fb, tex)
        except Exception as e:
            print(f"[blendcss] Failed to allocate offscreen framebuffer ({target_w}x{target_h}): {e}")
            self._offscreen_fb = None
            self._offscreen_tex = None
            self._effective_scale = 1
            return (None, None)

    @classmethod
    def _convert_css_px_to_dp(cls, css_text: str) -> str:
        """Converts CSS length px units to RmlUi density-independent dp units."""
        if not css_text:
            return css_text
        return cls._PX_UNIT_RE.sub(r'\1dp', css_text)

    @classmethod
    def _convert_value_px_to_dp(cls, value: str) -> str:
        """Converts standalone CSS property values such as '12px' or '4px 8px' to dp."""
        if not value:
            return value
        return cls._convert_css_px_to_dp(" " + str(value))[1:]

    @classmethod
    def _split_top_level(cls, text: str, sep: str = ","):
        """Splits text on sep outside (...) and quotes."""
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

    @classmethod
    def _tokenize_ws_paren(cls, text: str):
        """Tokenizes whitespace-separated CSS tokens while keeping func(...) calls intact."""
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

    @classmethod
    def _extract_font_face_blocks(cls, css_text: str, declared_families: set):
        """Normalizes standard CSS @font-face blocks and protects them from px->dp/stack rewrites."""
        blocks = []

        def _repl_block(match):
            body = match.group(1)
            decls = cls._split_top_level(body, ";")
            normalized_decls = []
            for raw_decl in decls:
                decl = raw_decl.strip()
                if not decl or ":" not in decl:
                    continue
                prop, val = decl.split(":", 1)
                prop_l = prop.strip().lower()
                val_s = val.strip()

                if prop_l == "font-family":
                    fam_clean = val_s.strip().strip('"').strip("'").strip()
                    if fam_clean:
                        declared_families.add(fam_clean.lower())
                        register_loaded_font_family(fam_clean)
                        normalized_decls.append(f"font-family: {fam_clean}")
                elif prop_l == "src":
                    cleaned_srcs = []
                    for entry in cls._split_top_level(val_s, ","):
                        part = entry.strip()
                        if not part or part.lower().startswith("local("):
                            continue
                        part = re.sub(r'\b(?:format|tech)\s*\([^)]*\)', '', part, flags=re.IGNORECASE).strip()
                        url_m = re.match(r'^url\s*\((.*)\)$', part, re.IGNORECASE | re.DOTALL)
                        if url_m:
                            part = url_m.group(1).strip()
                        part = part.strip().strip('"').strip("'").strip().replace("\\", "/")
                        if part:
                            cleaned_srcs.append(part)
                    if cleaned_srcs:
                        normalized_decls.append("src: " + ", ".join(cleaned_srcs))
                elif prop_l == "font-weight":
                    kw = val_s.lower()
                    mapped = cls._CSS_FONT_WEIGHT_KEYWORDS.get(kw, val_s)
                    normalized_decls.append(f"font-weight: {mapped}")
                else:
                    normalized_decls.append(f"{prop_l}: {val_s}")

            token = f"/*__BLENDCSS_FF_{len(blocks)}__*/"
            block_str = "@font-face {\n    " + ";\n    ".join(normalized_decls) + ";\n}" if normalized_decls else ""
            blocks.append((token, block_str))
            return token

        out = cls._FONT_FACE_BLOCK_RE.sub(_repl_block, css_text)
        return out, blocks

    @classmethod
    def _resolve_font_family_decls(cls, css_text: str, declared_families: set) -> str:
        """Resolves CSS comma-separated font-family fallback stacks to the first loaded font family."""
        available = set(get_loaded_font_families()) | set(declared_families)
        default_font = get_default_ui_font()

        def _repl(match):
            raw_val = match.group(1).strip()
            important = ""
            if raw_val.lower().endswith("!important"):
                important = " !important"
                raw_val = raw_val[:-len("!important")].strip()

            chosen = None
            for part in cls._split_top_level(raw_val, ","):
                cand = part.strip().strip('"').strip("'").strip()
                if not cand:
                    continue
                if cand.lower() in available:
                    chosen = cand
                    break

            if chosen is None:
                chosen = default_font
            return f"font-family: {chosen}{important}"

        return cls._FONT_FAMILY_DECL_RE.sub(_repl, css_text)

    @classmethod
    def _normalize_font_weight_decls(cls, css_text: str) -> str:
        """Normalizes extended CSS font-weight keywords (light, medium, semibold, etc.) to numbers."""
        def _repl(match):
            raw_val = match.group(1).strip()
            important = ""
            if raw_val.lower().endswith("!important"):
                important = " !important"
                raw_val = raw_val[:-len("!important")].strip()
            mapped = cls._CSS_FONT_WEIGHT_KEYWORDS.get(raw_val.lower(), raw_val)
            return f"font-weight: {mapped}{important}"

        return cls._FONT_WEIGHT_DECL_RE.sub(_repl, css_text)

    @classmethod
    def _normalize_text_shadow_decls(cls, css_text: str) -> str:
        """Translates standard CSS text-shadow into RmlUi font-effect shadow/glow."""
        def _is_zero_len(tok: str) -> bool:
            num_str = re.sub(r'[a-zA-Z%]+$', '', tok.strip())
            try:
                return abs(float(num_str)) < 1e-6
            except ValueError:
                return False

        def _repl(match):
            raw_val = match.group(1).strip()
            important = ""
            if raw_val.lower().endswith("!important"):
                important = " !important"
                raw_val = raw_val[:-len("!important")].strip()
            if raw_val.lower() == "none":
                return f"font-effect: none{important}"

            first_shadow = cls._split_top_level(raw_val, ",")[0].strip()
            tokens = cls._tokenize_ws_paren(first_shadow)
            lengths = []
            colors = []
            for tok in tokens:
                if cls._LENGTH_TOKEN_RE.match(tok):
                    lengths.append(tok if re.search(r'[a-zA-Z%]$', tok) else ("0px" if _is_zero_len(tok) else f"{tok}px"))
                else:
                    colors.append(tok)

            if len(lengths) < 2:
                return match.group(0)

            ox, oy = lengths[0], lengths[1]
            blur = lengths[2] if len(lengths) >= 3 else "0px"
            color = colors[0] if colors else "#000000cc"
            if _is_zero_len(blur):
                return f"font-effect: shadow({ox} {oy} {color}){important}"
            return f"font-effect: glow(0px {blur} {ox} {oy} {color}){important}"

        return cls._TEXT_SHADOW_DECL_RE.sub(_repl, css_text)

    _PREPROCESS_CSS_CACHE = {}
    _PREPROCESS_CSS_CACHE_MAX = 64

    @classmethod
    def _preprocess_css(
        cls,
        css_text: str,
        convert_px: bool,
        declared_families: set = None,
        grid_rules_out: dict = None,
        anim_info_out: dict = None,
    ) -> str:
        """Normalizes fonts, @font-face, CSS Grid, animations/transitions, font stacks, text-shadow, gradients, and px->dp units."""
        if not css_text:
            return css_text
        cache_key = (css_text, bool(convert_px))
        cached = cls._PREPROCESS_CSS_CACHE.get(cache_key)
        if cached is not None:
            out, cached_families, g_rules, a_meta = cached
            if declared_families is not None and cached_families:
                declared_families.update(cached_families)
            if grid_rules_out is not None and isinstance(g_rules, dict):
                grid_rules_out.setdefault("containers", []).extend(g_rules.get("containers", []))
                grid_rules_out.setdefault("items", []).extend(g_rules.get("items", []))
            if anim_info_out is not None and isinstance(a_meta, dict):
                anim_info_out.update(a_meta)
            return out

        families = set()
        out, ff_blocks = cls._extract_font_face_blocks(css_text, families)
        out = cls._ROOT_SELECTOR_RE.sub("body", out)
        out, g_rules = preprocess_grid_css(out)
        if grid_rules_out is not None and isinstance(g_rules, dict):
            grid_rules_out.setdefault("containers", []).extend(g_rules.get("containers", []))
            grid_rules_out.setdefault("items", []).extend(g_rules.get("items", []))
        out, a_meta = preprocess_animations_and_transitions(out)
        if anim_info_out is not None and isinstance(a_meta, dict):
            anim_info_out.update(a_meta)
        out = cls._resolve_font_family_decls(out, families)
        out = cls._normalize_font_weight_decls(out)
        out = cls._normalize_text_shadow_decls(out)
        out = cls._GRADIENT_BG_RE.sub("decorator: ", out)
        if convert_px:
            out = cls._convert_css_px_to_dp(out)
        for token, block_str in ff_blocks:
            out = out.replace(token, block_str)

        if declared_families is not None and families:
            declared_families.update(families)
        if len(cls._PREPROCESS_CSS_CACHE) >= cls._PREPROCESS_CSS_CACHE_MAX:
            cls._PREPROCESS_CSS_CACHE.pop(next(iter(cls._PREPROCESS_CSS_CACHE)))
        cls._PREPROCESS_CSS_CACHE[cache_key] = (out, frozenset(families), g_rules, a_meta)
        return out

    @classmethod
    def _convert_rml_px_to_dp(cls, rml_text: str) -> str:
        """Converts px units to dp strictly inside <style> blocks and inline style attributes."""
        return cls._preprocess_rml(rml_text, convert_px=True)

    @classmethod
    def _preprocess_rml(
        cls,
        rml_text: str,
        convert_px: bool,
        declared_families: set = None,
        grid_rules_out: dict = None,
    ) -> str:
        """Preprocesses <style> blocks and inline style attributes cleanly."""
        if not rml_text:
            return rml_text
        families = declared_families if declared_families is not None else set()
        converted = cls._STYLE_TAG_RE.sub(
            lambda m: m.group(1) + cls._preprocess_css(
                m.group(2), convert_px, declared_families=families, grid_rules_out=grid_rules_out,
            ) + m.group(3),
            rml_text,
        )
        converted = cls._INLINE_STYLE_RE.sub(
            lambda m: m.group(1) + m.group(2) + cls._preprocess_css(
                m.group(3), convert_px, declared_families=families,
            ) + m.group(2),
            converted,
        )
        return converted

    def _get_target_dp_ratio(self) -> float:
        """Returns the target density-independent pixel ratio for this document."""
        if not self.hi_dpi:
            return 1.0
        if self.dp_ratio is not None:
            return max(0.5, float(self.dp_ratio))
        return max(0.5, float(BlenderTheme.get_ui_scale()))

    def _sync_dp_ratio(self) -> bool:
        """Synchronizes RmlUi context dp_ratio with Blender's active UI scale."""
        target = self._get_target_dp_ratio()
        if abs(target - self._dp_ratio) > 1e-3:
            prev_dp = max(0.5, self._dp_ratio)
            self._dp_ratio = target
            if self._context and self._context.is_valid():
                if hasattr(self._context, "set_dp_ratio"):
                    self._context.set_dp_ratio(target)
                # Keep context dimensions proportional on live ui_scale changes before update_layout()
                if self._document is not None:
                    if not self.auto_width:
                        self.width = max(40, int(round(self.base_width * target)))
                    else:
                        self.width = max(40, int(round(self.width * (target / prev_dp))))
                    self.height = max(1, int(round(self.height * (target / prev_dp))))
                    self._context.set_dimensions(int(self.width), int(self.height))
            self._needs_update = True
            return True
        return False

    def _init_rmlui(self):
        if not HAS_RMLUI:
            return

        if not ensure_rmlui_initialised():
            return

        target_dp = self._get_target_dp_ratio()
        init_w = max(1, int(round(self.base_width * target_dp)))
        init_h = max(1, int(round(self.base_height * target_dp)))
        self.width = init_w
        self.height = init_h
        self.content_height = init_h
        self.parent_height = init_h

        self._context = rmlui_engine.create_context(self._context_name, init_w, init_h)
        self._sync_dp_ratio()
        self.load_content(rml=self.rml, rml_file=self.rml_file, css=self.css, css_file=self.css_file)

    def load_content(
        self,
        rml: str = "",
        rml_file: str = None,
        css: str = "",
        css_file: str = None,
        base_dir: str = None,
        html: str = None,
        html_file: str = None,
    ):
        """Loads or reloads HTML/RML content and CSS stylesheet."""
        if not self._context or not self._context.is_valid():
            return

        if base_dir is not None:
            self.base_dir = base_dir
        effective_base_dir = self.base_dir

        src_rml = rml if rml else (html or "")
        src_rml_file = rml_file if rml_file else html_file

        self.rml = src_rml
        self.rml_file = src_rml_file
        self.css = css or ""
        self.css_file = css_file

        # 1. Read files if provided
        final_css = css or ""
        if css_file and os.path.isfile(css_file):
            with open(css_file, "r", encoding="utf-8") as f:
                final_css += "\n" + f.read()

        final_rml = src_rml
        if src_rml_file and os.path.isfile(src_rml_file):
            with open(src_rml_file, "r", encoding="utf-8") as f:
                final_rml = f.read()

        # 2. Automatically wrap plain HTML snippets with RmlUi structure if needed
        wrapped_rml = self._wrap_rml(final_rml, final_css)

        # 3. Clear old bindings and close previous document if replacing an existing one
        if self._document and self._document.is_valid():
            self.unbind_all()
            self._hidden_displays.clear()
            self._document.close()

        # 4. Load into RmlUi with base URL for relative images/SVGs
        if effective_base_dir:
            base_url = os.path.abspath(effective_base_dir).replace("\\", "/").rstrip("/") + "/"
        elif src_rml_file:
            base_url = os.path.abspath(src_rml_file).replace("\\", "/")
        else:
            base_url = ""

        self._document = self._context.load_document_from_string(wrapped_rml, base_url)
        if self._document and self._document.is_valid():
            self._document.show()
            if self.sync_theme_enabled:
                self.sync_theme(force=True)
            self._grid_last_width = -1
            if self._grid_plans:
                self._context.update()
                apply_grid_layouts(self, self._grid_plans, dp_ratio=self._dp_ratio)
                self._grid_last_width = int(self.width)
            self._is_ready = True
            self.tag_update()

    def set_theme_override(self, overrides: dict = None):
        """Overrides specific --bl-* CSS theme custom properties (or pass None to clear)."""
        if not overrides:
            self._theme_overrides = {}
        else:
            cleaned = {}
            for k, v in overrides.items():
                key = str(k).strip()
                if not key:
                    continue
                if not key.startswith("--"):
                    key = f"--{key.lstrip('-')}"
                cleaned[key] = str(v)
            self._theme_overrides = cleaned
        if self.sync_theme_enabled:
            self.sync_theme(force=True)
            self.tag_update()

    def sync_theme(self, force: bool = False) -> bool:
        """Synchronizes Blender's live theme variables (--bl-*) and dark/light media queries into RmlUi."""
        if not self.sync_theme_enabled:
            return False
        if not self._context or not self._context.is_valid() or not self._document or not self._document.is_valid():
            return False

        now = time.monotonic()
        if not force and self._theme_sig is not None and (now - self._last_theme_check) < 0.5:
            return False
        self._last_theme_check = now

        sig = BlenderTheme.get_theme_signature(use_dp=self.hi_dpi, overrides=self._theme_overrides)
        if not force and sig == self._theme_sig:
            return False

        is_dark = bool(sig[0])
        css_vars = BlenderTheme.get_css_vars(use_dp=self.hi_dpi, overrides=self._theme_overrides)

        if hasattr(self._document, "set_property"):
            for k, v in css_vars.items():
                self._document.set_property(k, v)
        if hasattr(self._document, "set_class"):
            self._document.set_class("bl-theme-dark", is_dark)
            self._document.set_class("bl-theme-light", not is_dark)
        if hasattr(self._context, "activate_theme"):
            self._context.activate_theme("dark", is_dark)
            self._context.activate_theme("light", not is_dark)

        self._theme_sig = sig
        self._needs_update = True
        return True

    def register_image(
        self,
        name: str,
        source,
        width: int = None,
        height: int = None,
        flip_y: bool = None,
        premultiply: bool = True,
    ) -> str:
        """Registers or updates an in-memory image (bpy.types.Image, NumPy array, or RGBA bytes)."""
        uri = _register_rml_image(
            name=name,
            source=source,
            width=width,
            height=height,
            flip_y=flip_y,
            premultiply=premultiply,
        )
        self.tag_update()
        return uri

    def unregister_image(self, name: str):
        """Unregisters an in-memory image by name or blendcss:// URI."""
        _unregister_rml_image(name)
        self.tag_update()

    def _wrap_rml(self, rml_body: str, css_styles: str) -> str:
        """Wraps HTML body content into a valid RML document with Blender UI font defaults."""
        grid_rules = {"containers": [], "items": []}
        if "<rml>" in rml_body or "<html" in rml_body:
            out = self._preprocess_rml(rml_body, convert_px=self.hi_dpi, grid_rules_out=grid_rules)
            out, grid_plans = prepare_grid_html(out, grid_rules)
            self._grid_plans = grid_plans
            return out

        default_font = get_default_ui_font()
        theme_var_decls = ""
        default_text_color = "#f1f5f9"
        if self.sync_theme_enabled:
            vars_map = BlenderTheme.get_css_vars(use_dp=self.hi_dpi, overrides=self._theme_overrides)
            theme_var_decls = "\n            ".join(f"{k}: {v};" for k, v in vars_map.items())
            default_text_color = "var(--bl-text)"

        default_css = f"""
        body {{
            {theme_var_decls}
            font-family: {default_font};
            font-size: 13px;
            color: {default_text_color};
            width: 100%;
            height: 100%;
            margin: 0px;
            padding: 0px;
            box-sizing: border-box;
        }}
        #__blendcss_root__ {{
            display: flex;
            flex-direction: column;
            width: 100%;
            margin: 0px;
            padding: 0px;
            box-sizing: border-box;
        }}
        .is-disabled {{
            opacity: 0.45;
            cursor: not-allowed;
        }}
        """
        utility_css = """
        .bl-hidden {
            display: none;
        }
        """
        declared_families = set()
        grid_rules = {}
        anim_info = {}
        combined_css = self._preprocess_css(
            default_css + "\n" + (css_styles or "") + "\n" + utility_css,
            convert_px=self.hi_dpi,
            declared_families=declared_families,
            grid_rules_out=grid_rules,
            anim_info_out=anim_info,
        )
        self._apply_anim_metadata(anim_info)
        tagged_body, grid_plans = prepare_grid_html(rml_body, grid_rules)
        body_content = self._preprocess_rml(
            tagged_body,
            convert_px=self.hi_dpi,
            declared_families=declared_families,
        )
        self._grid_plans = grid_plans
        if self.auto_height and not self._EXPLICIT_ROOT_ID_RE.search(body_content):
            body_content = f'<div id="__blendcss_root__">{body_content}</div>'

        return f"""<rml>
<head>
    <style>
        {combined_css}
    </style>
</head>
<body>
    {body_content}
</body>
</rml>"""

    def _apply_anim_metadata(self, anim_info: dict):
        self._has_animations = bool(anim_info.get("has_animations", False))
        self._has_transitions = bool(anim_info.get("has_transitions", False))
        self._max_transition_dur = float(anim_info.get("max_transition_duration", 0.0))
        if self._has_animations:
            dur = float(anim_info.get("max_anim_duration", 0.0))
            if dur > 0.0:
                self._anim_active_until = max(self._anim_active_until, time.monotonic() + min(dur, 1e9))

    def notify_transition_activity(self, duration: float = None):
        """Activates the 60fps transition frame ticker for the duration of active CSS transitions."""
        if not self._has_transitions and duration is None:
            return
        dur = float(duration) if duration is not None else max(0.25, self._max_transition_dur)
        self._anim_active_until = max(self._anim_active_until, time.monotonic() + dur + 0.15)

    def has_active_animation(self) -> bool:
        """Returns True if this document has active CSS animations or transitions."""
        if not self.visible or not self._is_ready or not self._context or not self._context.is_valid():
            return False
        if self._has_animations:
            return True
        return time.monotonic() < self._anim_active_until

    def tick_animation(self) -> bool:
        """Advances RmlUi animations/transitions by one frame; returns True if visual output changed."""
        if not self._context or not self._context.is_valid() or not self._is_ready:
            return False
        if self._has_animations or time.monotonic() < self._anim_active_until:
            self._context.update()
            self._context.render()
            cur_sig = self._current_frame_signature()
            if cur_sig != self._last_frame_sig:
                self._last_frame_sig = cur_sig
                self._needs_update = True
                return True
        return False

    def tag_update(self):
        """Tags document layout for re-computation and redraw."""
        self._needs_update = True
        if hasattr(GpuDrawManager, "tag_redraw_space"):
            GpuDrawManager.tag_redraw_space(self._space_type)
        else:
            GpuDrawManager.tag_redraw_all_3d_views()

    def measure_content_height(self) -> float:
        """Measures the actual document content height from RmlUi DOM tree."""
        if not self._document or not self._document.is_valid():
            return float(max(1, int(round(self.base_height * self._dp_ratio))))
        self._sync_dp_ratio()
        if self._needs_update and self._context and self._context.is_valid():
            self._context.update()
        root_ids = (
            ("native_root", "content_root", "root", "body", "__blendcss_root__")
            if self.auto_height
            else ("native_root", "content_root", "root", "body")
        )
        for elem_id in root_ids:
            elem = self._document.get_element_by_id(elem_id)
            if elem and elem.is_valid():
                h = float(elem.get_offset_height())
                if h > 1.0:
                    self.content_height = h
                    return h
        return float(max(1, int(round(self.base_height * self._dp_ratio))))

    def get_total_height(self) -> float:
        """Returns the stable requested content height to reserve space in Blender panel."""
        return float(self.measure_content_height())

    def update_layout(self, parent_width: int, parent_height: int):
        """Called by blendcss Canvas to auto-scale width and anchor flush to panel top."""
        dp_changed = self._sync_dp_ratio()
        needs_resize = False

        if self.auto_width and parent_width > 0:
            target_w = max(40, int(parent_width))
        else:
            target_w = max(40, int(round(self.base_width * self._dp_ratio)))

        if parent_height > 0:
            self.parent_height = max(1, int(parent_height))

        if target_w != self.width:
            self.width = target_w
            needs_resize = True
            if self._context and self._context.is_valid():
                self._context.set_dimensions(int(self.width), max(int(self.height), int(self.parent_height)))
                self._needs_update = True

        # Solve responsive CSS Grid layouts whenever width or dp_ratio changes
        if self._grid_plans and (needs_resize or dp_changed or self._grid_last_width != int(self.width)):
            if self._context and self._context.is_valid():
                self._context.update()
            if apply_grid_layouts(self, self._grid_plans, dp_ratio=self._dp_ratio):
                self._needs_update = True
            self._grid_last_width = int(self.width)

        measured_h = int(math.ceil(self.measure_content_height()))
        target_h = max(1, measured_h)
        if target_h != self.height:
            self.height = target_h
            needs_resize = True

        # Anchor flush to top of panel with 0 offset
        self.x = 0
        self.y = 0

        if (needs_resize or dp_changed) and self._context and self._context.is_valid():
            self._context.set_dimensions(int(self.width), int(self.height))
            self._needs_update = True

    def get_element_by_id(self, elem_id: str):
        """Returns the RmlElement wrapper for the given DOM id."""
        if not self._document or not self._document.is_valid():
            return None
        elem = self._document.get_element_by_id(elem_id)
        return elem if (elem and elem.is_valid()) else None

    def el(self, elem_id: str):
        """Returns a live ElementHandle proxy (`handle.text`, `handle.visible`, `handle.style(...)`) for `elem_id`."""
        from ..ui import ElementHandle
        return ElementHandle(self, elem_id)

    def __getitem__(self, elem_id: str):
        return self.el(elem_id)

    def on(self, elem_id: str, event_type: str, callback) -> bool:
        """Convenience method to bind an event callback to a DOM element (supports 0-arg or 1-arg callbacks)."""
        elem = self.get_element_by_id(elem_id)
        if elem:
            elem.add_event_listener(event_type, _wrap_event_callback(callback))
            return True
        return False

    def set_text(self, elem_id: str, text) -> bool:
        """Sets plain text inside a DOM element with HTML escaping and dirty-checking."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        escaped = _html_mod.escape("" if text is None else str(text), quote=False)
        if elem.get_inner_rml() != escaped:
            elem.set_inner_rml(escaped)
            self.tag_update()
        return True

    def get_text(self, elem_id: str, default: str = "") -> str:
        """Returns unescaped plain text inside a DOM element."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return default
        raw = elem.get_inner_rml() or ""
        if "<" in raw:
            raw = re.sub(r'<[^>]+>', '', raw)
        return _html_mod.unescape(raw)

    def set_html(self, elem_id: str, html: str) -> bool:
        """Sets raw HTML/RML markup inside a DOM element with px->dp preprocessing and dirty-checking."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        rml_str = "" if html is None else str(html)
        if "style" in rml_str.lower():
            rml_str = self._preprocess_rml(rml_str, convert_px=self.hi_dpi)
        if elem.get_inner_rml() != rml_str:
            elem.set_inner_rml(rml_str)
            self.tag_update()
        return True

    def get_html(self, elem_id: str, default: str = "") -> str:
        """Returns the inner RML/HTML markup of a DOM element."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return default
        return elem.get_inner_rml()

    def set_style(self, elem_id: str, prop=None, value=None, **styles) -> bool:
        """Sets CSS style property/properties on a DOM element (supports dict and kwargs like background_color=...)."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False

        updates = {}
        if isinstance(prop, dict):
            updates.update(prop)
        elif prop is not None:
            updates[str(prop)] = value

        for k, v in styles.items():
            updates[str(k).replace("_", "-")] = v

        if not updates:
            return True

        for raw_key, raw_val in updates.items():
            prop_name = str(raw_key).strip()
            if not prop_name:
                continue
            val_str = "" if raw_val is None else str(raw_val).strip()
            if prop_name.lower() in ("background", "background-image") and self._GRADIENT_VALUE_RE.match(val_str):
                prop_name = "decorator"
            if self.hi_dpi and "px" in val_str:
                val_str = self._convert_value_px_to_dp(val_str)
            elem.set_property(prop_name, val_str)

        self.notify_transition_activity()
        self.tag_update()
        return True

    def set_attr(self, elem_id: str, name: str, value) -> bool:
        """Sets an HTML attribute on a DOM element with dirty-checking."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        val_str = "" if value is None else str(value)
        if elem.get_attribute(name) != val_str:
            elem.set_attribute(name, val_str)
            self.tag_update()
        return True

    def get_attr(self, elem_id: str, name: str, default: str = "") -> str:
        """Reads an HTML attribute from a DOM element."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return default
        val = elem.get_attribute(name)
        return val if val != "" else default

    def set_class(self, elem_id: str, class_name: str, activate: bool) -> bool:
        """Adds or removes a CSS class from a DOM element (preserving class order and dirty-checking)."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        current = elem.get_attribute("class") or ""
        classes = [c for c in current.split() if c]
        changed = False
        if activate:
            if class_name not in classes:
                classes.append(class_name)
                changed = True
        else:
            if class_name in classes:
                classes = [c for c in classes if c != class_name]
                changed = True
        if changed:
            elem.set_attribute("class", " ".join(classes))
            self.notify_transition_activity()
            self.tag_update()
        return True

    def add_class(self, elem_id: str, class_name: str) -> bool:
        """Adds a CSS class to a DOM element."""
        return self.set_class(elem_id, class_name, True)

    def remove_class(self, elem_id: str, class_name: str) -> bool:
        """Removes a CSS class from a DOM element."""
        return self.set_class(elem_id, class_name, False)

    def toggle_class(self, elem_id: str, class_name: str) -> bool:
        """Toggles a CSS class on a DOM element and returns its new active state."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        new_state = not self.is_class_set(elem_id, class_name)
        self.set_class(elem_id, class_name, new_state)
        return new_state

    def is_class_set(self, elem_id: str, class_name: str) -> bool:
        """Returns True if a DOM element has the specified CSS class."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        current = elem.get_attribute("class") or ""
        return class_name in current.split()

    def set_visible(self, elem_id: str, visible: bool, display: str = None) -> bool:
        """Shows or hides a DOM element while remembering and restoring its prior CSS display mode."""
        elem = self.get_element_by_id(elem_id)
        if not elem:
            return False
        show_flag = bool(visible)
        self.set_class(elem_id, "bl-hidden", not show_flag)
        cur_disp = (elem.get_property("display") or "").strip().lower()
        if not show_flag:
            if elem_id not in self._hidden_displays and cur_disp != "none":
                self._hidden_displays[elem_id] = cur_disp if cur_disp else "block"
            if cur_disp != "none":
                elem.set_property("display", "none")
                self.tag_update()
            return True

        if display is not None:
            target_disp = str(display).strip()
            self._hidden_displays.pop(elem_id, None)
        elif elem_id in self._hidden_displays:
            target_disp = self._hidden_displays.pop(elem_id)
        else:
            target_disp = "block" if cur_disp == "none" else cur_disp

        if target_disp and cur_disp != target_disp.lower():
            elem.set_property("display", target_disp)
            self.tag_update()
        return True

    def show(self, elem_id: str, display: str = None) -> bool:
        """Shows a hidden DOM element, restoring its previous CSS display mode (or optional override)."""
        return self.set_visible(elem_id, True, display=display)

    def hide(self, elem_id: str) -> bool:
        """Hides a DOM element (collapsing it from layout flow)."""
        return self.set_visible(elem_id, False)

    def bind_number(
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
    ) -> PropBinding:
        """Binds a numeric object/RNA/dict property with two-way sync, drag-scrubbing, and math editing."""
        b = PropBinding(
            element_id=element_id,
            target=target,
            prop_name=prop_name,
            index=index,
            hit_id=hit_id,
            unit=unit,
            step=step,
            min_val=min_val,
            max_val=max_val,
            precision=precision,
            is_rotation=is_rotation,
            on_change=on_change,
            formatter=formatter,
        )
        self.bindings[element_id] = b
        cur_val = b.get_value()
        b._cached_val = cur_val
        elem = self.get_element_by_id(element_id)
        if elem and elem.is_valid():
            elem.set_inner_rml(b.format_value(cur_val))
            self.tag_update()

        target_hit_id = hit_id or element_id
        def _on_number_mousedown():
            if self.bindings.get(element_id) is b:
                self._pending_mousedown_binding = b
        self.on(target_hit_id, "mousedown", _on_number_mousedown)
        return b

    def bind_prop(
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
    ) -> PropBinding:
        """Alias for bind_number() (kept for backwards compatibility)."""
        return self.bind_number(
            element_id=element_id,
            target=target,
            prop_name=prop_name,
            index=index,
            hit_id=hit_id,
            unit=unit,
            step=step,
            min_val=min_val,
            max_val=max_val,
            precision=precision,
            is_rotation=is_rotation,
            on_change=on_change,
            formatter=formatter,
        )

    def bind_toggle(
        self,
        element_id: str,
        target,
        prop_name: str,
        active_class: str = "active",
        inactive_class: str = None,
        hit_id: str = None,
        on_change=None,
    ) -> ToggleBinding:
        """Binds a boolean object/RNA/dict property to a clickable toggle element via CSS class."""
        b = ToggleBinding(
            element_id=element_id,
            target=target,
            prop_name=prop_name,
            active_class=active_class,
            inactive_class=inactive_class,
            hit_id=hit_id,
            on_change=on_change,
        )
        b.attach(self)
        self._reactive_bindings.append(b)
        return b

    def bind_choice(
        self,
        items,
        target,
        prop_name: str,
        active_class: str = "active",
        on_change=None,
    ) -> ChoiceBinding:
        """Binds an enum/tab/swatch selector group (dict or list of (elem_id, value)) to an object or dict."""
        b = ChoiceBinding(
            items=items,
            target=target,
            prop_name=prop_name,
            active_class=active_class,
            on_change=on_change,
        )
        b.attach(self)
        self._reactive_bindings.append(b)
        return b

    def bind_text(
        self,
        element_id: str,
        target,
        prop_name: str = None,
        default: str = "",
        format_fn=None,
        as_html: bool = False,
    ) -> TextBinding:
        """Binds a DOM element's text/HTML content to an object property, dict key, or callable."""
        b = TextBinding(
            element_id=element_id,
            target=target,
            prop_name=prop_name,
            default=default,
            format_fn=format_fn,
            as_html=as_html,
        )
        b.attach(self)
        self._reactive_bindings.append(b)
        return b

    def bind_operator(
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
        **op_kwargs,
    ) -> OperatorBinding:
        """Binds a Blender operator to a DOM element with live `poll()` disabling and context override."""
        b = OperatorBinding(
            element_id=element_id,
            operator=operator,
            props=_merge_operator_props(props, op_kwargs),
            exec_ctx=exec_ctx,
            undo=undo,
            hit_id=hit_id,
            event=event,
            disabled_class=disabled_class,
            sync_poll=sync_poll,
            context_override=context_override,
            on_done=on_done,
            on_error=on_error,
            default_space_type=self._space_type,
        )
        b.attach(self)
        self._reactive_bindings.append(b)
        return b

    def bind_color_picker(
        self,
        canvas_id: str,
        target,
        prop_name: str,
        *,
        swatch_id: str = None,
        hex_id: str = None,
        alpha: bool = True,
        on_change=None,
    ) -> ColorBinding:
        """Binds an interactive GPU HSV color wheel + Value/Alpha bars to an RGB/RGBA property."""
        b = ColorBinding(
            canvas_id=canvas_id,
            target=target,
            prop_name=prop_name,
            swatch_id=swatch_id,
            hex_id=hex_id,
            alpha=alpha,
            on_change=on_change,
        )
        b.sync(self)
        self._specialty_widgets.append(b)
        return b

    def bind_curve_editor(
        self,
        canvas_id: str,
        target,
        prop_name: str = None,
        *,
        curve_index: int = 0,
        mode: str = "SMOOTH",
        on_change=None,
    ) -> CurveBinding:
        """Binds an interactive GPU 2D spline curve editor to a list of `(x, y)` points or Blender `CurveMap`."""
        b = CurveBinding(
            canvas_id=canvas_id,
            target=target,
            prop_name=prop_name,
            curve_index=curve_index,
            mode=mode,
            on_change=on_change,
        )
        self._specialty_widgets.append(b)
        return b

    def bind_color_ramp(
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
    ) -> ColorRampBinding:
        """Binds an interactive GPU gradient/color ramp editor to a stop list or Blender `ColorRamp`."""
        b = ColorRampBinding(
            canvas_id=canvas_id,
            target=target,
            prop_name=prop_name,
            interpolation=interpolation,
            swatch_id=swatch_id,
            pos_id=pos_id,
            on_change=on_change,
            on_select=on_select,
        )
        b.sync(self)
        self._specialty_widgets.append(b)
        return b

    def bind_reorder_list(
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
    ) -> ReorderListBinding:
        """Binds vertical drag-and-drop reordering to a list container and Python list / CollectionProperty."""
        b = ReorderListBinding(
            container_id=container_id,
            item_ids=item_ids,
            target=target,
            prop_name=prop_name,
            selected_target=selected_target,
            selected_prop=selected_prop,
            on_reorder=on_reorder,
            on_select=on_select,
        )
        b.sync(self)
        self._specialty_widgets.append(b)
        return b

    def bind_text_input(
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
    ) -> TextInputBinding:
        """Binds an editable single-line or multiline text field to an object/RNA/dict string property."""
        b = TextInputBinding(
            element_id=element_id,
            target=target,
            prop_name=prop_name,
            hit_id=hit_id,
            multiline=multiline,
            placeholder=placeholder,
            max_length=max_length,
            read_only=read_only,
            on_change=on_change,
            on_commit=on_commit,
        )
        self._text_input_bindings[element_id] = b
        cur = b.get_value()
        b._cached_val = cur
        self._render_text_input_idle(b, cur)

        target_hit_id = hit_id or element_id
        def _on_ti_mousedown():
            if self._text_input_bindings.get(element_id) is b and not b.read_only:
                self._pending_text_input_binding = b
        self.on(target_hit_id, "mousedown", _on_ti_mousedown)
        return b

    def bind_dropdown(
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
    ) -> DropdownBinding:
        """Binds a dropdown trigger element to an unclipped floating select menu."""
        b = DropdownBinding(
            element_id=element_id,
            items=items,
            target=target,
            prop_name=prop_name,
            value_el_id=value_el_id,
            placeholder=placeholder,
            searchable=searchable,
            max_visible=max_visible,
            on_change=on_change,
        )
        self._dropdown_bindings[element_id] = b
        self._reactive_bindings.append(b)
        cur = b.get_value()
        b._cached_val = cur
        self.set_text(b.value_el_id, b.get_display_label(cur))

        def _on_dd_click():
            if self._active_dropdown is not None and self._active_dropdown.binding is b:
                self.close_dropdown()
            else:
                self.open_dropdown(b)
        self.on(element_id, "click", _on_dd_click)
        return b

    def open_dropdown(self, binding: DropdownBinding):
        """Opens the floating overlay menu for a bound dropdown widget."""
        if self._edit_binding:
            self._commit_inline_edit()
        if self._text_edit_binding:
            self._commit_text_edit()
        self._active_dropdown = DropdownOverlay(self, binding)
        self.is_focused = True
        self.add_class(binding.element_id, "is-open")
        self.tag_update()

    def close_dropdown(self):
        """Closes any open floating dropdown menu."""
        if self._active_dropdown is not None:
            eid = self._active_dropdown.binding.element_id
            self._active_dropdown = None
            self.remove_class(eid, "is-open")
            self.is_focused = False
            self.tag_update()

    def unbind_all(self):
        """Clears all registered numeric, text, dropdown, specialty, and reactive DOM bindings."""
        self.bindings.clear()
        self._reactive_bindings.clear()
        self._text_input_bindings.clear()
        self._dropdown_bindings.clear()
        self._active_dropdown = None
        self._specialty_widgets.clear()
        self._active_specialty_drag = None

    def sync_bindings(self):
        """Synchronizes all bound properties into DOM elements."""
        if self._syncing_bindings or not self._document or not self._document.is_valid():
            return
        self._bindings_synced_at = time.monotonic()
        self._syncing_bindings = True
        try:
            for b in self.bindings.values():
                if b is self._edit_binding:
                    continue
                cur_val = b.get_value()
                if cur_val is None:
                    continue
                if b._cached_val is None or abs(cur_val - b._cached_val) > 1e-4:
                    b._cached_val = cur_val
                    elem = self.get_element_by_id(b.element_id)
                    if elem and elem.is_valid():
                        elem.set_inner_rml(b.format_value(cur_val))
                        self._needs_update = True
            for tb in self._text_input_bindings.values():
                if tb is self._text_edit_binding:
                    continue
                cur_txt = tb.get_value()
                if cur_txt != tb._cached_val:
                    tb._cached_val = cur_txt
                    self._render_text_input_idle(tb, cur_txt)
            for rb in list(self._reactive_bindings):
                rb.sync(self)
            for sw in list(self._specialty_widgets):
                if hasattr(sw, "sync"):
                    sw.sync(self)
        finally:
            self._syncing_bindings = False

    def _render_text_input_idle(self, binding: TextInputBinding, value: str):
        elem = self.get_element_by_id(binding.element_id)
        if not elem or not elem.is_valid():
            return
        if not value:
            ph = _html_mod.escape(binding.placeholder, quote=False)
            elem.set_inner_rml(f'<span class="bl-input-placeholder">{ph}</span>')
        else:
            escaped = _html_mod.escape(value, quote=False)
            if binding.multiline:
                escaped = escaped.replace("\n", "<br/>")
            elem.set_inner_rml(escaped)
        self._needs_update = True

    def _hit_test_text_index(self, b: TextInputBinding, local_x: float, local_y: float) -> int:
        """Estimates character index in `_text_edit_buffer` from click coordinates `(local_x, local_y)`."""
        buf = self._text_edit_buffer
        if not buf:
            return 0
        elem = self.get_element_by_id(b.element_id)
        if not elem or not elem.is_valid():
            return len(buf)
        pad_x = 8.0 * self._dp_ratio
        pad_y = 6.0 * self._dp_ratio
        rel_x = max(0.0, float(local_x) - float(elem.get_absolute_left()) - pad_x)
        rel_y = max(0.0, float(local_y) - float(elem.get_absolute_top()) - pad_y)
        char_w = max(4.0, 6.2 * self._dp_ratio)
        line_h = max(10.0, 15.0 * self._dp_ratio)

        if b.multiline:
            lines = buf.split("\n")
            line_idx = max(0, min(len(lines) - 1, int(rel_y // line_h)))
            col_idx = max(0, min(len(lines[line_idx]), int(round(rel_x / char_w))))
            offset = sum(len(lines[i]) + 1 for i in range(line_idx))
            return min(len(buf), offset + col_idx)
        return max(0, min(len(buf), int(round(rel_x / char_w))))

    def _start_text_edit(self, binding: TextInputBinding, local_x: float = None, local_y: float = None):
        if self._edit_binding:
            self._commit_inline_edit()
        if self._active_dropdown:
            self.close_dropdown()
        already_editing = (self._text_edit_binding is binding)
        if self._text_edit_binding and not already_editing:
            self._commit_text_edit()

        now = time.monotonic()
        is_double_click = already_editing and (now - getattr(self, "_text_last_click_time", 0.0)) < 0.35
        self._text_last_click_time = now

        if not already_editing:
            self._text_edit_binding = binding
            self._text_edit_buffer = binding.get_value()

        if is_double_click:
            self._text_edit_sel_anchor = 0
            self._text_edit_cursor = len(self._text_edit_buffer)
            self._text_drag_selecting = False
        elif local_x is not None and local_y is not None:
            idx = self._hit_test_text_index(binding, local_x, local_y)
            self._text_edit_cursor = idx
            self._text_edit_sel_anchor = idx
            self._text_drag_selecting = True
        else:
            self._text_edit_cursor = len(self._text_edit_buffer)
            self._text_edit_sel_anchor = None
            self._text_drag_selecting = False

        self._caret_blink_last = now
        self._caret_visible = True
        self.is_focused = True
        self.is_text_selecting = self._text_drag_selecting
        self.is_dragging = self._text_drag_selecting
        self.add_class(binding.hit_id, "is-focused")
        self._render_text_edit_display()

    def _text_edit_selection_range(self):
        if self._text_edit_sel_anchor is None or self._text_edit_sel_anchor == self._text_edit_cursor:
            return None
        a, b = self._text_edit_sel_anchor, self._text_edit_cursor
        return (min(a, b), max(a, b))

    def _text_edit_delete_selection(self) -> bool:
        rng = self._text_edit_selection_range()
        if rng is None:
            return False
        lo, hi = rng
        self._text_edit_buffer = self._text_edit_buffer[:lo] + self._text_edit_buffer[hi:]
        self._text_edit_cursor = lo
        self._text_edit_sel_anchor = None
        return True

    def _render_text_edit_display(self):
        b = self._text_edit_binding
        if not b:
            return
        elem = self.get_element_by_id(b.element_id)
        if not elem or not elem.is_valid():
            return
        buf = self._text_edit_buffer
        cur = max(0, min(self._text_edit_cursor, len(buf)))
        rng = self._text_edit_selection_range()
        caret = '<span class="bl-caret">|</span>' if self._caret_visible else '<span class="bl-caret-off">|</span>'

        def _esc(s: str) -> str:
            t = _html_mod.escape(s, quote=False)
            return t.replace("\n", "<br/>") if b.multiline else t

        if rng is not None:
            lo, hi = rng
            html_out = _esc(buf[:lo]) + f'<span class="bl-text-sel">{_esc(buf[lo:hi])}</span>' + _esc(buf[hi:])
        else:
            html_out = _esc(buf[:cur]) + caret + _esc(buf[cur:])

        elem.set_inner_rml(html_out)
        self._needs_update = True

    def _commit_text_edit(self):
        b = self._text_edit_binding
        if not b:
            return
        final_val = b.set_value(self._text_edit_buffer, fire_commit=True)
        b._cached_val = final_val
        self.remove_class(b.hit_id, "is-focused")
        self._text_edit_binding = None
        self._text_edit_sel_anchor = None
        self.is_focused = False
        self.is_text_selecting = False
        self._render_text_input_idle(b, final_val)
        try:
            bpy.ops.ed.undo_push(message=f"Edit {b.prop_name}")
        except Exception:
            pass
        if self.hovered:
            self._sync_cursor()
        else:
            self.restore_cursor(owner=self)
        self.tag_update()

    def _cancel_text_edit(self):
        b = self._text_edit_binding
        if not b:
            return
        orig = b.get_value()
        self.remove_class(b.hit_id, "is-focused")
        self._text_edit_binding = None
        self._text_edit_sel_anchor = None
        self.is_focused = False
        self.is_text_selecting = False
        self._render_text_input_idle(b, orig)
        if self.hovered:
            self._sync_cursor()
        else:
            self.restore_cursor(owner=self)
        self.tag_update()

    def _handle_text_edit_key(self, event) -> bool:
        b = self._text_edit_binding
        if not b:
            return False
        if event.value != 'PRESS':
            return True

        ctrl = bool(getattr(event, 'ctrl', False) or getattr(event, 'oskey', False))
        shift = bool(getattr(event, 'shift', False))
        etype = event.type
        buf = self._text_edit_buffer
        cur = self._text_edit_cursor

        self._caret_blink_last = time.monotonic()
        self._caret_visible = True

        if etype == 'ESC':
            self._cancel_text_edit()
            return True
        if etype in ('RET', 'NUMPAD_ENTER'):
            if b.multiline and not ctrl:
                self._text_edit_delete_selection()
                buf = self._text_edit_buffer
                cur = self._text_edit_cursor
                if b.max_length is None or len(buf) < b.max_length:
                    self._text_edit_buffer = buf[:cur] + "\n" + buf[cur:]
                    self._text_edit_cursor = cur + 1
                    b.set_value(self._text_edit_buffer, fire_commit=False)
                self._render_text_edit_display()
                self.tag_update()
                return True
            self._commit_text_edit()
            return True

        if ctrl and etype == 'A':
            self._text_edit_sel_anchor = 0
            self._text_edit_cursor = len(buf)
            self._render_text_edit_display()
            self.tag_update()
            return True
        if ctrl and etype in ('C', 'X'):
            rng = self._text_edit_selection_range()
            if rng is not None:
                selected = buf[rng[0]:rng[1]]
                try:
                    bpy.context.window_manager.clipboard = selected
                except Exception:
                    pass
                if etype == 'X':
                    self._text_edit_delete_selection()
                    b.set_value(self._text_edit_buffer, fire_commit=False)
                    self._render_text_edit_display()
                    self.tag_update()
            return True
        if ctrl and etype == 'V':
            try:
                clip = str(bpy.context.window_manager.clipboard or "")
            except Exception:
                clip = ""
            if clip:
                if not b.multiline:
                    clip = clip.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
                else:
                    clip = clip.replace("\r\n", "\n").replace("\r", "\n")
                self._text_edit_delete_selection()
                buf = self._text_edit_buffer
                cur = self._text_edit_cursor
                new_buf = buf[:cur] + clip + buf[cur:]
                if b.max_length is not None:
                    new_buf = new_buf[: b.max_length]
                self._text_edit_buffer = new_buf
                self._text_edit_cursor = min(len(new_buf), cur + len(clip))
                b.set_value(self._text_edit_buffer, fire_commit=False)
                self._render_text_edit_display()
                self.tag_update()
            return True

        def _move_cursor(new_pos: int):
            new_pos = max(0, min(len(self._text_edit_buffer), new_pos))
            if shift:
                if self._text_edit_sel_anchor is None:
                    self._text_edit_sel_anchor = self._text_edit_cursor
            else:
                self._text_edit_sel_anchor = None
            self._text_edit_cursor = new_pos

        if etype == 'LEFT_ARROW':
            if ctrl:
                p = cur - 1
                while p > 0 and buf[p - 1].isspace():
                    p -= 1
                while p > 0 and not buf[p - 1].isspace():
                    p -= 1
                _move_cursor(p)
            else:
                rng = self._text_edit_selection_range()
                _move_cursor(rng[0] if (rng and not shift) else cur - 1)
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'RIGHT_ARROW':
            if ctrl:
                p = cur
                n = len(buf)
                while p < n and not buf[p].isspace():
                    p += 1
                while p < n and buf[p].isspace():
                    p += 1
                _move_cursor(p)
            else:
                rng = self._text_edit_selection_range()
                _move_cursor(rng[1] if (rng and not shift) else cur + 1)
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype in ('UP_ARROW', 'DOWN_ARROW') and b.multiline:
            line_start = buf.rfind("\n", 0, cur) + 1
            col = cur - line_start
            if etype == 'UP_ARROW':
                if line_start > 0:
                    prev_end = line_start - 1
                    prev_start = buf.rfind("\n", 0, prev_end) + 1
                    _move_cursor(min(prev_end, prev_start + col))
                else:
                    _move_cursor(0)
            else:
                next_nl = buf.find("\n", cur)
                if next_nl != -1:
                    next_start = next_nl + 1
                    next_end = buf.find("\n", next_start)
                    if next_end == -1:
                        next_end = len(buf)
                    _move_cursor(min(next_end, next_start + col))
                else:
                    _move_cursor(len(buf))
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'HOME':
            _move_cursor(0 if (ctrl or not b.multiline) else (buf.rfind("\n", 0, cur) + 1))
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'END':
            if ctrl or not b.multiline:
                _move_cursor(len(buf))
            else:
                line_end = buf.find("\n", cur)
                _move_cursor(len(buf) if line_end == -1 else line_end)
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'BACK_SPACE':
            if not self._text_edit_delete_selection() and cur > 0:
                if ctrl:
                    p = cur - 1
                    while p > 0 and buf[p - 1].isspace():
                        p -= 1
                    while p > 0 and not buf[p - 1].isspace():
                        p -= 1
                    self._text_edit_buffer = buf[:p] + buf[cur:]
                    self._text_edit_cursor = p
                else:
                    self._text_edit_buffer = buf[:cur - 1] + buf[cur:]
                    self._text_edit_cursor = cur - 1
            b.set_value(self._text_edit_buffer, fire_commit=False)
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'DEL':
            if not self._text_edit_delete_selection() and cur < len(buf):
                if ctrl:
                    p = cur
                    n = len(buf)
                    while p < n and not buf[p].isspace():
                        p += 1
                    while p < n and buf[p].isspace():
                        p += 1
                    self._text_edit_buffer = buf[:cur] + buf[p:]
                else:
                    self._text_edit_buffer = buf[:cur] + buf[cur + 1:]
            b.set_value(self._text_edit_buffer, fire_commit=False)
            self._render_text_edit_display()
            self.tag_update()
            return True

        if etype == 'TAB' and b.multiline:
            self._text_edit_delete_selection()
            buf = self._text_edit_buffer
            cur = self._text_edit_cursor
            self._text_edit_buffer = buf[:cur] + "    " + buf[cur:]
            self._text_edit_cursor = cur + 4
            b.set_value(self._text_edit_buffer, fire_commit=False)
            self._render_text_edit_display()
            self.tag_update()
            return True

        ch = getattr(event, "unicode", "")
        if ch and ord(ch) >= 32 and not ctrl:
            self._text_edit_delete_selection()
            buf = self._text_edit_buffer
            cur = self._text_edit_cursor
            if b.max_length is None or len(buf) < b.max_length:
                self._text_edit_buffer = buf[:cur] + ch + buf[cur:]
                self._text_edit_cursor = cur + len(ch)
                b.set_value(self._text_edit_buffer, fire_commit=False)
                self._render_text_edit_display()
                self.tag_update()
            return True

        return True

    def _start_inline_edit(self, binding: PropBinding):
        self._edit_binding = binding
        val = binding.get_value()
        self._edit_buffer = f"{val:.{binding.precision}f}"
        self.is_focused = True
        self.is_text_selecting = True
        self._update_edit_display()

    def _update_edit_display(self):
        if not self._edit_binding:
            return
        elem = self.get_element_by_id(self._edit_binding.element_id)
        if elem and elem.is_valid():
            elem.set_inner_rml(f'<span class="num-editing">{self._edit_buffer}|</span>')
            self._needs_update = True

    @staticmethod
    def _window_ptr(win) -> int:
        if win is None:
            return 0
        try:
            return int(win.as_pointer())
        except Exception:
            return id(win)

    @classmethod
    def _set_blender_cursor(cls, blender_cursor, window=None, owner=None):
        """Applies or restores Blender's modal cursor only on actual state transitions."""
        win = window if window is not None else getattr(bpy.context, "window", None)
        win_ptr = cls._window_ptr(win)
        if blender_cursor is None:
            if cls._ACTIVE_BLENDER_CURSOR is None:
                return
            # Prevent unhovered sibling panels or other GpuManagers from clearing another document's cursor
            if owner is not None and cls._ACTIVE_CURSOR_OWNER is not None and cls._ACTIVE_CURSOR_OWNER is not owner:
                return
            restore_win = window if window is not None else (
                win if win is not None else cls._ACTIVE_CURSOR_WINDOW
            )
            cls._ACTIVE_BLENDER_CURSOR = None
            cls._ACTIVE_CURSOR_WINDOW = None
            cls._ACTIVE_CURSOR_WINDOW_PTR = 0
            cls._ACTIVE_CURSOR_OWNER = None
            if restore_win is not None:
                try:
                    restore_win.cursor_modal_restore()
                except Exception:
                    pass
            return

        # Compare by native wmWindow pointer (bpy.context.window returns a new wrapper object each access)
        if blender_cursor == cls._ACTIVE_BLENDER_CURSOR and win_ptr == cls._ACTIVE_CURSOR_WINDOW_PTR:
            if owner is not None:
                cls._ACTIVE_CURSOR_OWNER = owner
            return
        if (
            cls._ACTIVE_BLENDER_CURSOR is not None
            and cls._ACTIVE_CURSOR_WINDOW is not None
            and win_ptr != cls._ACTIVE_CURSOR_WINDOW_PTR
        ):
            try:
                cls._ACTIVE_CURSOR_WINDOW.cursor_modal_restore()
            except Exception:
                pass
        cls._ACTIVE_BLENDER_CURSOR = blender_cursor
        cls._ACTIVE_CURSOR_WINDOW = win
        cls._ACTIVE_CURSOR_WINDOW_PTR = win_ptr
        cls._ACTIVE_CURSOR_OWNER = owner
        if win is not None:
            try:
                win.cursor_modal_set(blender_cursor)
            except Exception:
                pass

    @classmethod
    def restore_cursor(cls, window=None, owner=None):
        """Safely restores Blender's default cursor if currently overridden by `owner` (or globally if None)."""
        cls._set_blender_cursor(None, window=window, owner=owner)

    def _sync_cursor(self, window=None):
        """Reads the active CSS cursor from RmlUi and forwards it to Blender."""
        if not self._context or not self._context.is_valid():
            return
        if not hasattr(self._context, "get_mouse_cursor"):
            return
        css_cursor = self._context.get_mouse_cursor()
        self._set_blender_cursor(map_css_cursor(css_cursor), window=window, owner=self)

    def on_mouse_leave(self, window=None) -> bool:
        """Clears hover/pressed state, notifies RmlUi MouseLeave, and restores cursor."""
        owns_cursor = (
            UICssDocument._ACTIVE_BLENDER_CURSOR is not None
            and UICssDocument._ACTIVE_CURSOR_OWNER is self
        )
        if not self.hovered and not self.pressed and not owns_cursor:
            return False

        was_active = self.hovered or self.pressed or owns_cursor
        self.hovered = False
        self.pressed = False

        if self._context and self._context.is_valid() and hasattr(self._context, "process_mouse_leave"):
            self._context.process_mouse_leave()
            self.notify_transition_activity()
            self._context.update()
            self._context.render()
            self._last_frame_sig = self._current_frame_signature()
            self.tag_update()

        if owns_cursor:
            self.restore_cursor(window=window, owner=self)
        return bool(was_active)

    def _commit_inline_edit(self):
        if not self._edit_binding:
            return
        b = self._edit_binding
        new_val = safe_eval_math(self._edit_buffer, default=b.get_value())
        clamped_val = b.set_value(new_val)
        b._cached_val = clamped_val
        elem = self.get_element_by_id(b.element_id)
        if elem and elem.is_valid():
            elem.set_inner_rml(b.format_value(clamped_val))
            self._needs_update = True
        try:
            bpy.ops.ed.undo_push(message=f"Set {b.prop_name}")
        except Exception:
            pass
        self._edit_binding = None
        self.is_focused = False
        self.is_text_selecting = False
        if self.hovered:
            self._sync_cursor()
        else:
            self.restore_cursor(owner=self)
        self.tag_update()

    def _cancel_inline_edit(self):
        if not self._edit_binding:
            return
        b = self._edit_binding
        val = b.get_value()
        elem = self.get_element_by_id(b.element_id)
        if elem and elem.is_valid():
            elem.set_inner_rml(b.format_value(val))
            self._needs_update = True
        self._edit_binding = None
        self.is_focused = False
        self.is_text_selecting = False
        if self.hovered:
            self._sync_cursor()
        else:
            self.restore_cursor(owner=self)
        self.tag_update()

    def commit_edit(self):
        """Called by GpuManager when widget loses focus."""
        if self._edit_binding:
            self._commit_inline_edit()
        if self._text_edit_binding:
            self._commit_text_edit()
        if self._active_dropdown:
            self.close_dropdown()

    def handle_event(self, event, mouse_x, mouse_y, origin_x, origin_y, window=None) -> bool:
        """Routes Blender modal operator mouse events into overlays and RmlUi."""
        if not self.visible or not self.enabled or not self._context or not self._context.is_valid():
            return False

        # Active Specialty Widget Drag (Color Wheel / Curve / Ramp / Reorder)
        if self._active_specialty_drag is not None:
            sw = self._active_specialty_drag
            sw.handle_event(self, event, mouse_x, mouse_y, origin_x, origin_y)
            if not sw.is_dragging:
                self._active_specialty_drag = None
                self.is_dragging = False
            return True

        # Transform to local widget space (origin: top-left)
        panel_left = origin_x + self.x
        panel_top = origin_y + getattr(self, "parent_height", self.height) - self.y

        local_x = mouse_x - panel_left
        local_y = panel_top - mouse_y  # Inverted Y

        is_inside = (0 <= local_x <= self.width and 0 <= local_y <= self.height)

        # ---------------------------------------------------------------------
        # 1. Active Drag-Scrubbing Dispatch
        # ---------------------------------------------------------------------
        if self.is_dragging and self._scrub_binding:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                dx = mouse_x - self._scrub_last_mouse[0]
                total_dx = abs(mouse_x - self._scrub_start_mouse[0])
                if not self._scrub_has_dragged and total_dx >= 3.0 * self._dp_ratio:
                    self._scrub_has_dragged = True
                    self._set_blender_cursor('SCROLL_X', window=window, owner=self)

                if self._scrub_has_dragged and dx != 0:
                    step = self._scrub_binding.step
                    if getattr(event, 'shift', False):
                        step *= 0.1  # Precision mode
                    logical_dx = dx / max(0.5, self._dp_ratio)
                    new_val = self._scrub_binding.get_value() + logical_dx * step
                    if getattr(event, 'ctrl', False):
                        snap_step = 1.0 if step >= 0.1 else (0.1 if step >= 0.01 else 0.01)
                        new_val = round(new_val / snap_step) * snap_step

                    clamped_val = self._scrub_binding.set_value(new_val)
                    self._scrub_binding._cached_val = clamped_val
                    elem = self.get_element_by_id(self._scrub_binding.element_id)
                    if elem and elem.is_valid():
                        elem.set_inner_rml(self._scrub_binding.format_value(clamped_val))
                        self._needs_update = True
                    self._scrub_last_mouse = (mouse_x, mouse_y)
                    self.tag_update()
                return True

            elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                if self._scrub_has_dragged:
                    try:
                        bpy.ops.ed.undo_push(message=f"Change {self._scrub_binding.prop_name}")
                    except Exception:
                        pass
                    self.is_dragging = False
                    self._scrub_binding = None
                    self._scrub_has_dragged = False
                    if is_inside:
                        self.hovered = True
                        self._context.process_mouse_move(int(local_x), int(local_y))
                        self._sync_cursor(window=window)
                    else:
                        self.on_mouse_leave(window=window)
                    self.tag_update()
                    return True
                else:
                    # User clicked without dragging -> start inline text editing!
                    self.is_dragging = False
                    self._scrub_has_dragged = False
                    target_b = self._scrub_binding
                    self._scrub_binding = None
                    self._start_inline_edit(target_b)
                    self._set_blender_cursor('TEXT', window=window, owner=self)
                    self.tag_update()
                    return True

        # ---------------------------------------------------------------------
        # 1.5 Active Inline Text Drag-Selection
        # ---------------------------------------------------------------------
        if self._text_drag_selecting and self._text_edit_binding is not None:
            if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
                idx = self._hit_test_text_index(self._text_edit_binding, local_x, local_y)
                if idx != self._text_edit_cursor:
                    self._text_edit_cursor = idx
                    self._caret_visible = True
                    self._render_text_edit_display()
                    self.tag_update()
                return True
            elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                self._text_drag_selecting = False
                self.is_text_selecting = False
                self.is_dragging = False
                if self._text_edit_sel_anchor == self._text_edit_cursor:
                    self._text_edit_sel_anchor = None
                self._render_text_edit_display()
                self.tag_update()
                return True

        # ---------------------------------------------------------------------
        # 2. General Mouse Handling & Binding Hit Detection
        # ---------------------------------------------------------------------
        if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
            if not is_inside:
                if self.hovered or self.pressed:
                    return self.on_mouse_leave(window=window)
                return False

            self._context.process_mouse_move(int(local_x), int(local_y))
            state_changed = False

            if not self.hovered:
                self.hovered = True
                state_changed = True
            else:
                # Fast dirty-check: detect vertex or shader/shadow/filter hover changes
                self._context.update()
                self._context.render()
                cur_sig = self._current_frame_signature()
                if cur_sig != self._last_frame_sig:
                    self._last_frame_sig = cur_sig
                    state_changed = True

            self._sync_cursor(window=window)

            if state_changed:
                self.notify_transition_activity()
                self.tag_update()
                return True
            return False

        elif event.type == 'RIGHTMOUSE' and event.value == 'PRESS' and is_inside:
            for sw in self._specialty_widgets:
                if sw.handle_event(self, event, mouse_x, mouse_y, origin_x, origin_y):
                    return True

        elif event.type == 'LEFTMOUSE':
            if event.value == 'PRESS':
                if is_inside:
                    # Check interactive GPU specialty widgets first
                    for sw in self._specialty_widgets:
                        if sw.handle_event(self, event, mouse_x, mouse_y, origin_x, origin_y):
                            if self._edit_binding:
                                self._commit_inline_edit()
                            if sw.is_dragging:
                                self._active_specialty_drag = sw
                                self.is_dragging = True
                            self.is_focused = True
                            self.tag_update()
                            return True
                    # Let RmlUi's native DOM hit-testing dispatch mousedown so hidden
                    # elements inside display:none containers (e.g. inactive tabs)
                    # never intercept clicks or drags with stale cached coordinates.
                    self._pending_mousedown_binding = None
                    self._pending_text_input_binding = None
                    self._in_rml_event += 1
                    try:
                        self._context.process_mouse_move(int(local_x), int(local_y))
                        self._context.process_mouse_down(0)
                    finally:
                        self._in_rml_event -= 1
                    if self._destroyed or not self._context or not self._context.is_valid():
                        return True
                    b = self._pending_mousedown_binding
                    self._pending_mousedown_binding = None
                    ti = self._pending_text_input_binding
                    self._pending_text_input_binding = None

                    if ti is not None:
                        self._start_text_edit(ti, local_x=local_x, local_y=local_y)
                        self._set_blender_cursor('TEXT', window=window, owner=self)
                        self._in_rml_event += 1
                        try:
                            self._context.process_mouse_up(0)
                        finally:
                            self._in_rml_event -= 1
                        if self._destroyed:
                            return True
                        self.tag_update()
                        return True

                    if b is not None:
                        # Check if click is on stepper arrow children
                        arrow_hit = False
                        for suffix in ("_down", "_up"):
                            clean_id = b.element_id.replace('val_', '')
                            arr = self.get_element_by_id(f"btn_{clean_id}{suffix}")
                            if arr and arr.is_valid():
                                ax = arr.get_absolute_left()
                                ay = arr.get_absolute_top()
                                aw = arr.get_offset_width()
                                ah = arr.get_offset_height()
                                if ax <= local_x <= ax + aw and ay <= local_y <= ay + ah:
                                    arrow_hit = True
                                    break
                        if not arrow_hit:
                            if self._edit_binding and self._edit_binding is not b:
                                self._commit_inline_edit()
                            self._scrub_binding = b
                            self._scrub_start_mouse = (mouse_x, mouse_y)
                            self._scrub_last_mouse = (mouse_x, mouse_y)
                            self._scrub_start_val = b.get_value()
                            self._scrub_has_dragged = False
                            self.is_dragging = True
                            self.is_focused = True
                            self._context.process_mouse_up(0)
                            return True

                    # Clicked inside document but outside bound fields (or on a stepper arrow)
                    if self._edit_binding:
                        self._commit_inline_edit()
                    if self._text_edit_binding:
                        self._commit_text_edit()

                    self.pressed = True
                    self.is_focused = True
                    self.notify_transition_activity()
                    self.tag_update()
                    return True
                else:
                    if self._edit_binding:
                        self._commit_inline_edit()
                    if self._text_edit_binding:
                        self._commit_text_edit()

            elif event.value == 'RELEASE':
                was_pressed = self.pressed
                self.pressed = False
                self._in_rml_event += 1
                try:
                    self._context.process_mouse_up(0)
                finally:
                    self._in_rml_event -= 1
                if self._destroyed or not self._context or not self._context.is_valid():
                    return True
                if was_pressed:
                    self.notify_transition_activity()
                    self.tag_update()
                    return True

        elif event.type in ('WHEELUPMOUSE', 'WHEELDOWNMOUSE') and is_inside:
            delta = 1.0 if event.type == 'WHEELUPMOUSE' else -1.0
            self._context.process_mouse_wheel(delta * 20.0)
            self.tag_update()
            return True

        return False

    def handle_keyboard_event(self, event) -> bool:
        """Routes keystrokes into active dropdown, text input, inline numeric editor, or RmlUi."""
        if self._active_dropdown is not None:
            res = self._active_dropdown.handle_key(event)
            if res == "CLOSE":
                self.close_dropdown()
            return True

        if not self.is_focused:
            return False

        if self._text_edit_binding is not None:
            return self._handle_text_edit_key(event)

        if self._edit_binding:
            if event.type in ('RET', 'NUMPAD_ENTER') and event.value == 'PRESS':
                self._commit_inline_edit()
                return True
            elif event.type == 'ESC' and event.value == 'PRESS':
                self._cancel_inline_edit()
                return True
            elif event.type == 'BACK_SPACE' and event.value == 'PRESS':
                self._edit_buffer = self._edit_buffer[:-1]
                self._update_edit_display()
                self.tag_update()
                return True
            elif event.value == 'PRESS' and event.unicode:
                c = event.unicode
                if c in "0123456789.-+*/()% eE":
                    self._edit_buffer += c
                    self._update_edit_display()
                    self.tag_update()
                    return True
            return True  # Consume all keys while editing to prevent viewport hotkey leaks

        if not self._context or not self._context.is_valid():
            return False

        if event.value == 'PRESS':
            if event.unicode:
                self._context.process_text_input(event.unicode)
                self.tag_update()
                return True
        return False

    def _sync_textures(self):
        """Uploads font atlases and images generated by RmlUi into shared GPU textures."""
        gen = get_init_generation()
        if UICssDocument._TEXTURES_GEN != gen:
            UICssDocument._TEXTURES.clear()
            UICssDocument._TEXTURES_GEN = gen

        # 1. New/updated textures (NEAREST keeps fonts/1:1 SVGs crisp; LINEAR smooths raster images)
        for t in self._context.get_pending_textures():
            handle = t['handle']
            w, h = t['width'], t['height']
            pixels = t['pixels']
            arr_float = (np.frombuffer(pixels, dtype=np.uint8).astype(np.float32) / 255.0)
            buf = gpu.types.Buffer('FLOAT', w * h * 4, arr_float)
            tex = gpu.types.GPUTexture((w, h), format='RGBA8', data=buf)
            tex.filter_mode(bool(t.get('linear_filter', False)))
            tex.extend_mode('EXTEND')
            UICssDocument._TEXTURES[handle] = tex

        # 2. Released textures
        for handle in self._context.get_released_textures():
            UICssDocument._TEXTURES.pop(handle, None)

    @staticmethod
    def _restore_viewport_scissor(prev_viewport, prev_scissor):
        """Restores caller viewport, scissor rectangle, and scissor test state."""
        if prev_viewport[2] > 0 and prev_viewport[3] > 0:
            gpu.state.viewport_set(*prev_viewport)
        if prev_scissor[2] > 0 and prev_scissor[3] > 0:
            gpu.state.scissor_set(*prev_scissor)
            gpu.state.scissor_test_set(True)
        else:
            gpu.state.scissor_test_set(False)

    @staticmethod
    def _group_ordered_batches(batches, ind_arr):
        """Merges only adjacent batches with identical texture and scissor to preserve exact z-order."""
        ordered_groups = []
        curr_key = None
        curr_indices = []
        for b in batches:
            key = (
                b['texture_handle'],
                b['scissor_enabled'],
                tuple(b['scissor']) if b['scissor_enabled'] else None,
            )
            idx_offset = b['index_offset']
            num_idx = b['num_indices']
            b_ind = ind_arr[idx_offset // 3 : (idx_offset + num_idx) // 3]
            if len(b_ind) == 0:
                continue

            if key == curr_key:
                curr_indices.append(b_ind)
            else:
                if curr_indices:
                    ordered_groups.append((curr_key, np.vstack(curr_indices)))
                curr_key = key
                curr_indices = [b_ind]

        if curr_indices:
            ordered_groups.append((curr_key, np.vstack(curr_indices)))
        return ordered_groups

    def _current_frame_signature(self):
        """Returns compact hash of vertex buffers and render commands (gradients, shadows, filters)."""
        if hasattr(self._context, "get_frame_hash"):
            return self._context.get_frame_hash()
        return self._context.get_raw_vertex_bytes()

    def _extract_vertex_arrays(self, doc_h: int):
        """Zero-copy unpack of RmlUi vertex buffer via get_raw_vertex_bytes() (~40x faster than get_vertices_flat)."""
        raw_bytes = self._context.get_raw_vertex_bytes() if hasattr(self._context, "get_raw_vertex_bytes") else b""
        if raw_bytes and (len(raw_bytes) % 20 == 0):
            verts = np.frombuffer(raw_bytes, dtype=self._RML_VERTEX_DTYPE)
            pos_all = np.empty((len(verts), 2), dtype=np.float32)
            pos_all[:, 0] = verts['pos'][:, 0]
            pos_all[:, 1] = float(doc_h) - verts['pos'][:, 1]
            uv_all = np.ascontiguousarray(verts['uv'], dtype=np.float32)
            col_all = np.ascontiguousarray(verts['col'], dtype=np.float32) * np.float32(1.0 / 255.0)
            return pos_all, uv_all, col_all, raw_bytes

        flat_verts = self._context.get_vertices_flat()
        if not flat_verts:
            return None, None, None, b""
        raw_arr = np.asarray(flat_verts, dtype=np.float32).reshape(-1, 8)
        pos_all = np.empty((len(raw_arr), 2), dtype=np.float32)
        pos_all[:, 0] = raw_arr[:, 0]
        pos_all[:, 1] = float(doc_h) - raw_arr[:, 1]
        uv_all = np.ascontiguousarray(raw_arr[:, 2:4], dtype=np.float32)
        col_all = np.ascontiguousarray(raw_arr[:, 4:8], dtype=np.float32)
        return pos_all, uv_all, col_all, raw_bytes

    def _extract_index_array(self):
        """Zero-copy unpack of RmlUi index buffer via get_raw_index_bytes() (fallback to get_indices())."""
        if hasattr(self._context, "get_raw_index_bytes"):
            raw_idx = self._context.get_raw_index_bytes()
            if raw_idx and (len(raw_idx) % 12 == 0):
                return np.frombuffer(raw_idx, dtype=np.int32).reshape(-1, 3)
            return None
        indices = self._context.get_indices()
        if not indices:
            return None
        return np.asarray(indices, dtype=np.int32).reshape(-1, 3)

    def _render_to_offscreen(self, offscreen_fb, offscreen_tex, doc_w: int, doc_h: int):
        """Renders all RmlUi commands (geometry, shaders, layers, shadows, blurs) into offscreen buffer."""
        self._context.update()
        self._context.render()
        self._sync_textures()

        ind_arr = self._extract_index_array()
        commands = self._context.get_render_commands() if hasattr(self._context, "get_render_commands") else None

        target_w = offscreen_tex.width
        target_h = offscreen_tex.height

        if commands is not None:
            pos_all, uv_all, col_all, raw_bytes = self._extract_vertex_arrays(doc_h) if (commands and ind_arr is not None) else (None, None, None, b"")
            self._last_vertex_bytes = raw_bytes
            if commands and pos_all is not None and ind_arr is not None:

                sx = 2.0 / float(doc_w)
                sy = 2.0 / float(doc_h)
                ortho_mvp = mathutils.Matrix([
                    [sx,  0.0,  0.0, -1.0],
                    [0.0, sy,   0.0, -1.0],
                    [0.0, 0.0, -1.0,  0.0],
                    [0.0, 0.0,  0.0,  1.0],
                ])

                self._effects.execute_commands(
                    commands=commands,
                    pos_all=pos_all,
                    uv_all=uv_all,
                    col_all=col_all,
                    ind_arr=ind_arr,
                    ortho_mvp=ortho_mvp,
                    base_fb=offscreen_fb,
                    base_tex=offscreen_tex,
                    textures_dict=UICssDocument._TEXTURES,
                    doc_w=doc_w,
                    doc_h=doc_h,
                    eff_scale=self._effective_scale,
                    dummy_tex=self.get_dummy_texture(),
                )
            else:
                with offscreen_fb.bind():
                    gpu.state.viewport_set(0, 0, target_w, target_h)
                    gpu.state.scissor_test_set(False)
                    offscreen_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
            return

        batches = self._context.get_batches()
        scale_x = target_w / float(doc_w)
        scale_y = target_h / float(doc_h)

        with offscreen_fb.bind():
            offscreen_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
            gpu.state.blend_set('ALPHA_PREMULT')

            pos_all, uv_all, col_all, raw_bytes = self._extract_vertex_arrays(doc_h) if (batches and ind_arr is not None) else (None, None, None, b"")
            self._last_vertex_bytes = raw_bytes
            if batches and pos_all is not None and ind_arr is not None:

                sx = 2.0 / float(doc_w)
                sy = 2.0 / float(doc_h)
                ortho_mvp = mathutils.Matrix([
                    [sx,  0.0,  0.0, -1.0],
                    [0.0, sy,   0.0, -1.0],
                    [0.0, 0.0, -1.0,  0.0],
                    [0.0, 0.0,  0.0,  1.0],
                ])

                ordered_groups = self._group_ordered_batches(batches, ind_arr)
                shader = self.get_shader()
                dummy_tex = self.get_dummy_texture()

                prepared_draws = []
                for (tex_handle, sc_enabled, sc_rect), tri_ind in ordered_groups:
                    if tex_handle != 0 and tex_handle not in UICssDocument._TEXTURES:
                        continue

                    lo = int(tri_ind.min())
                    hi = int(tri_ind.max()) + 1
                    local_ind = np.ascontiguousarray(tri_ind - lo, dtype=np.int32)
                    batch_gpu = batch_for_shader(
                        shader,
                        'TRIS',
                        {
                            "pos": np.ascontiguousarray(pos_all[lo:hi], dtype=np.float32),
                            "texCoord": np.ascontiguousarray(uv_all[lo:hi], dtype=np.float32),
                            "color": np.ascontiguousarray(col_all[lo:hi], dtype=np.float32),
                        },
                        indices=local_ind,
                    )
                    prepared_draws.append((batch_gpu, tex_handle, sc_enabled, sc_rect))

                shader.bind()
                shader.uniform_float("ModelViewProjectionMatrix", ortho_mvp)

                for batch_gpu, tex_handle, sc_enabled, sc_rect in prepared_draws:
                    if sc_enabled:
                        sc_x, sc_y, sc_w, sc_h = sc_rect
                        x0_s = max(0.0, min(float(doc_w), float(sc_x)))
                        x1_s = max(x0_s, min(float(doc_w), float(sc_x + sc_w)))
                        y0_s = max(0.0, min(float(doc_h), float(doc_h - (sc_y + sc_h))))
                        y1_s = max(y0_s, min(float(doc_h), float(doc_h - sc_y)))
                        sub_sc_x = int(round(x0_s * scale_x))
                        sub_sc_y = int(round(y0_s * scale_y))
                        sub_sc_w = max(0, min(target_w - sub_sc_x, int(round((x1_s - x0_s) * scale_x))))
                        sub_sc_h = max(0, min(target_h - sub_sc_y, int(round((y1_s - y0_s) * scale_y))))
                        gpu.state.scissor_test_set(True)
                        gpu.state.scissor_set(sub_sc_x, sub_sc_y, sub_sc_w, sub_sc_h)
                    else:
                        gpu.state.scissor_test_set(False)

                    if tex_handle != 0:
                        shader.uniform_sampler("image", UICssDocument._TEXTURES[tex_handle])
                        shader.uniform_int("useTexture", 1)
                    else:
                        shader.uniform_sampler("image", dummy_tex)
                        shader.uniform_int("useTexture", 0)

                    batch_gpu.draw(shader)

            gpu.state.scissor_test_set(False)

    def draw(self, origin_x=0, origin_y=0):
        """Renders the HTML/CSS document onto Blender's 2D UI region with single-pass SSAA."""
        if not self.visible or not self._context or not self._context.is_valid() or not self._is_ready:
            return

        # Synchronize bound Blender RNA properties (skip if Panel.draw just synced <2ms ago),
        # throttled theme colors, and HiDPI scale before drawing
        if (time.monotonic() - self._bindings_synced_at) > 0.002:
            self.sync_bindings()
        self.sync_theme()
        self._sync_dp_ratio()

        prev_viewport = gpu.state.viewport_get()
        prev_scissor = gpu.state.scissor_get()
        prev_blend = gpu.state.blend_get()

        offscreen_fb, offscreen_tex = self._ensure_offscreen()

        doc_w = max(1, int(self.width))
        doc_h = max(1, int(self.height))

        # =========================================================================
        # 1. Single-Pass SSAA Offscreen Pipeline + Exact Box-Resolve Blit
        # =========================================================================
        if offscreen_fb is not None and offscreen_tex is not None:
            if self._needs_update:
                try:
                    self._render_to_offscreen(offscreen_fb, offscreen_tex, doc_w, doc_h)
                finally:
                    self._restore_viewport_scissor(prev_viewport, prev_scissor)
                    gpu.state.blend_set(prev_blend)
                self._last_frame_sig = self._current_frame_signature()
                self._needs_update = False

            # Composite resolved quad onto integer-snapped screen pixels (1 cached unit-quad draw call)
            x0 = float(int(round(origin_x + self.x)))
            y1 = float(int(round(origin_y + getattr(self, "parent_height", doc_h) - self.y)))
            y0 = y1 - float(doc_h)

            blit_shader = self.get_blit_shader()
            blit_batch = self.get_blit_unit_batch()

            gpu.state.blend_set('ALPHA_PREMULT')
            blit_shader.bind()
            quad_xform = mathutils.Matrix((
                (float(doc_w), 0.0, 0.0, x0),
                (0.0, float(doc_h), 0.0, y0),
                (0.0, 0.0, 1.0, 0.0),
                (0.0, 0.0, 0.0, 1.0),
            ))
            mvp = gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix() @ quad_xform
            blit_shader.uniform_float("ModelViewProjectionMatrix", mvp)
            blit_shader.uniform_float("texelSize", (1.0 / float(offscreen_tex.width), 1.0 / float(offscreen_tex.height)))
            blit_shader.uniform_int("ssaaScale", int(self._effective_scale))
            blit_shader.uniform_sampler("image", offscreen_tex)
            blit_batch.draw(blit_shader)

            gpu.state.blend_set(prev_blend)
            self._draw_specialty_inline(origin_x, origin_y)
            return

        # =========================================================================
        # 2. Direct Viewport Fallback (used only if offscreen buffer allocation fails)
        # =========================================================================
        self._context.update()
        self._context.render()
        self._sync_textures()

        batches = self._context.get_batches()
        if not batches:
            return

        flat_verts = self._context.get_vertices_flat()
        indices = self._context.get_indices()
        if not flat_verts or not indices:
            return

        panel_left = int(round(origin_x + self.x))
        panel_top = int(round(origin_y + getattr(self, "parent_height", doc_h) - self.y))

        num_verts = len(flat_verts) // 8
        pos_list = []
        uv_list = []
        color_list = []

        for i in range(num_verts):
            base = i * 8
            pos_list.append((panel_left + flat_verts[base], panel_top - flat_verts[base + 1]))
            uv_list.append((flat_verts[base + 2], flat_verts[base + 3]))
            color_list.append((flat_verts[base + 4], flat_verts[base + 5], flat_verts[base + 6], flat_verts[base + 7]))

        shader = self.get_shader()
        dummy_tex = self.get_dummy_texture()
        mvp = gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix()

        gpu.state.blend_set('ALPHA_PREMULT')

        base_sc_x = max(0, int(panel_left))
        base_sc_y = max(0, int(round(origin_y)))
        base_sc_w = doc_w
        base_sc_h = max(1, int(getattr(self, "parent_height", doc_h)))

        try:
            gpu.state.scissor_test_set(True)
            gpu.state.scissor_set(base_sc_x, base_sc_y, base_sc_w, base_sc_h)

            for b in batches:
                idx_offset = b['index_offset']
                num_idx = b['num_indices']
                tex_handle = b['texture_handle']
                if tex_handle != 0 and tex_handle not in UICssDocument._TEXTURES:
                    continue

                batch_raw_indices = indices[idx_offset : idx_offset + num_idx]
                tri_indices = [batch_raw_indices[j : j + 3] for j in range(0, len(batch_raw_indices), 3)]
                if not tri_indices:
                    continue

                batch_gpu = batch_for_shader(
                    shader,
                    'TRIS',
                    {"pos": pos_list, "texCoord": uv_list, "color": color_list},
                    indices=tri_indices,
                )

                if b['scissor_enabled']:
                    sc_x, sc_y, sc_w, sc_h = b['scissor']
                    sub_sc_x = max(base_sc_x, int(panel_left + sc_x))
                    sub_sc_y = max(base_sc_y, int(panel_top - (sc_y + sc_h)))
                    sub_sc_w = max(0, min(base_sc_x + base_sc_w - sub_sc_x, int(sc_w)))
                    sub_sc_h = max(0, min(base_sc_y + base_sc_h - sub_sc_y, int(sc_h)))
                    gpu.state.scissor_set(sub_sc_x, sub_sc_y, sub_sc_w, sub_sc_h)
                else:
                    gpu.state.scissor_set(base_sc_x, base_sc_y, base_sc_w, base_sc_h)

                shader.bind()
                shader.uniform_float("ModelViewProjectionMatrix", mvp)

                if tex_handle != 0:
                    shader.uniform_sampler("image", UICssDocument._TEXTURES[tex_handle])
                    shader.uniform_int("useTexture", 1)
                else:
                    shader.uniform_sampler("image", dummy_tex)
                    shader.uniform_int("useTexture", 0)

                batch_gpu.draw(shader)
        finally:
            self._restore_viewport_scissor(prev_viewport, prev_scissor)
            gpu.state.blend_set(prev_blend)
        self._draw_specialty_inline(origin_x, origin_y)

    def _draw_specialty_inline(self, origin_x=0, origin_y=0):
        """Draws inline GPU specialty canvases (HSV Wheel, Curve Editor, Color Ramp) aligned to DOM slots."""
        if not self._specialty_widgets:
            return
        for sw in self._specialty_widgets:
            if hasattr(sw, "draw"):
                try:
                    sw.draw(self, origin_x, origin_y)
                except Exception:
                    pass

    def draw_overlay(self, origin_x=0, origin_y=0):
        """Draws unclipped floating overlays (dropdown menus, drag-reorder ghosts) above panel scissor regions."""
        if not self.visible or not self._is_ready:
            return
        for sw in self._specialty_widgets:
            if hasattr(sw, "draw_overlay"):
                try:
                    sw.draw_overlay(self, origin_x, origin_y)
                except Exception:
                    pass
        if self._active_dropdown is not None:
            try:
                self._active_dropdown.draw(origin_x, origin_y)
            except Exception:
                pass
