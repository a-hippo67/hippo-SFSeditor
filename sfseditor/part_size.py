"""按蓝图 N 字段计算零件的真实视觉尺寸（单位 = 蓝图坐标 1，0.5 网格）。

SFS 事实（blue-example4/6 校准）：
  * Fuel Tank: width_original = 未变形半径，width_a = 上端半径，width_b = 贴合后半径，
    height = 高度。视觉宽度 = 半径值；柱形用柱形贴图，a≠b 才用梯形。
  * Separator: width = 半径；本体高度固定 0.5，N.height 是半透明膜的展开长度
    （0 = 薄环无膜）。绝不能拿 height 当贴图高度——h=0 会把贴图压成一条线。
  * Fairing / Fairing Cone: width_original = 半径，height = 高度。
  * Strut: size 是桁架长度（0.5~6），高度固定 0.5。
"""
from __future__ import annotations

from typing import Any

PARAMETRIC = {"Fuel Tank", "Separator", "Fairing", "Fairing Cone", "Strut"}
SEPARATOR_BODY_H = 0.5
STRUT_H = 0.5


def number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def params(part: dict[str, Any]) -> dict[str, Any]:
    value = part.get("N")
    return value if isinstance(value, dict) else {}


def visual_size(part: dict[str, Any]) -> tuple[float, float] | None:
    """返回 (宽, 高) 的占位尺寸；非参数化零件返回 None（用 catalog 贴图尺寸）。"""
    name = str(part.get("n", ""))
    n = params(part)
    if name == "Fuel Tank":
        w = number(n.get("width_original"), number(n.get("width_a"), 2.0))
        h = number(n.get("height"), 1.0)
        return max(0.5, w), max(0.5, h)
    if name == "Separator":
        w = number(n.get("width"), 2.0)
        return max(0.5, w), SEPARATOR_BODY_H
    if name in {"Fairing", "Fairing Cone"}:
        w = number(n.get("width_original"), number(n.get("width"), 2.0))
        h = number(n.get("height"), 1.0)
        return max(0.5, w), max(0.5, h)
    if name == "Strut":
        w = number(n.get("size"), 0.5)
        return max(0.5, w), STRUT_H
    return None


def tank_taper(part: dict[str, Any]) -> tuple[float, float]:
    """油箱的 (顶端半径 width_a, 底端半径 width_b)。

    只有 a≠b 才是梯形（贴合变形）；a=b 是柱形，必须用柱形贴图。
    """
    n = params(part)
    base = number(n.get("width_original"), number(n.get("width_a"), 2.0))
    a = number(n.get("width_a"), base)
    b = number(n.get("width_b"), base)
    if abs(a - base) < 0.01 and abs(b - base) < 0.01:
        return base, base
    return a, b


def separator_membrane(part: dict[str, Any]) -> float:
    """连接器的膜展开长度（蓝图单位）；0 表示薄环，没有膜。"""
    return max(0.0, number(params(part).get("height"), 0.0))
