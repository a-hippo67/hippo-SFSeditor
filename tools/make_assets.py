"""Generate the app icon and transparent part sprites.

Sources for sprites: resource/screenshots/编辑-221241.png (blue-example3 in game).
Run with Python 3.14. Outputs are committed; resource/ is not.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SPRITES = ASSETS / "sprites"
ASSETS.mkdir(exist_ok=True)
SPRITES.mkdir(exist_ok=True)


def make_icon() -> None:
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((18, 18, 494, 494), radius=104, fill=(15, 23, 42, 255), outline=(245, 158, 11, 255), width=14)
    # orbit ring
    d.ellipse((72, 86, 440, 454), outline=(56, 189, 248, 130), width=12)
    # rocket body
    d.polygon([(256, 88), (306, 210), (308, 330), (204, 330), (206, 210)], fill=(232, 237, 243, 255))
    d.polygon([(256, 88), (306, 210), (206, 210)], fill=(248, 250, 252, 255))
    d.ellipse((232, 154, 280, 202), fill=(56, 189, 248, 255), outline=(15, 23, 42, 255), width=8)
    d.polygon([(204, 330), (308, 330), (296, 372), (216, 372)], fill=(148, 163, 184, 255))
    d.polygon([(204, 268), (160, 330), (204, 326)], fill=(245, 158, 11, 255))
    d.polygon([(308, 268), (352, 330), (308, 326)], fill=(245, 158, 11, 255))
    d.polygon([(228, 372), (284, 372), (256, 466)], fill=(251, 146, 60, 255))
    d.polygon([(242, 372), (270, 372), (256, 428)], fill=(253, 224, 71, 255))
    img.save(ASSETS / "icon.png")
    img.save(ASSETS / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def _blue_free_alpha(image: Image.Image) -> Image.Image:
    """Remove blue grid/background connected to the crop border."""
    px = image.convert("RGBA")
    w, h = px.size
    data = px.load()
    visited = bytearray(w * h)
    stack = []
    for x in range(w):
        stack.extend(((x, 0), (x, h - 1)))
    for y in range(h):
        stack.extend(((0, y), (w - 1, y)))
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h:
            continue
        idx = y * w + x
        if visited[idx]:
            continue
        r, g, b, _ = data[x, y]
        if not (b - r > 28 and b - g > 12 and b > 90):
            continue
        visited[idx] = 1
        # Partial alpha on antialiased edges.
        strength = min(1.0, max(0.0, (b - r - 20) / 50))
        data[x, y] = (r, g, b, int(255 * (1 - strength)))
        stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return px


def make_sprites() -> int:
    source = Path(r"C:/Users/29328/Pictures/Screenshots/屏幕截图 2026-12-16 220414.png")
    if not source.exists():
        source = ROOT / "resource" / "screenshots" / "屏幕截图 2026-12-16 220414.png"
    if not source.exists():
        print("sprite source missing:", source)
        return 0
    shot = Image.open(source).convert("RGB")
    # This is the in-game part sheet used by blue-example3 (2242x2250).
    crops = {
        # cylindrical tanks
        "tank_cyl_1": (181, 129, 280, 287),
        "tank_cyl_2": (181, 336, 280, 458),
        "tank_cyl_3": (181, 550, 280, 768),
        "tank_cyl_4": (370, 686, 522, 847),
        "tank_cyl_6": (560, 42, 721, 472),
        "tank_cyl_8": (856, 791, 1070, 1015),
        # tapered tanks (top wider than bottom)
        "tank_taper_1": (342, 259, 501, 445),
        "tank_taper_2": (840, 367, 1050, 608),
        # fairings: with the bottom locating lip and without
        "fairing_notch": (567, 662, 818, 794),
        "fairing_plain": (316, 20, 472, 199),
        "fairing_wide_notch": (1765, 799, 2172, 988),
        # ring / separator and heat shield
        "separator": (1154, 39, 1373, 63),
        "heatshield": (1128, 144, 1345, 168),
    }
    count = 0
    for name, box in crops.items():
        sprite = _blue_free_alpha(shot.crop(box))
        sprite.save(SPRITES / f"{name}.png")
        count += 1
    # Tapered tanks of the remaining widths share the same sloped profile.
    base = Image.open(SPRITES / "tank_taper_2.png").convert("RGBA")
    for bucket, target_width in ((3, 130), (4, 200), (6, 160), (8, 280)):
        scaled = base.resize((target_width, base.height), Image.Resampling.LANCZOS)
        scaled.save(SPRITES / f"tank_taper_{bucket}.png")
        count += 1
    return count


if __name__ == "__main__":
    make_icon()
    print("icon:", ASSETS / "icon.ico")
    print("sprites:", make_sprites())
