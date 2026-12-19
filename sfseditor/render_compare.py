"""离屏渲染蓝图并与标准截图比对。

与 GUI 画布共用 catalog_sprite 的真实贴图与单位尺寸，坐标换算也一致
（x 向右、y 向上，1 蓝图单位 = scale 像素）。用于回归测试与人工核对，
避免 GUI 和测试各画各的造成「位置混乱 / 残留旧矢量渲染」。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .catalog_sprite import anchor_y, lookup, size_for

# 每个示例蓝图对应的游戏内标准截图（y 向上、x 向右，与蓝图坐标同向）
REFERENCE: dict[str, dict[str, Any]] = {
    "blue-example3": {"screenshot": "屏幕截图 2026-12-16 220414.png", "note": "零件总览表"},
    "blue-example4": {"screenshot": "屏幕截图 2026-12-17 214011.png", "note": "零件表"},
    "blue-example5": {"screenshot": "屏幕截图 2026-12-17 214456.png", "note": "底座/锥表"},
    "blue-example6_big-on-small": {"screenshot": "屏幕截图 2026-12-17 215521.png", "note": "梯形油箱"},
    "blue-example6_small-on-big": {"screenshot": "屏幕截图 2026-12-17 215521.png", "note": "梯形油箱"},
    "blue-example6_fairings": {"screenshot": "屏幕截图 2026-12-17 221623.png", "note": "整流罩"},
    "blue-example6_connector": {"screenshot": "屏幕截图 2026-12-18 205236.png", "note": "连接器"},
}


@dataclass
class PlacedPart:
    index: int
    name: str
    x: float
    y: float
    angle: float
    unit_w: float
    unit_h: float
    sprite_file: str
    hit: bool
    flip_x: float = 1.0
    flip_y: float = 1.0


def blueprint_path(name: str, games_dir: Path) -> Path:
    return games_dir / "Saving" / "Blueprints" / name / "Blueprint.txt"


def place_parts(parts: list[dict[str, Any]]) -> list[PlacedPart]:
    """纯数据：把蓝图零件映射到真实贴图与场景坐标，不做任何 Qt 绘制。"""
    placed: list[PlacedPart] = []
    for i, part in enumerate(parts):
        pos = part.get("p") if isinstance(part.get("p"), dict) else {}
        ori = part.get("o") if isinstance(part.get("o"), dict) else {}
        name = str(part.get("n", ""))
        ref = lookup(part)
        unit_w, unit_h = size_for(part)
        placed.append(PlacedPart(
            index=i, name=name,
            x=float(pos.get("x", 0) or 0),
            y=float(pos.get("y", 0) or 0) + anchor_y(part),
            angle=float(ori.get("z", 0) or 0),
            unit_w=unit_w, unit_h=unit_h,
            sprite_file=ref.file if ref else "",
            hit=ref is not None,
            flip_x=-1.0 if float(ori.get("x", 1) or 1) < 0 else 1.0,
            flip_y=-1.0 if float(ori.get("y", 1) or 1) < 0 else 1.0,
        ))
    return placed


def render_png(parts: list[dict[str, Any]], out: Path, scale: float = 26.0) -> Path:
    """用 PySide6 离屏绘制蓝图；需要已存在 QGuiApplication。"""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPixmap
    from .catalog_sprite import app_dir

    placed = place_parts(parts)
    pad = 200
    xs = [p.x for p in placed] or [0.0]
    ys = [p.y for p in placed] or [0.0]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = int((max_x - min_x + 8) * scale + pad * 2)
    h = int((max_y - min_y + 8) * scale + pad * 2)
    w = max(400, min(w, 4096)); h = max(400, min(h, 4096))
    image = QImage(w, h, QImage.Format.Format_ARGB32)
    image.fill(QColor("#0b1220"))
    painter = QPainter(image)
    base = app_dir() / "assets" / "sprites" / "catalog2"
    cache: dict[str, QPixmap] = {}

    # 0.5 单位网格线
    half = scale / 2
    painter.setPen(QColor("#1b2740"))
    gx = pad + (-min_x + 0) * scale
    for i in range(-40, 200):
        x = pad + (i * 0.5 - min_x + 2) * scale
        if 0 <= x < w:
            painter.drawLine(int(x), 0, int(x), h)
    for i in range(-40, 200):
        y = h - pad - (i * 0.5 - min_y + 2) * scale
        if 0 <= y < h:
            painter.drawLine(0, int(y), w, int(y))

    for p in placed:
        if not p.hit:
            continue
        pixmap = cache.get(p.sprite_file)
        if pixmap is None:
            pixmap = QPixmap(str(base / p.sprite_file))
            cache[p.sprite_file] = pixmap
        if pixmap.isNull():
            continue
        cx = pad + (p.x - min_x + 2) * scale
        cy = h - pad - (p.y - min_y + 2) * scale
        pw = p.unit_w * scale
        ph = p.unit_h * scale
        # 与游戏 OrientationModule 一致：localScale=(o.x,o.y)，localEuler.z=o.z。
        painter.save()
        painter.translate(cx, cy)
        painter.scale(p.flip_x, p.flip_y)
        painter.rotate(-p.angle)
        rect = QRectF(-pw / 2, -ph / 2, pw, ph)
        painter.drawPixmap(rect, pixmap, QRectF(pixmap.rect()))
        # 连接器膜：按 N.height 展开，与 GUI 的 _draw_membrane 一致。
        if p.name == "Separator":
            from .part_size import separator_membrane
            length = separator_membrane(parts[p.index])
            if length > 0:
                hpx = length * scale
                strips = max(6, min(48, int(hpx / 3)))
                for s in range(strips):
                    t = (s + 0.5) / strips
                    color = QColor("#93c5fd")
                    color.setAlpha(int(95 * math.sin(math.pi * t)))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(color))
                    painter.drawRect(QRectF(rect.left(), rect.top() - hpx + hpx * s / strips,
                                            pw, hpx / strips + 0.6))
        painter.restore()
    painter.end()
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(str(out))
    return out


def summary(name: str, placed: list[PlacedPart]) -> dict[str, Any]:
    hit = sum(1 for p in placed if p.hit)
    missing = sorted({p.name for p in placed if not p.hit})
    return {
        "blueprint": name,
        "parts": len(placed),
        "with_sprite": hit,
        "missing_sprite": missing,
        "reference": REFERENCE.get(name, {}).get("screenshot", ""),
    }
