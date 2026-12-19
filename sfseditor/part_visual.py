"""Visual interpretation of SFS part records.

The game has no public sprite schema. These rules map the documented part names
and N/T/B fields to a recognizable schematic. Mod definitions can override any
part by name with {kind, width_field, height_field, fill, stroke, accent}.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .sprite_index import is_notched, pick_sprite


@dataclass(frozen=True)
class PartVisual:
    kind: str
    width: float
    height: float
    fill: str
    stroke: str
    accent: str
    fuel: float | None = None
    flame: bool = False
    fragment: str = ""
    custom: bool = False
    sprite: str = ""
    membrane: float = 0.0
    notched: bool = False


COLOR_TEX: dict[str, str] = {
    # Real 1.5.x blueprints use "_" for the stock white/silver finish.
    "_": "#e8edf3",
    "": "#e8edf3",
    "Color_White": "#e2e8f0",
    "Color_Gray": "#94a3b8",
    "Color_Black": "#334155",
    "Color_Orange": "#f97316",
    "Metal": "#cbd5e1",
    "Metal_2": "#a8b3c4",
    "Metal_3": "#7f8da3",
    "Metal_4": "#5b677a",
    "Nozzle_2": "#94a3b8",
    "Nozzle_3": "#64748b",
    "Array": "#2563eb",
    "Strut_Gray": "#94a3b8",
    "Strut_Gray_2": "#64748b",
    "SV_S1_USA": "#dbe4f0",
    "SV_S1_Flag": "#dbe4f0",
    "SV_S2": "#e2e8f0",
    "SV_S3": "#e2e8f0",
    "Gold_Foil": "#d4a72c",
    "R": "#b91c1c",
    "USA": "#dbe4f0",
    "Arrows": "#22d3ee",
}

KIND_BY_NAME: dict[str, str] = {
    "Fuel Tank": "tank",
    "Capsule": "capsule",
    "CapsuleNew": "capsule",
    "Probe": "probe",
    "Big Probe": "probe",
    "Strut": "strut",
    "Side Fuselage": "strut",
    "Separator": "separator",
    "Side Separator": "separator",
    "Fairing": "fairing",
    "Fairing Cone": "fairing",
    "Heat Shield": "heatshield",
    "Heat Shield Hollow": "heatshield",
    "Cone": "cone",
    "Cone Side": "cone",
    "Parachute": "parachute",
    "Parachute Side": "parachute",
    "Docking Port": "docking",
    "Landing Leg": "leg",
    "Landing Leg Big": "leg",
    "Wheel Big": "wheel",
    "Wheel Medium": "wheel",
    "Solar Array 2": "array",
    "Solar Array 3": "array",
    "Base": "docking",
    "Base Small": "docking",
    "Placeholder ION": "engine",
    "RCS": "rcs",
}


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _texture_fill(part: dict, fallback: str) -> str:
    textures = part.get("T")
    name = textures.get("color_tex") if isinstance(textures, dict) else None
    if isinstance(name, str) and name in COLOR_TEX:
        return COLOR_TEX[name]
    if isinstance(name, str) and name.startswith("Color_"):
        return COLOR_TEX.get(name, fallback)
    return fallback


def visual_for(part: dict, custom_shapes: dict[str, dict] | None = None) -> PartVisual:
    name = str(part.get("n", "Part"))
    params = part.get("N") if isinstance(part.get("N"), dict) else {}
    orientation = part.get("o") if isinstance(part.get("o"), dict) else {}
    switches = part.get("B") if isinstance(part.get("B"), dict) else {}
    textures = part.get("T") if isinstance(part.get("T"), dict) else {}

    custom = (custom_shapes or {}).get(name)
    if custom:
        width_field = str(custom.get("width_field", "width_original"))
        height_field = str(custom.get("height_field", "height"))
        width = _number(params.get(width_field), _number(custom.get("width"), 1.0))
        height = _number(params.get(height_field), _number(custom.get("height"), 1.0))
        return PartVisual(
            str(custom.get("kind", "generic")), max(0.25, width), max(0.25, height),
            str(custom.get("fill", "#8b5cf6")), str(custom.get("stroke", "#0b1220")),
            str(custom.get("accent", "#f8fafc")), custom=True,
        )

    kind = KIND_BY_NAME.get(name, "engine" if name.startswith("Engine") else "generic")
    sx = abs(_number(orientation.get("x"), 1.0)) or 1.0
    sy = abs(_number(orientation.get("y"), 1.0)) or 1.0
    fuel = None
    # Flame follows engine_on only. The 1.5.x double-underscore
    # heat_on__for_creative_use switch is a creative heat flag, not ignition.
    flame = bool(switches.get("engine_on")) if name.startswith("Engine") or name == "Placeholder ION" else False
    fragment = str(textures.get("fragment") or "")

    if kind == "tank":
        width = _number(params.get("width_original"), 2.0)
        height = _number(params.get("height"), 1.0)
        fuel = _number(params.get("fuel_percent"), 1.0)
        fill = _texture_fill(part, "#3b82f6")
        accent = "#fbbf24"
    elif kind == "strut":
        width = _number(params.get("size"), sx * 2.0)
        height = 0.35
        fill = "#94a3b8"
        accent = "#e2e8f0"
    elif kind == "engine":
        width = max(0.6, sx * 1.4)
        height = max(0.8, sy * 1.6)
        fill = "#f59e0b"
        accent = "#fde68a"
    elif kind in {"cone", "fairing"}:
        width = max(0.6, _number(params.get("width_original"), _number(params.get("width"), 2.0)))
        height = max(0.8, _number(params.get("height"), sx * 1.2))
        fill = _texture_fill(part, "#cbd5e1")
        accent = "#64748b"
    elif kind == "array":
        width = max(1.0, _number(params.get("width"), sx * 2.0))
        height = max(0.6, _number(params.get("height"), sy * 1.2))
        fill = "#1e3a8a"
        accent = "#60a5fa"
    elif kind == "heatshield":
        width = max(1.0, _number(params.get("width_original"), _number(params.get("width"), 2.0)))
        height = 0.55
        fill = "#78716c"
        accent = "#d6d3d1"
    elif kind == "separator":
        width = max(1.0, _number(params.get("width"), _number(params.get("width_original"), sx * 2.0)))
        height = max(0.2, _number(params.get("height"), 0.4))
        fill = "#64748b"
        accent = "#22d3ee"
    elif kind == "parachute":
        width, height = max(1.0, sx * 2.0), max(0.6, sy * 1.2)
        fill = "#ef4444"
        accent = "#fecaca"
    elif kind == "capsule":
        width, height = max(0.8, sx * 1.2), max(1.0, sy * 1.4)
        fill = "#e2e8f0"
        accent = "#38bdf8"
    elif kind == "probe":
        width, height = max(0.7, sx * 1.1), max(0.5, sy * 0.8)
        fill = "#dbe4f0"
        accent = "#38bdf8"
    elif kind == "docking":
        width, height = max(0.6, sx * 0.9), max(0.4, sy * 0.6)
        fill = "#94a3b8"
        accent = "#f8fafc"
    elif kind == "leg":
        width, height = max(0.5, sx * 1.0), max(0.8, sy * 1.2)
        fill = "#94a3b8"
        accent = "#e2e8f0"
    elif kind == "wheel":
        width, height = max(0.5, sx * 0.8), max(0.5, sy * 0.8)
        fill = "#334155"
        accent = "#94a3b8"
    elif kind == "rcs":
        width, height = max(0.35, sx * 0.5), max(0.35, sy * 0.5)
        fill = "#94a3b8"
        accent = "#fbbf24"
    else:
        width, height = max(0.5, sx), max(0.5, sy)
        fill = "#8b5cf6"
        accent = "#e9d5ff"
    sprite = pick_sprite(kind, part)
    if not sprite:
        if kind == "tank":
            base = _number(params.get("width_original"), 2.0)
            bucket = 1 if base <= 1.2 else 2 if base <= 2.2 else 3 if base <= 3.2 else 4 if base <= 5 else 8
            top = params.get("width_a", base)
            bottom = params.get("width_b", base)
            tapered = abs(_number(top, base) - _number(bottom, base)) > 0.05
            sprite = f"tank_{'taper' if tapered else 'cyl'}_{bucket}"
        elif kind in {"fairing", "cone"}:
            sprite = "fairing_notch" if name in {"Fairing", "Fairing Cone"} else "fairing_plain"
        elif kind == "separator":
            sprite = "separator"
        elif kind == "heatshield":
            sprite = "heatshield"
    membrane = 0.0
    if kind == "separator":
        membrane = max(0.0, min(1.0, _number(params.get("force_percent"), 0.5)))
    return PartVisual(kind, width, height, fill, "#0b1220", accent, fuel, flame, fragment, False, sprite, membrane, is_notched(sprite))


def stage_color(stage_id: Any) -> str:
    palette = ["#f59e0b", "#22d3ee", "#a78bfa", "#4ade80", "#f472b6"]
    try:
        return palette[abs(int(stage_id)) % len(palette)]
    except (TypeError, ValueError):
        return palette[0]
