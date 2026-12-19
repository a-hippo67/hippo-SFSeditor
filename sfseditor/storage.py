from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .core import Document, SfsFormatError, detect_kind, parse_json_text, serialize_json


def _application_dir() -> Path:
    # run.py sets this for both source and frozen builds. One-file builds unpack
    # modules into a temporary _MEIxxxxx folder; settings and backups must live
    # next to the real exe instead.
    override = os.environ.get("SFSEDITOR_APP_DIR")
    if override:
        return Path(override).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


APP_DIR = _application_dir()
DATA_DIR = APP_DIR / "data"
SETTINGS_PATH = DATA_DIR / "settings.json"
BACKUP_DIR = DATA_DIR / "backups"


@dataclass
class Settings:
    game_directory: str = ""
    minimum_version: str = "1.5"
    json_indent: int = 2
    grid_snap: bool = True
    autosave_backup: bool = True
    max_backups: int = 20
    warn_unknown_parts: bool = True
    custom_semantics: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> "Settings":
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        allowed = cls.__dataclass_fields__
        return cls(**{k: v for k, v in raw.items() if k in allowed})

    def save(self, path: Path = SETTINGS_PATH) -> None:
        atomic_write_text(path, json.dumps(self.__dict__, ensure_ascii=False, indent=2) + "\n")


@dataclass
class ScanNode:
    label: str
    path: Path | None = None
    category: str = "folder"
    children: list["ScanNode"] = field(default_factory=list)
    document_kind: str = ""

    def find(self, path: Path) -> "ScanNode | None":
        if self.path == path:
            return self
        for child in self.children:
            found = child.find(path)
            if found:
                return found
        return None


class LibraryScanner:
    def __init__(self, settings: Settings):
        self.settings = settings

    def scan(self, mode: str = "all", extra_roots: list[Path] | None = None) -> ScanNode:
        """按工作模式过滤资料库。

        mode=blueprint 只给蓝图子树；world 只给世界/快照；
        mod 只给 .pack / 贴图包 / 太阳系 / DLL；config 不扫描文件。
        """
        titles = {"blueprint": "蓝图", "world": "世界 / 快照", "mod": "模组文件", "all": "SFS 资料库"}
        root = ScanNode(titles.get(mode, "SFS 资料库"))
        paths: list[Path] = []
        if self.settings.game_directory:
            game = Path(self.settings.game_directory)
            saving = game / "Saving"
            data = game / "SpaceflightSimulator_Data"
            if mode == "blueprint":
                if (saving / "Blueprints").exists():
                    paths.append(saving / "Blueprints")
            elif mode == "world":
                if (saving / "Worlds").exists():
                    paths.append(saving / "Worlds")
            elif mode == "mod":
                for candidate in (data / "Planet Data", data / "Custom Solar Systems", data):
                    if candidate.exists() and candidate.is_dir():
                        paths.append(candidate)
                for pack in data.rglob("*.pack"):
                    paths.append(pack)
            else:
                if saving.exists():
                    paths.append(saving)
                if data.exists():
                    paths.append(data)
        if extra_roots:
            paths.extend(p for p in extra_roots if p.exists())
        for path in paths:
            node = self._scan_path(path)
            if node.label in {"Blueprints", "Worlds"}:
                node.label = {"Blueprints": "蓝图", "Worlds": "世界"}.get(node.label, node.label)
            root.children.append(node)
        if not root.children:
            root.children.append(ScanNode("该模式下没有找到文件；可在设置中绑定 SFS 主目录"))
        return root

    def _scan_path(self, path: Path) -> ScanNode:
        if path.name == "Saving" or (path.is_dir() and (path / "Blueprints").is_dir() and (path / "Worlds").is_dir()):
            node = self._scan_saving(path)
            if path.name != "Saving":
                node.label = path.name
            return node
        if path.name == "Blueprints":
            node = ScanNode("蓝图", path, "blueprints")
            for folder in sorted(path.iterdir(), key=lambda p: p.name.lower()) if path.is_dir() else []:
                candidate = folder / "Blueprint.txt" if folder.is_dir() else folder
                if candidate.is_file() and candidate.suffix.lower() in {".txt", ".bp", ".json"}:
                    node.children.append(ScanNode(folder.stem, candidate, "blueprint", document_kind="blueprint"))
            return node
        if path.name.lower() in {"planet data", "custom solar systems", "spaceflightsimulator_data"}:
            return self._scan_data(path)
        return self._scan_generic(path)

    def _scan_saving(self, saving: Path) -> ScanNode:
        node = ScanNode("Saving", saving)
        blueprints = saving / "Blueprints"
        if blueprints.exists():
            bp_node = ScanNode("蓝图", blueprints, "blueprints")
            for folder in sorted(blueprints.iterdir(), key=lambda p: p.name.lower()):
                candidate = folder / "Blueprint.txt" if folder.is_dir() else folder
                if candidate.is_file() and candidate.suffix.lower() in {".txt", ".bp", ".json"}:
                    bp_node.children.append(ScanNode(folder.stem if folder.is_dir() else folder.stem, candidate, "blueprint", document_kind="blueprint"))
            node.children.append(bp_node)
        worlds = saving / "Worlds"
        if worlds.exists():
            world_node = ScanNode("世界", worlds, "worlds")
            for world in sorted(worlds.iterdir(), key=lambda p: p.name.lower()):
                if not world.is_dir():
                    continue
                world_item = ScanNode(world.name, world, "world")
                settings_file = world / "WorldSettings.txt"
                if settings_file.exists():
                    world_item.children.append(ScanNode("世界设置", settings_file, "world_settings", document_kind="world_settings"))
                bp_persistent = world / "BlueprintPersistent" / "Blueprint.txt"
                if bp_persistent.exists():
                    world_item.children.append(ScanNode("建造中的蓝图", bp_persistent, "blueprint", document_kind="blueprint"))
                for group_name in ("Persistent", "RevertLaunch", "Quicksaves"):
                    group = world / group_name
                    if not group.exists():
                        continue
                    if group_name == "Quicksaves":
                        group_node = ScanNode("快照", group, "snapshots")
                        for quick in sorted(group.iterdir(), key=lambda p: p.name.lower()):
                            if quick.is_dir():
                                group_node.children.append(self._snapshot_node(quick))
                        world_item.children.append(group_node)
                    else:
                        world_item.children.append(self._snapshot_node(group, group_name))
                world_node.children.append(world_item)
            node.children.append(world_node)
        settings_dir = saving / "Settings"
        if settings_dir.exists():
            settings_node = ScanNode("游戏设置", settings_dir, "settings")
            for file in sorted(settings_dir.rglob("*.txt")):
                settings_node.children.append(ScanNode(str(file.relative_to(settings_dir)), file, "json", document_kind="json"))
            node.children.append(settings_node)
        return node

    def _snapshot_node(self, folder: Path, label: str | None = None) -> ScanNode:
        node = ScanNode(label or folder.name, folder, "snapshot")
        for filename, kind, label_text in (
            ("Rockets.txt", "rockets", "火箭"),
            ("Branches.txt", "branches", "分支"),
            ("WorldState.txt", "world_state", "世界状态"),
            ("Version.txt", "version", "版本"),
        ):
            file = folder / filename
            if file.exists():
                node.children.append(ScanNode(label_text, file, kind, document_kind=kind))
        return node

    def _scan_data(self, path: Path) -> ScanNode:
        node = ScanNode(path.name, path, "game_data")
        planet_dirs = [path] if path.name.lower() == "planet data" else list(path.rglob("Planet Data"))
        for planet_dir in planet_dirs:
            try:
                files = sorted(planet_dir.glob("*.txt"))
            except OSError:
                continue
            planet_node = ScanNode("行星数据", planet_dir, "planets")
            for file in files:
                planet_node.children.append(ScanNode(file.stem, file, "planet", document_kind="planet"))
            node.children.append(planet_node)
        # Mod/custom part JSON files are exposed as generic JSON, never guessed.
        for pattern in ("*Part*.json", "*part*.json"):
            for file in path.rglob(pattern):
                node.children.append(ScanNode(str(file.relative_to(path)), file, "part_config", document_kind="json"))
        return node

    def _scan_generic(self, path: Path) -> ScanNode:
        if path.is_file():
            return ScanNode(path.name, path, "file", document_kind=detect_kind(None, path))
        node = ScanNode(path.name, path)
        try:
            children = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return node
        for child in children[:500]:
            if child.is_dir():
                if child.name.startswith("."):
                    continue
                node.children.append(self._scan_generic(child))
            elif child.suffix.lower() in {".txt", ".json", ".bp"}:
                node.children.append(ScanNode(child.name, child, "file", document_kind=detect_kind(None, child)))
        return node


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def backup_file(path: Path, settings: Settings) -> Path | None:
    if not settings.autosave_backup or not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    try:
        if settings.game_directory:
            relative = path.resolve().relative_to(Path(settings.game_directory).resolve())
        else:
            relative = path.resolve().relative_to((DATA_DIR / "sample_saving").resolve())
    except (ValueError, OSError):
        relative = Path(*path.resolve().parts[-3:])
    target = BACKUP_DIR / relative / f"{stamp}{path.suffix or '.bak'}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    prune_backups(target.parent, settings.max_backups)
    return target


def prune_backups(folder: Path, keep: int) -> None:
    files = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[max(1, keep):]:
        old.unlink(missing_ok=True)


def save_document(document: Document, settings: Settings, indent: int | None = None) -> Path | None:
    if document.path is None:
        raise SfsFormatError("当前文档没有保存路径。")
    text = serialize_json(document.data, settings.json_indent if indent is None else indent)
    backup = backup_file(document.path, settings)
    atomic_write_text(document.path, text)
    document.original_text = text
    document.dirty = False
    version_path = document.path.with_name("Version.txt")
    if document.version and version_path.parent == document.path.parent and document.kind in {"blueprint", "rockets"}:
        if not version_path.exists():
            atomic_write_text(version_path, json.dumps(document.version) + "\n")
    return backup


def export_sfs(document: Document, target: Path, preview: bytes | None = None) -> None:
    if document.kind not in {"blueprint", "rockets"}:
        raise SfsFormatError(".sfs 包目前用于蓝图或世界火箭快照。")
    manifest = {
        "format": "hippo-SFSeditor",
        "manifest_version": 1,
        "kind": document.kind,
        "version": document.version,
        "entry": "Blueprint.txt" if document.kind == "blueprint" else "Rockets.txt",
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr(manifest["entry"], serialize_json(document.data, 2))
        if document.version:
            archive.writestr("Version.txt", json.dumps(document.version))
        if preview:
            archive.writestr("preview.png", preview)


def import_sfs(path: Path) -> Document:
    try:
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            entry = manifest.get("entry", "Blueprint.txt")
            text = archive.read(entry).decode("utf-8-sig")
            data = parse_json_text(text, f"{path.name}:{entry}")
            version = ""
            if "Version.txt" in archive.namelist():
                version = archive.read("Version.txt").decode("utf-8-sig").strip().strip('"')
    except (KeyError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        raise SfsFormatError(f"无法读取 .sfs 包：{exc}") from exc
    return Document(path=None, data=data, kind=manifest.get("kind", detect_kind(data)), version=version, original_text=text, metadata={"preview": None})
