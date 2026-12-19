"""
Six progressive BlendCSS UI examples (from simple to complex) for showcase & documentation.
Each class is a real, runnable `blendcss.Panel` subclass.
"""

import numpy as np

try:
    from .. import blendcss
except ImportError:
    import blendcss


# =============================================================================
# 1. SIMPLE: Quick Object Inspector
# =============================================================================

SIMPLE_CSS = """
.quick-card {
    border-top: 3px var(--bl-accent);
    padding: 12px;
    gap: 8px;
}
.quick-title {
    font-size: 14px;
    font-weight: 700;
    color: var(--bl-text-title);
}
.quick-sub {
    font-size: 10px;
    color: var(--bl-text-muted);
}
"""


class QuickObjectPanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "1. Quick Object"
    idname = "BLENDCSS_PT_quick_object"
    order = 0
    css = SIMPLE_CSS

    def __init__(self):
        super().__init__()
        self.state = {"sx": 1.000, "sy": 1.000, "sz": 1.000, "wire": True}

    def draw(self, ui, context):
        with ui.card(cls="quick-card"):
            hdr = ui.row(justify="space-between", align="center")
            hdr.label("Hero_Robot_Rig", cls="quick-title")
            hdr.badge("MESH", variant="accent")
            ui.label("Transform & viewport display controls", cls="quick-sub")
            ui.divider()
            ui.number("Scale X", bind=(self.state, "sx"), precision=3, step=0.02)
            ui.number("Scale Y", bind=(self.state, "sy"), precision=3, step=0.02)
            ui.number("Scale Z", bind=(self.state, "sz"), precision=3, step=0.02)
            ui.toggle("Wireframe Overlay", subtitle="Show topology edges", bind=(self.state, "wire"))
            with ui.row(gap=6):
                ui.button("Duplicate", icon="layers", variant="primary", cls="flex-1", style={"flex": "1"})
                ui.button("Frame", icon="eye", style={"flex": "1"})


# =============================================================================
# 2. SIMPLE-MEDIUM: Material & Shader Studio
# =============================================================================

MATERIAL_CSS = """
.mat-stack { gap: 8px; }
.mat-header {
    padding: 12px;
    border-radius: 10px;
    background: linear-gradient(135deg, #2d3748 0%, #1f2430 100%);
    border: 1px var(--bl-border-subtle);
    gap: 4px;
}
.mat-eyebrow { font-size: 9px; font-weight: 700; letter-spacing: 1px; color: var(--bl-accent); }
.mat-name { font-size: 15px; font-weight: 700; color: var(--bl-text-title); }
.swatch-row { gap: 6px; margin-top: 4px; }
.swatch {
    width: 24px;
    height: 24px;
    border-radius: 6px;
    border: 1px #ffffff30;
    cursor: default;
}
.swatch-active { border: 2px #ffffff; }
.meter-label { font-size: 10px; color: var(--bl-text-muted); }
"""


class MaterialStudioPanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "2. Material Studio"
    idname = "BLENDCSS_PT_material_studio"
    options = {'DEFAULT_CLOSED'}
    order = 1
    css = MATERIAL_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "tab": "surface",
            "preset": "Brushed",
            "roughness": 0.28,
            "metallic": 0.92,
            "ior": 1.45,
            "coat": True,
        }

    def draw(self, ui, context):
        with ui.col(cls="mat-stack"):
            with ui.col(cls="mat-header"):
                ui.label("PRINCIPLED BSDF", cls="mat-eyebrow")
                hdr = ui.row(justify="space-between", align="center")
                hdr.label("Anodized_Titanium", cls="mat-name")
                hdr.badge("PBR", variant="success")
                with ui.row(cls="swatch-row"):
                    ui.div(cls="swatch swatch-active", style={"background_color": "#4772b3"})
                    ui.div(cls="swatch", style={"background_color": "#d97736"})
                    ui.div(cls="swatch", style={"background_color": "#3aa76d"})
                    ui.div(cls="swatch", style={"background_color": "#9b5de5"})
                    ui.div(cls="swatch", style={"background_color": "#d4d7dd"})

            ui.tabs({"surface": "Surface", "coat": "Coat", "emission": "Emission"}, bind=(self.state, "tab"))

            with ui.card(title="Surface Parameters"):
                ui.number("Metallic", bind=(self.state, "metallic"), min_val=0.0, max_val=1.0, precision=2)
                ui.number("Roughness", bind=(self.state, "roughness"), min_val=0.0, max_val=1.0, precision=2)
                ui.number("IOR", bind=(self.state, "ior"), min_val=1.0, max_val=2.5, precision=2)
                ui.toggle("Clearcoat Layer", subtitle="Secondary specular lobe", bind=(self.state, "coat"))
                ui.divider()
                m = ui.row(justify="space-between")
                m.label("Reflectivity", cls="meter-label")
                m.label("92%", cls="meter-label")
                ui.progress(self.state["metallic"], max_val=1.0)

            ui.choice(
                [("Brushed", "Brushed"), ("Polished", "Polished"), ("Matte", "Matte"), ("Chrome", "Chrome")],
                bind=(self.state, "preset"),
            )


# =============================================================================
# 3. MEDIUM: Studio Lighting & HDRI Rig
# =============================================================================

LIGHTING_CSS = """
.hdri-frame {
    width: 100%;
    height: 92px;
    border-radius: 10px;
    border: 1px var(--bl-border-subtle);
}
.light-meta { font-size: 10px; color: var(--bl-text-muted); }
.light-pill {
    padding: 3px 8px;
    border-radius: 999px;
    font-size: 9px;
    font-weight: 700;
    background-color: var(--bl-accent-alpha);
    color: var(--bl-accent-text);
}
.key-row {
    padding: 6px 8px;
    border-radius: 6px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
}
"""


def _make_hdri_preview():
    w, h = 240, 96
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    # Sunset sky + warm sun disk + horizon glow + dark studio floor
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    sky_mask = y < 0.62
    t = np.clip(y / 0.62, 0.0, 1.0)
    r = np.where(sky_mask, 24 + 215 * (t ** 1.4), 22 + 30 * (1.0 - (y - 0.62) / 0.38))
    g = np.where(sky_mask, 36 + 115 * (t ** 1.6), 24 + 22 * (1.0 - (y - 0.62) / 0.38))
    b = np.where(sky_mask, 82 + 48 * (1.0 - t), 34 + 18 * (1.0 - (y - 0.62) / 0.38))
    # Sun glow
    dist = np.sqrt(((x - 0.72) * 2.2) ** 2 + (y - 0.42) ** 2)
    sun = np.exp(-dist * dist * 42.0)
    r = np.clip(r + sun * 255.0, 0, 255)
    g = np.clip(g + sun * 210.0, 0, 255)
    b = np.clip(b + sun * 130.0, 0, 255)
    arr[:, :, 0] = r.astype(np.uint8)
    arr[:, :, 1] = g.astype(np.uint8)
    arr[:, :, 2] = b.astype(np.uint8)
    arr[:, :, 3] = 255
    return arr


class LightingRigPanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "3. Lighting Rig"
    idname = "BLENDCSS_PT_lighting_rig"
    options = {'DEFAULT_CLOSED'}
    order = 2
    css = LIGHTING_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "preset": "golden",
            "exposure": 0.45,
            "rotation": 124.0,
            "strength": 1.35,
            "backplate": True,
        }

    def on_mount(self, doc):
        doc.register_image("hdri_preview", _make_hdri_preview())

    def draw(self, ui, context):
        with ui.col(gap=8):
            with ui.card(title="Environment HDRI", subtitle="4K EXR • 32-bit Linear"):
                ui.img("blendcss://hdri_preview", cls="hdri-frame")
                bar = ui.row(justify="space-between", align="center")
                bar.label("golden_canyon_4k.exr", cls="light-meta")
                bar.span("CYCLES", cls="light-pill")

                ui.choice(
                    {"golden": "Golden", "studio": "Studio", "neon": "Cyber", "overcast": "Overcast"},
                    bind=(self.state, "preset"),
                )

            with ui.card(title="World & Key Light"):
                ui.number("Exposure", bind=(self.state, "exposure"), unit="EV", precision=2)
                ui.number("Z Rotation", bind=(self.state, "rotation"), unit="°", precision=1)
                ui.number("Strength", bind=(self.state, "strength"), precision=2)
                ui.toggle("Visible Backplate", subtitle="Show sky in camera rays", bind=(self.state, "backplate"))

                with ui.row(justify="space-between", align="center", cls="key-row"):
                    r = ui.row(gap=6, align="center")
                    r.icon("sun", size=14, color="var(--bl-warning)")
                    r.label("Key_Area_Softbox", style={"font_size": "11px"})
                    ui.badge("650 W", variant="warning")

            with ui.row(gap=6):
                ui.button("Solo Key", icon="zap", variant="primary", style={"flex": "1"})
                ui.button("Reset Rig", icon="refresh", variant="ghost", style={"flex": "1"})


# =============================================================================
# 4. MEDIUM-COMPLEX: Batch Render Queue & Telemetry
# =============================================================================

RENDER_CSS = """
.rq-banner {
    padding: 12px;
    border-radius: 10px;
    background: linear-gradient(135deg, #2b456e 0%, #1d2638 100%);
    border: 1px #4772b380;
    gap: 6px;
}
.rq-stat-val { font-size: 18px; font-weight: 700; color: #ffffff; }
.rq-stat-lbl { font-size: 9px; color: #c8d6ee; }
.rq-job {
    padding: 8px;
    border-radius: 8px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    gap: 4px;
}
.rq-job-active {
    border: 1px var(--bl-accent);
    background-color: var(--bl-bg-card);
}
.rq-job-name { font-size: 11px; font-weight: 700; color: var(--bl-text-title); }
.rq-job-meta { font-size: 9px; color: var(--bl-text-muted); }
"""


class RenderQueuePanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "4. Render Queue"
    idname = "BLENDCSS_PT_render_queue"
    options = {'DEFAULT_CLOSED'}
    order = 3
    css = RENDER_CSS

    def __init__(self):
        super().__init__()
        self.state = {"samples": 256, "denoise": True, "progress": 0.68}

    def draw(self, ui, context):
        with ui.col(gap=8):
            with ui.col(cls="rq-banner"):
                top = ui.row(justify="space-between", align="center")
                top.label("ACTIVE RENDER JOB", style={"font_size": "9px", "font_weight": "700", "color": "#8cb8ff"})
                top.badge("FRAME 68 / 100", variant="accent")
                stats = ui.row(justify="space-between", align="center")
                c1 = stats.col(gap=1)
                c1.label("68%", cls="rq-stat-val")
                c1.label("Completed", cls="rq-stat-lbl")
                c2 = stats.col(gap=1)
                c2.label("01:42", cls="rq-stat-val")
                c2.label("Remaining", cls="rq-stat-lbl")
                c3 = stats.col(gap=1)
                c3.label("4.1 GB", cls="rq-stat-val")
                c3.label("VRAM Peak", cls="rq-stat-lbl")
                ui.progress(self.state["progress"], max_val=1.0)

            with ui.card(title="Queue (3 Shots)"):
                # Job 1 - Done
                with ui.col(cls="rq-job"):
                    r1 = ui.row(justify="space-between", align="center")
                    r1.label("01_Hero_Turntable.blend", cls="rq-job-name")
                    r1.badge("DONE", variant="success")
                    ui.label("1920x1080 • 128 samples • 02:14", cls="rq-job-meta")

                # Job 2 - Active
                with ui.col(cls="rq-job rq-job-active"):
                    r2 = ui.row(justify="space-between", align="center")
                    r2.label("02_CloseUp_Detail.blend", cls="rq-job-name")
                    r2.badge("ACTIVE", variant="accent")
                    ui.label("3840x2160 • 256 samples • OptiX", cls="rq-job-meta")

                # Job 3 - Queued
                with ui.col(cls="rq-job"):
                    r3 = ui.row(justify="space-between", align="center")
                    r3.label("03_Wireframe_Pass.blend", cls="rq-job-name")
                    r3.badge("QUEUED")
                    ui.label("1920x1080 • 64 samples • Pending", cls="rq-job-meta")

            with ui.card(title="Global Overrides"):
                ui.number("Max Samples", bind=(self.state, "samples"), precision=0, step=16)
                ui.toggle("OpenImageDenoise", subtitle="Albedo + Normal passes", bind=(self.state, "denoise"))

            with ui.row(gap=6):
                ui.button("Pause Queue", icon="sliders", variant="primary", style={"flex": "1"})
                ui.button("Cancel", variant="danger")


# =============================================================================
# 5. COMPLEX: Procedural Asset & Texture Shelf
# =============================================================================

ASSET_CSS = """
.shelf-grid {
    display: flex;
    flex-direction: row;
    flex-wrap: wrap;
    gap: 8px;
}
.asset-tile {
    width: 47%;
    padding: 6px;
    border-radius: 9px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    gap: 5px;
    box-sizing: border-box;
    cursor: default;
}
.asset-tile-selected {
    border: 1px var(--bl-accent);
    background-color: var(--bl-bg-card);
}
.asset-thumb {
    width: 100%;
    height: 62px;
    border-radius: 6px;
}
.asset-name { font-size: 10px; font-weight: 700; color: var(--bl-text-title); }
.asset-res { font-size: 9px; color: var(--bl-text-muted); }
"""


def _make_swatch(kind: str):
    w, h = 112, 68
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    if kind == "metal":
        s = 0.55 + 0.35 * np.sin(x * 9.0 + y * 2.0) + 0.08 * np.sin(y * 90.0)
        arr[:, :, 0] = np.clip(s * 170, 0, 255)
        arr[:, :, 1] = np.clip(s * 185, 0, 255)
        arr[:, :, 2] = np.clip(s * 210, 0, 255)
    elif kind == "copper":
        s = 0.5 + 0.4 * np.cos((x - 0.3) * 7.0 + y * 3.0)
        arr[:, :, 0] = np.clip(s * 235, 0, 255)
        arr[:, :, 1] = np.clip(s * 130, 0, 255)
        arr[:, :, 2] = np.clip(s * 75, 0, 255)
    elif kind == "wood":
        rings = np.sin((x * 6.0 + 0.3 * np.sin(y * 10.0)) * np.pi * 2.0) * 0.5 + 0.5
        arr[:, :, 0] = np.clip(95 + rings * 85, 0, 255)
        arr[:, :, 1] = np.clip(58 + rings * 52, 0, 255)
        arr[:, :, 2] = np.clip(32 + rings * 28, 0, 255)
    elif kind == "carbon":
        chk = (((np.floor(x * 16).astype(int) + np.floor(y * 10).astype(int)) % 2) * 26 + 34).astype(np.float32)
        arr[:, :, 0] = chk
        arr[:, :, 1] = chk + 3
        arr[:, :, 2] = chk + 8
    elif kind == "marble":
        v = np.abs(np.sin((x * 3.2 + y * 2.1 + 0.25 * np.sin(x * 12.0)) * np.pi))
        v = 0.65 + 0.35 * (v ** 0.35)
        arr[:, :, 0] = np.clip(v * 235, 0, 255)
        arr[:, :, 1] = np.clip(v * 235, 0, 255)
        arr[:, :, 2] = np.clip(v * 242, 0, 255)
    else:  # emerald glass
        g = np.exp(-((x - 0.35) ** 2 + (y - 0.35) ** 2) * 8.0)
        arr[:, :, 0] = np.clip(20 + g * 80, 0, 255)
        arr[:, :, 1] = np.clip(110 + g * 130, 0, 255)
        arr[:, :, 2] = np.clip(95 + g * 120, 0, 255)
    arr[:, :, 3] = 255
    return arr


_ASSETS = (
    ("metal", "Brushed Steel", "4K PBR", True),
    ("copper", "Raw Copper", "4K PBR", False),
    ("wood", "Walnut Plank", "2K PBR", False),
    ("carbon", "Carbon Weave", "4K PBR", False),
    ("marble", "Carrara Stone", "4K PBR", False),
    ("glass", "Emerald Glass", "Procedural", False),
)


class AssetShelfPanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "5. Asset Shelf"
    idname = "BLENDCSS_PT_asset_shelf"
    options = {'DEFAULT_CLOSED'}
    order = 4
    css = ASSET_CSS

    def __init__(self):
        super().__init__()
        self.state = {"cat": "all"}

    def on_mount(self, doc):
        for key, _name, _res, _sel in _ASSETS:
            doc.register_image(f"tex_{key}", _make_swatch(key))

    def draw(self, ui, context):
        with ui.col(gap=8):
            hdr = ui.row(justify="space-between", align="center")
            left = hdr.row(gap=6, align="center")
            left.icon("folder", size=15, color="var(--bl-accent)")
            left.heading("Material Library", level=2)
            hdr.badge("142 Assets")

            ui.tabs({"all": "All", "metal": "Metal", "wood": "Organic", "glass": "Glass"}, bind=(self.state, "cat"))

            with ui.card():
                with ui.div(cls="shelf-grid"):
                    for key, name, res, selected in _ASSETS:
                        tile_cls = "asset-tile asset-tile-selected" if selected else "asset-tile"
                        with ui.col(cls=tile_cls):
                            ui.img(f"blendcss://tex_{key}", cls="asset-thumb")
                            ui.label(name, cls="asset-name")
                            ui.label(res, cls="asset-res")

            with ui.row(gap=6):
                ui.button("Apply to Selected", icon="sparkles", variant="primary", style={"flex": "1"})
                ui.button("", icon="refresh", variant="ghost")


# =============================================================================
# 6. COMPLEX SHOWCASE: Color Grading & Look Dev Console
# =============================================================================

GRADE_CSS = """
.grade-hero {
    padding: 14px;
    border-radius: 12px;
    background: linear-gradient(135deg, #27344d 0%, #1b1f2b 60%, #2a2136 100%);
    border: 1px #5a7fb870;
    gap: 8px;
}
.grade-title { font-size: 16px; font-weight: 700; color: #ffffff; }
.grade-sub { font-size: 10px; color: #a9b8d4; }
.scope-img {
    width: 100%;
    height: 82px;
    border-radius: 8px;
    border: 1px #ffffff22;
}
.axis-dot {
    width: 8px;
    height: 8px;
    border-radius: 4px;
}
.channel-card {
    padding: 10px;
    border-radius: 10px;
    background: linear-gradient(180deg, var(--bl-bg-card-top) 0%, var(--bl-bg-card-bottom) 100%);
    border: 1px var(--bl-border-subtle);
    gap: 6px;
}
.channel-hdr { font-size: 10px; font-weight: 700; letter-spacing: 0.8px; color: var(--bl-text-muted); }
.pill-row { gap: 4px; }
"""


def _make_rgb_scope():
    w, h = 240, 84
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = 16
    arr[:, :, 1] = 19
    arr[:, :, 2] = 26
    arr[:, :, 3] = 255
    # Subtle grid lines
    arr[21, :, :3] = (34, 38, 48)
    arr[42, :, :3] = (40, 46, 58)
    arr[63, :, :3] = (34, 38, 48)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    curves = (
        (0, 0.72 * np.exp(-((xs - 0.34) / 0.16) ** 2) + 0.35 * np.exp(-((xs - 0.74) / 0.14) ** 2), (255, 72, 92)),
        (1, 0.65 * np.exp(-((xs - 0.48) / 0.18) ** 2) + 0.28 * np.exp(-((xs - 0.24) / 0.12) ** 2), (110, 224, 96)),
        (2, 0.78 * np.exp(-((xs - 0.62) / 0.17) ** 2) + 0.25 * np.exp(-((xs - 0.28) / 0.13) ** 2), (66, 152, 255)),
    )
    for _ch, curve, col in curves:
        ys = np.clip((1.0 - curve) * (h - 6) + 2, 1, h - 2).astype(int)
        for xi in range(w):
            yi = ys[xi]
            # Fill soft translucent area under curve
            arr[yi:, xi, 0] = np.clip(arr[yi:, xi, 0].astype(int) + col[0] // 5, 0, 255)
            arr[yi:, xi, 1] = np.clip(arr[yi:, xi, 1].astype(int) + col[1] // 5, 0, 255)
            arr[yi:, xi, 2] = np.clip(arr[yi:, xi, 2].astype(int) + col[2] // 5, 0, 255)
            # Crisp 2px bright stroke
            arr[max(0, yi - 1):min(h, yi + 1), xi, 0] = col[0]
            arr[max(0, yi - 1):min(h, yi + 1), xi, 1] = col[1]
            arr[max(0, yi - 1):min(h, yi + 1), xi, 2] = col[2]
    return arr


class ColorGradePanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "6. Color Grade Console"
    idname = "BLENDCSS_PT_color_grade"
    options = {'DEFAULT_CLOSED'}
    order = 5
    css = GRADE_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "view": "agx",
            "mode": "wheels",
            "lift_r": 0.02,
            "gamma_g": 1.04,
            "gain_b": 1.12,
            "exposure": 0.35,
            "contrast": 1.18,
            "saturation": 1.08,
            "bloom": True,
        }

    def on_mount(self, doc):
        doc.register_image("grade_scope", _make_rgb_scope())

    def draw(self, ui, context):
        with ui.col(gap=8):
            with ui.col(cls="grade-hero"):
                hdr = ui.row(justify="space-between", align="center")
                t = hdr.row(gap=6, align="center")
                t.icon("palette", size=16, color="#7eb2ff")
                t.label("Look Dev Console", cls="grade-title")
                hdr.badge("AgX PUNCHY", variant="accent")
                ui.label("Live RGB Parade & Real-Time Compositor Grade", cls="grade-sub")
                ui.img("blendcss://grade_scope", cls="scope-img")

            ui.tabs({"wheels": "Balance", "curves": "Tone", "lut": "LUTs"}, bind=(self.state, "mode"))

            with ui.col(cls="channel-card"):
                ui.label("RGB CHANNEL BALANCE", cls="channel-hdr")
                with ui.row(gap=6, align="center"):
                    ui.div(cls="axis-dot", style={"background_color": "var(--bl-axis-x)"})
                    ui.number("Lift (Red)", bind=(self.state, "lift_r"), precision=3, step=0.01)
                with ui.row(gap=6, align="center"):
                    ui.div(cls="axis-dot", style={"background_color": "var(--bl-axis-y)"})
                    ui.number("Gamma (Green)", bind=(self.state, "gamma_g"), precision=3, step=0.01)
                with ui.row(gap=6, align="center"):
                    ui.div(cls="axis-dot", style={"background_color": "var(--bl-axis-z)"})
                    ui.number("Gain (Blue)", bind=(self.state, "gain_b"), precision=3, step=0.01)

            with ui.col(cls="channel-card"):
                ui.label("VIEW TRANSFORM & OUTPUT", cls="channel-hdr")
                ui.choice({"agx": "AgX", "filmic": "Filmic", "khronos": "PBR Neutral"}, bind=(self.state, "view"))
                ui.number("Exposure", bind=(self.state, "exposure"), unit="EV", precision=2)
                ui.number("Contrast", bind=(self.state, "contrast"), precision=2)
                ui.toggle("Glare / Bloom Pass", subtitle="Fog Glow compositor node", bind=(self.state, "bloom"))

            with ui.row(gap=6):
                ui.button("Bake LUT (.cube)", icon="sparkles", variant="primary", style={"flex": "1"})
                ui.button("Reset", icon="refresh", variant="ghost")


# =============================================================================
# 7. MODERN UI: CSS Grid, Animations, Inputs, Dropdowns, Specialty & Popovers
# =============================================================================

MODERN_CSS = """
@keyframes modern-pulse {
    0% { opacity: 0.35; }
    50% { opacity: 1.0; }
    100% { opacity: 0.35; }
}
.modern-stack { gap: 8px; }
.modern-pulse { animation: modern-pulse 1.5s ease-in-out infinite; }
.modern-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    width: 100%;
}
.modern-tile {
    padding: 7px 6px;
    border-radius: 6px;
    background-color: var(--bl-bg-sub);
    border: 1px var(--bl-border-subtle);
    text-align: center;
    font-size: 10px;
    font-weight: 600;
    color: var(--bl-text);
    transition: background-color 0.2s ease-out;
}
.modern-tile:hover {
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
}
.modern-span-2 { grid-column: span 2; }
"""


class ShowcaseQuickPopover(blendcss.Popover):
    title = "BlendCSS Floating Popover"
    width = 260
    css = MODERN_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "note": "Floating popover over any editor.\nDrag header or press Esc.",
            "preset": "Studio",
        }

    def draw(self, ui, context):
        with ui.col(gap=8):
            ui.dropdown(["Studio", "Outdoor", "Clay", "Wireframe"], label="Preset", bind=(self.state, "preset"))
            ui.textarea("Notes", bind=(self.state, "note"), rows=3)
            ui.button("Close", variant="primary", on_click=self.close)


class ModernWidgetsPanel(blendcss.Panel):
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "7. Modern UI & Specialty"
    idname = "BLENDCSS_PT_modern_widgets"
    options = {'DEFAULT_CLOSED'}
    order = 6
    css = MODERN_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "name": "Hero_Shader",
            "notes": "Multiline textarea\nSupports Enter & Ctrl+C/V/A",
            "shader": "principled",
            "color": [0.28, 0.56, 0.92, 1.0],
            "curve": [(0.0, 0.05), (0.35, 0.25), (0.70, 0.82), (1.0, 0.96)],
            "ramp": [
                (0.0, (0.08, 0.12, 0.26, 1.0)),
                (0.5, (0.28, 0.62, 0.96, 1.0)),
                (1.0, (0.98, 0.80, 0.34, 1.0)),
            ],
            "layers": ["Base Coat", "Edge Wear", "Dust Pass", "Clearcoat"],
            "sel": 0,
        }

    def draw(self, ui, context):
        with ui.col(cls="modern-stack"):
            with ui.card(title="Inputs, Dropdown & Popover"):
                hdr = ui.row(justify="space-between", align="center")
                hdr.label("60 FPS @keyframes + transitions", cls="meter-label")
                hdr.badge("LIVE", variant="accent", cls="modern-pulse")
                ui.text_input("Asset Name", bind=(self.state, "name"))
                ui.textarea("Notes", bind=(self.state, "notes"), rows=2)
                ui.dropdown(
                    [("principled", "Principled BSDF"), ("glass", "Glass BSDF"), ("emission", "Emission"), ("toon", "Toon NPR")],
                    label="Shader",
                    bind=(self.state, "shader"),
                    searchable=True,
                )
                ui.button("Open Floating Popover", variant="primary", on_click=lambda: ShowcaseQuickPopover.toggle())

            with ui.card(title="CSS Grid (repeat + span 2)"):
                with ui.div(cls="modern-grid"):
                    ui.div("Span 2", cls="modern-tile modern-span-2")
                    ui.div("1fr", cls="modern-tile")
                    ui.div("A", cls="modern-tile")
                    ui.div("B", cls="modern-tile")
                    ui.div("C", cls="modern-tile")

            with ui.accordion("Color Wheel, Curve & Ramp", open=True, icon="palette"):
                ui.color_picker("Tint", bind=(self.state, "color"), height=112)
                ui.curve_editor("Falloff", bind=(self.state, "curve"), height=112)
                ui.color_ramp("Gradient", bind=(self.state, "ramp"), height=42)

            with ui.accordion("Drag-and-Drop Layers", open=False, icon="layers"):
                ui.reorder_list(bind=(self.state, "layers"), selected_bind=(self.state, "sel"))


class NodeEditorToolsPanel(blendcss.Panel):
    """Multi-editor demo: BlendCSS N-Panel inside the Node Editor (Shader / Geometry / Compositor)."""
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "BlendCSS Node Tools"
    space_type = "NODE_EDITOR"
    region_type = "UI"
    min_height = 220

    css = """
    .ed-card {
        background-color: var(--bl-bg-card);
        border: 1px var(--bl-border);
        border-radius: 8px;
        padding: 10px;
        display: flex;
        flex-direction: column;
        gap: 8px;
    }
    .ed-sub { font-size: 11px; color: var(--bl-text-muted); }
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.state = {"auto_layout": True, "grid_snap": 20.0}

    def sync_key(self, context):
        space = getattr(context, "space_data", None)
        tree = getattr(space, "edit_tree", None) if space else None
        return (tree.name if tree else None, len(tree.nodes) if tree else 0)

    def draw(self, ui, context):
        space = getattr(context, "space_data", None)
        tree = getattr(space, "edit_tree", None) if space else None
        tree_name = tree.name if tree else "No Active Node Tree"
        node_count = len(tree.nodes) if tree else 0

        with ui.col(gap=8):
            with ui.col(cls="ed-card"):
                hdr = ui.row(justify="space-between", align="center")
                hdr.heading("Node Editor", level=3)
                hdr.badge("NODE_EDITOR", variant="accent")
                ui.label(f"Tree: {tree_name} ({node_count} nodes)", cls="ed-sub")

            with ui.col(cls="ed-card"):
                ui.toggle("Auto-Arrange Nodes", bind=(self.state, "auto_layout"))
                ui.number("Grid Snap", bind=(self.state, "grid_snap"), unit="px", precision=0, step=5)


class ImageEditorToolsPanel(blendcss.Panel):
    """Multi-editor demo: BlendCSS N-Panel inside the Image / UV Editor."""
    addon_id = "blendcss_showcase"
    category = "BlendCSS Showcase"
    label = "BlendCSS Image Tools"
    space_type = "IMAGE_EDITOR"
    region_type = "UI"
    min_height = 200

    css = NodeEditorToolsPanel.css

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.state = {"exposure": 0.0, "show_alpha": False}

    def sync_key(self, context):
        space = getattr(context, "space_data", None)
        img = getattr(space, "image", None) if space else None
        return (img.name, tuple(img.size)) if img else ("", (0, 0))

    def draw(self, ui, context):
        space = getattr(context, "space_data", None)
        img = getattr(space, "image", None) if space else None
        img_label = f"{img.name} ({img.size[0]}x{img.size[1]})" if img else "No Active Image"

        with ui.col(gap=8):
            with ui.col(cls="ed-card"):
                hdr = ui.row(justify="space-between", align="center")
                hdr.heading("Image / UV Editor", level=3)
                hdr.badge("IMAGE_EDITOR", variant="accent")
                ui.label(img_label, cls="ed-sub")

            with ui.col(cls="ed-card"):
                ui.number("Exposure", bind=(self.state, "exposure"), unit="EV", precision=2, step=0.1)
                ui.toggle("Preview Alpha Channel", bind=(self.state, "show_alpha"))


class PropertiesScenePanel(blendcss.Panel):
    """Multi-editor demo: BlendCSS Panel inside the Properties Editor (Scene tab)."""
    addon_id = "blendcss_showcase"
    label = "BlendCSS Scene Info"
    space_type = "PROPERTIES"
    context = "scene"
    min_height = 160

    css = NodeEditorToolsPanel.css

    def sync_key(self, context):
        scene = getattr(context, "scene", None)
        return (scene.name, len(scene.objects)) if scene else ("", 0)

    def draw(self, ui, context):
        scene = getattr(context, "scene", None)
        scene_name = scene.name if scene else "Scene"
        obj_count = len(scene.objects) if scene else 0

        with ui.col(cls="ed-card"):
            hdr = ui.row(justify="space-between", align="center")
            hdr.heading(scene_name, level=3)
            hdr.badge("PROPERTIES", variant="accent")
            ui.label(f"Objects in scene: {obj_count}", cls="ed-sub")


SHOWCASE_PANELS = [
    ("01_quick_object", QuickObjectPanel),
    ("02_material_studio", MaterialStudioPanel),
    ("03_lighting_rig", LightingRigPanel),
    ("04_render_queue", RenderQueuePanel),
    ("05_asset_shelf", AssetShelfPanel),
    ("06_color_grade", ColorGradePanel),
    ("07_modern_widgets", ModernWidgetsPanel),
    ("08_node_editor", NodeEditorToolsPanel),
    ("09_image_editor", ImageEditorToolsPanel),
    ("10_properties_scene", PropertiesScenePanel),
]

SHOWCASE_PANEL_CLASSES = tuple(cls for _slug, cls in SHOWCASE_PANELS)


def register():
    blendcss.register(SHOWCASE_PANEL_CLASSES)


def unregister():
    blendcss.close_all_popovers()
    blendcss.unregister(SHOWCASE_PANEL_CLASSES)


if __name__ == "__main__":
    register()
