"""Finishing overlays for the Shorts formula: leader-line labels on dark pills, and a soft
glow on the accent-coloured flows. Works on one RGB PIL image at a time."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

def glow(im, accent=(25, 190, 255), radius=14, gain=1.1):
    """Soft glow keyed on the accent colour, done at quarter size for speed."""
    a = np.asarray(im).astype(np.int16)
    c = np.array(accent, np.int16)
    d = np.abs(a - c).sum(axis=2)
    mask = (d < 170) & (a.max(axis=2) > 120)
    if not mask.any():
        return im
    layer = np.zeros_like(a, np.uint8); layer[mask] = np.clip(a[mask], 0, 255)
    small = Image.fromarray(layer).resize((im.width // 4, im.height // 4), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(radius / 4))
    g = np.asarray(small.resize(im.size, Image.BILINEAR)).astype(np.float32) * gain
    out = np.clip(a + g, 0, 255).astype(np.uint8)
    return Image.fromarray(out)

def labels(im, items, font_path, size=40, accent=(25, 190, 255)):
    """items: [{"text","x","y","side","age"}]. Label sits beside the part on a dark pill;
    the leader line is white on a dark outline so it shows on any background."""
    W, H = im.size
    base = im.convert("RGBA"); over = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(over)
    f = ImageFont.truetype(font_path, size)
    for it in items:
        fade = max(0.0, min(1.0, it.get("age", 1) / 0.25))
        if fade <= 0:
            continue
        x, y = it["x"], it["y"]
        side = it.get("side", "auto")
        right = (x < W * 0.55) if side == "auto" else side == "right"
        lx = min(W - 60, x + 240) if right else max(60, x - 240)
        ly = max(150, min(H - 150, y + it.get("dy", -200)))
        tw = d.textlength(it["text"], font=f); pad = 18; h = size + 2 * pad - 6
        px0 = lx if right else lx - tw - 2 * pad
        px0 = max(24, min(px0, W - tw - 2 * pad - 24)); px1 = px0 + tw + 2 * pad
        py0, py1 = ly - h // 2, ly + h // 2
        al = int(255 * fade)
        end = (px0, ly) if right else (px1, ly)
        for wdt, col in ((10, (0, 0, 0, int(170 * fade))), (4, (255, 255, 255, al))):
            d.line([(x, y), end], fill=col, width=wdt)
        d.ellipse((x - 13, y - 13, x + 13, y + 13), fill=(0, 0, 0, int(170 * fade)))
        d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=accent + (al,), outline=(255, 255, 255, al), width=3)
        d.rounded_rectangle((px0, py0, px1, py1), radius=h // 2, fill=(8, 10, 14, int(215 * fade)),
                            outline=accent + (al,), width=3)
        d.text((px0 + pad, ly), it["text"], font=f, fill=(255, 255, 255, al), anchor="lm")
    return Image.alpha_composite(base, over).convert("RGB")
