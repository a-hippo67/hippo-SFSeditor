from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .semantics import FIELD_MIN_VERSION, PART_MIN_VERSION, compare_versions, walk_fields


class SfsFormatError(ValueError):
    pass


@dataclass
class Diagnostic:
    level: str
    message: str
    path: str = ""


@dataclass
class Document:
    path: Path | None
    data: Any
    kind: str
    version: str = ""
    original_text: str = ""
    dirty: bool = False
    rocket_index: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def clone_data(self) -> Any:
        return copy.deepcopy(self.data)

    def touch(self) -> None:
        self.dirty = True

    @property
    def title(self) -> str:
        if self.path:
            return self.path.name
        return "未命名"


def detect_kind(data: Any, path: Path | None = None) -> str:
    name = path.name.lower() if path else ""
    if name in {"rockets.txt", "rockets.json"} or (
        isinstance(data, list) and data and all(isinstance(x, dict) and "parts" in x for x in data)
    ):
        return "rockets"
    if name == "blueprint.txt" or name.endswith(".bp") or (
        isinstance(data, dict) and isinstance(data.get("parts"), list)
    ):
        return "blueprint"
    if isinstance(data, dict) and any(k in data for k in ("BASE_DATA", "ORBIT_DATA", "TERRAIN_DATA")):
        return "planet"
    if name == "worldsettings.txt" or (isinstance(data, dict) and "solarSystem" in data):
        return "world_settings"
    if name == "branches.txt":
        return "branches"
    if name == "worldstate.txt":
        return "world_state"
    return "json"


def parse_json_text(text: str, source: str = "JSON") -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SfsFormatError(f"{source} 第 {exc.lineno} 行，第 {exc.colno} 列：{exc.msg}") from exc


def load_document(path: Path) -> Document:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = path.read_text(encoding="gb18030")
    data = parse_json_text(text, str(path))
    kind = detect_kind(data, path)
    version_path = path.with_name("Version.txt")
    version = ""
    if version_path.exists():
        version = version_path.read_text(encoding="utf-8-sig").strip().strip('"')
    return Document(path=path, data=data, kind=kind, version=version, original_text=text)


def json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    return value


def serialize_json(data: Any, indent: int = 2) -> str:
    return json.dumps(json_safe(data), ensure_ascii=False, indent=indent, allow_nan=False) + "\n"


def iter_parts(document: Document) -> Iterable[tuple[int | None, int, dict]]:
    if document.kind == "blueprint":
        for index, part in enumerate(document.data.get("parts", [])):
            if isinstance(part, dict):
                yield None, index, part
    elif document.kind == "rockets":
        rockets = document.data if isinstance(document.data, list) else []
        for rocket_index, rocket in enumerate(rockets):
            if not isinstance(rocket, dict):
                continue
            for part_index, part in enumerate(rocket.get("parts", [])):
                if isinstance(part, dict):
                    yield rocket_index, part_index, part


def active_parts(document: Document) -> list[dict]:
    if document.kind == "blueprint":
        return [p for p in document.data.get("parts", []) if isinstance(p, dict)]
    if document.kind == "rockets" and document.rocket_index is not None:
        if 0 <= document.rocket_index < len(document.data):
            rocket = document.data[document.rocket_index]
            return [p for p in rocket.get("parts", []) if isinstance(p, dict)]
    return []


def validate_document(document: Document, minimum_version: str = "1.5") -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    data = document.data
    if document.kind == "blueprint":
        if not isinstance(data, dict) or not isinstance(data.get("parts"), list):
            diagnostics.append(Diagnostic("error", "蓝图顶层必须是对象，且 parts 必须是数组。"))
            return diagnostics
        if not data["parts"]:
            diagnostics.append(Diagnostic("warning", "蓝图没有任何零件。"))
    elif document.kind == "rockets":
        if not isinstance(data, list):
            diagnostics.append(Diagnostic("error", "Rockets.txt 顶层必须是数组。"))
            return diagnostics
        ids: set[int] = set()
        for index, rocket in enumerate(data):
            if not isinstance(rocket, dict):
                diagnostics.append(Diagnostic("error", f"第 {index} 个火箭不是对象。"))
                continue
            branch = rocket.get("branch")
            if branch is not None:
                try:
                    ids.add(int(branch))
                except (TypeError, ValueError):
                    diagnostics.append(Diagnostic("error", f"火箭 {index} 的 branch 不是数字。", "branch"))
            if not isinstance(rocket.get("parts"), list):
                diagnostics.append(Diagnostic("error", f"火箭 {index} 缺少 parts 数组。"))
        if len(ids) != len([r for r in data if isinstance(r, dict) and r.get("branch") is not None]):
            diagnostics.append(Diagnostic("warning", "Rockets.txt 中存在重复 branch；合并世界前必须修正。"))

    required = "1.0"
    unknown_parts: set[str] = set()
    for rocket_index, part_index, part in iter_parts(document):
        name = str(part.get("n", "<未命名>"))
        if name not in PART_MIN_VERSION:
            unknown_parts.add(name)
        else:
            required = max((required, PART_MIN_VERSION[name]), key=_version_sort_key)
        for field_path, _ in walk_fields(part):
            leaf = field_path.rsplit(".", 1)[-1]
            if leaf in FIELD_MIN_VERSION:
                required = max((required, FIELD_MIN_VERSION[leaf]), key=_version_sort_key)
        pos = part.get("p")
        if not isinstance(pos, dict) or not all(is_number(pos.get(k)) for k in ("x", "y")):
            diagnostics.append(Diagnostic("error", f"零件 {part_index} 的 p.x/p.y 必须是数字。", f"parts[{part_index}].p"))
        orientation = part.get("o")
        if isinstance(orientation, dict):
            angle = orientation.get("z")
            # Real 1.5.x saves written by the game contain 360/450/630 degrees.
            # Values outside one turn are legal in practice; only negatives are
            # downgraded to a warning instead of a hard error.
            if is_number(angle) and float(angle) < 0:
                diagnostics.append(Diagnostic("warning", f"零件 {part_index} 旋转为负数；游戏内部按模 360 处理，建议写成 0~360。", f"parts[{part_index}].o.z"))
    if compare_versions(required, minimum_version) > 0:
        diagnostics.append(Diagnostic("warning", f"检测到最高需求版本 {required}，高于设置的最低版本 {minimum_version}。"))
    if unknown_parts:
        diagnostics.append(Diagnostic("info", "未知零件版本：" + "、".join(sorted(unknown_parts))))
    if document.kind == "planet":
        version = data.get("version") if isinstance(data, dict) else None
        if not version:
            diagnostics.append(Diagnostic("warning", "Planet Data 缺少 version；1.5 文件通常需要 \"version\": \"1.5\"。"))
        elif isinstance(version, str) and len(version_key_parts(version)) > 2:
            diagnostics.append(Diagnostic("warning", "Planet Data 的 version 建议只写 1.5 或 1.6，不要写完整补丁号。"))
    return diagnostics


def _version_sort_key(value: str) -> tuple[int, ...]:
    parts = version_key_parts(value)
    return parts + (0,) * (4 - len(parts))


def version_key_parts(value: str) -> tuple[int, ...]:
    result = tuple(int(x) for x in re.findall(r"\d+", value or "")[:4])
    return result or (0,)


def branch_reference_errors(document: Document) -> list[Diagnostic]:
    if document.kind != "rockets" or document.path is None:
        return []
    branches_path = document.path.with_name("Branches.txt")
    if not branches_path.exists():
        return [Diagnostic("warning", "同目录没有 Branches.txt，无法核对火箭分支引用。")]
    try:
        branches = parse_json_text(branches_path.read_text(encoding="utf-8-sig"), str(branches_path))
    except (OSError, SfsFormatError) as exc:
        return [Diagnostic("error", f"Branches.txt 无法读取：{exc}")]
    if not isinstance(branches, dict):
        return [Diagnostic("error", "Branches.txt 顶层必须是对象。")]
    missing = []
    for index, rocket in enumerate(document.data if isinstance(document.data, list) else []):
        if not isinstance(rocket, dict):
            continue
        branch = rocket.get("branch")
        if branch is not None and str(branch) not in branches:
            missing.append(f"火箭 {index} -> branch {branch}")
    if missing:
        return [Diagnostic("error", "Branches.txt 缺少引用：" + "；".join(missing))]
    return []


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def set_path(data: Any, path: str, value: Any) -> None:
    """Set a semantic dotted path such as parts[0].N.fuel_percent."""
    tokens = re.findall(r"[^.\[\]]+|\[\d+\]", path)
    if not tokens:
        raise SfsFormatError("空字段路径")
    current = data
    for token in tokens[:-1]:
        if token.startswith("["):
            current = current[int(token[1:-1])]
        else:
            current = current[token]
    last = tokens[-1]
    if last.startswith("["):
        current[int(last[1:-1])] = value
    else:
        current[last] = value


def get_path(data: Any, path: str, default: Any = None) -> Any:
    try:
        current = data
        for token in re.findall(r"[^.\[\]]+|\[\d+\]", path):
            current = current[int(token[1:-1])] if token.startswith("[") else current[token]
        return current
    except (KeyError, IndexError, TypeError):
        return default


def part_template(name: str = "Fuel Tank") -> dict:
    part: dict[str, Any] = {
        "n": name,
        "p": {"x": 0.0, "y": 0.0},
        "o": {"x": 1.0, "y": 1.0, "z": 0.0},
        "t": "-Infinity",
        "f": 0,
    }
    if name == "Fuel Tank":
        part["N"] = {"width_original": 2.0, "width_a": 2.0, "width_b": 2.0, "height": 1.0, "fuel_percent": 1.0}
        part["T"] = {"color_tex": "_", "shape_tex": "_"}
    elif name.startswith("Engine"):
        part["B"] = {"engine_on": False, "heat_on__for_creative_use": True}
    elif name == "Parachute":
        part["N"] = {"deploy_state": 0.0, "animation_state": 0.0}
    return part


def required_version(document: Document) -> tuple[str, list[str]]:
    required = "1.0"
    unknown: set[str] = set()
    for _, _, part in iter_parts(document):
        name = str(part.get("n", "<未命名>"))
        if name in PART_MIN_VERSION:
            required = max((required, PART_MIN_VERSION[name]), key=_version_sort_key)
        else:
            unknown.add(name)
        for path, _ in walk_fields(part):
            leaf = path.rsplit(".", 1)[-1]
            if leaf in FIELD_MIN_VERSION:
                required = max((required, FIELD_MIN_VERSION[leaf]), key=_version_sort_key)
    return required, sorted(unknown)
