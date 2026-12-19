"""SFS 零件占位尺寸与重叠检测。

尺寸来源：blue-example4/5/6 蓝图的 N 字段 + 用户校准的真实占位值。
SFS 放置时按 0.5 网格向上取整；没有 N 字段的零件用校准表。
"""
from __future__ import annotations

import math
from typing import Any

# 用户明确给出的真实占位（单位：SFS 位置单位）
FIXED: dict[str, tuple[float, float]] = {
    "RCS": (0.5, 0.75),
    "Parachute": (0.75, 0.5),
    "Parachute Side": (0.5, 1.5),
    "Placeholder ION": (0.75, 0.5),
    "Side Separator": (0.5, 1.5),
    "Wheel Big": (1.5, 1.5),
    "Wheel Medium": (1.0, 1.0),
    "Capsule": (2.0, 2.0),
    "Probe": (2.0, 1.0),
    "Landing Leg": (1.0, 2.5),
    "Landing Leg Big": (1.0, 3.5),
    "Solar Array 2": (1.0, 2.0),
    "Solar Array 3": (3.0, 1.5),
    "Engine Hawk": (2.5, 3.5),
    "Engine Valiant": (2.0, 2.0),
    "Engine Kolibri": (1.5, 1.5),
    "Engine Titan": (3.5, 4.5),
    "Engine Frontier": (2.5, 4.0),
}
# 由 N.size 推出的固定形状（用户校准）
SIZE_SHAPES: dict[str, tuple[float, float]] = {
    "Cone": (1.0, 0.5),
    "Cone Side": (1.0, 0.5),
    "Strut": (1.0, 0.0),
}


# 同一模块存在多种尺寸时，图鉴展示的“代表尺寸”取用户校准过的基准款
CANONICAL: dict[str, tuple[float, float]] = {
    "Docking Port": (1.0, 0.5),
    "Heat Shield": (2.0, 0.5),
    "Heat Shield Hollow": (2.0, 0.5),
    "Cone": (2.0, 2.5),
    "Cone Side": (3.0, 3.5),
    "Side Fuselage": (2.0, 4.0),
    "Fuel Tank": (2.0, 1.0),
    "Separator": (2.0, 0.5),
    "Strut": (0.5, 0.5),
    "Fairing": (2.0, 1.0),
    "Fairing Cone": (2.0, 1.0),
}


def canonical_size(name: str, part: dict | None = None) -> tuple[float, float]:
    if name in CANONICAL:
        return CANONICAL[name]
    if name in FIXED:
        return FIXED[name]
    return size_of(part) if part else (0.0, 0.0)


def ceil05(value: float) -> float:
    return math.ceil(float(value) * 2 - 1e-9) / 2


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def size_of(part: dict) -> tuple[float, float]:
    """返回零件在蓝图坐标中的占位宽、高。"""
    name = str(part.get("n", "Part"))
    N = part.get("N") if isinstance(part.get("N"), dict) else {}
    o = part.get("o") if isinstance(part.get("o"), dict) else {}
    w = h = 0.0

    if name in FIXED:
        w, h = FIXED[name]
    elif name in {"Heat Shield", "Heat Shield Hollow"}:
        w, h = _num(N.get("width_original", N.get("width")), 2.0), 0.5
    elif name == "Docking Port":
        w, h = _num(N.get("width"), 1.0), 0.5
    elif name in SIZE_SHAPES:
        size = _num(N.get("size"), 1.5)
        if name in {"Cone", "Cone Side"}:
            w, h = size, size + 0.5
        else:
            w, h = size, 0.5
    elif name == "Side Fuselage":
        size = _num(N.get("size"), 2.5)
        w, h = (2.0, 4.0) if size <= 2.5 else (2.5, 5.5)
    elif name == "Separator":
        w = _num(N.get("width"), _num(N.get("width_original"), 2.0))
        h = max(0.5, _num(N.get("height"), 0.5))
    elif name == "Fuel Tank":
        widths = [N[k] for k in ("width_original", "width_a", "width_b") if k in N]
        w = max([_num(v) for v in widths] or [2.0])
        h = _num(N.get("height"), 1.0)
    elif name in {"Fairing", "Fairing Cone"}:
        w = _num(N.get("width_a", N.get("width")), 2.0)
        h = _num(N.get("height"), 1.0)
    elif name in {"Base", "Base Small"}:
        w = _num(N.get("width"), 2.0)
        h = _num(N.get("height"), 1.0)
    else:
        # 未知模组：从蓝图字段尽力推断
        w = _num(N.get("width_original", N.get("width_a", N.get("width", N.get("size")))), 1.0)
        h = _num(N.get("height"), 1.0)

    # 除用户校准值（可能含 0.75）外，占位按 0.5 上取整
    if name not in FIXED:
        w, h = ceil05(w), ceil05(h)
    w, h = max(0.5, w), max(0.25, h)

    # 90° 旋转交换宽高
    angle = abs(_num(o.get("z"), 0.0)) % 180
    if 80 <= angle <= 100:
        w, h = h, w
    return round(w, 2), round(h, 2)


def rect_of(part: dict) -> tuple[float, float, float, float]:
    p = part.get("p") if isinstance(part.get("p"), dict) else {}
    x, y = _num(p.get("x")), _num(p.get("y"))
    w, h = size_of(part)
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def overlaps(parts: list[dict]) -> list[tuple[int, int]]:
    """返回发生占位重叠的零件索引对（不修改文档）。"""
    rects = [rect_of(p) for p in parts]
    result = []
    for i in range(len(rects)):
        ax0, ay0, ax1, ay1 = rects[i]
        for j in range(i + 1, len(rects)):
            bx0, by0, bx1, by1 = rects[j]
            if min(ax1, bx1) - max(ax0, bx0) > 1e-6 and min(ay1, by1) - max(ay0, by0) > 1e-6:
                result.append((i, j))
    return result


def describe_overlap(parts: list[dict], pair: tuple[int, int]) -> str:
    i, j = pair
    a, b = parts[i], parts[j]
    return (f"#{i} {a.get('n', 'Part')} 与 #{j} {b.get('n', 'Part')} "
            f"占位 {size_of(a)[0]:g}×{size_of(a)[1]:g} / {size_of(b)[0]:g}×{size_of(b)[1]:g}")
