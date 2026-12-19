"""Arabic caption rendering with Pillow.

Pillow is the only third-party dependency of the whole tool. It renders the
Arabic text as a transparent PNG that ffmpeg then overlays on the video, so
letter joining and right-to-left order are always correct.
"""

from __future__ import annotations

import math
import os
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, features

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "assets", "fonts")

FONTS = {
    "black": os.path.join(FONT_DIR, "NotoSansArabic-Black.ttf"),
    "bold": os.path.join(FONT_DIR, "NotoSansArabic-Bold.ttf"),
    "kufi": os.path.join(FONT_DIR, "NotoKufiArabic-Black.ttf"),
}

_RAQM = features.check("raqm")


def shaping_note() -> Optional[str]:
    """Return a warning string when Arabic shaping will not be correct."""
    if _RAQM:
        return None
    try:  # optional fallback, only if the user installed it
        import arabic_reshaper  # noqa: F401
        import bidi  # noqa: F401
        return None
    except Exception:
        return (
            "تنبيه: مكتبة Pillow عندك من غير دعم تشكيل الحروف العربية (raqm). "
            "الحروف ممكن تطلع مقطّعة. الحل: pip install --upgrade pillow"
        )


def _shape(text: str) -> str:
    """Pillow with raqm shapes on its own; this covers the fallback case."""
    if _RAQM:
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def font_path(name: str = "black") -> str:
    path = FONTS.get(name, name)
    if not os.path.exists(path):
        raise SystemExit(f"ملف الخط مش موجود: {path}")
    return path


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        box = draw.textbbox((0, 0), trial, font=font)
        if box[2] - box[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _burst(draw: ImageDraw.ImageDraw, cx: int, cy: int, r_out: int, r_in: int,
           points: int, fill: str, outline: str, width: int, rot: float):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = math.pi * i / points + rot
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    draw.polygon(pts, fill=fill, outline=outline, width=width)


def render_caption(
    text: str,
    out_path: str,
    width: int = 1080,
    style: str = "burst",
    size: int = 110,
    color: str = "#FFD400",
    stroke: str = "#111111",
    fill_bg: str = "#E11D48",
    font: str = "black",
    rotate: float = -5.0,
    max_width: float = 0.84,
) -> str:
    """Render one caption to a transparent PNG and return its path."""
    text = _shape(text).strip()
    probe = Image.new("RGBA", (10, 10))
    pd = ImageDraw.Draw(probe)
    f = ImageFont.truetype(font_path(font), size)
    lines = _wrap(pd, text, f, int(width * max_width))
    while len(lines) > 2 and size > 42:      # long line: shrink instead of flooding
        size = int(size * 0.86)
        f = ImageFont.truetype(font_path(font), size)
        lines = _wrap(pd, text, f, int(width * max_width))
    line_h = int(size * 1.28)
    text_w = max(
        (pd.textbbox((0, 0), ln, font=f)[2] - pd.textbbox((0, 0), ln, font=f)[0]) for ln in lines
    ) if lines else 0
    text_h = line_h * len(lines)
    pad = int(size * 0.55) if style != "burst" else int(size * 0.9)
    canvas_w = min(width, text_w + pad * 2)
    canvas_h = text_h + pad * 2
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = canvas_w // 2, canvas_h // 2
    if style == "burst":
        r_out = int(0.5 * math.hypot(canvas_w, canvas_h) * 0.99)
        _burst(d, cx, cy, r_out, int(r_out * 0.74), 14, fill_bg, stroke,
               max(4, size // 14), -math.pi / 2)
    elif style == "banner":
        r = int(size * 0.22)
        d.rounded_rectangle([6, 6, canvas_w - 6, canvas_h - 6], radius=r,
                            fill=fill_bg, outline=stroke, width=max(4, size // 16))
    elif style == "box":
        d.rectangle([6, 6, canvas_w - 6, canvas_h - 6], fill=fill_bg,
                    outline=stroke, width=max(4, size // 16))
    y = (canvas_h - text_h) // 2 + line_h // 2
    for ln in lines:
        d.text((cx, y), ln, font=f, fill=color, anchor="mm",
               stroke_width=max(3, size // 12), stroke_fill=stroke)
        y += line_h
    if rotate:
        img = img.rotate(rotate, resample=Image.BICUBIC, expand=True)
    img.save(out_path)
    return out_path
