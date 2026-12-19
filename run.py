from __future__ import annotations

import os
import sys
from pathlib import Path


def application_dir() -> Path:
    """One-file builds unpack to a temporary _MEIxxxxx folder.

    The real application root is the folder containing the executable (or run.py
    in source mode). Settings, backups and exported files must live there.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = application_dir()
os.environ["SFSEDITOR_APP_DIR"] = str(APP_DIR)
os.chdir(APP_DIR)

# exe 只是启动壳：源码 sfseditor/ 放在 exe 同目录（外部），构建时用
# --exclude-module sfseditor 不把源码打进 exe。冻结时把 exe 目录放到 sys.path
# 最前，import 就会加载外部源码——改 .py 不用重打包。
# 注意：exe 必须与 sfseditor/ 目录、assets/ 目录放在一起运行（zip 已含）。
if getattr(sys, "frozen", False):
    sys.path.insert(0, str(APP_DIR))

from sfseditor.__main__ import main


if "--print-app-dir" in sys.argv:
    print(APP_DIR)
    raise SystemExit(0)


_selftest = next((arg for arg in sys.argv if arg.startswith("--selftest=")), None)
if _selftest:
    # Windowed builds have no stdout; write a report so a frozen exe can be checked.
    report = Path(_selftest.split("=", 1)[1])
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication
    from sfseditor.main_window import MainWindow
    from sfseditor.storage import SETTINGS_PATH

    app = QApplication([])
    app.setFont(QFont("Microsoft YaHei UI", 9))
    window = MainWindow()
    window.show()
    app.processEvents()
    fixture = APP_DIR / "tests" / "fixtures" / "Blueprint" / "Blueprint.txt"
    if fixture.exists():
        window._open_path(fixture)
        app.processEvents()
    window.resize(1480, 900)
    app.processEvents()
    screenshot = report.with_name("sfs_exe_window.png")
    window.grab().save(str(screenshot))
    window.close()
    report.write_text(
        f"app_dir={APP_DIR}\nsettings={SETTINGS_PATH}\nwindow=ok\nscreenshot={screenshot}\n",
        encoding="utf-8",
    )
    raise SystemExit(0)


if __name__ == "__main__":
    raise SystemExit(main())
