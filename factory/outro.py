"""Like-and-subscribe outro, drawn with Pillow as transparent PNG frames.

style "short": full end card for a 1080x1920 Short (heading, Like and Subscribe buttons, cursor click, bell).
style "terra": small calm card for a 1920x1080 long video, lower left, leaving the right side free
               for YouTube end-screen elements.
Usage: frames(out_dir, style, fps=24, seconds=3.5) -> number of frames written (out_dir/ov_0001.png ...).
The last frame holds the final state, so a player can repeat it."""
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts")
BOLD = os.path.join(FONT_DIR, "inter-800.ttf")
SS = 2  # supersampling for smooth edges

RED = (255, 0, 0, 255)
GREY = (52, 52, 56, 245)
WHITE = (255, 255, 255, 255)
BLUE = (62, 166, 255, 255)


def _ease_back(x):
    x = max(0.0, min(1.0, x))
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _font(px):
    return ImageFont.truetype(BOLD, int(px))


def _thumb(d, cx, cy, s, fill):
    """Thumbs-up icon centred on (cx, cy), size s."""
    u = s / 10.0
    d.rounded_rectangle([cx - 5 * u, cy - 0.5 * u, cx - 3 * u, cy + 4.5 * u], radius=0.6 * u, fill=fill)       # cuff
    d.rounded_rectangle([cx - 2.4 * u, cy - 1.2 * u, cx + 4.6 * u, cy + 4.5 * u], radius=1.4 * u, fill=fill)   # fist
    d.polygon([(cx - 2.4 * u, cy - 0.6 * u), (cx - 0.2 * u, cy - 5 * u), (cx + 1.3 * u, cy - 4.6 * u),
               (cx + 0.9 * u, cy - 1.0 * u)], fill=fill)                                                       # thumb
    d.ellipse([cx - 0.9 * u, cy - 5.6 * u, cx + 1.5 * u, cy - 3.4 * u], fill=fill)


def _bell(d, cx, cy, s, fill, angle=0.0):
    u = s / 10.0
    pts = []
    for k in range(25):  # dome
        a = math.pi * k / 24
        pts.append((cx - 3.6 * u * math.cos(a), cy - 1 * u - 4 * u * math.sin(a)))
    body = [(cx - 3.6 * u, cy - 1 * u)] + pts[::-1][::-1] + [(cx + 3.6 * u, cy - 1 * u), (cx + 4.8 * u, cy + 2.6 * u), (cx - 4.8 * u, cy + 2.6 * u)]
    ca, sa = math.cos(angle), math.sin(angle)
    rot = lambda p: (cx + (p[0] - cx) * ca - (p[1] - (cy - 5 * u)) * sa, cy - 5 * u + (p[0] - cx) * sa + (p[1] - (cy - 5 * u)) * ca)
    d.polygon([rot(p) for p in body], fill=fill)
    c = rot((cx, cy + 3.6 * u))
    d.ellipse([c[0] - 1.3 * u, c[1] - 1.3 * u, c[0] + 1.3 * u, c[1] + 1.3 * u], fill=fill)


def _cursor(d, x, y, s):
    u = s / 10.0
    pts = [(x, y), (x, y + 9 * u), (x + 2.4 * u, y + 6.8 * u), (x + 4.2 * u, y + 10.6 * u), (x + 5.8 * u, y + 9.8 * u),
           (x + 4.0 * u, y + 6.1 * u), (x + 7.2 * u, y + 6.1 * u)]
    d.polygon(pts, fill=(0, 0, 0, 255))
    shrink = [(x + 0.9 * u, y + 2.0 * u), (x + 0.9 * u, y + 7.0 * u), (x + 2.6 * u, y + 5.4 * u), (x + 4.4 * u, y + 9.2 * u),
              (x + 4.8 * u, y + 9.0 * u), (x + 3.0 * u, y + 5.2 * u), (x + 5.2 * u, y + 5.2 * u)]
    d.polygon(shrink, fill=WHITE)


def _pill(layer, cx, cy, w, h, fill, text, font, scale, icon=None, icon_fill=WHITE, icon_arg=0.0):
    if scale <= 0.01:
        return
    w2, h2 = w * scale, h * scale
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2], radius=h2 / 2, fill=fill)
    f = font.font_variant(size=max(6, int(font.size * scale)))
    tw = d.textlength(text, font=f)
    gap = h2 * 0.75 if icon else 0
    x0 = cx - (tw + gap) / 2
    if icon == "thumb":
        _thumb(d, x0 + gap * 0.35, cy, h2 * 0.5, icon_fill)
    elif icon == "bell":
        _bell(d, x0 + gap * 0.35, cy + h2 * 0.05, h2 * 0.48, icon_fill, icon_arg)
    d.text((x0 + gap, cy), text, font=f, fill=WHITE, anchor="lm")


def _text(layer, cx, cy, text, px, alpha, dy=0.0, anchor="mm"):
    if alpha <= 0.01:
        return
    d = ImageDraw.Draw(layer)
    d.text((cx, cy + dy), text, font=_font(px), fill=(255, 255, 255, int(255 * alpha)), anchor=anchor)


def draw(t, style="short"):
    """One overlay frame (RGBA) at time t seconds."""
    if style == "short":
        W, H = 1080, 1920
        cx, top, pw, ph, fs, head_px, sub_px = 540, 640, 520, 128, 54, 92, 46
        like_y, sub_y, foot_y = top + 290, top + 470, top + 650
        heading, footer = "ENJOYED IT?", "New videos every day"
    else:
        W, H = 1920, 1080
        cx, top, pw, ph, fs, head_px, sub_px = 430, 640, 330, 78, 32, 44, 28
        like_y, sub_y, foot_y = top + 120, top + 215, top + 300
        heading, footer = "Enjoying the calm?", "New nature sounds every day"
    S = SS
    layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    font = _font(fs * S)
    # soft dark panel behind the card (Terra only; the Short darkens the whole frame in ffmpeg)
    if style == "terra":
        a = _ease(t / 0.5)
        panel = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(panel).rounded_rectangle([(cx - 300) * S, (top - 70) * S, (cx + 300) * S, (foot_y + 45) * S],
                                                radius=40 * S, fill=(0, 0, 0, int(120 * a)))
        layer = Image.alpha_composite(layer, panel.filter(ImageFilter.GaussianBlur(18 * S)))
    _text(layer, cx * S, top * S, heading, head_px * S, _ease(t / 0.35), dy=(1 - _ease(t / 0.35)) * 40 * S)
    # Like button: pops in, then turns into "Liked"
    liked = t >= 0.95
    _pill(layer, cx * S, like_y * S, pw * S, ph * S, BLUE if liked else GREY, "LIKED" if liked else "LIKE", font,
          _ease_back((t - 0.25) / 0.3) * (1 + 0.08 * math.sin(min(1, max(0, (t - 0.95) / 0.25)) * math.pi)),
          icon="thumb")
    # Subscribe button: pops in, cursor clicks it at 1.8 s, it turns grey with a ringing bell
    clicked = t >= 1.85
    squash = 1 - 0.07 * math.sin(min(1, max(0, (t - 1.8) / 0.15)) * math.pi)
    ring = math.sin((t - 1.95) * 22) * 0.35 * max(0, 1 - (t - 1.95) / 0.9) if t > 1.95 else 0
    _pill(layer, cx * S, sub_y * S, pw * S, ph * S, GREY if clicked else RED, "SUBSCRIBED" if clicked else "SUBSCRIBE", font,
          _ease_back((t - 0.55) / 0.3) * squash, icon="bell" if clicked else None, icon_arg=ring)
    _text(layer, cx * S, foot_y * S, footer, sub_px * S, _ease((t - 1.2) / 0.4))
    # cursor glides in, clicks, then leaves
    if 1.05 <= t <= 2.6:
        k = _ease((t - 1.05) / 0.7)
        sx, sy = (cx + pw * 0.95) * S, (sub_y + ph * 2.2) * S
        ex, ey = (cx + pw * 0.18) * S, (sub_y + ph * 0.05) * S
        x, y = sx + (ex - sx) * k, sy + (ey - sy) * k
        if t > 2.2:
            x += (t - 2.2) * 900 * S
            y += (t - 2.2) * 500 * S
        _cursor(ImageDraw.Draw(layer), x, y, ph * 0.42 * S)
    return layer.resize((W, H), Image.LANCZOS)


def frames(out_dir, style="short", fps=24, seconds=3.5):
    os.makedirs(out_dir, exist_ok=True)
    n = int(round(seconds * fps))
    for i in range(n):
        draw(i / fps, style).save(os.path.join(out_dir, f"ov_{i + 1:04d}.png"))
    return n


if __name__ == "__main__":
    import sys
    st = sys.argv[1] if len(sys.argv) > 1 else "short"
    for tt in (0.4, 1.2, 1.7, 2.4, 3.4):
        draw(tt, st).save(f"/tmp/outro_{st}_{tt}.png")
