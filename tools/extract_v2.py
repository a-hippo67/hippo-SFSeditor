"""Rebuild part sprites from the blue-example4/5/6 reference sheets.

Key fixes over extract_sheet.py:
  * Tapered tanks: the thin cylindrical tank stacked on top only holds the
    taper open in game. Drop that constant-width cap and keep the taper only.
  * Fairings: keep the bottom locating lip only on the lowest part of a stack.
  * Connector (Separator): crop each节 against the blueprint column so the
    many-segment columns do not get mixed up.

Outputs assets/sprites/lib/*.png plus assets/catalog.json.
"""
from __future__ import annotations

import json
from collections import deque, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "sprites" / "lib"
CATALOG = ROOT / "assets" / "catalog.json"
SHOTS = Path("C:/Users/29328/Pictures/Screenshots")
BP = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1/Saving/Blueprints")

TAPER_SHEETS = {
    "small_on_big": ("屏幕截图 2026-12-17 215521.png", 60),
    "big_on_small": ("屏幕截图 2026-12-17 220327.png", 92),
    "fairings": ("屏幕截图 2026-12-17 221623.png", 36),
}
CONNECTOR_SHEET = ("屏幕截图 2026-12-18 205236.png", 30)


def components(path: Path, min_area: int = 120):
    image = Image.open(path).convert("RGB")
    rgb = np.asarray(image).astype(np.int16)
    bg = ((rgb[:, :, 2] - rgb[:, :, 0] > 12)
          & (rgb[:, :, 2] - rgb[:, :, 1] > 6)
          & (rgb[:, :, 2] > 100))
    fg = ~bg
    height, width = fg.shape
    seen = np.zeros((height, width), bool)
    boxes = []
    ys, xs = np.nonzero(fg)
    for sy, sx in zip(ys, xs):
        if seen[sy, sx]:
            continue
        q = deque([(int(sy), int(sx))])
        seen[sy, sx] = True
        x0 = x1 = int(sx); y0 = y1 = int(sy); area = 0
        while q:
            y, x = q.popleft(); area += 1
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for ny, nx in ((y-1, x), (y+1, x), (y, x-1), (y, x+1)):
                if 0 <= ny < height and 0 <= nx < width and fg[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True; q.append((ny, nx))
        if area >= min_area:
            boxes.append((x0, y0, x1 + 1, y1 + 1))
    boxes.sort(key=lambda b: (b[1] // 60, b[0]))
    return image, fg, boxes


def transparent(image: Image.Image, box, fg=None):
    left, top, right, bottom = box
    crop = image.crop((max(0, left-2), max(0, top-2), min(image.width, right+2), min(image.height, bottom+2)))
    rgb = np.asarray(crop).astype(np.int16)
    blueness = np.minimum(rgb[:, :, 2]-rgb[:, :, 0]-8, rgb[:, :, 2]-rgb[:, :, 1]-4)
    alpha = np.clip((28-blueness)*10, 0, 255).astype(np.uint8)
    alpha[rgb[:, :, 2] < 80] = 255
    out = Image.fromarray(np.dstack([rgb.clip(0, 255).astype(np.uint8), alpha]), "RGBA")
    bounds = out.getbbox()
    return out.crop(bounds) if bounds else out


def row_widths(fg: np.ndarray, box) -> list[int]:
    x0, y0, x1, y1 = box
    result = []
    for y in range(y0, y1):
        xs = np.nonzero(fg[y, x0:x1])[0]
        result.append(int(xs[-1]-xs[0]+1) if len(xs) else 0)
    return result


def taper_crop(fg: np.ndarray, box, unit: float):
    """Return (box_without_cap, cap_height_units, taper_kind).

    The cap is a constant-width run at the top. Only remove it when a real
    taper follows (width changes by >= 12% over >= 25% of the height).
    """
    widths = row_widths(fg, box)
    if len(widths) < 8:
        return box, 0, "plain"
    top = widths[0]
    run = 0
    for i in range(1, len(widths)):
        if abs(widths[i]-top) <= 2:
            run = i
        else:
            break
    tail = widths[run:]
    if not tail:
        return box, 0, "plain"
    spread = abs(tail[-1]-tail[0]) / max(1, tail[0])
    if spread < 0.12 or len(tail) < len(widths)*0.25:
        return box, 0, "plain"
    x0, y0, x1, y1 = box
    return (x0, y0+run, x1, y1), round(run/unit*2)/2, ("up" if tail[-1] > tail[0] else "down")


def has_lip(fg: np.ndarray, box) -> bool:
    x0, y0, x1, y1 = box
    if y1-y0 < 12:
        return False
    last = fg[y1-1, x0:x1]
    runs = []
    run = 0
    for v in last:
        if v:
            run += 1
        elif run:
            runs.append(run); run = 0
    if run:
        runs.append(run)
    return len(runs) >= 2 and sum(runs[:2]) < 0.6*float(last.size)


def unit_round(value: float) -> float:
    return max(0.5, round(value*2)/2)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    catalog = {"version": 3, "taper": [], "fairing": [], "connector": [], "small": []}

    for tag, (filename, unit) in TAPER_SHEETS.items():
        path = SHOTS / filename
        if not path.exists():
            print("missing", path); continue
        image, fg, boxes = components(path)
        for i, box in enumerate(boxes):
            if tag == "fairings":
                lip = has_lip(fg, box)
                sprite = transparent(image, box)
                name = f"fairing_{tag}_{i:02d}_{'lip' if lip else 'plain'}"
                sprite.save(OUT / f"{name}.png")
                catalog["fairing"].append({"name": name, "file": f"lib/{name}.png",
                                           "box": box, "lip": lip, "sheet": tag})
            else:
                cut, cap, direction = taper_crop(fg, box, unit)
                sprite = transparent(image, cut)
                name = f"taper_{tag}_{i:02d}_{direction}"
                sprite.save(OUT / f"{name}.png")
                widths = row_widths(fg, cut)
                catalog["taper"].append({"name": name, "file": f"lib/{name}.png",
                                         "box": cut, "cap": cap, "direction": direction,
                                         "w_top": unit_round(widths[0]/unit) if widths else 0,
                                         "w_bottom": unit_round(widths[-1]/unit) if widths else 0,
                                         "h": unit_round(len(widths)/unit), "sheet": tag})
        print(tag, len(boxes))

    # Connector: crop each节, infer r from width, group by screenshot column.
    filename, unit = CONNECTOR_SHEET
    path = SHOTS / filename
    image, fg, boxes = components(path)
    columns = defaultdict(list)
    for box in boxes:
        columns[box[0]//30].append(box)
    for col, boxes in sorted(columns.items()):
        boxes.sort(key=lambda b: b[1])
        for i, box in enumerate(boxes):
            widths = row_widths(fg, box)
            r = unit_round(max(widths)/unit/2)
            sprite = transparent(image, box)
            name = f"connector_c{col:02d}_{i:02d}_r{r:g}"
            sprite.save(OUT / f"{name}.png")
            catalog["connector"].append({"name": name, "file": f"lib/{name}.png",
                                         "box": box, "column": col, "index": i,
                                         "r": r, "height": unit_round(len(widths)/unit)})
    print("connector", len(catalog["connector"]), "columns", len(columns))

    # Small parts from example4 sheet (hand-labelled set kept from v1).
    sheet4 = SHOTS / "屏幕截图 2026-12-17 214011.png"
    if sheet4.exists():
        image4, _, boxes4 = components(sheet4)
        labels = ["landing_leg_big", "probe", "cone_dark", "strut_short", "fuel_tank_4x4",
                  "engine_frontier", "engine_hawk", "engine_kolibri", "heat_shield_s", "base_small",
                  "strut_mid", "rcs_slim", "parachute", "rcs_pair", "landing_leg", "side_separator",
                  "wheel_medium_side", "heat_shield_l", "strut_long", "heat_shield_m",
                  "heat_shield_xl", "strut_wide", "heat_shield_s2", "heat_shield_m2", "heat_shield_xl2",
                  "strut_xwide", "heat_shield_l2", "heat_shield_xl3", "engine_titan", "engine_valiant",
                  "wheel_big", "docking_small", "docking_port", "base_frame", "rcs_block", "base_big",
                  "wheel_medium", "strut_grid", "strut_grid_short", "landing_pad", "strut_grid_long", "strut_flat"]
        for i, box in enumerate(boxes4):
            if i >= len(labels):
                break
            name = labels[i]
            transparent(image4, box).save(OUT / f"{name}.png")
            catalog["small"].append({"name": name, "file": f"lib/{name}.png", "box": box})
        print("small", len(catalog["small"]))

    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    print("catalog", CATALOG, "total", sum(len(v) for k, v in catalog.items() if isinstance(v, list)))


if __name__ == "__main__":
    main()
