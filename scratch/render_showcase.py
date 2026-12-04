"""
Renders all 6 BlendCSS showcase panels to crisp 2x HiDPI PNG screenshots
using Blender 5.2's real GPU pipeline (`GPUOffScreen` + `UICssDocument`).
"""

import os
import sys
import traceback
import numpy as np
import bpy
import gpu
from mathutils import Matrix

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

OUT_DIR = os.path.join(ROOT, "docs", "public", "showcase")
LOG_PATH = os.path.join(ROOT, "scratch", "render_showcase.log")


def _log(msg):
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(msg + "\n")
    print(msg, flush=True)


def _ortho_2d(w: float, h: float) -> Matrix:
    return Matrix((
        (2.0 / w, 0.0, 0.0, -1.0),
        (0.0, 2.0 / h, 0.0, -1.0),
        (0.0, 0.0, -1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))


def _save_png(out_path: str, rgba_u8: np.ndarray):
    h, w, _ = rgba_u8.shape
    img = bpy.data.images.new(os.path.basename(out_path), width=w, height=h, alpha=True)
    img.colorspace_settings.name = 'sRGB'
    pixels = (rgba_u8.astype(np.float32) / 255.0).ravel()
    img.pixels.foreach_set(pixels)
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def render_all():
    os.makedirs(OUT_DIR, exist_ok=True)
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)

    try:
        import importlib.util
        import blendcss
        spec = importlib.util.spec_from_file_location(
            "showcase_panels", os.path.join(ROOT, "demo", "showcase_panels.py")
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        SHOWCASE_PANELS = mod.SHOWCASE_PANELS

        _log(f"Blender: {bpy.app.version_string} | HAS_RMLUI={blendcss.HAS_RMLUI}")
        if not blendcss.HAS_RMLUI:
            _log("ERROR: HAS_RMLUI is False")
            os._exit(1)

        dp = 2.0
        logical_w = 320           # 320dp -> 640px crisp 2x HiDPI panel width
        panel_w = int(logical_w * dp)
        pad = int(14 * dp)        # 28px outer padding
        bg = blendcss.BlenderTheme.get_panel_bg_rgba()

        for slug, panel_cls in SHOWCASE_PANELS:
            inst = panel_cls()
            builder = blendcss.UIBuilder()
            inst.draw(builder, bpy.context)
            rml = builder.render_html()
            user_css = inst.build_css() or ""
            css = (blendcss.DEFAULT_UI_CSS + "\n" + user_css) if inst.default_styles else user_css

            doc = blendcss.UICssDocument(
                rml="",
                css=css,
                width=logical_w,
                height=800,
                auto_width=True,
                auto_height=True,
                anti_aliasing=True,
                scale=2.0,
                hi_dpi=True,
                dp_ratio=dp,
                sync_theme=True,
            )
            inst._doc = doc
            inst.on_mount(doc)
            doc.load_content(rml=rml, css=css)
            builder.attach(doc)
            doc.sync_bindings()
            doc.sync_theme(force=True)
            doc.tag_update()

            # Measure exact content height after layout at exact physical width
            doc.update_layout(panel_w, int(1200 * dp))
            measured_h = max(int(120 * dp), int(round(doc.measure_content_height())) + int(4 * dp))
            doc.update_layout(panel_w, measured_h)
            doc.height = measured_h
            doc.parent_height = measured_h
            doc._context.set_dimensions(panel_w, measured_h)
            doc._needs_update = True

            canvas_w = panel_w + pad * 2
            canvas_h = measured_h + pad * 2

            offscreen = gpu.types.GPUOffScreen(canvas_w, canvas_h)
            try:
                with offscreen.bind():
                    fb = gpu.state.active_framebuffer_get()
                    fb.clear(color=(bg[0], bg[1], bg[2], 1.0))
                    gpu.state.viewport_set(0, 0, canvas_w, canvas_h)
                    gpu.state.scissor_set(0, 0, canvas_w, canvas_h)
                    with gpu.matrix.push_pop():
                        with gpu.matrix.push_pop_projection():
                            gpu.matrix.load_identity()
                            gpu.matrix.load_projection_matrix(_ortho_2d(float(canvas_w), float(canvas_h)))
                            doc.draw(origin_x=pad, origin_y=pad)

                    buf = fb.read_color(0, 0, canvas_w, canvas_h, 4, 0, 'UBYTE')
                    buf.dimensions = canvas_w * canvas_h * 4
                    arr = np.frombuffer(bytes(buf), dtype=np.uint8).reshape((canvas_h, canvas_w, 4))
            finally:
                offscreen.free()

            out_path = os.path.join(OUT_DIR, f"{slug}.png")
            _save_png(out_path, arr)
            _log(f"Saved {out_path} ({canvas_w}x{canvas_h})")

            doc.destroy()
            builder.release()

        _log("ALL_DONE")
        os._exit(0)
    except Exception:
        _log("EXCEPTION:\n" + traceback.format_exc())
        os._exit(1)


bpy.app.timers.register(render_all, first_interval=0.5)
