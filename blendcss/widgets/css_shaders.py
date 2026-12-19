"""GPU shader programs, layer pool, blur, filter, and clip-mask execution for UICssDocument."""

import math
import gpu
import mathutils
import numpy as np
from gpu_extras.batch import batch_for_shader


# Command / enum IDs matching RmlBlender::RenderCommandType, CompiledShaderType, CompiledFilterType
CMD_DRAW_GEOMETRY = 0
CMD_DRAW_SHADER = 1
CMD_PUSH_LAYER = 2
CMD_POP_LAYER = 3
CMD_COMPOSITE_LAYERS = 4
CMD_SAVE_LAYER_AS_TEXTURE = 5
CMD_SAVE_LAYER_AS_MASK_IMAGE = 6
CMD_ENABLE_CLIP_MASK = 7
CMD_RENDER_TO_CLIP_MASK = 8

SHADER_GRADIENT = 1
SHADER_CREATION = 2

FILTER_OPACITY = 1
FILTER_BLUR = 2
FILTER_DROP_SHADOW = 3
FILTER_COLOR_MATRIX = 4
FILTER_MASK_IMAGE = 5

CLIP_SET = 0
CLIP_SET_INVERSE = 1
CLIP_INTERSECT = 2

BLEND_REPLACE = 1

_MAIN_SHADER = None
_GRADIENT_SHADER = None
_CREATION_SHADER = None
_PASSTHROUGH_SHADER = None
_BLUR_SHADER = None
_DROP_SHADOW_SHADER = None
_COLOR_MATRIX_SHADER = None
_BLEND_MASK_SHADER = None
_CLIP_MASK_SHADER = None
_CLIP_MULTIPLY_SHADER = None


def get_main_shader():
    """Returns cached shader for standard geometry/texture rendering with optional R8 clip mask."""
    global _MAIN_SHADER
    if _MAIN_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.push_constant('INT', 'useTexture')
        info.push_constant('INT', 'useClipMask')
        info.push_constant('VEC2', 'invTargetSize')
        info.sampler(0, 'FLOAT_2D', 'image')
        info.sampler(1, 'FLOAT_2D', 'clipMask')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')
        info.vertex_in(2, 'VEC4', 'color')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_main_iface')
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
            if (useClipMask == 1 && texture(clipMask, gl_FragCoord.xy * invTargetSize).r < 0.5) {
                discard;
            }
            vec4 col = (useTexture == 1) ? (vColor * texture(image, vTexCoord)) : vColor;
            FragColor = col;
        }
        ''')
        _MAIN_SHADER = gpu.shader.create_from_info(info)
    return _MAIN_SHADER


def get_gradient_shader():
    """Returns cached shader for CSS linear, radial, and conic gradients via std140 UBO."""
    global _GRADIENT_SHADER
    if _GRADIENT_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.typedef_source('''
        struct GradientData {
            vec4 stopColors[16];
            vec4 stopPos[4];
            vec4 params0;
            vec4 params1;
            vec4 params2;
        };
        ''')
        info.uniform_buf(0, 'GradientData', 'grad')
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.sampler(0, 'FLOAT_2D', 'clipMask')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')
        info.vertex_in(2, 'VEC4', 'color')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_grad_iface')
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
        float getStopPos(int idx) {
            return grad.stopPos[idx >> 2][idx & 3];
        }

        vec4 mixStopColors(float t, int numStops) {
            vec4 col = grad.stopColors[0];
            for (int i = 1; i < 16; i++) {
                if (i >= numStops) break;
                float p0 = getStopPos(i - 1);
                float p1 = getStopPos(i);
                float span = p1 - p0;
                float u = (span > 1e-6) ? clamp((t - p0) / span, 0.0, 1.0) : step(p0, t);
                col = mix(col, grad.stopColors[i], smoothstep(0.0, 1.0, u));
            }
            return col;
        }

        void main() {
            int func = int(grad.params1.x + 0.5);
            int numStops = int(grad.params1.y + 0.5);
            int useClipMask = int(grad.params1.z + 0.5);

            vec2 p = grad.params0.xy;
            vec2 v = grad.params0.zw;
            float t = 0.0;

            if (func == 0 || func == 3) {
                float distSq = max(dot(v, v), 1e-8);
                t = dot(v, vTexCoord - p) / distSq;
            } else if (func == 1 || func == 4) {
                t = length(v * (vTexCoord - p));
            } else {
                mat2 rot = mat2(v.x, -v.y, v.y, v.x);
                vec2 V = rot * (vTexCoord - p);
                t = 0.5 + atan(-V.x, V.y) / 6.28318530718;
            }

            if (func >= 3 && numStops > 1) {
                float t0 = getStopPos(0);
                float t1 = getStopPos(numStops - 1);
                float span = t1 - t0;
                if (span > 1e-6) {
                    t = t0 + mod(t - t0, span);
                }
            }

            if (useClipMask == 1 && texture(clipMask, gl_FragCoord.xy * grad.params2.xy).r < 0.5) {
                discard;
            }
            vec4 col = vColor * mixStopColors(t, max(1, numStops));
            FragColor = col;
        }
        ''')
        _GRADIENT_SHADER = gpu.shader.create_from_info(info)
    return _GRADIENT_SHADER


def get_creation_shader():
    """Returns cached shader for RmlUi's built-in decorator: shader('creation')."""
    global _CREATION_SHADER
    if _CREATION_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.push_constant('VEC2', 'dimensions')
        info.push_constant('FLOAT', 'timeValue')
        info.push_constant('INT', 'useClipMask')
        info.push_constant('VEC2', 'invTargetSize')
        info.sampler(0, 'FLOAT_2D', 'clipMask')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')
        info.vertex_in(2, 'VEC4', 'color')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_creation_iface')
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
            float t = timeValue;
            vec3 c;
            float l = 1.0;
            float aspect = dimensions.x / max(dimensions.y, 1.0);
            for (int i = 0; i < 3; i++) {
                vec2 uv = vTexCoord;
                vec2 p = vTexCoord - 0.5;
                p.x *= aspect;
                float z = t + float(i) * 0.07;
                l = max(length(p), 1e-4);
                uv += (p / l) * (sin(z) + 1.0) * abs(sin(l * 9.0 - z - z));
                c[i] = 0.01 / max(length(mod(uv, 1.0) - 0.5), 1e-4);
            }
            if (useClipMask == 1 && texture(clipMask, gl_FragCoord.xy * invTargetSize).r < 0.5) {
                discard;
            }
            vec4 col = vec4(c / l, 1.0) * vColor.a;
            FragColor = col;
        }
        ''')
        _CREATION_SHADER = gpu.shader.create_from_info(info)
    return _CREATION_SHADER


def get_passthrough_shader():
    """Returns cached NDC quad copy/composite shader with alphaScale and optional clip mask."""
    global _PASSTHROUGH_SHADER
    if _PASSTHROUGH_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('FLOAT', 'alphaScale')
        info.push_constant('INT', 'useClipMask')
        info.push_constant('VEC2', 'invTargetSize')
        info.push_constant('VEC2', 'uvOffset')
        info.push_constant('VEC2', 'uvScale')
        info.sampler(0, 'FLOAT_2D', 'image')
        info.sampler(1, 'FLOAT_2D', 'clipMask')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_pass_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord * uvScale + uvOffset;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            if (useClipMask == 1 && texture(clipMask, gl_FragCoord.xy * invTargetSize).r < 0.5) {
                discard;
            }
            vec4 col = texture(image, vTexCoord) * alphaScale;
            FragColor = col;
        }
        ''')
        _PASSTHROUGH_SHADER = gpu.shader.create_from_info(info)
    return _PASSTHROUGH_SHADER


def get_blur_shader():
    """Returns cached 7-tap separable Gaussian blur shader with texCoord clamping."""
    global _BLUR_SHADER
    if _BLUR_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('VEC2', 'texelOffset')
        info.push_constant('VEC2', 'texCoordMin')
        info.push_constant('VEC2', 'texCoordMax')
        info.push_constant('VEC4', 'weights')
        info.sampler(0, 'FLOAT_2D', 'image')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_blur_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            vec4 color = vec4(0.0);
            for (int i = -3; i <= 3; i++) {
                vec2 uv = vTexCoord + float(i) * texelOffset;
                vec2 inRegion = step(texCoordMin, uv) * step(uv, texCoordMax);
                float w = weights[abs(i)];
                color += texture(image, uv) * inRegion.x * inRegion.y * w;
            }
            FragColor = color;
        }
        ''')
        _BLUR_SHADER = gpu.shader.create_from_info(info)
    return _BLUR_SHADER


def get_drop_shadow_shader():
    """Returns cached drop-shadow color extraction shader."""
    global _DROP_SHADOW_SHADER
    if _DROP_SHADOW_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('VEC4', 'shadowColor')
        info.push_constant('VEC2', 'texCoordMin')
        info.push_constant('VEC2', 'texCoordMax')
        info.push_constant('VEC2', 'uvOffset')
        info.sampler(0, 'FLOAT_2D', 'image')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_dropshadow_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord + uvOffset;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            vec2 inRegion = step(texCoordMin, vTexCoord) * step(vTexCoord, texCoordMax);
            float a = texture(image, vTexCoord).a * inRegion.x * inRegion.y;
            FragColor = a * shadowColor;
        }
        ''')
        _DROP_SHADOW_SHADER = gpu.shader.create_from_info(info)
    return _DROP_SHADOW_SHADER


def get_color_matrix_shader():
    """Returns cached 4x4 premultiplied-alpha color matrix filter shader."""
    global _COLOR_MATRIX_SHADER
    if _COLOR_MATRIX_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'colorMatrix')
        info.sampler(0, 'FLOAT_2D', 'image')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_cmat_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            vec4 texCol = texture(image, vTexCoord);
            vec3 rgb = (colorMatrix * texCol).rgb;
            FragColor = vec4(rgb, texCol.a);
        }
        ''')
        _COLOR_MATRIX_SHADER = gpu.shader.create_from_info(info)
    return _COLOR_MATRIX_SHADER


def get_blend_mask_shader():
    """Returns cached mask-image alpha multiply shader."""
    global _BLEND_MASK_SHADER
    if _BLEND_MASK_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.sampler(0, 'FLOAT_2D', 'image')
        info.sampler(1, 'FLOAT_2D', 'maskTex')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_bmask_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            vec4 col = texture(image, vTexCoord);
            float maskA = texture(maskTex, vTexCoord).a;
            FragColor = col * maskA;
        }
        ''')
        _BLEND_MASK_SHADER = gpu.shader.create_from_info(info)
    return _BLEND_MASK_SHADER


def get_clip_mask_shader():
    """Returns cached shader for rasterizing clip geometry into R8 clip mask FBO."""
    global _CLIP_MASK_SHADER
    if _CLIP_MASK_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'ModelViewProjectionMatrix')
        info.push_constant('FLOAT', 'maskValue')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_source('''
        void main() {
            gl_Position = ModelViewProjectionMatrix * vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            FragColor = vec4(maskValue, maskValue, maskValue, 1.0);
        }
        ''')
        _CLIP_MASK_SHADER = gpu.shader.create_from_info(info)
    return _CLIP_MASK_SHADER


def get_clip_multiply_shader():
    """Returns cached shader for intersecting R8 clip masks with MULTIPLY blend."""
    global _CLIP_MULTIPLY_SHADER
    if _CLIP_MULTIPLY_SHADER is None:
        info = gpu.types.GPUShaderCreateInfo()
        info.sampler(0, 'FLOAT_2D', 'image')

        info.vertex_in(0, 'VEC2', 'pos')
        info.vertex_in(1, 'VEC2', 'texCoord')

        stage = gpu.types.GPUStageInterfaceInfo('rmlui_clipmul_iface')
        stage.smooth('VEC2', 'vTexCoord')
        info.vertex_out(stage)

        info.vertex_source('''
        void main() {
            vTexCoord = texCoord;
            gl_Position = vec4(pos, 0.0, 1.0);
        }
        ''')

        info.fragment_out(0, 'VEC4', 'FragColor')
        info.fragment_source('''
        void main() {
            float m = texture(image, vTexCoord).r;
            FragColor = vec4(m, m, m, 1.0);
        }
        ''')
        _CLIP_MULTIPLY_SHADER = gpu.shader.create_from_info(info)
    return _CLIP_MULTIPLY_SHADER


def _rml_scissor_to_gl(sc_enabled: bool, sc_rect, doc_w: int, doc_h: int, target_w: int, target_h: int):
    """Converts RmlUi top-left scissor rect into offscreen GL bottom-left (x, y, w, h)."""
    if not sc_enabled:
        return (0, 0, target_w, target_h)
    scale_x = target_w / float(doc_w)
    scale_y = target_h / float(doc_h)
    sc_x, sc_y, sc_w, sc_h = sc_rect
    x0_s = max(0.0, min(float(doc_w), float(sc_x)))
    x1_s = max(x0_s, min(float(doc_w), float(sc_x + sc_w)))
    y0_s = max(0.0, min(float(doc_h), float(doc_h - (sc_y + sc_h))))
    y1_s = max(y0_s, min(float(doc_h), float(doc_h - sc_y)))
    gl_x = int(round(x0_s * scale_x))
    gl_y = int(round(y0_s * scale_y))
    gl_w = max(0, min(target_w - gl_x, int(round((x1_s - x0_s) * scale_x))))
    gl_h = max(0, min(target_h - gl_y, int(round((y1_s - y0_s) * scale_y))))
    return (gl_x, gl_y, gl_w, gl_h)


def _compute_blur_weights(sigma: float):
    """Computes symmetric 4-weight half-kernel [w0, w1, w2, w3] for 7-tap Gaussian blur."""
    if sigma < 0.1:
        return (1.0, 0.0, 0.0, 0.0)
    raw = [math.exp(-float(i * i) / (2.0 * sigma * sigma)) / (math.sqrt(2.0 * math.pi) * sigma) for i in range(4)]
    norm = raw[0] + 2.0 * (raw[1] + raw[2] + raw[3])
    return tuple(w / norm for w in raw)


def _ndc_rect_quad(x0: float, y0: float, x1: float, y1: float, W: int, H: int,
                   u0: float, v0: float, u1: float, v1: float):
    """Builds vertex positions (NDC) and UVs for a subrect in pixel coords."""
    nx0 = (2.0 * x0 / float(W)) - 1.0
    nx1 = (2.0 * x1 / float(W)) - 1.0
    ny0 = (2.0 * y0 / float(H)) - 1.0
    ny1 = (2.0 * y1 / float(H)) - 1.0
    pos = [(nx0, ny0), (nx1, ny0), (nx1, ny1), (nx0, ny1)]
    uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return pos, uvs


class CssEffectsState:
    """Lazy per-document pool of offscreen layers, postprocess targets, and R8 clip masks."""

    def __init__(self):
        self._w = 0
        self._h = 0
        self._layers = {}       # layer_id -> (fb, tex)
        self._postprocess = {}  # idx (0..3) -> (fb, tex)
        self._clip = None       # (fb, tex)
        self._clip_temp = None  # (fb, tex)
        self._dummy_r8 = None

    def reset(self):
        """Releases all pooled GPU framebuffers and textures."""
        self._layers.clear()
        self._postprocess.clear()
        self._clip = None
        self._clip_temp = None
        self._w = 0
        self._h = 0

    def _ensure_size(self, target_w: int, target_h: int):
        if self._w != target_w or self._h != target_h:
            self.reset()
            self._w = target_w
            self._h = target_h

    @staticmethod
    def _alloc_rgba(w: int, h: int):
        tex = gpu.types.GPUTexture((w, h), format='RGBA8')
        tex.filter_mode(True)
        tex.extend_mode('EXTEND')
        fb = gpu.types.GPUFrameBuffer(color_slots=tex)
        return (fb, tex)

    @staticmethod
    def _alloc_r8(w: int, h: int):
        tex = gpu.types.GPUTexture((w, h), format='R8')
        tex.filter_mode(False)
        tex.extend_mode('EXTEND')
        fb = gpu.types.GPUFrameBuffer(color_slots=tex)
        return (fb, tex)

    def _get_dummy_r8(self):
        if self._dummy_r8 is None:
            buf = gpu.types.Buffer('FLOAT', 1, [1.0])
            self._dummy_r8 = gpu.types.GPUTexture((1, 1), format='R8', data=buf)
        return self._dummy_r8

    def get_layer(self, layer_id: int, base_fb, base_tex):
        if layer_id <= 0:
            return (base_fb, base_tex)
        pair = self._layers.get(layer_id)
        if pair is None:
            pair = self._alloc_rgba(self._w, self._h)
            self._layers[layer_id] = pair
        return pair

    def get_postprocess(self, idx: int):
        pair = self._postprocess.get(idx)
        if pair is None:
            pair = self._alloc_rgba(self._w, self._h)
            self._postprocess[idx] = pair
        return pair

    def get_clip_mask(self):
        if self._clip is None:
            self._clip = self._alloc_r8(self._w, self._h)
        return self._clip

    def get_clip_mask_temp(self):
        if self._clip_temp is None:
            self._clip_temp = self._alloc_r8(self._w, self._h)
        return self._clip_temp

    def _copy_rect(self, src_tex, dst_fb, gl_rect, target_w: int, target_h: int,
                   alpha_scale: float = 1.0, blend_mode: str = 'NONE',
                   clip_mask_tex=None, use_clip: bool = False):
        gl_x, gl_y, gl_w, gl_h = gl_rect
        if gl_w <= 0 or gl_h <= 0:
            return
        sh = get_passthrough_shader()
        pos, uvs = _ndc_rect_quad(
            gl_x, gl_y, gl_x + gl_w, gl_y + gl_h, target_w, target_h,
            gl_x / float(target_w), gl_y / float(target_h),
            (gl_x + gl_w) / float(target_w), (gl_y + gl_h) / float(target_h),
        )
        batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
        mask_tex = clip_mask_tex if clip_mask_tex is not None else self._get_dummy_r8()
        with dst_fb.bind():
            gpu.state.viewport_set(0, 0, target_w, target_h)
            gpu.state.scissor_test_set(True)
            gpu.state.scissor_set(gl_x, gl_y, gl_w, gl_h)
            gpu.state.blend_set(blend_mode)
            sh.bind()
            sh.uniform_float("alphaScale", float(alpha_scale))
            sh.uniform_int("useClipMask", 1 if (use_clip and clip_mask_tex is not None) else 0)
            sh.uniform_float("invTargetSize", (1.0 / float(target_w), 1.0 / float(target_h)))
            sh.uniform_float("uvOffset", (0.0, 0.0))
            sh.uniform_float("uvScale", (1.0, 1.0))
            sh.uniform_sampler("image", src_tex)
            sh.uniform_sampler("clipMask", mask_tex)
            batch.draw(sh)
            gpu.state.scissor_test_set(False)

    def _render_blur(self, sigma_texels: float, src_dst_pair, temp_pair, gl_rect, target_w: int, target_h: int):
        """Iterative multi-pass downsampled separable 7-tap Gaussian blur inside gl_rect."""
        gl_x, gl_y, gl_w, gl_h = gl_rect
        if sigma_texels < 0.1 or gl_w <= 0 or gl_h <= 0:
            return

        src_fb, src_tex = src_dst_pair
        tmp_fb, tmp_tex = temp_pair

        max_single = 3.0
        ratio = sigma_texels * (2.0 / max_single)
        pass_level = max(0, min(8, int(math.floor(math.log2(ratio))))) if ratio >= 1.0 else 0
        while pass_level > 0 and ((gl_w >> pass_level) < 2 or (gl_h >> pass_level) < 2):
            pass_level -= 1
        sigma = max(0.0, min(max_single, sigma_texels / float(1 << pass_level)))
        weights = _compute_blur_weights(sigma)

        pass_sh = get_passthrough_shader()
        blur_sh = get_blur_shader()
        dummy_r8 = self._get_dummy_r8()

        lx0, ly0, lx1, ly1 = float(gl_x), float(gl_y), float(gl_x + gl_w), float(gl_y + gl_h)
        cur_pair = (src_fb, src_tex)
        other_pair = (tmp_fb, tmp_tex)

        # Iterative 2x downscale passes into top-right-shrunk pixel boxes starting at (0, 0) or shifted
        for _ in range(pass_level):
            nw = max(1, int(math.ceil((lx1 - lx0) * 0.5)))
            nh = max(1, int(math.ceil((ly1 - ly0) * 0.5)))
            nx0 = max(0, int(math.floor(lx0 * 0.5)))
            ny0 = max(0, int(math.floor(ly0 * 0.5)))
            nx1 = min(target_w, nx0 + nw)
            ny1 = min(target_h, ny0 + nh)

            pos, uvs = _ndc_rect_quad(
                float(nx0), float(ny0), float(nx1), float(ny1), target_w, target_h,
                lx0 / float(target_w), ly0 / float(target_h),
                lx1 / float(target_w), ly1 / float(target_h),
            )
            batch = batch_for_shader(pass_sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
            dst_fb, _ = other_pair
            _, cur_tex = cur_pair
            with dst_fb.bind():
                gpu.state.viewport_set(0, 0, target_w, target_h)
                gpu.state.scissor_test_set(True)
                pad_x = max(0, nx0 - 1)
                pad_y = max(0, ny0 - 1)
                pad_w = min(target_w - pad_x, (nx1 - pad_x) + 1)
                pad_h = min(target_h - pad_y, (ny1 - pad_y) + 1)
                gpu.state.scissor_set(pad_x, pad_y, pad_w, pad_h)
                dst_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
                gpu.state.scissor_set(nx0, ny0, nx1 - nx0, ny1 - ny0)
                gpu.state.blend_set('NONE')
                pass_sh.bind()
                pass_sh.uniform_float("alphaScale", 1.0)
                pass_sh.uniform_int("useClipMask", 0)
                pass_sh.uniform_float("invTargetSize", (1.0 / float(target_w), 1.0 / float(target_h)))
                pass_sh.uniform_float("uvOffset", (0.0, 0.0))
                pass_sh.uniform_float("uvScale", (1.0, 1.0))
                pass_sh.uniform_sampler("image", cur_tex)
                pass_sh.uniform_sampler("clipMask", dummy_r8)
                batch.draw(pass_sh)
                gpu.state.scissor_test_set(False)

            cur_pair, other_pair = other_pair, cur_pair
            lx0, ly0, lx1, ly1 = float(nx0), float(ny0), float(nx1), float(ny1)

        bw = max(1, int(round(lx1 - lx0)))
        bh = max(1, int(round(ly1 - ly0)))
        bx0 = int(round(lx0))
        by0 = int(round(ly0))

        u0, v0 = lx0 / float(target_w), ly0 / float(target_h)
        u1, v1 = lx1 / float(target_w), ly1 / float(target_h)
        tc_min = (min((lx0 + 0.5), (lx1 - 0.5)) / float(target_w), min((ly0 + 0.5), (ly1 - 0.5)) / float(target_h))
        tc_max = (max((lx0 + 0.5), (lx1 - 0.5)) / float(target_w), max((ly0 + 0.5), (ly1 - 0.5)) / float(target_h))

        pos, uvs = _ndc_rect_quad(lx0, ly0, lx1, ly1, target_w, target_h, u0, v0, u1, v1)
        batch_v = batch_for_shader(blur_sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
        batch_h = batch_for_shader(blur_sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])

        # Vertical blur pass: cur -> other
        _, src_v_tex = cur_pair
        dst_v_fb, _ = other_pair
        with dst_v_fb.bind():
            gpu.state.viewport_set(0, 0, target_w, target_h)
            gpu.state.scissor_test_set(True)
            pad_x = max(0, bx0 - 1)
            pad_y = max(0, by0 - 1)
            gpu.state.scissor_set(pad_x, pad_y, min(target_w - pad_x, bw + 2), min(target_h - pad_y, bh + 2))
            dst_v_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
            gpu.state.scissor_set(bx0, by0, bw, bh)
            gpu.state.blend_set('NONE')
            blur_sh.bind()
            blur_sh.uniform_float("texelOffset", (0.0, 1.0 / float(target_h)))
            blur_sh.uniform_float("texCoordMin", tc_min)
            blur_sh.uniform_float("texCoordMax", tc_max)
            blur_sh.uniform_float("weights", weights)
            blur_sh.uniform_sampler("image", src_v_tex)
            batch_v.draw(blur_sh)
            gpu.state.scissor_test_set(False)

        # Horizontal blur pass: other -> cur (with 1px padded transparent border for clean upscale)
        _, src_h_tex = other_pair
        dst_h_fb, _ = cur_pair
        with dst_h_fb.bind():
            gpu.state.viewport_set(0, 0, target_w, target_h)
            gpu.state.scissor_test_set(True)
            pad_x = max(0, bx0 - 1)
            pad_y = max(0, by0 - 1)
            gpu.state.scissor_set(pad_x, pad_y, min(target_w - pad_x, bw + 2), min(target_h - pad_y, bh + 2))
            dst_h_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
            gpu.state.scissor_set(bx0, by0, bw, bh)
            gpu.state.blend_set('NONE')
            blur_sh.bind()
            blur_sh.uniform_float("texelOffset", (1.0 / float(target_w), 0.0))
            blur_sh.uniform_float("texCoordMin", tc_min)
            blur_sh.uniform_float("texCoordMax", tc_max)
            blur_sh.uniform_float("weights", weights)
            blur_sh.uniform_sampler("image", src_h_tex)
            batch_h.draw(blur_sh)
            gpu.state.scissor_test_set(False)

        # Ensure final blurred result sits in src_dst_pair inside gl_rect
        final_fb, final_tex = cur_pair
        if final_fb is not src_fb or pass_level > 0:
            up_pos, up_uvs = _ndc_rect_quad(
                float(gl_x), float(gl_y), float(gl_x + gl_w), float(gl_y + gl_h),
                target_w, target_h, u0, v0, u1, v1,
            )
            up_batch = batch_for_shader(pass_sh, 'TRIS', {"pos": up_pos, "texCoord": up_uvs}, indices=[(0, 1, 2), (0, 2, 3)])
            with src_fb.bind():
                gpu.state.viewport_set(0, 0, target_w, target_h)
                gpu.state.scissor_test_set(True)
                gpu.state.scissor_set(gl_x, gl_y, gl_w, gl_h)
                gpu.state.blend_set('NONE')
                pass_sh.bind()
                pass_sh.uniform_float("alphaScale", 1.0)
                pass_sh.uniform_int("useClipMask", 0)
                pass_sh.uniform_float("invTargetSize", (1.0 / float(target_w), 1.0 / float(target_h)))
                pass_sh.uniform_float("uvOffset", (0.0, 0.0))
                pass_sh.uniform_float("uvScale", (1.0, 1.0))
                pass_sh.uniform_sampler("image", final_tex)
                pass_sh.uniform_sampler("clipMask", dummy_r8)
                up_batch.draw(pass_sh)
                gpu.state.scissor_test_set(False)

    def _apply_filters(self, filters, gl_rect, target_w: int, target_h: int, doc_w: int, doc_h: int, eff_scale: int):
        """Runs filter pipeline on postprocess[0] (swapping with postprocess[1..3] as needed)."""
        pp_idx = 0
        other_idx = 1
        gl_x, gl_y, gl_w, gl_h = gl_rect
        if gl_w <= 0 or gl_h <= 0:
            return pp_idx

        u0, v0 = gl_x / float(target_w), gl_y / float(target_h)
        u1, v1 = (gl_x + gl_w) / float(target_w), (gl_y + gl_h) / float(target_h)
        tc_min = (min(gl_x + 0.5, gl_x + gl_w - 0.5) / float(target_w), min(gl_y + 0.5, gl_y + gl_h - 0.5) / float(target_h))
        tc_max = (max(gl_x + 0.5, gl_x + gl_w - 0.5) / float(target_w), max(gl_y + 0.5, gl_y + gl_h - 0.5) / float(target_h))
        pos, uvs = _ndc_rect_quad(float(gl_x), float(gl_y), float(gl_x + gl_w), float(gl_y + gl_h), target_w, target_h, u0, v0, u1, v1)

        for f in filters:
            ftype = f['type']
            src_fb, src_tex = self.get_postprocess(pp_idx)
            dst_fb, dst_tex = self.get_postprocess(other_idx)

            if ftype == FILTER_OPACITY:
                self._copy_rect(src_tex, dst_fb, gl_rect, target_w, target_h, alpha_scale=f['value'], blend_mode='NONE')
                pp_idx, other_idx = other_idx, pp_idx

            elif ftype == FILTER_BLUR:
                self._render_blur(f['value'] * float(eff_scale), (src_fb, src_tex), (dst_fb, dst_tex), gl_rect, target_w, target_h)

            elif ftype == FILTER_DROP_SHADOW:
                ox, oy = f['offset']
                sh = get_drop_shadow_shader()
                batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
                with dst_fb.bind():
                    gpu.state.viewport_set(0, 0, target_w, target_h)
                    gpu.state.scissor_test_set(True)
                    gpu.state.scissor_set(gl_x, gl_y, gl_w, gl_h)
                    gpu.state.blend_set('NONE')
                    sh.bind()
                    sh.uniform_float("shadowColor", tuple(f['color']))
                    sh.uniform_float("texCoordMin", tc_min)
                    sh.uniform_float("texCoordMax", tc_max)
                    sh.uniform_float("uvOffset", (-ox / float(doc_w), oy / float(doc_h)))
                    sh.uniform_sampler("image", src_tex)
                    batch.draw(sh)
                    gpu.state.scissor_test_set(False)

                sigma_px = f['value'] * float(eff_scale)
                if sigma_px >= 0.5:
                    tert_pair = self.get_postprocess(2)
                    self._render_blur(sigma_px, (dst_fb, dst_tex), tert_pair, gl_rect, target_w, target_h)

                # Composite original sharp content ON TOP of shadow in dst_fb
                self._copy_rect(src_tex, dst_fb, gl_rect, target_w, target_h, alpha_scale=1.0, blend_mode='ALPHA_PREMULT')
                pp_idx, other_idx = other_idx, pp_idx

            elif ftype == FILTER_COLOR_MATRIX:
                m = f['color_matrix']
                mat = mathutils.Matrix([m[0:4], m[4:8], m[8:12], m[12:16]])
                sh = get_color_matrix_shader()
                batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
                with dst_fb.bind():
                    gpu.state.viewport_set(0, 0, target_w, target_h)
                    gpu.state.scissor_test_set(True)
                    gpu.state.scissor_set(gl_x, gl_y, gl_w, gl_h)
                    gpu.state.blend_set('NONE')
                    sh.bind()
                    sh.uniform_float("colorMatrix", mat)
                    sh.uniform_sampler("image", src_tex)
                    batch.draw(sh)
                    gpu.state.scissor_test_set(False)
                pp_idx, other_idx = other_idx, pp_idx

            elif ftype == FILTER_MASK_IMAGE:
                _, mask_tex = self.get_postprocess(3)
                sh = get_blend_mask_shader()
                batch = batch_for_shader(sh, 'TRIS', {"pos": pos, "texCoord": uvs}, indices=[(0, 1, 2), (0, 2, 3)])
                with dst_fb.bind():
                    gpu.state.viewport_set(0, 0, target_w, target_h)
                    gpu.state.scissor_test_set(True)
                    gpu.state.scissor_set(gl_x, gl_y, gl_w, gl_h)
                    gpu.state.blend_set('NONE')
                    sh.bind()
                    sh.uniform_sampler("image", src_tex)
                    sh.uniform_sampler("maskTex", mask_tex)
                    batch.draw(sh)
                    gpu.state.scissor_test_set(False)
                pp_idx, other_idx = other_idx, pp_idx

        return pp_idx

    def _build_gradient_ubo(self, sdict, use_clip_mask: bool, inv_target_x: float, inv_target_y: float):
        """Packs GradientData std140 UBO buffer (92 floats)."""
        buf = np.zeros(92, dtype=np.float32)
        stops_col = sdict['stop_colors']
        stops_pos = sdict['stop_positions']
        num_stops = min(16, len(stops_pos))
        if num_stops > 0:
            buf[:num_stops * 4] = np.asarray(stops_col[:num_stops * 4], dtype=np.float32)
            buf[64:64 + num_stops] = np.asarray(stops_pos[:num_stops], dtype=np.float32)
        px, py = sdict['p']
        vx, vy = sdict['v']
        buf[80:84] = (px, py, vx, vy)
        buf[84:88] = (float(sdict['gradient_func']), float(num_stops), 1.0 if use_clip_mask else 0.0, 0.0)
        buf[88:92] = (inv_target_x, inv_target_y, 0.0, 0.0)
        return gpu.types.GPUUniformBuf(buf.tobytes())

    def execute_commands(
        self,
        commands,
        pos_all,
        uv_all,
        col_all,
        ind_arr,
        ortho_mvp,
        base_fb,
        base_tex,
        textures_dict,
        doc_w: int,
        doc_h: int,
        eff_scale: int,
        dummy_tex,
    ):
        """Replays the ordered C++ RenderInterface command stream into offscreen FBOs."""
        target_w = base_tex.width
        target_h = base_tex.height
        self._ensure_size(target_w, target_h)

        inv_tx = 1.0 / float(target_w)
        inv_ty = 1.0 / float(target_h)
        active_layer = 0
        dummy_r8 = self._get_dummy_r8()

        with base_fb.bind():
            gpu.state.viewport_set(0, 0, target_w, target_h)
            gpu.state.scissor_test_set(False)
            base_fb.clear(color=(0.0, 0.0, 0.0, 0.0))

        main_sh = get_main_shader()
        grad_sh = get_gradient_shader()
        creat_sh = get_creation_shader()
        clip_sh = get_clip_mask_shader()

        # Tier 3: Upload ONE shared VBO/IBO for the entire document when GPUBatch.draw_range is available,
        # eliminating all per-command batch_for_shader() GPU allocations and NumPy slices.
        shared_main_batch = None
        if hasattr(gpu.types.GPUBatch, "draw_range") and len(pos_all) > 0 and len(ind_arr) > 0:
            shared_main_batch = batch_for_shader(
                main_sh,
                'TRIS',
                {"pos": pos_all, "texCoord": uv_all, "color": col_all},
                indices=ind_arr,
            )

        for cmd in commands:
            ctype = cmd['type']

            if ctype == CMD_PUSH_LAYER:
                layer_id = cmd['layer_id']
                l_fb, _ = self.get_layer(layer_id, base_fb, base_tex)
                with l_fb.bind():
                    gpu.state.scissor_test_set(False)
                    l_fb.clear(color=(0.0, 0.0, 0.0, 0.0))
                active_layer = layer_id

            elif ctype == CMD_POP_LAYER:
                active_layer = cmd['layer_id']

            elif ctype == CMD_ENABLE_CLIP_MASK:
                pass

            elif ctype == CMD_RENDER_TO_CLIP_MASK:
                idx_off = cmd['index_offset']
                num_idx = cmd['num_indices']
                tri_ind = ind_arr[idx_off // 3 : (idx_off + num_idx) // 3]
                if len(tri_ind) == 0:
                    continue
                lo = int(tri_ind.min())
                hi = int(tri_ind.max()) + 1
                local_ind = np.ascontiguousarray(tri_ind - lo, dtype=np.int32)
                batch_clip = batch_for_shader(
                    clip_sh, 'TRIS',
                    {"pos": np.ascontiguousarray(pos_all[lo:hi], dtype=np.float32)},
                    indices=local_ind,
                )

                clip_op = cmd['clip_op']
                clip_fb, clip_tex = self.get_clip_mask()
                sc_gl = _rml_scissor_to_gl(cmd['scissor_enabled'], cmd['scissor'], doc_w, doc_h, target_w, target_h)

                if clip_op == CLIP_SET or clip_op == CLIP_SET_INVERSE:
                    clear_val = 1.0 if clip_op == CLIP_SET_INVERSE else 0.0
                    draw_val = 0.0 if clip_op == CLIP_SET_INVERSE else 1.0
                    with clip_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        gpu.state.scissor_test_set(False)
                        clip_fb.clear(color=(clear_val, clear_val, clear_val, 1.0))
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*sc_gl)
                        gpu.state.blend_set('NONE')
                        clip_sh.bind()
                        clip_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        clip_sh.uniform_float("maskValue", draw_val)
                        batch_clip.draw(clip_sh)
                        gpu.state.scissor_test_set(False)

                elif clip_op == CLIP_INTERSECT:
                    tmp_fb, tmp_tex = self.get_clip_mask_temp()
                    with tmp_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        gpu.state.scissor_test_set(False)
                        tmp_fb.clear(color=(0.0, 0.0, 0.0, 1.0))
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*sc_gl)
                        gpu.state.blend_set('NONE')
                        clip_sh.bind()
                        clip_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        clip_sh.uniform_float("maskValue", 1.0)
                        batch_clip.draw(clip_sh)
                        gpu.state.scissor_test_set(False)

                    mul_sh = get_clip_multiply_shader()
                    pos_f = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
                    uv_f = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
                    mul_batch = batch_for_shader(mul_sh, 'TRIS', {"pos": pos_f, "texCoord": uv_f}, indices=[(0, 1, 2), (0, 2, 3)])
                    with clip_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        gpu.state.scissor_test_set(False)
                        gpu.state.blend_set('MULTIPLY')
                        mul_sh.bind()
                        mul_sh.uniform_sampler("image", tmp_tex)
                        mul_batch.draw(mul_sh)
                        gpu.state.blend_set('NONE')

            elif ctype == CMD_DRAW_GEOMETRY:
                tex_handle = cmd['texture_handle']
                if tex_handle != 0 and tex_handle not in textures_dict:
                    continue
                idx_off = cmd['index_offset']
                num_idx = cmd['num_indices']
                if num_idx <= 0:
                    continue
                l_fb, _ = self.get_layer(active_layer, base_fb, base_tex)
                use_clip = bool(cmd['clip_mask_enabled'] and self._clip is not None)
                mask_tex = self._clip[1] if use_clip else dummy_r8

                if shared_main_batch is not None:
                    with l_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*_rml_scissor_to_gl(True, cmd['scissor'], doc_w, doc_h, target_w, target_h))
                        else:
                            gpu.state.scissor_test_set(False)
                        gpu.state.blend_set('ALPHA_PREMULT')
                        main_sh.bind()
                        main_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        main_sh.uniform_int("useTexture", 1 if tex_handle != 0 else 0)
                        main_sh.uniform_int("useClipMask", 1 if use_clip else 0)
                        main_sh.uniform_float("invTargetSize", (inv_tx, inv_ty))
                        main_sh.uniform_sampler("image", textures_dict[tex_handle] if tex_handle != 0 else dummy_tex)
                        main_sh.uniform_sampler("clipMask", mask_tex)
                        shared_main_batch.draw_range(main_sh, elem_start=idx_off, elem_count=num_idx)
                        gpu.state.scissor_test_set(False)
                else:
                    tri_ind = ind_arr[idx_off // 3 : (idx_off + num_idx) // 3]
                    if len(tri_ind) == 0:
                        continue
                    lo = int(tri_ind.min())
                    hi = int(tri_ind.max()) + 1
                    local_ind = np.ascontiguousarray(tri_ind - lo, dtype=np.int32)
                    batch_gpu = batch_for_shader(
                        main_sh, 'TRIS',
                        {
                            "pos": np.ascontiguousarray(pos_all[lo:hi], dtype=np.float32),
                            "texCoord": np.ascontiguousarray(uv_all[lo:hi], dtype=np.float32),
                            "color": np.ascontiguousarray(col_all[lo:hi], dtype=np.float32),
                        },
                        indices=local_ind,
                    )
                    with l_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*_rml_scissor_to_gl(True, cmd['scissor'], doc_w, doc_h, target_w, target_h))
                        else:
                            gpu.state.scissor_test_set(False)
                        gpu.state.blend_set('ALPHA_PREMULT')
                        main_sh.bind()
                        main_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        main_sh.uniform_int("useTexture", 1 if tex_handle != 0 else 0)
                        main_sh.uniform_int("useClipMask", 1 if use_clip else 0)
                        main_sh.uniform_float("invTargetSize", (inv_tx, inv_ty))
                        main_sh.uniform_sampler("image", textures_dict[tex_handle] if tex_handle != 0 else dummy_tex)
                        main_sh.uniform_sampler("clipMask", mask_tex)
                        batch_gpu.draw(main_sh)
                        gpu.state.scissor_test_set(False)

            elif ctype == CMD_DRAW_SHADER:
                sdict = cmd['shader']
                stype = sdict['type']
                idx_off = cmd['index_offset']
                num_idx = cmd['num_indices']
                tri_ind = ind_arr[idx_off // 3 : (idx_off + num_idx) // 3]
                if len(tri_ind) == 0:
                    continue
                lo = int(tri_ind.min())
                hi = int(tri_ind.max()) + 1
                local_ind = np.ascontiguousarray(tri_ind - lo, dtype=np.int32)
                use_clip = bool(cmd['clip_mask_enabled'] and self._clip is not None)
                mask_tex = self._clip[1] if use_clip else dummy_r8
                l_fb, _ = self.get_layer(active_layer, base_fb, base_tex)

                verts_dict = {
                    "pos": np.ascontiguousarray(pos_all[lo:hi], dtype=np.float32),
                    "texCoord": np.ascontiguousarray(uv_all[lo:hi], dtype=np.float32),
                    "color": np.ascontiguousarray(col_all[lo:hi], dtype=np.float32),
                }

                if stype == SHADER_GRADIENT:
                    batch_gpu = batch_for_shader(grad_sh, 'TRIS', verts_dict, indices=local_ind)
                    ubo = self._build_gradient_ubo(sdict, use_clip, inv_tx, inv_ty)
                    with l_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*_rml_scissor_to_gl(True, cmd['scissor'], doc_w, doc_h, target_w, target_h))
                        else:
                            gpu.state.scissor_test_set(False)
                        gpu.state.blend_set('ALPHA_PREMULT')
                        grad_sh.bind()
                        grad_sh.uniform_block("grad", ubo)
                        grad_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        grad_sh.uniform_sampler("clipMask", mask_tex)
                        batch_gpu.draw(grad_sh)
                        gpu.state.scissor_test_set(False)

                elif stype == SHADER_CREATION:
                    batch_gpu = batch_for_shader(creat_sh, 'TRIS', verts_dict, indices=local_ind)
                    with l_fb.bind():
                        gpu.state.viewport_set(0, 0, target_w, target_h)
                        if cmd['scissor_enabled']:
                            gpu.state.scissor_test_set(True)
                            gpu.state.scissor_set(*_rml_scissor_to_gl(True, cmd['scissor'], doc_w, doc_h, target_w, target_h))
                        else:
                            gpu.state.scissor_test_set(False)
                        gpu.state.blend_set('ALPHA_PREMULT')
                        creat_sh.bind()
                        creat_sh.uniform_float("ModelViewProjectionMatrix", ortho_mvp)
                        creat_sh.uniform_float("dimensions", tuple(sdict['dimensions']))
                        creat_sh.uniform_float("timeValue", float(sdict['elapsed_time']))
                        creat_sh.uniform_int("useClipMask", 1 if use_clip else 0)
                        creat_sh.uniform_float("invTargetSize", (inv_tx, inv_ty))
                        creat_sh.uniform_sampler("clipMask", mask_tex)
                        batch_gpu.draw(creat_sh)
                        gpu.state.scissor_test_set(False)

            elif ctype == CMD_COMPOSITE_LAYERS:
                src_fb, src_tex = self.get_layer(cmd['src_layer'], base_fb, base_tex)
                dst_fb, _ = self.get_layer(cmd['dst_layer'], base_fb, base_tex)
                gl_rect = _rml_scissor_to_gl(cmd['scissor_enabled'], cmd['scissor'], doc_w, doc_h, target_w, target_h)
                if gl_rect[2] <= 0 or gl_rect[3] <= 0:
                    continue

                pp0_fb, pp0_tex = self.get_postprocess(0)
                self._copy_rect(src_tex, pp0_fb, gl_rect, target_w, target_h, alpha_scale=1.0, blend_mode='NONE')

                filters = cmd.get('filters', [])
                out_idx = self._apply_filters(filters, gl_rect, target_w, target_h, doc_w, doc_h, eff_scale) if filters else 0
                _, out_tex = self.get_postprocess(out_idx)

                use_clip = bool(cmd['clip_mask_enabled'] and self._clip is not None)
                clip_tex = self._clip[1] if use_clip else None
                blend_str = 'NONE' if cmd['blend_mode'] == BLEND_REPLACE else 'ALPHA_PREMULT'
                self._copy_rect(
                    out_tex, dst_fb, gl_rect, target_w, target_h,
                    alpha_scale=1.0, blend_mode=blend_str, clip_mask_tex=clip_tex, use_clip=use_clip,
                )

            elif ctype == CMD_SAVE_LAYER_AS_TEXTURE:
                handle = cmd['texture_handle']
                src_fb, src_tex = self.get_layer(cmd['layer_id'], base_fb, base_tex)
                gl_x, gl_y, gl_w, gl_h = _rml_scissor_to_gl(cmd['scissor_enabled'], cmd['scissor'], doc_w, doc_h, target_w, target_h)
                gl_w = max(1, gl_w)
                gl_h = max(1, gl_h)

                saved_tex = gpu.types.GPUTexture((gl_w, gl_h), format='RGBA8')
                saved_tex.filter_mode(True)
                saved_tex.extend_mode('EXTEND')
                saved_fb = gpu.types.GPUFrameBuffer(color_slots=saved_tex)

                pass_sh = get_passthrough_shader()
                pos_f = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
                uv_f = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
                batch = batch_for_shader(pass_sh, 'TRIS', {"pos": pos_f, "texCoord": uv_f}, indices=[(0, 1, 2), (0, 2, 3)])

                # Flip vertically so RmlUi top (gl_y + gl_h) sits at saved_tex v=0
                uv_off = (gl_x / float(target_w), (gl_y + gl_h) / float(target_h))
                uv_sc = (gl_w / float(target_w), -gl_h / float(target_h))
                with saved_fb.bind():
                    gpu.state.viewport_set(0, 0, gl_w, gl_h)
                    gpu.state.scissor_test_set(False)
                    gpu.state.blend_set('NONE')
                    pass_sh.bind()
                    pass_sh.uniform_float("alphaScale", 1.0)
                    pass_sh.uniform_int("useClipMask", 0)
                    pass_sh.uniform_float("invTargetSize", (1.0 / float(gl_w), 1.0 / float(gl_h)))
                    pass_sh.uniform_float("uvOffset", uv_off)
                    pass_sh.uniform_float("uvScale", uv_sc)
                    pass_sh.uniform_sampler("image", src_tex)
                    pass_sh.uniform_sampler("clipMask", dummy_r8)
                    batch.draw(pass_sh)

                textures_dict[handle] = saved_tex

            elif ctype == CMD_SAVE_LAYER_AS_MASK_IMAGE:
                _, src_tex = self.get_layer(cmd['layer_id'], base_fb, base_tex)
                gl_rect = _rml_scissor_to_gl(cmd['scissor_enabled'], cmd['scissor'], doc_w, doc_h, target_w, target_h)
                mask_fb, _ = self.get_postprocess(3)
                self._copy_rect(src_tex, mask_fb, gl_rect, target_w, target_h, alpha_scale=1.0, blend_mode='NONE')
