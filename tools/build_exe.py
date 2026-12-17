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
    run([
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "hippo-SFSeditor",
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        "--distpath", str(ROOT),
        "--workpath", str(scratch / "build"),
        "--specpath", str(scratch / "spec"),
        str(ROOT / "run.py"),
    ])
    exe = ROOT / "hippo-SFSeditor.exe"
    print(f"Built: {exe} ({exe.stat().st_size / 1024 / 1024:.1f} MiB)" if exe.exists() else "Build failed")


if __name__ == "__main__":
    main()
