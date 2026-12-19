"""渲染 blue-example3/4/5/6 并与游戏标准截图并排对照。

用法：
  python tools/render_compare.py
输出：
  data/render_compare/<name>.png      离屏渲染图
  data/render_compare/index.html      对照页面（渲染图 + 标准截图 + 命中表）
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SFSEDITOR_APP_DIR", str(ROOT))

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from sfseditor.catalog_sprite import app_dir
from sfseditor.render_compare import (
    REFERENCE, blueprint_path, place_parts, render_png, summary,
)

# resource/standard 中的归档截图名（不再依赖系统截图目录的中文原始名）。
ARCHIVED_SHOTS = {
    "blue-example3": "blue-example3.png",
    "blue-example4": "blue-example4.png",
    "blue-example5": "blue-example5.png",
    "blue-example6_big-on-small": "blue-example6_tanks.png",
    "blue-example6_small-on-big": "blue-example6_tanks.png",
    "blue-example6_fairings": "blue-example6_fairings.png",
    "blue-example6_connector": "blue-example6_connector.png",
}

GAMES = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1")
# 标准截图优先从随项目归档的 resource/standard 读；系统截图目录只是兜底，
# 用户清空截图后仍能重渲染。
SHOTS = ROOT / "resource" / "standard" / "screenshots"
if not SHOTS.exists():
    SHOTS = Path(r"C:/Users/29328/Pictures/Screenshots")
OUT = ROOT / "data" / "render_compare"


def uri(path: Path) -> str:
    if not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def main() -> None:
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Microsoft YaHei UI", 9))
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in REFERENCE:
        bp = blueprint_path(name, GAMES)
        if not bp.exists():
            print("skip", name, "(no blueprint)")
            continue
        data = json.loads(bp.read_text(encoding="utf-8-sig"))
        parts = data.get("parts", [])
        placed = place_parts(parts)
        png = render_png(parts, OUT / f"{name}.png")
        s = summary(name, placed)
        shot_name = ARCHIVED_SHOTS.get(name, REFERENCE[name]["screenshot"])
        ref = SHOTS / shot_name
        if not ref.exists():
            ref = Path(r"C:/Users/29328/Pictures/Screenshots") / REFERENCE[name]["screenshot"]
        miss = "、".join(s["missing_sprite"]) if s["missing_sprite"] else "无"
        miss_html = f'<span class="ok">全部命中</span>' if not s["missing_sprite"] else f'<span class="bad">{miss}</span>'
        rows.append(f"""<section>
  <h2>{name} <small>{REFERENCE[name]['note']}</small></h2>
  <p>零件 {s['parts']} · 有真实贴图 {s['with_sprite']} · 无贴图模块：{miss_html}</p>
  <div class="grid">
    <figure><figcaption>编辑器渲染（离屏，真实贴图 + 蓝图坐标）</figcaption>
      <img src="{uri(png)}"></figure>
    <figure><figcaption>游戏标准截图</figcaption>
      <img src="{uri(ref)}" onerror="this.style.display='none'"></figure>
  </div>
</section>""")
        print(name, s["with_sprite"], "/", s["parts"], "missing:", s["missing_sprite"])

    html = f"""<!doctype html><meta charset="utf-8">
<title>SFS 蓝图渲染比对</title>
<style>
body{{background:#0b1220;color:#dbe4f0;font:14px 'Microsoft YaHei UI',sans-serif;margin:24px}}
h1{{font-size:22px;margin:0 0 8px}} h2{{font-size:17px;margin:28px 0 8px;color:#7dd3fc}}
small{{color:#64748b;font-weight:400}}
section{{border-top:1px solid #1e293b;padding-top:8px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
figure{{margin:0}} figcaption{{color:#94a3b8;font-size:12px;margin-bottom:6px}}
img{{max-width:100%;border:1px solid #1e293b;border-radius:6px;background:#111c33}}
.ok{{color:#4ade80}} .bad{{color:#f87171}}
p{{color:#94a3b8}}
</style>
<h1>SFS 蓝图渲染 vs 标准截图</h1>
<p>渲染使用与 GUI、图鉴相同的 catalog2 真实贴图；坐标为蓝图 p.x/p.y（y 向上），0.5 单位网格。</p>
{''.join(rows)}
"""
    (OUT / "index.html").write_text(html, encoding="utf-8")
    print("wrote", OUT / "index.html")


if __name__ == "__main__":
    main()
