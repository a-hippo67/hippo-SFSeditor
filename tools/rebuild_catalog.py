"""按蓝图坐标 ↔ 截图坐标的对应关系重截 SFS 模块图鉴。

坐标映射（均已用蓝图 part.p 与截图中连通域中心校准）：
  blue-example4  : x_px = 104 * x - 168      (52px 网格 = 0.5 单位)
  blue-example5  : x_px = 55.5 * x + 43.5    (26px 网格 = 0.5 单位)
  blue-example6-small-on-big : x_px = 30.3 * x - 27
  blue-example6-big-on-small : x_px = 46.5 * x - 189
  blue-example6-fairings     : 尺度约 23.5 px/单位
  blue-example6-connector    : 尺度约 40 px/单位

截图 y 向下、蓝图 y 向上；同一 x 列内按蓝图 y 降序 ↔ 截图 y 升序一一对应。
输出 assets/sprites/catalog2/*.png、assets/catalog_v2.json 与根目录 SFS模块图鉴.html。
"""
from __future__ import annotations

import base64
import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
from sfseditor.footprint import canonical_size
OUT = ROOT / "assets" / "sprites" / "catalog2"
CATALOG = ROOT / "assets" / "catalog_v2.json"
HTML = ROOT.parent / "SFS模块图鉴.html"
SHOTS = ROOT / "resource" / "standard" / "screenshots"
if not SHOTS.exists():
    SHOTS = Path("C:/Users/29328/Pictures/Screenshots")
BP = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1/Saving/Blueprints")

# ---------------------------------------------------------------- 裁切工具
def components(path: Path, min_area: int = 200):
    image = Image.open(path).convert("RGB")
    rgb = np.asarray(image).astype(np.int16)
    bg = ((rgb[:, :, 2] - rgb[:, :, 0] > 12)
          & (rgb[:, :, 2] - rgb[:, :, 1] > 6)
          & (rgb[:, :, 2] > 100))
    fg = ~bg
    h, w = fg.shape
    seen = np.zeros((h, w), bool)
    boxes = []
    ys, xs = np.nonzero(fg)
    from collections import deque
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
                if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True; q.append((ny, nx))
        if area >= min_area:
            boxes.append((x0, y0, x1 + 1, y1 + 1))
    boxes.sort(key=lambda b: (b[1] // 60, b[0]))
    return image, fg, boxes


def transparent(image: Image.Image, box, fg=None):
    left, top, right, bottom = box
    crop = image.crop((max(0, left-2), max(0, top-2),
                       min(image.width, right+2), min(image.height, bottom+2)))
    rgb = np.asarray(crop).astype(np.int16)
    blueness = np.minimum(rgb[:, :, 2]-rgb[:, :, 0]-8, rgb[:, :, 2]-rgb[:, :, 1]-4)
    alpha = np.clip((28-blueness)*10, 0, 255).astype(np.uint8)
    alpha[rgb[:, :, 2] < 80] = 255
    out = Image.fromarray(np.dstack([rgb.clip(0, 255).astype(np.uint8), alpha]), "RGBA")
    bounds = out.getbbox()
    return out.crop(bounds) if bounds else out


def row_widths(fg: np.ndarray, box) -> list[int]:
    x0, y0, x1, y1 = box
    out = []
    for y in range(y0, y1):
        xs = np.nonzero(fg[y, x0:x1])[0]
        out.append(int(xs[-1]-xs[0]+1) if len(xs) else 0)
    return out


def cut_top_cap(fg: np.ndarray, box, min_run: int = 12):
    """截掉梯形油箱顶上用于撑开锥形的薄柱形油箱。"""
    widths = row_widths(fg, box)
    if len(widths) < 20:
        return box, 0
    top = widths[0]
    run = 0
    for i, v in enumerate(widths):
        if abs(v-top) <= 2:
            run = i + 1
        else:
            break
    if run < min_run or run > len(widths)*0.7:
        return box, 0
    x0, y0, x1, y1 = box
    return (x0, y0+run, x1, y1), run


# ---------------------------------------------------------------- 蓝图坐标表
# blue-example4 中 42 个零件与截图连通域一一对应（按 x 列 + y 顺序核对）
MAP4 = {
    0: "Landing Leg Big", 1: "Parachute", 2: "Capsule", 3: "Separator",
    4: "Fuel Tank", 5: "Engine Hawk", 6: "Engine Valiant", 7: "Engine Kolibri",
    8: "Heat Shield", 9: "Placeholder ION", 10: "Fuel Tank", 11: "Parachute Side",
    12: "Cone", 13: "RCS", 14: "Landing Leg", 15: "Side Separator",
    16: "Solar Array 2", 17: "Heat Shield", 18: "Separator", 19: "Heat Shield",
    20: "Separator", 21: "Separator", 22: "Heat Shield Hollow", 23: "Heat Shield",
    24: "Heat Shield Hollow", 25: "Separator", 26: "Heat Shield Hollow",
    27: "Heat Shield", 28: "Engine Titan", 29: "Engine Frontier", 30: "Wheel Big",
    31: "Strut", 32: "Strut", 33: "Strut", 34: "Docking Port", 35: "Probe",
    36: "Wheel Medium", 37: "Strut", 38: "Docking Port", 39: "Solar Array 3",
    40: "Strut", 41: "Docking Port",
}
# blue-example5 需要的补充截图（锥、底座、侧挂段）
MAP5 = {2: "Cone", 3: "Cone Side", 11: "Base Small", 16: "Base", 28: "Side Fuselage"}

# ---------------------------------------------------------------- 元数据
DESC = {
    "Fuel Tank": "燃料箱。width_a 顶半径、width_b 底半径、height 高度；可柱形或梯形。",
    "Cone": "锥形头。size 决定大小；截图已与 Parachute 分开。",
    "Cone Side": "侧向锥，挂在燃料箱侧面。",
    "Base": "底座平台，width 与 height 定义承载面。",
    "Base Small": "小型底座。",
    "Side Fuselage": "侧挂整流段，贴在大半径油箱侧面。",
    "Fairing": "整流罩。等径叠放时仅最下一节保留底部卡槽。",
    "Fairing Cone": "整流罩锥顶，非柱形整流罩。",
    "Separator": "级间分离器 / 拼接器。force_percent 控制膜强度，height=0 为薄环。",
    "Side Separator": "侧向分离器。",
    "Heat Shield": "隔热罩，返回时用。",
    "Heat Shield Hollow": "空心隔热罩，与实心隔热罩分开。",
    "Capsule": "返回舱 / 驾驶舱。",
    "Parachute": "降落伞，deploy_state 控制展开。",
    "Parachute Side": "侧向降落伞。",
    "Engine Hawk": "鹰号发动机。engine_on 点火。",
    "Engine Valiant": "勇敢号发动机。",
    "Engine Kolibri": "蜂鸟号小型发动机。",
    "Engine Titan": "泰坦号重型发动机。",
    "Engine Frontier": "边境号发动机。",
    "Placeholder ION": "离子推进占位件，不是 Frontier 发动机。",
    "RCS": "姿态控制喷口。",
    "Docking Port": "对接端口。",
    "Probe": "探测头。",
    "Landing Leg": "着陆腿。",
    "Landing Leg Big": "重型着陆腿。",
    "Wheel Big": "大轮。",
    "Wheel Medium": "中轮。",
    "Solar Array 2": "太阳能板 2。",
    "Solar Array 3": "太阳能板 3。",
    "Strut": "支撑桁架，不是拼接器。",
}
ADAPT = {
    "Fuel Tank": ("A1", "油箱：移到共轴贴合处，半径 a → b；不支持 r=2↔6，Δr≤3"),
    "Fairing": ("A2", "整流罩：小半径在拼接处扩为大半径，不论先后；不支持 Δr=4"),
    "Fairing Cone": ("A2", "整流罩：小半径在拼接处扩为大半径，不论先后；不支持 Δr=4"),
    "Separator": ("A3", "拼接器：r=a 上方有共轴物体时展开半透明膜"),
}


def collect():
    counts = Counter()
    sizes = defaultdict(set)
    footprints = {}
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
            footprints.setdefault(name, canonical_size(name, part))
            N = part.get("N") if isinstance(part.get("N"), dict) else {}
            a = N.get("width_original", N.get("width_a", N.get("width")))
            b = N.get("width_b", a)
            h = N.get("height", N.get("size"))
            if a is not None and h is not None:
                sizes[name].add((round(float(a), 2), round(float(b), 2), round(float(h), 2)))
    return counts, sizes, footprints


# ---------------------------------------------------------------- 主流程
def build_assets():
    OUT.mkdir(parents=True, exist_ok=True)
    made = {}

    # --- example4：42 个模块，按已校准的 x↔y 对应关系命名
    im4, _, boxes4 = components(SHOTS / "屏幕截图 2026-12-17 214011.png")
    for idx, name in MAP4.items():
        fn = f"ex4_{idx:02d}_{name.replace(' ', '_')}.png"
        transparent(im4, boxes4[idx]).save(OUT / fn)
        made.setdefault(name, []).append({"file": fn, "scale": 104, "box": boxes4[idx]})

    # --- example5：锥 / 底座 / 侧挂段
    im5, _, boxes5 = components(SHOTS / "屏幕截图 2026-12-17 214456.png")
    for idx, name in MAP5.items():
        fn = f"ex5_{idx:02d}_{name.replace(' ', '_')}.png"
        transparent(im5, boxes5[idx]).save(OUT / fn)
        made.setdefault(name, []).append({"file": fn, "scale": 55.5, "box": boxes5[idx]})

    # --- example6 梯形油箱：单节截切，去掉顶部薄油箱
    im6, fg6, boxes6 = components(SHOTS / "屏幕截图 2026-12-17 215521.png")
    cut, cap_px = cut_top_cap(fg6, boxes6[3])
    transparent(im6, cut).save(OUT / "taper_cut.png")
    made["Fuel Tank"] = [{"file": "taper_cut.png", "scale": 30.3, "cap_px": cap_px}]

    # --- example6 整流罩：柱形与锥形分开
    imf, _, boxf = components(SHOTS / "屏幕截图 2026-12-17 221623.png")
    for idx, fn in [(2, "fairing_cyl.png"), (33, "fairing_cone.png")]:
        transparent(imf, boxf[idx]).save(OUT / fn)
    made["Fairing"] = [{"file": "fairing_cyl.png", "scale": 23.5}]
    made["Fairing Cone"] = [{"file": "fairing_cone.png", "scale": 23.5}]

    # --- 连接器：复用已逐节裁切的真实截图段
    src = ROOT / "assets" / "sprites" / "lib" / "connector_c01_04_r1.png"
    if src.exists():
        shutil.copyfile(src, OUT / "connector.png")
    made["Separator"] = [{"file": "connector.png", "scale": 40}]
    return made


def size_text(name: str, sizes: set, made: dict) -> str:
    if sizes:
        ordered = sorted(sizes)
        if len(ordered) == 1:
            a, b, h = ordered[0]
            return f"{a:g} × {h:g}" if abs(a-b) < 1e-6 else f"顶{a:g}/底{b:g} × {h:g}"
        widths = sorted({a for a, _, _ in ordered})
        heights = sorted({h for _, _, h in ordered})
        if len(widths) <= 8 and len(heights) <= 8:
            return "宽 " + "/".join(f"{w:g}" for w in widths) + " · 高 " + "/".join(f"{h:g}" for h in heights)
        return f"{len(ordered)} 种尺寸"
    # 无蓝图尺寸时用贴图尺寸 / 已校准尺度
    for v in made.get(name, made.get(name.replace(" ", "_"), [])):
        p = OUT / (v["file"] if v["file"].endswith(".png") else v["file"] + ".png")
        if p.exists():
            im = Image.open(p)
            s = v.get("scale", 30)
            return f"贴图≈{im.width/s:.1f} × {im.height/s:.1f}"
    return "—"


def sprite_uri(name: str, made: dict) -> str:
    for v in made.get(name, []):
        fn = v["file"] if v["file"].endswith(".png") else v["file"] + ".png"
        p = OUT / fn
        if p.exists():
            raw = base64.b64encode(p.read_bytes()).decode("ascii")
            return f"data:image/png;base64,{raw}", v.get("scale", 30)
    return "", 30


def all_sprite_uris(name: str, made: dict) -> list[tuple[str, str]]:
    """返回该类所有变体 (base64 uri, 文件名)，不再只取第一张。"""
    out = []
    for v in made.get(name, []):
        fn = v["file"] if v["file"].endswith(".png") else v["file"] + ".png"
        p = OUT / fn
        if p.exists():
            raw = base64.b64encode(p.read_bytes()).decode("ascii")
            out.append((f"data:image/png;base64,{raw}", fn))
    return out


def build_html(counts, sizes, made, footprints):
    cards = []
    for name, count in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
        code, rule = ADAPT.get(name, ("—", "无适应变形"))
        variants = all_sprite_uris(name, made)
        fw, fh = footprints.get(name, (2.0, 1.0))
        disp = f"{max(1.5, min(8, fw))*26:.0f}px"
        if variants:
            thumbs = "".join(
                f'<div class="variant"><img src="{uri}" style="max-width:{disp}" alt="{fn}"><span class="vlabel">{fn.replace(name.replace(" ", "_"), "").lstrip("_") or "代表图"}</span></div>'
                for uri, fn in variants
            )
            image = f'<div class="thumbs">{thumbs}</div>'
        else:
            image = '<div class="no-image">无示例图</div>'
        cover = (f'<span class="cover-ok">已截 {len(variants)} 个变体</span>' if variants
                 else '<span class="cover-bad">缺贴图</span>')
        cards.append(f"""    <article class="card">
      <div class="card-head"><span class="code">{code}</span><h3>{name}</h3></div>
      <div class="thumb">{image}</div>
      <p class="desc">{DESC.get(name, 'SFS 零件。')}</p>
      <dl>
        <dt>占位 (x*y)</dt><dd>{fw:g} × {fh:g}</dd>
        <dt>出现次数</dt><dd>{count} · {cover}</dd>
        <dt>适应变形</dt><dd>{rule}</dd>
      </dl>
    </article>""")

    rules_html = "".join(f"<li><b>{c}</b> {r}</li>" for c, r in ADAPT.values())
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
  h1 {{ margin: 0 0 6px; font-size: 22px; }}
  header p {{ margin: 0; color: #94a3b8; }}
  .rules {{ margin: 16px 32px 0; padding: 14px 18px; background: #111c33;
    border: 1px solid #2563eb; border-radius: 10px; }}
  .rules h2 {{ margin: 0 0 8px; font-size: 15px; color: #7dd3fc; }}
  .rules ul {{ margin: 0; padding-left: 20px; }}
  .rules b {{ color: #fbbf24; font-family: ui-monospace, monospace; }}
  main {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 14px; padding: 20px 32px 40px; }}
  .card {{ background: #111c33; border: 1px solid #1e293b; border-radius: 10px; padding: 14px; }}
  .card-head {{ display: flex; align-items: center; gap: 8px; }}
  .card-head h3 {{ margin: 0; font-size: 15px; }}
  .code {{ font: 12px ui-monospace, monospace; color: #fbbf24;
    background: #3f2d0b; border: 1px solid #b45309; border-radius: 4px; padding: 1px 6px; }}
  .thumb {{ min-height: 120px; margin: 10px 0; display: flex; align-items: center;
    justify-content: center; background:
      linear-gradient(90deg, rgba(148,163,184,.10) 1px, transparent 1px) 0 0/26px 26px,
      linear-gradient(rgba(148,163,184,.10) 1px, transparent 1px) 0 0/26px 26px, #0e1626;
    border: 1px solid #1e293b; border-radius: 6px; padding: 6px; }}
  .thumbs {{ display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; width: 100%; }}
  .variant {{ display: flex; flex-direction: column; align-items: center; gap: 2px; max-width: 46%; }}
  .variant img {{ max-height: 96px; object-fit: contain; image-rendering: auto; }}
  .vlabel {{ font-size: 10px; color: #64748b; }}
  .no-image {{ color: #475569; }}
  .cover-ok {{ color: #4ade80; }} .cover-bad {{ color: #f87171; }}
  .desc {{ margin: 0 0 10px; color: #cbd5e1; min-height: 44px; }}
  dl {{ margin: 0; display: grid; grid-template-columns: 86px 1fr; gap: 4px 8px; font-size: 12px; }}
  dt {{ color: #64748b; }} dd {{ margin: 0; color: #e2e8f0; }}
  footer {{ padding: 0 32px 30px; color: #64748b; font-size: 12px; }}
</style>
</head>
<body>
<header>
  <h1>SFS 模块图鉴</h1>
  <p>hippo-SFSeditor · 共 {len(counts)} 类模块 · 蓝图坐标 ↔ 截图坐标校准后重截</p>
</header>
<section class="rules"><h2>适应变形编号</h2><ul>{rules_html}</ul></section>
<main>
{chr(10).join(cards)}
</main>
<footer>示例图按 blue-example4/5/6 的 part.p 与截图连通域逐列对应，卡片展示该类<b>全部已截变体</b>（不再只显示一张）。固定造型零件（如发动机、隔热罩、Strut）已逐实例截取；可变尺寸零件（Fuel Tank 94 种、Fairing 50 种、Separator 55 种）按<b>代表图 + 适应变形规则</b>覆盖，不逐尺寸截图——尺寸在「占位」字段列出。梯形油箱已去掉顶部薄油箱；占位按 SFS 0.5 网格上取整；背景每格 = 1 蓝图单位。</footer>
</body>
</html>"""
    HTML.write_text(html, encoding="utf-8")
    print("html", HTML, HTML.stat().st_size // 1024, "KiB", "modules", len(counts))


def main():
    made = build_assets()
    counts, sizes, footprints = collect()
    CATALOG.write_text(json.dumps({
        "version": 4,
        "coordinate_map": {
            "blue-example4": "x_px=104*x-168",
            "blue-example5": "x_px=55.5*x+43.5",
            "small-on-big": "x_px=30.3*x-27",
            "big-on-small": "x_px=46.5*x-189",
        },
        "modules": {
            n: {"footprint": footprints.get(n, [0, 0]),
                "sizes": sorted(sizes.get(n, set())), "sprites": made.get(n, [])}
            for n in counts
        },
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    build_html(counts, sizes, made, footprints)
    print("catalog", CATALOG, "sprites", len(list(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
