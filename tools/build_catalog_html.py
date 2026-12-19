"""Build a self-contained HTML catalogue of all SFS modules.

Each entry shows: adaptation code, name, short description, size (x*y) and a
transparent example sprite. Sprites are embedded as base64 so the HTML works
without a server or relative asset paths.

The example5 overlap issue is avoided: every example is an individual
connected component cropped with its own tight alpha bounds, never a shared
bounding rectangle around two adjacent parts.
"""
from __future__ import annotations

import base64
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
OUT = ROOT.parent / "SFS模块图鉴.html"
BP = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1/Saving/Blueprints")

# Adaptation codes assigned per user rules.
ADAPT = {
    "Fuel Tank": ("A1", "油箱：移到共轴贴合处，半径 a → b；不支持 r=2↔6，Δr≤3"),
    "Fairing": ("A2", "整流罩：小半径在拼接处扩为大半径，不论先后；不支持 Δr=4"),
    "Fairing Cone": ("A2", "整流罩：小半径在拼接处扩为大半径，不论先后；不支持 Δr=4"),
    "Separator": ("A3", "拼接器：r=a 上方有共轴物体时展开半透明膜"),
}

DESC = {
    "Fuel Tank": "燃料箱。width_a 顶半径、width_b 底半径、height 高度；可柱形或梯形。",
    "Cone": "锥形头。size 决定大小。",
    "Cone Side": "侧向锥，挂在燃料箱侧面。",
    "Base": "底座平台，width 与 height 定义承载面。",
    "Base Small": "小型底座。",
    "Side Fuselage": "侧挂整流段，贴在大半径油箱侧面。",
    "Fairing": "整流罩。等径叠放时仅最下一节保留底部卡槽。",
    "Fairing Cone": "整流罩锥顶。",
    "Separator": "级间分离器 / 拼接器。force_percent 控制膜强度，height=0 为薄环。",
    "Side Separator": "侧向分离器。",
    "Heat Shield": "隔热罩，返回时用。",
    "Heat Shield Hollow": "空心隔热罩。",
    "Capsule": "返回舱 / 驾驶舱。",
    "Parachute": "降落伞，deploy_state 控制展开。",
    "Parachute Side": "侧向降落伞。",
    "Engine Hawk": "鹰号发动机。engine_on 点火。",
    "Engine Valiant": "勇敢号发动机。",
    "Engine Kolibri": "蜂鸟号小型发动机。",
    "Engine Titan": "泰坦号重型发动机。",
    "Engine Frontier": "边境号发动机。",
    "Placeholder ION": "离子推进占位件。",
    "RCS": "姿态控制喷口。",
    "Docking Port": "对接端口。",
    "Probe": "探测头。",
    "Landing Leg": "着陆腿。",
    "Landing Leg Big": "重型着陆腿。",
    "Wheel Big": "大轮。",
    "Wheel Medium": "中轮。",
    "Solar Array 2": "太阳能板 2。",
    "Solar Array 3": "太阳能板 3。",
    "Strut": "支撑桁架。",
}

# Map module name -> preferred sprite file in assets/sprites/lib (or root sprites).
SPRITE = {
    "Fuel Tank": "taper_small_on_big_00_up", "Cone": "cone_dark", "Cone Side": "cone_dark",
    "Base": "base_big", "Base Small": "base_small", "Side Fuselage": "strut_long",
    "Fairing": "fairing_fairings_00_plain", "Fairing Cone": "fairing_fairings_00_plain",
    "Separator": "connector_c01_04_r1", "Side Separator": "side_separator",
    "Heat Shield": "heat_shield_s", "Heat Shield Hollow": "heat_shield_s",
    "Capsule": "probe", "Parachute": "parachute", "Parachute Side": "parachute",
    "Engine Hawk": "engine_hawk", "Engine Valiant": "engine_valiant",
    "Engine Kolibri": "engine_kolibri", "Engine Titan": "engine_titan",
    "Engine Frontier": "engine_frontier", "Placeholder ION": "engine_kolibri",
    "RCS": "rcs_pair", "Docking Port": "docking_port", "Probe": "probe",
    "Landing Leg": "landing_leg", "Landing Leg Big": "landing_leg_big",
    "Wheel Big": "wheel_big", "Wheel Medium": "wheel_medium",
    "Solar Array 2": "strut_grid", "Solar Array 3": "strut_grid_long", "Strut": "strut_short",
}


def collect() -> tuple[dict, dict]:
    counts: Counter = Counter()
    sizes: dict[str, set] = defaultdict(set)
    for path in sorted(BP.glob("*/Blueprint.txt")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        for part in data.get("parts", []):
            name = str(part.get("n", ""))
            if not name:
                continue
            counts[name] += 1
            params = part.get("N") if isinstance(part.get("N"), dict) else {}
            w = params.get("width_original", params.get("width", params.get("size")))
            h = params.get("height")
            if w is not None and h is not None:
                sizes[name].add((int(w), round(float(h), 2)))
    return counts, sizes


def sprite_uri(name: str) -> str:
    candidates = [ASSETS / "sprites" / "lib" / f"{name}.png", ASSETS / "sprites" / f"{name}.png"]
    for path in candidates:
        if path.exists():
            raw = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"data:image/png;base64,{raw}"
    return ""


def size_text(name: str, sizes: set) -> str:
    if not sizes:
        return "—"
    ordered = sorted(sizes)
    if len(ordered) == 1:
        w, h = ordered[0]
        return f"{w:g} × {h:g}"
    widths = sorted({w for w, _ in ordered})
    heights = sorted({h for _, h in ordered})
    if len(widths) <= 6 and len(heights) <= 6:
        return "宽 " + "/".join(f"{w:g}" for w in widths) + " · 高 " + "/".join(f"{h:g}" for h in heights)
    return f"{len(ordered)} 种尺寸"


def build() -> None:
    counts, sizes = collect()
    cards = []
    for name, count in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        code, rule = ADAPT.get(name, ("—", "无适应变形"))
        uri = sprite_uri(SPRITE.get(name, ""))
        image = f'<img src="{uri}" alt="{name}">' if uri else '<div class="no-image">无示例图</div>'
        cards.append(f"""    <article class="card">
      <div class="card-head"><span class="code">{code}</span><h3>{name}</h3></div>
      <div class="thumb">{image}</div>
      <p class="desc">{DESC.get(name, 'SFS 零件。')}</p>
      <dl>
        <dt>尺寸 (x*y)</dt><dd>{size_text(name, sizes.get(name, set()))}</dd>
        <dt>出现次数</dt><dd>{count}</dd>
        <dt>适应变形</dt><dd>{rule}</dd>
      </dl>
    </article>""")

    rules_html = "".join(
        f"<li><b>{code}</b> {rule}</li>" for code, rule in ADAPT.values()
    )
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SFS 模块图鉴 · hippo-SFSeditor</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #0b1220; color: #e2e8f0;
    font: 14px/1.6 "Microsoft YaHei UI", "Segoe UI", sans-serif; }}
  header {{ padding: 24px 32px; border-bottom: 1px solid #1e293b;
    background: linear-gradient(120deg, #0f172a, #111c33); }}
  h1 {{ margin: 0 0 6px; font-size: 22px; letter-spacing: .5px; }}
  header p {{ margin: 0; color: #94a3b8; }}
  .rules {{ margin: 16px 32px 0; padding: 14px 18px; background: #111c33;
    border: 1px solid #2563eb; border-radius: 10px; }}
  .rules h2 {{ margin: 0 0 8px; font-size: 15px; color: #7dd3fc; }}
  .rules ul {{ margin: 0; padding-left: 20px; }}
  .rules b {{ color: #fbbf24; font-family: ui-monospace, monospace; }}
  main {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 14px; padding: 20px 32px 40px; }}
  .card {{ background: #111c33; border: 1px solid #1e293b; border-radius: 10px;
    padding: 14px; overflow: hidden; }}
  .card-head {{ display: flex; align-items: center; gap: 8px; }}
  .card-head h3 {{ margin: 0; font-size: 15px; }}
  .code {{ font: 12px ui-monospace, monospace; color: #fbbf24;
    background: #3f2d0b; border: 1px solid #b45309; border-radius: 4px; padding: 1px 6px; }}
  .thumb {{ height: 120px; margin: 10px 0; display: flex; align-items: center;
    justify-content: center; background:
      linear-gradient(90deg, rgba(148,163,184,.08) 1px, transparent 1px) 0 0/16px 16px,
      linear-gradient(rgba(148,163,184,.08) 1px, transparent 1px) 0 0/16px 16px, #0e1626;
    border: 1px solid #1e293b; border-radius: 6px; }}
  .thumb img {{ max-width: 92%; max-height: 104px; object-fit: contain; }}
  .no-image {{ color: #475569; }}
  .desc {{ margin: 0 0 10px; color: #cbd5e1; min-height: 44px; }}
  dl {{ margin: 0; display: grid; grid-template-columns: 78px 1fr; gap: 4px 8px;
    font-size: 12px; }}
  dt {{ color: #64748b; }}
  dd {{ margin: 0; color: #e2e8f0; }}
  footer {{ padding: 0 32px 30px; color: #475569; }}
</style>
</head>
<body>
<header>
  <h1>SFS 模块图鉴</h1>
  <p>hippo-SFSeditor · 共 {len(counts)} 类模块 · 示例图取自 blue-example3/4/5/6 真实透明贴图</p>
</header>
<section class="rules">
  <h2>适应变形编号</h2>
  <ul>{rules_html}</ul>
</section>
<main>
{chr(10).join(cards)}
</main>
<footer>每个示例均为独立连通域裁切，避免 example5 中相邻模块共享矩形框的重合问题。</footer>
</body>
</html>"""
    OUT.write_text(html, encoding="utf-8")
    print("html", OUT, OUT.stat().st_size // 1024, "KiB", "modules", len(counts))


if __name__ == "__main__":
    build()
