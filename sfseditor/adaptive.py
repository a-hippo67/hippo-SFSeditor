"""适应变形引擎（仅用于交互预测；已保存的蓝图 width_a/width_b 是变形后的真值）。

触发规则（用户 2026-12-19 明确给出）：

  * 不是必须同类才能触发。能触发油箱变形的邻件：控制舱(Capsule)、气动头
    (Cone/Cone Side/Fairing Cone)、油箱本身(Fuel Tank)。
  * 整流罩(Fairing/Fairing Cone) 只能由整流罩触发。
  * 连接器(Separator) 只能由 油箱 / 连接器本身 / 控制舱 / 气动头 触发。
  * 连接器只有一个方向（上方，y 更大）；油箱和整流罩两个方向都能触发。
  * 只有共轴紧贴才触发；半径相同（无变形）跳过；Δr≤3，不支持 r=2↔6。
"""
from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

MAX_DELTA = 3
COAXIAL_TOLERANCE = 0.35
STACK_TOLERANCE = 0.55

# 对应游戏 AdaptModule.disableAdaptation：运行时开关，不写进蓝图。
# 关闭后 compute() 返回空字典，画布按蓝图已保存的 width_a/width_b 原样显示。
_adaptation_enabled = True


def set_enabled(enabled: bool) -> None:
    global _adaptation_enabled
    _adaptation_enabled = bool(enabled)


def enabled() -> bool:
    return _adaptation_enabled

# 触发源分类
CAPSULE = {"Capsule", "CapsuleNew", "Probe", "Big Probe"}
NOSE = {"Cone", "Cone Side", "Fairing Cone"}
TANK = {"Fuel Tank"}
FAIRING = {"Fairing", "Fairing Cone"}
SEPARATOR = {"Separator"}

# 能触发油箱变形的邻件
TANK_TRIGGERS = CAPSULE | NOSE | TANK
# 能触发连接器膜展开的邻件
SEPARATOR_TRIGGERS = TANK | SEPARATOR | CAPSULE | NOSE


@lru_cache(maxsize=1)
def rules() -> dict[str, Any]:
    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        roots.append(Path(getattr(sys, "_MEIPASS", ".")))
    roots.append(Path(os.environ.get("SFSEDITOR_APP_DIR", Path(__file__).resolve().parents[1])))
    for root in roots:
        path = root / "assets" / "adaptive_rules.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
    return {"tank": [], "fairing": [], "separator": []}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def radius_of(part: dict[str, Any]) -> float:
    params = part.get("N") if isinstance(part.get("N"), dict) else {}
    name = str(part.get("n", ""))
    if name.startswith("Engine"):
        return _num(params.get("width"), 1.0)
    if name in FAIRING:
        return _num(params.get("width_original"), _num(params.get("width"), 1.0))
    if name == "Separator":
        return _num(params.get("width"), 1.0)
    return _num(params.get("width_original"), _num(params.get("width"), 1.0))


def height_of(part: dict[str, Any]) -> float:
    params = part.get("N") if isinstance(part.get("N"), dict) else {}
    name = str(part.get("n", ""))
    if name.startswith("Engine"):
        return 1.6
    if name == "Separator":
        # 本体 0.5 + 展开的膜；膜展开后才是实际堆叠占据的高度。
        return 0.5 + _num(params.get("height"), 0.0)
    if name in FAIRING:
        return _num(params.get("height"), 1.2)
    if name in {"Cone", "Cone Side"}:
        return _num(params.get("size"), 1.0)
    return _num(params.get("height"), 1.0)


def _supported(kind: str, a: int, b: int, height: float) -> bool:
    """Look up the rule sheet; plus the delta / extreme guard."""
    delta = abs(a - b)
    if kind in {"tank", "fairing"} and delta > MAX_DELTA:
        return False
    table = rules().get(kind, [])
    for entry in table:
        if kind == "separator":
            if int(entry.get("radius", -1)) == a and abs(float(entry.get("height", -1)) - height) < 0.26:
                return True
        elif kind == "tank":
            if int(entry.get("source_radius", -1)) == a and int(entry.get("target_radius", -1)) == b:
                return True
        else:
            if (int(entry.get("source_radius", -1)) == a
                    and int(entry.get("target_radius", -1)) == b
                    and abs(float(entry.get("height", -1)) - height) < 0.26):
                return True
    return False


def _is_stack(lower: dict[str, Any], upper: dict[str, Any]) -> bool:
    """upper sits directly on top of lower, coaxial."""
    pl = lower.get("p") if isinstance(lower.get("p"), dict) else {}
    pu = upper.get("p") if isinstance(upper.get("p"), dict) else {}
    if abs(_num(pl.get("x")) - _num(pu.get("x"))) > COAXIAL_TOLERANCE:
        return False
    gap = _num(pu.get("y")) - _num(pl.get("y"))
    expected = (height_of(lower) + height_of(upper)) / 2
    return abs(gap - expected) <= STACK_TOLERANCE


def compute(parts: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Return index -> deformation description for each part that adapts."""
    if not _adaptation_enabled:
        return {}
    result: dict[int, dict[str, Any]] = {}
    for i, part in enumerate(parts):
        name = str(part.get("n", ""))
        kind = ("tank" if name in TANK
                else "fairing" if name in FAIRING
                else "separator" if name in SEPARATOR else "")
        if not kind:
            continue
        radius = radius_of(part)
        height = height_of(part)
        ps = part.get("p") if isinstance(part.get("p"), dict) else {}
        for j, other in enumerate(parts):
            if j == i:
                continue
            other_name = str(other.get("n", ""))
            po = other.get("p") if isinstance(other.get("p"), dict) else {}

            if kind == "separator":
                if other_name not in SEPARATOR_TRIGGERS:
                    continue
                # 单向：只有上方（y 更大）的共轴紧贴件才展开膜。
                if _num(po.get("y")) <= _num(ps.get("y")):
                    continue
                other_radius = radius_of(other)
                if abs(other_radius - radius) < 0.1:
                    continue
                if _is_stack(part, other) and _supported("separator", int(radius), int(other_radius), height):
                    result[i] = {"kind": "separator", "membrane": 0.5}
                    break
                continue

            if kind == "fairing":
                if other_name not in FAIRING:
                    continue
                other_radius = radius_of(other)
                if abs(other_radius - radius) < 0.1:
                    continue
                # 双向：上方或下方紧贴都能触发，小半径扩到大半径。
                stacked = _is_stack(part, other) or _is_stack(other, part)
                if stacked and _supported("fairing", int(radius), int(other_radius), height):
                    result[i] = {"kind": "fairing", "top_radius": max(radius, other_radius),
                                 "bottom_radius": radius, "widen": True}
                    break
                continue

            # Tank: 控制舱 / 气动头 / 油箱本身触发，双向。
            if other_name not in TANK_TRIGGERS:
                continue
            other_radius = radius_of(other)
            if abs(other_radius - radius) < 0.1:
                continue
            upper = _num(ps.get("y")) > _num(po.get("y"))
            stacked = _is_stack(other, part) if upper else _is_stack(part, other)
            if not stacked:
                continue
            params = part.get("N") if isinstance(part.get("N"), dict) else {}
            key = "width_b" if upper else "width_a"  # 贴合端
            current_contact = _num(params.get(key), radius)
            if abs(current_contact - other_radius) < 0.1:
                continue
            if _supported("tank", int(radius), int(other_radius), height):
                result[i] = {"kind": "tank", key: other_radius, "delta": abs(other_radius - radius)}
                break
    return result


def describe(deform: dict[str, Any]) -> str:
    kind = deform.get("kind")
    if kind == "tank":
        return f"油箱贴合端半径 {deform.get('width_b', deform.get('width_a', '?')):g}（Δr={deform.get('delta', 0):g}）"
    if kind == "fairing":
        return f"整流罩在拼接处扩到 r={deform.get('top_radius', 0):g}"
    if kind == "separator":
        return "拼接器上方有共轴物体，膜展开"
    return ""
