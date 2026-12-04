"""
Generates a 1600x840 studio hero banner (docs/public/hero.png) compositing
the 6 real Blender 5.2 BlendCSS UI screenshots as a tilted, depth-layered
backdrop behind crisp BlendCSS hero typography.
"""

import os
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SHOWCASE_DIR = os.path.join(ROOT, "docs", "public", "showcase")
OUT_PATH = os.path.join(ROOT, "docs", "public", "hero.png")

W, H = 1600, 840


def make_backdrop(w: int, h: int) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = xx / float(w)
    ny = yy / float(h)

    # Base deep slate-charcoal gradient
    r = 14.0 + 10.0 * (1.0 - ny) + 8.0 * nx
    g = 17.0 + 12.0 * (1.0 - ny) + 10.0 * nx
    b = 24.0 + 18.0 * (1.0 - ny) + 16.0 * nx

    # Ambient Blender-blue bloom (behind UIs on right)
    d_blue = ((nx - 0.72) / 0.42) ** 2 + ((ny - 0.35) / 0.55) ** 2
    glow_blue = np.exp(-d_blue * 2.2)
    r += glow_blue * 46.0
    g += glow_blue * 88.0
    b += glow_blue * 155.0

    # Warm Blender-orange subtle accent bloom (bottom-left / mid-right depth)
    d_orange = ((nx - 0.18) / 0.34) ** 2 + ((ny - 0.85) / 0.45) ** 2
    glow_orange = np.exp(-d_orange * 2.5)
    r += glow_orange * 95.0
    g += glow_orange * 48.0
    b += glow_orange * 14.0

    # Soft cyan/indigo secondary rim glow
    d_indigo = ((nx - 0.48) / 0.30) ** 2 + ((ny - 0.15) / 0.40) ** 2
    glow_indigo = np.exp(-d_indigo * 2.4)
    r += glow_indigo * 28.0
    g += glow_indigo * 42.0
    b += glow_indigo * 92.0

    # Subtle dot grid
    dot_x = (xx.astype(int) % 28 == 0)
    dot_y = (yy.astype(int) % 28 == 0)
    dots = (dot_x & dot_y).astype(np.float32) * 14.0
    r += dots
    g += dots
    b += dots * 1.2

    arr = np.zeros((h, w, 4), dtype=np.uint8)
    arr[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(g, 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
    arr[:, :, 3] = 255
    return Image.fromarray(arr, mode="RGBA")


def make_rounded_card(img_path: str, target_w: int, radius: int = 16) -> Image.Image:
    im = Image.open(img_path).convert("RGBA")
    aspect = im.height / float(im.width)
    target_h = int(round(target_w * aspect))
    im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Rounded mask
    mask = Image.new("L", (target_w, target_h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((0, 0, target_w - 1, target_h - 1), radius=radius, fill=255)
    im.putalpha(mask)

    # Crisp 1.5px light rim highlight
    rim = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rim)
    rdraw.rounded_rectangle(
        (0, 0, target_w - 1, target_h - 1),
        radius=radius,
        outline=(255, 255, 255, 42),
        width=2,
    )
    im = Image.alpha_composite(im, rim)
    return im


def build_ui_collage(w: int, h: int) -> Image.Image:
    """Builds a 3-column staggered collage of all 6 real UIs, then tilts it cleanly."""
    col_w = 300
    gap = 24
    # Build on an oversized transparent canvas so rotation never clips
    cw, ch = 1300, 1450
    collage = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

    columns = [
        # Column 1 (leftmost of collage, partially behind fade)
        (40, 120, ["01_quick_object.png", "03_lighting_rig.png"]),
        # Column 2 (center hero column — most prominent)
        (40 + col_w + gap, 20, ["06_color_grade.png", "02_material_studio.png"]),
        # Column 3 (rightmost column)
        (40 + (col_w + gap) * 2, 110, ["05_asset_shelf.png", "04_render_queue.png"]),
    ]

    for x0, y0, files in columns:
        y = y0
        for fname in files:
            card = make_rounded_card(os.path.join(SHOWCASE_DIR, fname), col_w, radius=16)

            # Soft deep drop shadow
            pad = 36
            sh_layer = Image.new("RGBA", (card.width + pad * 2, card.height + pad * 2), (0, 0, 0, 0))
            sh_draw = ImageDraw.Draw(sh_layer)
            sh_draw.rounded_rectangle(
                (pad, pad + 10, pad + card.width, pad + card.height + 10),
                radius=16,
                fill=(0, 0, 0, 165),
            )
            sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(18))

            collage.alpha_composite(sh_layer, (x0 - pad, y - pad))
            collage.alpha_composite(card, (x0, y))
            y += card.height + gap

    # Tilt slightly for a dynamic studio showcase angle
    tilted = collage.rotate(-10.5, resample=Image.Resampling.BICUBIC, expand=True)

    # Place onto full banner canvas on the right side
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.alpha_composite(tilted, (540, -110))
    return layer


def apply_left_scrim(base: Image.Image) -> Image.Image:
    """Smoothly darkens the left side behind the headline so text pops cleanly."""
    w, h = base.size
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    # Strong opaque scrim on left 0..0.38, smooth falloff to 0.66
    alpha = np.clip((0.64 - xx) / (0.64 - 0.34), 0.0, 1.0)
    alpha = (alpha * alpha * (3.0 - 2.0 * alpha)) * 0.94  # smoothstep

    scrim = np.zeros((h, w, 4), dtype=np.uint8)
    scrim[:, :, 0] = 13
    scrim[:, :, 1] = 16
    scrim[:, :, 2] = 23
    scrim[:, :, 3] = np.broadcast_to((alpha * 255.0).astype(np.uint8), (h, w))
    return Image.alpha_composite(base, Image.fromarray(scrim, mode="RGBA"))


def draw_hero_text(canvas: Image.Image) -> Image.Image:
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_bold_path = r"C:\Windows\Fonts\segoeuib.ttf"
    font_semi_path = r"C:\Windows\Fonts\seguisb.ttf"
    font_reg_path = r"C:\Windows\Fonts\segoeui.ttf"

    f_pill = ImageFont.truetype(font_bold_path, 15)
    f_title = ImageFont.truetype(font_bold_path, 96)
    f_sub = ImageFont.truetype(font_semi_path, 30)
    f_body = ImageFont.truetype(font_reg_path, 21)
    f_chip = ImageFont.truetype(font_semi_path, 16)

    x = 84
    y = 186

    # 1. Top accent pill (alpha-composited translucent glass)
    pill_text = "BLENDER 4.2 – 5.2+   •   GPU ACCELERATED"
    pb = draw.textbbox((0, 0), pill_text, font=f_pill)
    pw = (pb[2] - pb[0]) + 32
    ph = (pb[3] - pb[1]) + 18
    draw.rounded_rectangle(
        (x, y, x + pw, y + ph),
        radius=ph // 2,
        fill=(71, 114, 179, 54),
        outline=(116, 164, 240, 140),
        width=1,
    )
    draw.text((x + 16, y + 7), pill_text, font=f_pill, fill=(176, 210, 255, 255))

    # 2. Brand Headline: "Blend" (white) + "CSS" (bright Blender blue)
    y_title = y + ph + 26
    t1 = "Blend"
    t2 = "CSS"
    b1 = draw.textbbox((0, 0), t1, font=f_title)
    w1 = b1[2] - b1[0]
    draw.text((x, y_title), t1, font=f_title, fill=(248, 250, 255, 255))
    draw.text((x + w1 + 2, y_title), t2, font=f_title, fill=(108, 166, 255, 255))

    # 3. Subtitle
    y_sub = y_title + 122
    draw.text(
        (x, y_sub),
        "HTML & CSS UI Framework for Blender",
        font=f_sub,
        fill=(228, 234, 246, 255),
    )

    # 4. Supporting copy (2 crisp, accessible lines)
    y_body = y_sub + 54
    draw.text(
        (x, y_body),
        "Design modern, responsive Blender panels with familiar CSS,",
        font=f_body,
        fill=(164, 176, 200, 255),
    )
    draw.text(
        (x, y_body + 31),
        "custom icons, live previews, and automatic theme matching.",
        font=f_body,
        fill=(164, 176, 200, 255),
    )

    # 5. Bottom feature chips (clear, benefit-driven, non-jargon)
    y_chips = y_body + 98
    cx = x
    for label in ("Real HTML & CSS", "Crisp GPU UI", "Auto Dark / Light", "Zero Boilerplate"):
        cb = draw.textbbox((0, 0), label, font=f_chip)
        cw = (cb[2] - cb[0]) + 28
        ch = (cb[3] - cb[1]) + 18
        draw.rounded_rectangle(
            (cx, y_chips, cx + cw, y_chips + ch),
            radius=9,
            fill=(255, 255, 255, 18),
            outline=(255, 255, 255, 48),
            width=1,
        )
        draw.text((cx + 14, y_chips + 7), label, font=f_chip, fill=(224, 232, 246, 255))
        cx += cw + 12

    return Image.alpha_composite(canvas, overlay)


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    canvas = make_backdrop(W, H)
    collage = build_ui_collage(W, H)
    canvas = Image.alpha_composite(canvas, collage)
    canvas = apply_left_scrim(canvas)
    canvas = draw_hero_text(canvas)

    # Subtle outer vignette border
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, W - 1, H - 1), outline=(255, 255, 255, 24), width=2)

    canvas.convert("RGB").save(OUT_PATH, format="PNG", optimize=True)
    print(f"Saved hero banner: {OUT_PATH} ({W}x{H})")


if __name__ == "__main__":
    main()
