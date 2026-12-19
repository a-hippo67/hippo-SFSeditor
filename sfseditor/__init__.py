"""hippo-SFSeditor 包入口。

版本号外置到 exe/项目同目录的 version.txt：改该文件即可生效，不必重新打包 exe。
内置默认值只在 version.txt 缺失时兜底。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

__app_name__ = "hippo-SFSeditor"
_FALLBACK_VERSION = "0.4.3"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("SFSEDITOR_APP_DIR", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[1]


def read_version() -> str:
    """运行时读取 version.txt；改文件即可改版本号，无需重打包 exe。"""
    roots = [_app_dir()]
    if getattr(sys, "frozen", False):
        roots.append(Path(getattr(sys, "_MEIPASS", ".")))
    for root in roots:
        path = root / "version.txt"
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
        except (OSError, UnicodeError):
            continue
    return _FALLBACK_VERSION


__version__ = read_version()
