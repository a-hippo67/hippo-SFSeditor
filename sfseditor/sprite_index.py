"""Lookup extracted part sprites by blueprint field values.

assets/sprites/manifest.json is produced by tools/extract_sheet.py from the
blue-example4/5/6 reference sheets. Missing manifest means the old procedural
sprite names are used instead.
"""
from __future__ import annotations

import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

_ENTRIES: list[dict[str, Any]] = []


@lru_cache(maxsize=1)
def entries() -> list[dict[str, Any]]:
    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        roots.append(Path(getattr(sys, "_MEIPASS", ".")))
    roots.append(Path(os.environ.get("SFSEDITOR_APP_DIR", Path(__file__).resolve().parents[1])))
    global _ENTRIES
    for root in roots:
        path = root / "assets" / "sprites" / "manifest.json"
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                _ENTRIES = data.get("sprites", [])
            except (ValueError, OSError):
                _ENTRIES = []
            break
    return _ENTRIES


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _named(prefix: str) -> list[dict[str, Any]]:
    return [item for item in entries() if item["name"].startswith(prefix)]


def _closest(candidates: list[dict[str, Any]], score) -> str:
    if not candidates:
        return ""
    return min(candidates, key=score)["name"]


def pick_sprite(kind: str, part: dict[str, Any]) -> str:
    params = part.get("N") if isinstance(part.get("N"), dict) else {}
    name = str(part.get("n", ""))
    items = entries()
    if not items:
        return ""

    if kind == "tank":
        base = _num(params.get("width_original"), 2.0)
        top = _num(params.get("width_a"), base)
        bottom = _num(params.get("width_b"), base)
        height = _num(params.get("height"), 1.0)
        tapered = abs(top - bottom) > 0.05
        wanted = {"taper", "cone"} if tapered else {"cylinder"}
        candidates = [item for item in items if item.get("kind") in wanted]
        candidates += [item for item in _named("fuel_tank_")]
        return _closest(candidates, lambda item: (
            abs(_num(item.get("top"), base) - top) * 2.5
            + abs(_num(item.get("bottom"), base) - bottom) * 2.5
            + abs(_num(item.get("h"), height) - height) * 1.0
            + abs(max(_num(item.get("top")), _num(item.get("bottom"))) - base) * 0.5
        ))

    if kind in {"fairing", "cone"}:
        is_fairing = name.startswith("Fairing")
        width = _num(params.get("width_original"), _num(params.get("width"), _num(params.get("size"), 2.0)))
        height = _num(params.get("height"), 2.0)
        if is_fairing:
            candidates = [item for item in items if str(item.get("kind", "")).startswith("fairing_")]
            return _closest(candidates, lambda item: (
                abs(_num(item.get("w")) - width) * 2.0
                + abs(_num(item.get("h")) - height) * 1.5
                + (0 if item.get("notched") else 0.8)
            ))
        candidates = [item for item in items if item.get("kind") == "cone"]
        candidates += _named("cone_")
        return _closest(candidates, lambda item: (
            abs(_num(item.get("w")) - width) * 2.0 + abs(_num(item.get("h")) - height)
        ))

    if kind == "heatshield":
        width = _num(params.get("width_original"), _num(params.get("width"), 2.0))
        candidates = _named("heat_shield_") + [item for item in items if item.get("kind") == "shield"]
        return _closest(candidates, lambda item: abs(_num(item.get("w"), width) - width))

    slug = "".join(char if char.isalnum() else "_" for char in name.lower()).strip("_")
    exact = [item for item in items if item["name"] == slug or item["name"].endswith("_" + slug)]
    if exact:
        return exact[0]["name"]

    prefixes: dict[str, tuple[str, ...]] = {
        "engine": ("engine_",), "strut": ("strut_",), "wheel": ("wheel_",),
        "leg": ("landing_",), "docking": ("docking_", "base_"),
        "rcs": ("rcs_",), "probe": ("probe",), "capsule": ("capsule",),
        "parachute": ("parachute",), "separator": ("side_separator",),
        "array": ("solar_",),
    }
    for prefix in prefixes.get(kind, ()):
        found = _named(prefix)
        if found:
            return found[0]["name"]
    return ""


def is_notched(sprite: str) -> bool:
    for item in entries():
        if item["name"] == sprite:
            return bool(item.get("notched"))
    return False
