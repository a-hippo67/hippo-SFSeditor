from __future__ import annotations

import copy
import json
import shlex
from dataclasses import dataclass
from typing import Any, Callable

from .core import Document, SfsFormatError, active_parts, get_path, parse_json_text, part_template, set_path


@dataclass
class CommandResult:
    message: str
    changed: bool = False


def parse_value(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text.strip('"\'')


def _parts_container(document: Document) -> list:
    if document.kind == "blueprint":
        return document.data.setdefault("parts", [])
    if document.kind == "rockets" and document.data:
        index = document.rocket_index if document.rocket_index is not None else 0
        if 0 <= index < len(document.data) and isinstance(document.data[index], dict):
            return document.data[index].setdefault("parts", [])
    raise SfsFormatError("当前文档没有可编辑的零件数组。")


def _selected_indices(document: Document) -> list[int]:
    raw = document.metadata.get("selected_parts", [])
    return [int(i) for i in raw if isinstance(i, int) or str(i).isdigit()]


def _part_count(document: Document) -> int:
    try:
        return len(_parts_container(document))
    except SfsFormatError:
        return len(active_parts(document))


def _stage_list(document: Document) -> list:
    if document.kind == "blueprint":
        stages = document.data.get("stages")
    elif document.kind == "rockets" and document.data:
        index = document.rocket_index if document.rocket_index is not None else 0
        rocket = document.data[index] if 0 <= index < len(document.data) else {}
        stages = rocket.get("stages") if isinstance(rocket, dict) else None
    else:
        stages = None
    return stages if isinstance(stages, list) else []


def _joint_list(document: Document) -> list:
    if document.kind != "rockets" or not document.data:
        return []
    index = document.rocket_index if document.rocket_index is not None else 0
    rocket = document.data[index] if 0 <= index < len(document.data) else {}
    joints = rocket.get("joints") if isinstance(rocket, dict) else None
    return joints if isinstance(joints, list) else []


def remap_part_references(document: Document, mapping: dict[int, int], drop_invalid: bool = False) -> None:
    """Keep stages[].partIndexes and joints a/b pointing at the right parts."""
    for stage in _stage_list(document):
        if not isinstance(stage, dict) or not isinstance(stage.get("partIndexes"), list):
            continue
        updated = []
        for old in stage["partIndexes"]:
            new = mapping.get(int(old)) if isinstance(old, (int, float, str)) and str(old).lstrip("-").isdigit() else None
            if new is not None and new >= 0:
                updated.append(new)
            elif not drop_invalid:
                updated.append(old)
        stage["partIndexes"] = updated
    joints = _joint_list(document)
    if not joints:
        return
    kept = []
    for joint in joints:
        if not isinstance(joint, dict):
            kept.append(joint)
            continue
        endpoints = {}
        valid = True
        for side in ("a", "b"):
            old = joint.get(side)
            new = mapping.get(int(old)) if isinstance(old, (int, float, str)) and str(old).lstrip("-").isdigit() else None
            if new is None or new < 0:
                valid = False
                break
            endpoints[side] = new
        if valid:
            updated = dict(joint)
            updated.update(endpoints)
            kept.append(updated)
        elif not drop_invalid:
            kept.append(joint)
    joints[:] = kept


def _identity_mapping(count: int) -> dict[int, int]:
    return {i: i for i in range(count)}


def clean_link_groups(document: Document) -> list[list[int]]:
    count = _part_count(document)
    groups = []
    for raw in document.metadata.get("link_groups", []):
        group = sorted({int(i) for i in raw if str(i).isdigit() and 0 <= int(i) < count})
        if len(group) >= 2 and group not in groups:
            groups.append(group)
    document.metadata["link_groups"] = groups
    return groups


def linked_indices(document: Document, indices: list[int]) -> list[int]:
    result = set(indices)
    for group in clean_link_groups(document):
        if result.intersection(group):
            result.update(group)
    return sorted(i for i in result if 0 <= i < _part_count(document))


def copy_region(document: Document, count: int, dx: float, dy: float, link: bool = False) -> tuple[list[int], int]:
    if count < 1:
        raise SfsFormatError("复制次数必须大于 0。")
    selected = linked_indices(document, _selected_indices(document))
    if not selected:
        raise SfsFormatError("先选中要复制的零件。")
    container = _parts_container(document)
    source = {index: copy.deepcopy(container[index]) for index in selected}
    new_indices: list[int] = []
    joints = None
    if document.kind == "rockets" and document.data:
        index = document.rocket_index if document.rocket_index is not None else 0
        rocket = document.data[index]
        joints = rocket.setdefault("joints", [])
        source_joints = [copy.deepcopy(joint) for joint in joints if isinstance(joint, dict) and joint.get("a") in source and joint.get("b") in source]
    for iteration in range(1, count + 1):
        mapping: dict[int, int] = {}
        for old_index in selected:
            part = copy.deepcopy(source[old_index])
            pos = part.setdefault("p", {})
            pos["x"] = float(pos.get("x", 0)) + dx * iteration
            pos["y"] = float(pos.get("y", 0)) + dy * iteration
            mapping[old_index] = len(container)
            container.append(part)
            new_indices.append(mapping[old_index])
        if joints is not None:
            for joint in source_joints:
                copied = copy.deepcopy(joint)
                copied["a"] = mapping[int(joint["a"])]
                copied["b"] = mapping[int(joint["b"])]
                joints.append(copied)
    if link:
        # One selection = one dynamic tree. All source parts and all copies must
        # stay in a single group, otherwise editing one copy leaves others stale.
        source_set = set(selected)
        groups = [group for group in clean_link_groups(document) if not source_set.intersection(group)]
        groups.append(sorted(source_set.union(new_indices)))
        document.metadata["link_groups"] = groups
    if not document.metadata.get("selection_locked", False):
        document.metadata["selected_parts"] = new_indices
    document.touch()
    return new_indices, len(source_joints) if joints is not None else 0


def execute_command(document: Document, command_line: str) -> CommandResult:
    tokens = shlex.split(command_line, posix=False)
    if not tokens:
        return CommandResult("空命令", False)
    command = tokens[0].lower()
    args = tokens[1:]
    parts = active_parts(document)
    selected = [i for i in _selected_indices(document) if 0 <= i < len(parts)] or list(range(len(parts)))
    selected = linked_indices(document, selected)

    if command in {"help", "?"}:
        return CommandResult("命令：add, delete, duplicate, copyn, link, unlink, move, rotate, set, replace, fuel, align, sort, normalize, select", False)
    if command == "select":
        if document.metadata.get("selection_locked", False):
            return CommandResult("选择已锁定；先解除锁定再重新选择。", False)
        if not args:
            return CommandResult("; ".join(f"{i}:{p.get('n', '?')}" for i, p in enumerate(parts)), False)
        query = " ".join(args).lower()
        matches = [i for i, p in enumerate(parts) if query in str(p.get("n", "")).lower()]
        document.metadata["selected_parts"] = matches
        return CommandResult(f"选中 {len(matches)} 个零件", False)
    if command == "add":
        if document.kind not in {"blueprint", "rockets"}:
            raise SfsFormatError("只有蓝图和火箭快照可以添加零件。")
        name = " ".join(args) if args else "Fuel Tank"
        container = _parts_container(document)
        part = part_template(name)
        if parts:
            source = parts[int(document.metadata.get("active_part", 0)) % len(parts)]
            part["p"] = copy.deepcopy(source.get("p", {"x": 0.0, "y": 0.0}))
            part["p"]["x"] = float(part["p"].get("x", 0)) + 2.0
        container.append(part)
        document.touch()
        if not document.metadata.get("selection_locked", False):
            document.metadata["selected_parts"] = [len(container) - 1]
        return CommandResult(f"已添加 {name}", True)
    if command in {"delete", "remove"}:
        container = _parts_container(document)
        removed = sorted(set(index for index in selected if 0 <= index < len(container)))
        mapping = {
            index: index - sum(1 for r in removed if r < index)
            for index in range(len(container))
            if index not in removed
        }
        for index in reversed(removed):
            container.pop(index)
        remap_part_references(document, mapping, drop_invalid=True)
        document.touch()
        document.metadata["selected_parts"] = []
        clean_link_groups(document)
        return CommandResult(f"已删除 {len(selected)} 个零件", True)
    if command == "duplicate":
        container = _parts_container(document)
        copies = []
        for index in selected:
            part = copy.deepcopy(container[index])
            part["p"]["x"] = float(part.get("p", {}).get("x", 0)) + 1.0
            copies.append(part)
        container.extend(copies)
        document.touch()
        if not document.metadata.get("selection_locked", False):
            document.metadata["selected_parts"] = list(range(len(container) - len(copies), len(container)))
        clean_link_groups(document)
        return CommandResult(f"已复制 {len(copies)} 个零件", True)
    if command in {"copyn", "copyregion"}:
        if len(args) < 3:
            raise SfsFormatError("用法：copyn <次数> <dx> <dy> [link]")
        count = int(args[0])
        dx, dy = float(args[1]), float(args[2])
        link = len(args) > 3 and args[3].lower() in {"link", "true", "1", "关联"}
        new_indices, joint_count = copy_region(document, count, dx, dy, link)
        suffix = f"，复制 {joint_count} 个内部连接" if joint_count else ""
        return CommandResult(f"已复制 {len(new_indices)} 个零件{suffix}" + ("，并建立动态关联" if link else ""), True)
    if command == "link":
        groups = clean_link_groups(document)
        selected_set = set(selected)
        merged = sorted(selected_set.union(*(set(group) for group in groups if selected_set.intersection(group))))
        groups = [group for group in groups if not selected_set.intersection(group)]
        if len(merged) >= 2:
            groups.append(merged)
        document.metadata["link_groups"] = groups
        return CommandResult(f"动态关联 {len(merged)} 个零件", False)
    if command == "unlink":
        groups = clean_link_groups(document)
        selected_set = set(selected)
        document.metadata["link_groups"] = [group for group in groups if not selected_set.intersection(group)]
        return CommandResult(f"已解除 {len(selected_set)} 个零件的动态关联", False)
    if command in {"move", "mv"}:
        if len(args) != 2:
            raise SfsFormatError("用法：move <dx> <dy>")
        dx, dy = float(args[0]), float(args[1])
        for index in selected:
            pos = parts[index].setdefault("p", {})
            pos["x"] = float(pos.get("x", 0)) + dx
            pos["y"] = float(pos.get("y", 0)) + dy
        document.touch()
        return CommandResult(f"已移动 {len(selected)} 个零件", True)
    if command == "rotate":
        if len(args) != 1:
            raise SfsFormatError("用法：rotate <角度>，例如 rotate 90")
        angle = float(args[0]) % 360
        for index in selected:
            orientation = parts[index].setdefault("o", {})
            orientation["z"] = (float(orientation.get("z", 0)) + angle) % 360
        document.touch()
        return CommandResult(f"已旋转 {len(selected)} 个零件", True)
    if command == "set":
        if len(args) < 2:
            raise SfsFormatError("用法：set <字段路径> <JSON值>；字段路径如 N.fuel_percent 或 o.z")
        path = args[0]
        value = parse_value(" ".join(args[1:]))
        for index in selected:
            target = parts[index]
            # Convenience: allow N.foo without repeating the part prefix.
            set_path(target, path, value)
        document.touch()
        return CommandResult(f"已设置 {len(selected)} 个零件的 {path}", True)
    if command == "replace":
        if len(args) != 2:
            raise SfsFormatError("用法：replace <旧文本> <新文本>")
        old, new = args
        raw = json.dumps(parts, ensure_ascii=False)
        count = raw.count(old)
        if not count:
            return CommandResult("没有匹配", False)
        raw = raw.replace(old, new)
        replacement = parse_json_text(raw)
        container = _parts_container(document)
        previous_count = len(container)
        container[:] = replacement
        remap_part_references(document, _identity_mapping(min(previous_count, len(replacement))), drop_invalid=True)
        document.touch()
        clean_link_groups(document)
        return CommandResult(f"替换 {count} 处", True)
    if command == "fuel":
        value = float(args[0]) if args else 1.0
        count = 0
        for index in selected:
            part = parts[index]
            if part.get("n") == "Fuel Tank":
                part.setdefault("N", {})["fuel_percent"] = min(1.0, max(0.0, value))
                count += 1
        document.touch()
        return CommandResult(f"已设置 {count} 个燃料箱", True)
    if command == "align":
        if len(args) != 2 or args[0] not in {"x", "y"}:
            raise SfsFormatError("用法：align <x|y> <平均值|最小值|最大值|数值>")
        axis, mode = args
        values = [float(parts[i].get("p", {}).get(axis, 0)) for i in selected]
        target = {"平均值": sum(values) / len(values), "最小值": min(values), "最大值": max(values)}.get(mode)
        if target is None:
            target = float(mode)
        for index in selected:
            parts[index].setdefault("p", {})[axis] = target
        document.touch()
        return CommandResult(f"已对齐 {len(selected)} 个零件", True)
    if command == "sort":
        axis = args[0] if args else "y"
        reverse = len(args) > 1 and args[1].lower() in {"desc", "reverse", "-"}
        container = _parts_container(document)
        order = sorted(range(len(container)), key=lambda i: float(container[i].get("p", {}).get(axis, 0)), reverse=reverse)
        mapping = {old: new for new, old in enumerate(order)}
        container[:] = [container[index] for index in order]
        remap_part_references(document, mapping)
        document.touch()
        document.metadata["selected_parts"] = []
        document.metadata["link_groups"] = []
        return CommandResult(f"已按 {axis} 排序；stages 与 joints 索引已同步重映射", True)
    if command == "normalize":
        count = 0
        for part in parts:
            orientation = part.get("o")
            if isinstance(orientation, dict) and "z" in orientation:
                orientation["z"] = float(orientation["z"]) % 360
                count += 1
        document.touch()
        return CommandResult(f"已规范化 {count} 个旋转值", True)
    raise SfsFormatError(f"未知命令：{command}。输入 help 查看命令。")


COMMAND_HELP = [
    ("add [零件名]", "添加零件，默认 Fuel Tank"),
    ("select [名称]", "按名称选零件；不填参数列出全部"),
    ("delete", "删除选中零件"),
    ("duplicate", "复制选中零件并向右偏移"),
    ("copyn <n> <dx> <dy> [link]", "把选区整体复制 n 遍，每遍叠加位移；link 建立动态关联"),
    ("link / unlink", "把选中零件建立 / 解除动态关联"),
    ("move <dx> <dy>", "移动选中零件及其动态关联副本；半格为 0.25"),
    ("rotate <角度>", "旋转选中零件"),
    ("set <路径> <JSON值>", "批量设置字段，如 set N.fuel_percent 0.5"),
    ("replace <旧> <新>", "在当前零件 JSON 中替换文本"),
    ("fuel [0~1]", "设置选中燃料箱燃料"),
    ("align <x|y> <目标>", "平均值/最小值/最大值/具体数值"),
    ("sort <x|y> [desc]", "排序；不会自动修复 joints 索引"),
    ("normalize", "把旋转角规范到 [0, 360)"),
]
