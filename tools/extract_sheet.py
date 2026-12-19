"""Extract every part sprite from the five blue-example4/5/6 reference sheets.

The sheets use a solid blue editor background. Connected-component segmentation
separates the parts; each sprite is saved with a real alpha channel and indexed
in assets/sprites/manifest.json so the renderer can pick by field values.

Run with Python 3.14. Re-running is idempotent.
"""
from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "sprites" / "lib"
MANIFEST = ROOT / "assets" / "sprites" / "manifest.json"
SHOT_DIR = Path("C:/Users/29328/Pictures/Screenshots")

# (tag, file, pixels per game unit, hand-labelled sprite names by component index)
SHEETS = [
    ("s4", "屏幕截图 2026-12-17 214011.png", 26.0, {
        0: "landing_leg_big", 1: "probe", 2: "cone_dark", 3: "strut_short",
        4: "fuel_tank_4x4", 5: "engine_frontier", 6: "engine_hawk", 7: "engine_kolibri",
        8: "heat_shield_s", 9: "base_small", 10: "strut_mid", 11: "rcs_slim",
        12: "parachute", 13: "rcs_pair", 14: "landing_leg", 15: "side_separator",
        16: "wheel_medium_side", 17: "heat_shield_l", 18: "strut_long",
        19: "heat_shield_m", 20: "heat_shield_xl", 21: "strut_wide",
        22: "heat_shield_s2", 23: "heat_shield_m2", 24: "heat_shield_xl2",
        25: "strut_xwide", 26: "heat_shield_l2", 27: "heat_shield_xl3",
        28: "engine_titan", 29: "engine_valiant", 30: "wheel_big",
        31: "docking_small", 32: "docking_port", 33: "base_frame",
        34: "rcs_block", 35: "base_big", 36: "wheel_medium",
        37: "strut_grid", 38: "strut_grid_short", 39: "landing_pad",
        40: "strut_grid_long", 41: "strut_flat",
    }),
    ("s5", "屏幕截图 2026-12-17 214456.png", 55.0, {}),
    ("small_on_big", "屏幕截图 2026-12-17 215521.png", 60.0, {}),
    ("fairings", "屏幕截图 2026-12-17 221623.png", 36.0, {}),
    ("big_on_small", "屏幕截图 2026-12-17 220327.png", 92.0, {}),
]


def _components(path: Path, min_area: int = 120) -> tuple[Image.Image, list[tuple[int, int, int, int]]]:
    image = Image.open(path).convert("RGB")
    rgb = np.asarray(image).astype(np.int16)
    background = (
        (rgb[:, :, 2] - rgb[:, :, 0] > 12)
        & (rgb[:, :, 2] - rgb[:, :, 1] > 6)
        & (rgb[:, :, 2] > 100)
    )
    foreground = ~background
    height, width = foreground.shape
    seen = np.zeros((height, width), dtype=bool)
    boxes: list[tuple[int, int, int, int]] = []
    ys, xs = np.nonzero(foreground)
    for seed_y, seed_x in zip(ys, xs):
        if seen[seed_y, seed_x]:
            continue
        queue = deque([(int(seed_y), int(seed_x))])
        seen[seed_y, seed_x] = True
        x0 = x1 = int(seed_x)
        y0 = y1 = int(seed_y)
        area = 0
        while queue:
            y, x = queue.popleft()
            area += 1
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < height and 0 <= nx < width and foreground[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    queue.append((ny, nx))
        if area >= min_area:
            boxes.append((x0, y0, x1 + 1, y1 + 1))
    boxes.sort(key=lambda b: (b[1] // 60, b[0]))
    return image, boxes


def _transparent_crop(image: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    left, top, right, bottom = box
    crop = image.crop((max(0, left - 3), max(0, top - 3), min(image.width, right + 3), min(image.height, bottom + 3)))
    rgb = np.asarray(crop).astype(np.int16)
    blueness = np.minimum(rgb[:, :, 2] - rgb[:, :, 0] - 8, rgb[:, :, 2] - rgb[:, :, 1] - 4)
    alpha = np.clip((28 - blueness) * 10, 0, 255).astype(np.uint8)
    alpha[rgb[:, :, 2] < 80] = 255
    rgba = np.dstack([rgb.clip(0, 255).astype(np.uint8), alpha])
    result = Image.fromarray(rgba, "RGBA")
    bounds = result.getbbox()
    return result.crop(bounds) if bounds else result


def _profile(image: Image.Image) -> tuple[float, float, float, bool]:
    alpha = np.asarray(image)[:, :, 3] > 128
    rows = np.nonzero(alpha.any(axis=1))[0]
    if not len(rows):
        return 0.0, 0.0, 0.0, False
    top, bottom = int(rows[0]), int(rows[-1])
    band = max(1, (bottom - top) // 10)

    def span(y0: int, y1: int) -> int:
        columns = np.nonzero(alpha[y0:y1 + 1].any(axis=0))[0]
        return int(columns[-1] - columns[0] + 1) if len(columns) else 0

    top_width = span(top, top + band)
    bottom_width = span(bottom - band, bottom)
    middle = span((top + bottom) // 2 - band, (top + bottom) // 2 + band)
    last = alpha[-1]
    runs: list[int] = []
    run = 0
    for value in last:
        if value:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    if run:
        runs.append(run)
    notched = len(runs) >= 2 and sum(runs[:2]) < 0.6 * float(last.size)
    return float(top_width), float(bottom_width), float(middle), notched


def _round_unit(value: float, unit: float) -> float:
    stepped = round(value / unit * 2) / 2
    return max(0.5, stepped)


def _auto_name(tag: str, sprite: Image.Image, unit: float) -> tuple[str, dict]:
    top, bottom, middle, notched = _profile(sprite)
    width_units = _round_unit(max(top, bottom, middle), unit)
    height_units = _round_unit(sprite.height, unit)
    ratio = sprite.height / max(1.0, max(top, bottom))
    if tag == "fairings":
        if ratio < 0.55:
            kind = "fairing_ring"
        elif top > bottom * 1.15:
            kind = "fairing_trapezoid"
        else:
            kind = "fairing_cylinder"
        name = f"{kind}_w{width_units:g}_h{height_units:g}_{'notch' if notched else 'plain'}"
    elif ratio < 0.4:
        name = f"shield_w{width_units:g}"
        kind = "shield"
    elif top > bottom * 1.18:
        name = f"taper_w{width_units:g}_t{_round_unit(top, unit):g}_b{_round_unit(bottom, unit):g}_h{height_units:g}"
        kind = "taper"
    elif bottom > top * 1.18:
        name = f"cone_w{width_units:g}_h{height_units:g}"
        kind = "cone"
    else:
        name = f"cylinder_w{width_units:g}_h{height_units:g}"
        kind = "cylinder"
    return name, {"kind": kind, "w": width_units, "h": height_units,
                  "top": _round_unit(top, unit), "bottom": _round_unit(bottom, unit),
                  "notched": notched}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    for tag, filename, unit, labels in SHEETS:
        path = SHOT_DIR / filename
        if not path.exists():
            print("missing", path)
            continue
        image, boxes = _components(path)
        for index, box in enumerate(boxes):
            sprite = _transparent_crop(image, box)
            if sprite.width < 8 or sprite.height < 8:
                continue
            if index in labels:
                name = labels[index]
                top, bottom, _middle, notched = _profile(sprite)
                info = {"kind": "part", "w": _round_unit(sprite.width, unit),
                        "h": _round_unit(sprite.height, unit),
                        "top": _round_unit(top, unit), "bottom": _round_unit(bottom, unit),
                        "notched": notched}
            else:
                name, info = _auto_name(tag, sprite, unit)
            target = OUT / f"{name}.png"
            if target.exists():
                # Same silhouette can appear in several sheets; keep the first capture.
                name = f"{tag}_{name}"
                target = OUT / f"{name}.png"
            sprite.save(target)
            entries.append({"name": name, "file": f"lib/{name}.png", "sheet": tag,
                            "index": index, "box": box, **info})
        print(tag, "components", len(boxes), "saved", sum(e["sheet"] == tag for e in entries))
    MANIFEST.write_text(json.dumps({"version": 2, "unit": "game grid", "sprites": entries},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print("manifest", MANIFEST, "sprites", len(entries))
    return len(entries)


if __name__ == "__main__":
    main()
