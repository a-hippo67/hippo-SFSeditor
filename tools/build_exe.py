from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyInstaller.__main__ import run


def main() -> None:
    scratch = Path(tempfile.gettempdir()) / "hippo_sfs_pyinstaller"
    scratch.mkdir(parents=True, exist_ok=True)
    print(f"Building single-file exe into: {ROOT}")
    # exe 只做启动壳：源码 sfseditor/ 与 assets/ 全部外置到 exe 同目录。
    # 排除 sfseditor 模块，运行时由 run.py 把 exe 目录插到 sys.path 最前加载外部源码。
    # 这样改 .py / .json / .png 都不用重打包 exe。
    # 因为 sfseditor 被排除，PyInstaller 看不到它的 import，必须用 hidden-import
    # 显式收集外部源码依赖的标准库与第三方模块。
    hidden = [
        "copy", "dataclasses", "datetime", "functools", "json", "math", "os",
        "pathlib", "re", "shlex", "shutil", "sys", "tempfile", "typing", "zipfile",
        "PIL", "PIL.Image",
    ]
    args = [
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "hippo-SFSeditor",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--exclude-module", "sfseditor",
    ]
    for module in hidden:
        args += ["--hidden-import", module]
    args += [
        "--distpath", str(ROOT),
        "--workpath", str(scratch / "build"),
        "--specpath", str(scratch / "spec"),
        str(ROOT / "run.py"),
    ]
    run(args)
    exe = ROOT / "hippo-SFSeditor.exe"
    print(f"Built: {exe} ({exe.stat().st_size / 1024 / 1024:.1f} MiB)" if exe.exists() else "Build failed")


if __name__ == "__main__":
    main()
