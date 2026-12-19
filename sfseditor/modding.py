"""Read-only mod discovery plus editor-side custom shape definitions.

The game's .pack files are Unity AssetBundles, not editable JSON. This module
never claims to modify them. It scans installed mod folders for inventory and
loads small JSON files from data/mods/ that describe how custom part names
should be rendered and which variables the editor should surface.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ModReport:
    part_packs: list[str] = field(default_factory=list)
    texture_packs: list[str] = field(default_factory=list)
    solar_systems: list[str] = field(default_factory=list)
    code_mods: list[str] = field(default_factory=list)
    reference_sources: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"零件包：{len(self.part_packs)}",
            f"贴图包：{len(self.texture_packs)}",
            f"自定义太阳系：{len(self.solar_systems)}",
            f"代码 Mod：{len(self.code_mods)}",
        ]
        for label, values in (
            ("零件包", self.part_packs),
            ("贴图包", self.texture_packs),
            ("太阳系", self.solar_systems),
            ("代码 Mod", self.code_mods),
        ):
            if values:
                lines.append(f"{label}: " + "、".join(values[:20]))
        if self.reference_sources:
            lines.append("已收录参考资料：")
            lines.extend("  " + item for item in self.reference_sources[:12])
        for warning in self.warnings:
            lines.append(f"提示：{warning}")
        return "\n".join(lines)


def _mods_root(game_directory: str | Path | None) -> Path | None:
    if not game_directory:
        return None
    root = Path(game_directory)
    candidates = [
        root / "Mods",
        root / "Spaceflight Simulator Game" / "Mods",
        root / "Spaceflight Simulator_Data" / "Mods",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def scan_game_mods(game_directory: str | Path | None) -> ModReport:
    report = ModReport()
    mods = _mods_root(game_directory)
    if mods is None:
        report.warnings.append("未找到 Mods 目录；绑定游戏主目录后可扫描。")
        return report
    assets = mods / "Custom Assets"
    if not assets.is_dir():
        assets = mods / "Custom_Assets"
    parts_dir = assets / "Parts" if assets.is_dir() else None
    textures_dir = assets / "Texture Packs" if assets.is_dir() else None
    solar_dir = mods / "Custom Solar Systems"
    if parts_dir and parts_dir.is_dir():
        report.part_packs = sorted(p.name for p in parts_dir.rglob("*.pack"))
    if textures_dir and textures_dir.is_dir():
        report.texture_packs = sorted(p.name for p in textures_dir.iterdir() if p.is_dir())
    if solar_dir.is_dir():
        report.solar_systems = sorted(p.name for p in solar_dir.iterdir() if p.is_dir())
    report.code_mods = sorted(p.name for p in mods.rglob("*.dll"))
    report.warnings.append(".pack 是 Unity AssetBundle；本工具只登记，不改写其中的零件定义。")
    return report


def scan_reference_sources(app_dir: str | Path | None) -> ModReport:
    """Inventory the bundled research资料 in resource/mods_sources.

    Nothing there is executed or written; it only informs the editor's docs.
    """
    report = ModReport()
    root = (Path(app_dir) / "resource" / "mods_sources") if app_dir else None
    if root is None or not root.is_dir():
        return report
    known = {
        "Part-Text-Mod-SFS-main": "零件 JSON 字段编辑 / 非 90° 镜像修正（C# 源码）",
        "SFS-SystemMaker-main": "自定义太阳系 heightmap / 基础文件生成（Python）",
        "SFS system editor": "完整 Vanilla 行星数据预设",
        "Orbit Editor V1.0": "轨道 sma/ecc/arg/phase 实时编辑（依赖 UITools）",
    }
    for folder in root.iterdir():
        if folder.is_dir():
            report.reference_sources.append(f"{folder.name}：{known.get(folder.name, '参考资料')}")
    if (root / "UITools.dll").exists():
        report.reference_sources.append("UITools.dll：Orbit Editor 的 UI 框架依赖")
    if (root / "orbit editor.txt").exists():
        report.reference_sources.append("orbit editor.txt：轨道编辑器说明原文")
    return report


# 首次进入模组编辑时写入的默认示例（冻结态也能生成，不依赖外部 data 模板）
EXAMPLE_CUSTOM_PARTS: dict[str, Any] = {
    "_说明": "自定义零件外观定义。kind 可选 tank/capsule/probe/strut/separator/fairing/heatshield/cone/parachute/docking/leg/wheel/rcs/engine/generic；width_field/height_field 指向蓝图 N 字段。保存后立即用于画布。",
    "parts": {
        "Hippo Cargo Tank": {
            "kind": "tank", "width_field": "width_original", "height_field": "height",
            "width": 3.0, "height": 2.0, "fill": "#38bdf8", "stroke": "#0b1220", "accent": "#fbbf24",
        },
        "Hippo Ion Drive": {
            "kind": "engine", "width_field": "size", "height_field": "height",
            "width": 1.0, "height": 2.0, "fill": "#a78bfa", "stroke": "#0b1220", "accent": "#e9d5ff",
        },
        "Hippo Docking Ring": {
            "kind": "docking", "width_field": "width", "height_field": "height",
            "width": 1.5, "height": 0.5, "fill": "#94a3b8", "stroke": "#0b1220", "accent": "#f8fafc",
        },
    },
}


def ensure_custom_parts(data_dir: Path) -> Path:
    """保证 data/mods/custom_parts.json 存在且含示例，返回路径。"""
    folder = data_dir / "mods"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "custom_parts.json"
    if not path.exists():
        path.write_text(json.dumps(EXAMPLE_CUSTOM_PARTS, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict) or not payload.get("parts"):
            raise ValueError("empty")
    except (OSError, ValueError):
        path.write_text(json.dumps(EXAMPLE_CUSTOM_PARTS, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_custom_shapes(data_dir: Path) -> dict[str, dict]:
    """Merge data/mods/*.json: {"parts": {"PartName": {kind, width_field, ...}}}."""
    shapes: dict[str, dict] = {}
    folder = data_dir / "mods"
    if not folder.is_dir():
        return shapes
    for path in sorted(folder.glob("*.json")):
        try:
            payload: Any = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        parts = payload.get("parts") if isinstance(payload, dict) else None
        if not isinstance(parts, dict):
            continue
        for name, definition in parts.items():
            if isinstance(name, str) and isinstance(definition, dict):
                shapes[name] = dict(definition)
    return shapes
