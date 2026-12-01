#!/usr/bin/env python3
"""앱 아이콘 생성 (Pillow 필요). python3 tools/make_icons.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "icons"
OUT.mkdir(exist_ok=True)
GREEN, ORANGE, WHITE = (15, 81, 50), (194, 65, 12), (255, 255, 255)


def font(size):
    for name in ("georgiab.ttf", "Georgia Bold.ttf", "DejaVuSerif-Bold.ttf"):
        for base in ("C:/Windows/Fonts/", "/Library/Fonts/", "/usr/share/fonts/truetype/dejavu/", ""):
            try:
                return ImageFont.truetype(base + name, size)
            except OSError:
                pass
    return ImageFont.load_default()


def draw(size, pad_ratio=0.0, rounded=False):
    S = 1024
    im = Image.new("RGBA", (S, S), GREEN + (255,))
    d = ImageDraw.Draw(im)
    if rounded:
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([0, 0, S, S], radius=220, fill=GREEN)
    inset = S * (0.2 + pad_ratio)
    # 카드
    x0, y0, x1, y1 = inset, inset + 20, S - inset, S - inset + 20
    d.rounded_rectangle([x0, y0, x1, y1], radius=70, fill=WHITE)
    f = font(int((x1 - x0) * 0.52))
    text = "Aa"
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 - (y1 - y0) * 0.06
    d.text((cx - tw / 2 - bb[0], cy - th / 2 - bb[1]), text, font=f, fill=GREEN)
    # 밑줄(예문 강조)
    uy = y1 - (y1 - y0) * 0.2
    d.rounded_rectangle([x0 + (x1 - x0) * 0.2, uy, x1 - (x1 - x0) * 0.2, uy + 26], radius=13, fill=GREEN)
    # 몰랐음 점
    r = (x1 - x0) * 0.085
    d.ellipse([x1 - r * 2.6, y0 + r * 0.6, x1 - r * 0.6, y0 + r * 2.6], fill=ORANGE)
    return im.resize((size, size), Image.LANCZOS)


draw(180).convert("RGB").save(OUT / "apple-touch-icon.png")
draw(192).convert("RGB").save(OUT / "icon-192.png")
draw(512).convert("RGB").save(OUT / "icon-512.png")
draw(512, pad_ratio=0.06).convert("RGB").save(OUT / "icon-maskable-512.png")
draw(64, rounded=True).save(OUT / "favicon-64.png")
print("icons/ 생성 완료")
