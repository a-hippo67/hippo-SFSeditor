"""真实贴图索引：按模块名从 catalog_v2 取透明贴图 + 真实单位尺寸。

GUI 画布与离屏渲染共用这一份数据。

尺寸与锚点规则（v0.4.3 校准）：
  * 尺寸严格按 SFS 0.5 网格占位（footprint.size_of），不用贴图像素/scale——
    截图裁切带 1~2px 边距，px/scale 会让 Capsule 变成 2.01 格、Heat Shield
    变成 0.26 格。占位表是用户校准过的真值。
  * 参数化零件（油箱/连接器/整流罩）按蓝图 N 字段，但连接器本体高度固定，
    height 是膜展开长度，不能拿它当贴图高度（否则 h=0 时贴图被压成一条线）。
  * 柱形油箱用柱形贴图，梯形油箱才用 taper_cut.png；Strut 按 N.size 选变体。
  * y 锚点：截图连通域中心与蓝图 p.y 在 y 方向有系统偏差，逐零件校准。
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from .footprint import size_of as footprint_size

# 少数变体的截图跨度与 SFS 占位数不一致，按已校准的 footprint 修正。
_UNIT_OVERRIDE: dict[str, tuple[float, float]] = {
    "Fuel Tank": None,   # 尺寸完全由 N 字段决定
    "Strut": None,       # 长度可变，按 N.size 选变体
    "Separator": None,   # 本体固定，膜另算
}

# y 方向锚点修正（蓝图单位）：截图连通域中心相对蓝图 p.y 的偏移。
# 用户用 example3 实测给出：降落伞 +0.25、载人控制舱 +0.75。
# 其余零件默认 0——与 0.5 网格对齐时显示为整数/半格线。
ANCHOR_Y: dict[str, float] = {
    "Parachute": 0.25,
    "Capsule": 0.75,
}

# 连接器本体固定高度（蓝图单位）；膜展开长度由 N.height 单独表达。
SEPARATOR_BODY_H = 0.5


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("SFSEDITOR_APP_DIR", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class SpriteRef:
    name: str
    file: str
    scale: float
    unit_w: float
    unit_h: float
    path: Path


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    path = app_dir() / "assets" / "catalog_v2.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def index() -> dict[str, list[SpriteRef]]:
    """模块名 -> 变体贴图列表（含真实单位尺寸，按 0.5 网格校准）。"""
    base = app_dir() / "assets" / "sprites" / "catalog2"
    out: dict[str, list[SpriteRef]] = {}
    for name, info in catalog().get("modules", {}).items():
        fp = info.get("footprint") or [None, None]
        refs: list[SpriteRef] = []
        for sprite in info.get("sprites", []):
            file = sprite.get("file", "")
            if not file.endswith(".png"):
                file += ".png"
            path = base / file
            if not path.exists():
                continue
            scale = float(sprite.get("scale", 30) or 30)
            from PIL import Image
            with Image.open(path) as image:
                px_w, px_h = image.size
            unit_w, unit_h = px_w / scale, px_h / scale
            if name == "Strut":
                # 桁架长度就是贴图跨度（0.5/1/2/4/6 格），不能被 footprint 覆盖，
                # 否则 lookup 无法按 N.size 选到「组合版」多段桁架。
                pass
            else:
                override = _UNIT_OVERRIDE.get(name, "keep")
                if override and override != "keep":
                    unit_w, unit_h = override
                elif fp[0] and fp[1] and (unit_w / max(fp[0], 0.01) > 1.5 or unit_h / max(fp[1], 0.01) > 1.5):
                    unit_w, unit_h = float(fp[0]), float(fp[1])
            refs.append(SpriteRef(name, file, scale, unit_w, unit_h, path))
        if refs:
            out[name] = refs
    return out


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def lookup(part: dict[str, Any]) -> SpriteRef | None:
    """按蓝图零件取贴图：柱形/梯形油箱、按长度的 Strut 分别选变体。"""
    if not isinstance(part, dict):
        return None
    name = str(part.get("n", ""))
    refs = index().get(name, [])
    if not refs:
        return None
    n = part.get("N") if isinstance(part.get("N"), dict) else {}

    if name == "Fuel Tank":
        a, b = _num(n.get("width_a"), 2.0), _num(n.get("width_b"), 2.0)
        tapered = abs(a - b) > 0.05
        # taper_cut.png 是梯形贴图；柱形必须用截自 example4 的柱形油箱。
        want = "taper_cut.png" if tapered else "ex4_04_Fuel_Tank.png"
        for ref in refs:
            if ref.file == want:
                return ref
        return refs[0] if not tapered else next((r for r in refs if "taper" in r.file), refs[0])

    if name == "Strut":
        size = _num(n.get("size"), 0.5)
        span = max(0.5, size)
        # 贴图宽度 px/scale 即桁架长度；选最接近 N.size 的变体。
        return min(refs, key=lambda r: abs(r.unit_w - span))

    return refs[0]


@lru_cache(maxsize=1)
def anchors() -> dict[str, float]:
    """从 assets/anchors.json 读锚点表；改文件重启即可，不用重打包。"""
    result = dict(ANCHOR_Y)
    for root in (app_dir(), Path(getattr(sys, "_MEIPASS", "."))):
        path = root / "assets" / "anchors.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                result.update({str(k): _num(v) for k, v in data.items() if not str(k).startswith("_")})
                break
            except (OSError, ValueError):
                pass
    return result


def anchor_y(part: dict[str, Any]) -> float:
    """y 锚点修正（蓝图单位）：贴图可见中心 = p.y + 此值。

    游戏的 p 是 collider 包围盒中心按 0.5 取整的结果，截图贴图的可见中心
    与 collider 中心不完全重合，差额按零件逐项校准。o.y=-1 时取反。
    """
    if not isinstance(part, dict):
        return 0.0
    base = anchors().get(str(part.get("n", "")), 0.0)
    orientation = part.get("o") if isinstance(part.get("o"), dict) else {}
    flip = -1.0 if _num(orientation.get("y"), 1.0) < 0 else 1.0
    return base * flip


def size_for(part: dict[str, Any]) -> tuple[float, float]:
    """零件真实占位尺寸（蓝图单位，0.5 网格）。

    固定零件用校准后的 footprint（不信贴图像素）；参数化零件按 N 字段。
    """
    from .part_size import visual_size
    measured = visual_size(part)
    if measured is not None:
        return measured
    name = str(part.get("n", ""))
    fixed = footprint_size(part)
    if fixed[0] > 0 and fixed[1] > 0:
        return fixed
    ref = lookup(part)
    return (ref.unit_w, ref.unit_h) if ref else (1.0, 1.0)


def variants(name: str) -> list[SpriteRef]:
    return index().get(name, [])


def covered_modules() -> set[str]:
    return set(index())


def all_module_names() -> set[str]:
    return set(catalog().get("modules", {}))
