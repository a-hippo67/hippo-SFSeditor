"""诊断：标准测试蓝图渲染 + 蓝图 p 与截图视觉中心的锚点偏移。"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SFSEDITOR_APP_DIR", str(ROOT))

from PySide6.QtWidgets import QApplication
from sfseditor.render_compare import render_png
from sfseditor.catalog_sprite import size_for, lookup

SHOTS = Path("C:/Users/29328/Pictures/Screenshots")
BP = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1/Saving/Blueprints")
OUT = ROOT / "data" / "render_compare"

# ---------- 1) 锚点分析：example4 蓝图 p vs 截图 box 中心 ----------
def anchor_analysis():
    from tools.rebuild_catalog import components, MAP4
    im, _, boxes = components(SHOTS / "屏幕截图 2026-12-17 214011.png")
    data = json.loads((BP / "blue-example4/Blueprint.txt").read_text(encoding="utf-8-sig"))
    print("=== 锚点分析 (example4, scale=104) ===")
    print(f"{'name':22} {'bp.x':>6} {'bp.y':>6} {'px.cx':>7} {'px.cy':>7} {'xoff':>7} {'yoff':>7}")
    yoffs = {}
    for idx, name in MAP4.items():
        if idx >= len(data["parts"]) or idx >= len(boxes):
            continue
        part = data["parts"][idx]
        if part["n"] != name:
            continue
        x0, y0, x1, y1 = boxes[idx]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        bx, by = part["p"]["x"], part["p"]["y"]
        xpx = 104 * bx - 168
        yoff = (cy - (286.5 - 104 * by)) / 104  # 以 Capsule 为基准
        yoffs.setdefault(name, []).append(yoff)
        print(f"{name:22} {bx:6.2f} {by:6.2f} {cx:7.1f} {cy:7.1f} {cx-xpx:7.1f} {yoff:7.3f}")
    print("--- 按零件类型的 y 偏移中位数 ---")
    import statistics
    for name, vals in sorted(yoffs.items()):
        print(f"  {name:22} {statistics.median(vals):+.3f}  (n={len(vals)})")


# ---------- 2) 标准测试蓝图 ----------
def make_standard():
    def part(n, x, y, N=None, o=None):
        p = {"n": n, "p": {"x": x, "y": y}, "o": o or {"x": 1.0, "y": 1.0, "z": 0.0}}
        if N is not None:
            p["N"] = N
        return p

    parts = []
    # 第一列：已知尺寸的固定零件，中心放在整数/半格线，便于数格子
    fixed = [
        ("Parachute", {}),
        ("Capsule", None),
        ("Heat Shield", {"width_original": 2.0, "width": 2.0}),
        ("Cone", {"size": 2.0}),
        ("RCS", {}),
        ("Probe", {}),
        ("Docking Port", {"width": 1.0}),
        ("Engine Hawk", {}),
        ("Strut", {"size": 0.5}),
        ("Strut", {"size": 1.0}),
        ("Strut", {"size": 2.0}),
        ("Strut", {"size": 4.0}),
        ("Strut", {"size": 6.0}),
    ]
    for i, (name, N) in enumerate(fixed):
        parts.append(part(name, 0.0, 20.0 - i * 4, N))

    # 第二列：油箱（柱形 / 梯形）
    parts.append(part("Fuel Tank", 10.0, 20.0, {"width_original": 2.0, "width_a": 2.0, "width_b": 2.0, "height": 1.0}))
    parts.append(part("Fuel Tank", 10.0, 15.0, {"width_original": 3.0, "width_a": 3.0, "width_b": 3.0, "height": 2.0}))
    parts.append(part("Fuel Tank", 10.0, 9.0, {"width_original": 4.0, "width_a": 2.0, "width_b": 4.0, "height": 3.0}))

    # 第三列：连接器（height = 0 / 2 / 4）
    for i, h in enumerate([0.0, 2.0, 4.0]):
        parts.append(part("Separator", 20.0, 20.0 - i * 6,
                          {"width": 2.0, "width_b": 2.0, "height": h, "height_max": 4.0, "force_percent": 1.0}))

    # 第四列：整流罩
    parts.append(part("Fairing", 30.0, 20.0, {"width_original": 2.0, "height": 2.0}))
    parts.append(part("Fairing Cone", 30.0, 15.0, {"width_original": 2.0, "height": 2.0}))

    doc = {"parts": parts, "version": 1.6}
    out = ROOT / "data" / "standard_test.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n标准测试蓝图: {out} ({len(parts)} 零件)")

    for i, pt in enumerate(parts):
        ref = lookup(pt)
        print(f"  {i:02d} {pt['n']:16} p=({pt['p']['x']:5.1f},{pt['p']['y']:5.1f}) "
              f"size_for={size_for(pt)} sprite={ref.file if ref else '-'}")
    return parts


def main():
    app = QApplication.instance() or QApplication([])
    anchor_analysis()
    parts = make_standard()
    png = render_png(parts, OUT / "standard_test.png", scale=40)
    print("渲染:", png)


if __name__ == "__main__":
    main()
