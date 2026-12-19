from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QItemSelectionModel, QSettings, QSize, QTimer, Qt
from PySide6.QtGui import QAction, QBrush, QCloseEvent, QColor, QIcon, QKeySequence, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFrame,
    QMdiArea,
    QMdiSubWindow,
    QMenu,
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QStackedWidget,
)

from . import read_version
from .commands import COMMAND_HELP, clean_link_groups, execute_command, linked_indices
from .core import (
    Document,
    SfsFormatError,
    active_parts,
    branch_reference_errors,
    get_path,
    load_document,
    parse_json_text,
    required_version,
    serialize_json,
    set_path,
    validate_document,
)
from .links import (
    add_to_chains as link_add_to_chains,
    clipboard_size,
    copy_parts,
    dissolve_set as link_dissolve,
    display_sets,
    paste_parts,
    unlink_indices,
)
from .footprint import describe_overlap, overlaps as footprint_overlaps
from .modding import ensure_custom_parts, load_custom_shapes, scan_game_mods, scan_reference_sources
from .palette import PART_CATEGORIES
from .part_visual import stage_color
from .semantics import FIELD_SPECS, field_label, walk_fields
from .storage import (
    DATA_DIR,
    LibraryScanner,
    ScanNode,
    SETTINGS_PATH,
    Settings,
    export_sfs,
    import_sfs,
    save_document,
)
from .widgets import (
    CommandBar, CopyRegionDialog, JsonCodeEdit, JsonFieldTree, LinkPanel,
    PasteDialog, PartCanvas, PropertyEditor, SettingsDialog,
)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings.load()
        self.document: Document | None = None
        self.selection_locked = False
        self._loading = False
        self._last_directory = str(DATA_DIR)
        ensure_custom_parts(DATA_DIR)  # 首次启动即生成模组示例（冻结态同样可用）
        self.custom_shapes = load_custom_shapes(DATA_DIR)
        self.setWindowTitle(f"hippo-SFSeditor v{read_version()}")
        icon_path = Path(__file__).resolve().parents[1] / "assets" / "icon.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.layout_mode = "single"
        self.work_mode = "blueprint"
        self.float_panel = None
        self.resize(1480, 900)
        self._build_ui()
        self.canvas.set_custom_shapes(self.custom_shapes)
        self.compile_canvas.set_custom_shapes(self.custom_shapes)
        self._build_actions()
        self._refresh_library()
        self._update_enabled()
        self._update_batch_state()
        self.statusBar().showMessage("就绪。可扫描游戏目录或导入蓝图；不会直接改写游戏原存档。")

    def _build_ui(self) -> None:
        self.tabs = QTabWidget()
        self._build_edit_tab()
        self._build_compile_tab()
        self._build_help_tab()
        self.pages = [self.tabs.widget(i) for i in range(self.tabs.count())]
        self.page_titles = [self.tabs.tabText(i) for i in range(self.tabs.count())]
        self._splitter = QSplitter()
        self._mdi = QMdiArea()
        self.workspace = QTabWidget()
        self.workspace.setTabBarAutoHide(True)
        from PySide6.QtWidgets import QStackedWidget

        self.workspace_stack = QStackedWidget()
        for widget in (self.tabs, self._splitter, self._mdi):
            self.workspace_stack.addWidget(widget)
        self.setCentralWidget(self.workspace_stack)
        self._build_mode_selector()
        self.library = QTreeWidget()
        self.library.setHeaderLabel("SFS 资料库")
        self.library.setMinimumWidth(240)
        self.library.setMaximumWidth(340)
        self.library.itemDoubleClicked.connect(self._library_double_clicked)
        self.library_dock = self._create_dock("资料库", self.library, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.library_dock)
        self.catalog_list = QListWidget()
        self.catalog_list.setIconSize(QSize(48, 48))
        self.catalog_list.itemDoubleClicked.connect(self._catalog_double_clicked)
        self.catalog_dock = self._create_dock("零件图鉴", self.catalog_list, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.catalog_dock)
        self._refresh_catalog()
        self.mode_panel = QWidget()
        mode_layout = QVBoxLayout(self.mode_panel)
        self.mode_hint = QTextBrowser()
        self.mode_hint.setOpenExternalLinks(False)
        self.mode_hint.setMaximumHeight(200)
        mode_layout.addWidget(self.mode_hint)
        self.mode_editor = JsonFieldTree()
        self.mode_editor.valueChanged.connect(self._mode_field_changed)
        mode_layout.addWidget(self.mode_editor)
        mod_btn_row = QHBoxLayout()
        self.mode_add_example = QPushButton("插入示例零件")
        self.mode_add_example.setToolTip("在 parts 下新增一个自定义零件实例")
        self.mode_add_example.clicked.connect(self._mode_add_example)
        mod_btn_row.addWidget(self.mode_add_example)
        self.mode_import_resource = QPushButton("导入 resource 示例")
        self.mode_import_resource.setToolTip("把随包 resource 的蓝图/太阳系样例加入资料库")
        self.mode_import_resource.clicked.connect(self._import_resource_examples)
        mod_btn_row.addWidget(self.mode_import_resource)
        self.mode_save = QPushButton("保存")
        self.mode_save.clicked.connect(self._mode_save)
        mod_btn_row.addWidget(self.mode_save)
        mode_layout.addLayout(mod_btn_row)
        self.mode_path: Path | None = None
        self.mode_data: Any = None
        self.mode_dock = self._create_dock("模式面板", self.mode_panel, Qt.DockWidgetArea.RightDockWidgetArea)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.mode_dock)
        self.mode_dock.hide()
        self.version_label = QLabel("版本：—")
        self.dirty_label = QLabel("未修改")
        self.statusBar().addPermanentWidget(self.version_label)
        self.statusBar().addPermanentWidget(self.dirty_label)
        self._apply_theme()

    def _create_dock(self, title: str, widget: QWidget, area) -> QWidget:
        from PySide6.QtWidgets import QDockWidget
        dock = QDockWidget(title, self)
        dock.setObjectName(title)
        dock.setWidget(widget)
        return dock

    def _refresh_catalog(self) -> None:
        """Load the rebuilt sprite catalogue into a clickable dock."""
        self.catalog_list.clear()
        root = Path(__file__).resolve().parents[1]
        data_path = root / "assets" / "catalog_v2.json"
        if not data_path.exists():
            self.catalog_list.addItem("未找到 catalog_v2.json")
            return
        try:
            data = json.loads(data_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.catalog_list.addItem("图鉴数据读取失败")
            return
        from .palette import display_name
        for name, info in sorted(data.get("modules", {}).items()):
            fw, fh = info.get("footprint", [0, 0])
            item = QListWidgetItem(f"{display_name(name)}  {fw:g}×{fh:g}")
            item.setData(256, name)
            sprites = info.get("sprites", [])
            if sprites:
                fn = sprites[0].get("file", "")
                if not fn.endswith(".png"):
                    fn += ".png"
                path = root / "assets" / "sprites" / "catalog2" / fn
                if path.exists():
                    item.setIcon(QIcon(str(path)))
            self.catalog_list.addItem(item)

    def _catalog_double_clicked(self, item: QListWidgetItem) -> None:
        name = item.data(256)
        if not name or not self.document:
            self.statusBar().showMessage("先打开蓝图，再从图鉴双击零件放置。", 4000)
            return
        self.canvas.begin_placement(str(name))
        self.statusBar().showMessage(f"放置模式：{name}；左键画布落点，Esc 取消。", 4000)

    def _build_mode_selector(self) -> None:
        bar = QWidget(self.menuBar())
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("模式"))
        self.work_mode_combo = QComboBox()
        self.work_mode_combo.addItems(["蓝图编辑", "世界 / 快照", "模组编辑", "应用配置"])
        self.work_mode_combo.currentTextChanged.connect(self._work_mode_changed)
        row.addWidget(self.work_mode_combo)
        row.addWidget(QLabel("布局"))
        self.layout_combo = QComboBox()
        self.layout_combo.addItems(["横向排布", "纵向排布", "分屏", "单屏", "多窗口", "实时浮窗"])
        self.layout_combo.currentTextChanged.connect(self._layout_changed)
        row.addWidget(self.layout_combo)
        self.page_combo = QComboBox()
        self.page_combo.addItems(self.page_titles)
        self.page_combo.currentIndexChanged.connect(self._show_page)
        row.addWidget(self.page_combo)
        # 对应游戏 AdaptModule.disableAdaptation：运行时开关，不写进蓝图。
        self.adaptation_check = QCheckBox("禁用适应变形")
        self.adaptation_check.setToolTip("关闭后按蓝图已保存的 width_a/width_b 显示，不再预测共轴贴合变形")
        self.adaptation_check.toggled.connect(self._adaptation_toggled)
        row.addWidget(self.adaptation_check)
        self.menuBar().setCornerWidget(bar, Qt.Corner.TopRightCorner)
        self._float_panel = None

    def _adaptation_toggled(self, checked: bool) -> None:
        canvas = getattr(self, "canvas", None)
        if canvas is None:
            return
        canvas.set_adaptive_enabled(not checked)
        self.statusBar().showMessage(
            "已禁用适应变形预览：按蓝图已保存的 width_a/width_b 显示。" if checked
            else "已启用适应变形预览：共轴紧贴时预测贴合端变形。", 3000,
        )

    def _detach_pages(self) -> None:
        for widget in self.pages:
            index = self.tabs.indexOf(widget)
            if index >= 0:
                self.tabs.removeTab(index)
            if widget.parent() is not None:
                widget.setParent(None)
            sub = getattr(self, "_mdi_subwindows", {}).get(id(widget))
            if sub is not None:
                sub.setWidget(None)
                self._mdi.removeSubWindow(sub)
                sub.deleteLater()
        self._mdi_subwindows = {}
        self._taskbar_buttons = {}
        bar = getattr(self, "_mdi_taskbar", None)
        if bar is not None:
            bar.clear()
            bar.hide()
        # 独立顶层窗口：把 page 取回，关闭窗口对象（不销毁 page）
        old_windows = list(getattr(self, "_top_windows", {}).values())
        self._top_windows = {}
        self._closing = True
        for window in old_windows:
            try:
                window.setCentralWidget(QWidget())  # 占位的空 widget，避免关闭时带走 page
                window.close()
                window.deleteLater()
            except RuntimeError:
                pass
        self._closing = False

    def _on_top_window_closed(self, page: QWidget) -> None:
        """独立窗口被用户关闭：把 page 还回主窗口的标签页，避免丢失。"""
        if getattr(self, "_closing", False):
            return
        if id(page) in getattr(self, "_top_windows", {}):
            page.setParent(None)
            del self._top_windows[id(page)]
            if self.tabs.indexOf(page) < 0:
                self.tabs.addTab(page, self.page_titles[self.pages.index(page)])
            self.workspace_stack.setCurrentIndex(0)
            self.statusBar().showMessage(f"窗口已关闭，页面已移回标签：{self.page_titles[self.pages.index(page)]}", 3000)

    def _open_mdi_windows(self) -> None:
        """多窗口：主窗口内部的 MDI 子窗口 + 底部任务栏。

        子窗口可移动/调整大小/最大化/最小化，但**不可关闭**（去掉系统关闭按钮，
        并屏蔽 Close 事件）——页面只能通过切换布局离开，不会丢失。
        """
        self._mdi_subwindows = {}
        self._taskbar_buttons = {}
        self._top_windows = {}
        self._mdi.setViewMode(QMdiArea.ViewMode.SubWindowView)
        self._mdi.setBackground(QBrush(QColor("#0b1220")))
        for offset, (widget, title) in enumerate(zip(self.pages, self.page_titles)):
            sub = QMdiSubWindow()
            sub.setWindowTitle(title)
            icon_path = Path(__file__).resolve().parents[1] / "assets" / "icon.ico"
            if icon_path.exists():
                sub.setWindowIcon(QIcon(str(icon_path)))
            # 去掉系统菜单里的关闭项，保留最大化/最小化/移动/调整大小。
            flags = (Qt.WindowType.SubWindow | Qt.WindowType.WindowMinimizeButtonHint
                     | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowTitleHint)
            sub.setWindowFlags(flags)
            sub.setWidget(widget)
            sub.resize(760, 560)
            sub.move(40 + offset * 36, 30 + offset * 30)
            sub.installEventFilter(self)
            self._mdi.addSubWindow(sub)
            self._mdi_subwindows[id(widget)] = sub
            sub.show()
        self._build_taskbar()
        self.statusBar().showMessage("多窗口：底部任务栏切换；子窗口可移动/缩放/最大化/最小化，不可关闭。", 3000)

    def _build_taskbar(self) -> None:
        """底部自绘任务栏：每个页面一个按钮，点击激活对应 MDI 子窗口。"""
        bar = getattr(self, "_mdi_taskbar", None)
        if bar is None:
            bar = QToolBar("窗口任务栏", self)
            bar.setObjectName("mdiTaskbar")
            bar.setMovable(False)
            self._mdi_taskbar = bar
        bar.clear()
        self._taskbar_buttons = {}
        for widget, title in zip(self.pages, self.page_titles):
            btn = QToolButton(bar)
            btn.setText(title)
            btn.setCheckable(True)
            btn.setToolTip(f"切换到：{title}")
            btn.clicked.connect(lambda checked=False, w=widget: self._activate_mdi_page(w))
            bar.addWidget(btn)
            self._taskbar_buttons[id(widget)] = btn
        self.addToolBar(Qt.ToolBarArea.BottomToolBarArea, bar)
        bar.show()
        if self._mdi_subwindows:
            first = next(iter(self._mdi_subwindows.values()))
            self._sync_taskbar_check(first)

    def _activate_mdi_page(self, widget: QWidget) -> None:
        sub = getattr(self, "_mdi_subwindows", {}).get(id(widget))
        if sub is None:
            return
        sub.showNormal() if sub.isMinimized() else None
        sub.raise_()
        sub.setFocus()
        self._sync_taskbar_check(sub)

    def _sync_taskbar_check(self, active_sub: QMdiSubWindow) -> None:
        for page_id, sub in getattr(self, "_mdi_subwindows", {}).items():
            btn = getattr(self, "_taskbar_buttons", {}).get(page_id)
            if btn is not None:
                btn.setChecked(sub is active_sub)

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        # MDI 子窗口不可关闭：吞掉 Close，改为恢复显示。
        if event.type() == QEvent.Type.Close:
            for page_id, sub in list(getattr(self, "_mdi_subwindows", {}).items()):
                if obj is sub:
                    sub.showNormal()
                    sub.raise_()
                    self._sync_taskbar_check(sub)
                    event.ignore()
                    return True
            for page_id, window in list(getattr(self, "_top_windows", {}).items()):
                if obj is window:
                    page = next((p for p in self.pages if id(p) == page_id), None)
                    if page is not None:
                        window.setCentralWidget(QWidget())
                        self._on_top_window_closed(page)
                    break
        if event.type() in (QEvent.Type.WindowActivate, QEvent.Type.FocusIn):
            for page_id, sub in getattr(self, "_mdi_subwindows", {}).items():
                if obj is sub:
                    self._sync_taskbar_check(sub)
                    break
        return super().eventFilter(obj, event)

    def _attach_to_tabs(self) -> None:
        self._detach_pages()
        for widget, title in zip(self.pages, self.page_titles):
            self.tabs.addTab(widget, title)

    def _layout_changed(self, mode: str) -> None:
        if mode == "横向排布":
            self._attach_to_tabs()
            self.edit_splitter.setOrientation(Qt.Orientation.Horizontal)
            self.tabs.setTabPosition(QTabWidget.TabPosition.North)
            index = 0
        elif mode == "纵向排布":
            self._attach_to_tabs()
            self.edit_splitter.setOrientation(Qt.Orientation.Vertical)
            self.tabs.setTabPosition(QTabWidget.TabPosition.West)
            index = 0
        elif mode == "分屏":
            self._detach_pages()
            self._splitter.setOrientation(Qt.Orientation.Horizontal)
            for widget in self.pages:
                self._splitter.addWidget(widget)
            self._splitter.setSizes([560, 480, 440])
            index = 1
        elif mode == "多窗口":
            # 主窗口内部的 MDI 子窗口 + 底部任务栏（不可关闭）
            self._detach_pages()
            self._open_mdi_windows()
            index = 2  # workspace_stack 第 3 页是 _mdi
        else:
            self._attach_to_tabs()
            self.tabs.setTabPosition(QTabWidget.TabPosition.North)
            index = 0
        self.workspace_stack.setCurrentIndex(index)
        self.page_combo.setVisible(mode in {"单屏", "实时浮窗"})
        self._sync_float_panel(mode == "实时浮窗")
        self.statusBar().showMessage(f"布局：{mode}；拖动分隔条可调整比例。", 3000)

    def _show_page(self, index: int) -> None:
        if not 0 <= index < len(self.pages):
            return
        widget = self.pages[index]
        if self.tabs.indexOf(widget) >= 0:
            self.tabs.setCurrentWidget(widget)
        sub = getattr(self, "_mdi_subwindows", {}).get(id(widget))
        if sub is not None:
            sub.show()
            sub.raise_()
        top = getattr(self, "_top_windows", {}).get(id(widget))
        if top is not None:
            top.show()
            top.raise_()
            top.activateWindow()
        self.workspace_stack.setCurrentIndex(0 if self.tabs.indexOf(widget) >= 0 else (2 if sub is not None else 1))

    def _sync_float_panel(self, enabled: bool) -> None:
        if not enabled:
            if self._float_panel is not None:
                self._float_panel.hide()
            return
        if self._float_panel is None:
            panel = QFrame()
            panel.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
            panel.setWindowTitle("零件属性浮窗")
            panel.setStyleSheet("QFrame { background:#111827; border:2px solid #f59e0b; }")
            layout = QVBoxLayout(panel)
            layout.addWidget(QLabel("零件属性（选中时显示）"))
            self.float_properties = PropertyEditor()
            self.float_properties.valueChanged.connect(self._property_changed)
            layout.addWidget(self.float_properties)
            panel.resize(360, 420)
            self._float_panel = panel
        selected = self.document.metadata.get("selected_parts", []) if self.document else []
        parts = active_parts(self.document) if self.document else []
        active = int(self.document.metadata.get("active_part", 0)) if self.document else 0
        self.float_properties.set_part(parts[active] if selected and 0 <= active < len(parts) else None)
        self._float_panel.setVisible(bool(selected))

    def _work_mode_changed(self, mode: str) -> None:
        self.work_mode = {
            "蓝图编辑": "blueprint", "世界 / 快照": "world",
            "模组编辑": "mod", "应用配置": "config",
        }.get(mode, "blueprint")
        # 资料库始终可见，并按模式过滤：蓝图模式只看蓝图目录。
        self.library_dock.setVisible(True)
        self._refresh_library()
        show_panel = self.work_mode in {"mod", "config"}
        self.mode_dock.setVisible(show_panel)
        if self.work_mode == "mod":
            self.mode_path = ensure_custom_parts(DATA_DIR)
            self._scan_mods(silent=True)
        elif self.work_mode == "config":
            self.mode_path = SETTINGS_PATH
        if show_panel:
            self._reload_mode_data()
        hints = {
            "blueprint": "蓝图编辑：左侧图鉴双击零件进入放置模式；画布始终显示 0.5 单位格线。",
            "world": "世界 / 快照：可编辑 Saving 中的火箭快照，画布同样按 0.5 格线对齐。",
            "mod": (
                "<b>模组编辑 · 三步上手</b><br>"
                "1. 左侧资料库已切到「模组文件」，显示 resource 与游戏目录里的 .pack / 太阳系 / DLL。<br>"
                "2. 下方表格是自定义零件：<b>插入示例零件</b> → 改名字和颜色 → <b>保存</b>，画布立即生效。<br>"
                "3. 用<b>导入 resource 示例</b>把随包样例加入资料库；.pack / DLL 是 Unity 资源，本工具只读登记、不改写。"
            ),
            "config": "应用配置：编辑 WorkBuddy 本地设置；保存后生效于当前用户。",
        }
        self.mode_hint.setHtml(hints.get(self.work_mode, ""))
        self.mode_dock.setWindowTitle("模组 / 模式面板" if self.work_mode == "mod" else "模式面板")
        self.statusBar().showMessage(f"工作模式：{mode}", 3000)

    def _reload_mode_data(self) -> None:
        if not self.mode_path:
            return
        try:
            self.mode_data = parse_json_text(self.mode_path.read_text(encoding="utf-8-sig"), str(self.mode_path))
        except (OSError, SfsFormatError) as exc:
            QMessageBox.warning(self, "模式数据", f"读取失败：{exc}")
            self.mode_data = {}
        self.mode_editor.set_data(self.mode_data)

    def _mode_field_changed(self, path: str, value: Any) -> None:
        if self.mode_data is not None:
            try:
                set_path(self.mode_data, path, value)
            except (KeyError, IndexError, TypeError):
                pass

    def _mode_save(self) -> None:
        if not self.mode_path or self.mode_data is None:
            return
        try:
            self.mode_path.write_text(serialize_json(self.mode_data, self.settings.json_indent), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        # 模组编辑：保存后立即重载自定义外观到两个画布（面板文字承诺的行为）
        if self.work_mode == "mod":
            self._reload_custom_shapes(silent=True)
        self.statusBar().showMessage(f"已保存 {self.mode_path}（外观已生效）", 3000)

    def _mode_add_example(self) -> None:
        """在模组 JSON 的 parts 下插入一个可编辑的示例零件实例。"""
        if self.work_mode != "mod" or not isinstance(self.mode_data, dict):
            self.statusBar().showMessage("先切换到「模组编辑」模式。", 3000)
            return
        parts = self.mode_data.setdefault("parts", {})
        if not isinstance(parts, dict):
            parts = {}
            self.mode_data["parts"] = parts
        n = len(parts) + 1
        name, unique = f"My Custom Part {n}", f"My Custom Part {n}"
        i = 1
        while unique in parts:
            i += 1
            unique = f"My Custom Part {n}_{i}"
        parts[unique] = {
            "kind": "generic", "width_field": "width", "height_field": "height",
            "width": 1.5, "height": 1.0,
            "fill": "#38bdf8", "stroke": "#0b1220", "accent": "#f8fafc",
        }
        self.mode_editor.set_data(self.mode_data)
        self.statusBar().showMessage(f"已插入示例零件「{unique}」，编辑后点保存。", 4000)

    def _import_resource_examples(self) -> None:
        """把随包 resource 的蓝图 / 太阳系 / 世界样例加入左侧资料库。"""
        root = Path(os.environ.get("SFSEDITOR_APP_DIR", Path(__file__).resolve().parents[1]))
        resource = root / "resource"
        if getattr(sys, "frozen", False) and not resource.exists():
            resource = Path(getattr(sys, "_MEIPASS", ".")) / "resource"
        candidates = [
            resource / "blueprints", resource / "solar", resource / "world",
            resource / "mods_sources", resource / "unpacked",
        ]
        found = [p for p in candidates if p.is_dir()]
        if not found:
            QMessageBox.information(self, "导入 resource 示例",
                                    "没找到随包 resource 目录。\n"
                                    "源码版：把示例资料放到 SFSeditor/resource/ 下。\n"
                                    "exe 版：把 resource 文件夹放到 exe 同目录。")
            return
        self._resource_roots = found
        self._refresh_library()
        QMessageBox.information(
            self, "导入 resource 示例",
            f"已把 {len(found)} 个资料目录加入左侧资料库：\n"
            + "\n".join(f"· {p.name}" for p in found)
            + "\n\n双击文件即可打开查看。若要常驻，可在设置里绑定 SFS 主目录。",
        )

    def _build_edit_tab(self) -> None:
        page = QWidget()
        outer = QVBoxLayout(page)
        self.rocket_row = QWidget()
        rocket_layout = QHBoxLayout(self.rocket_row)
        rocket_layout.setContentsMargins(0, 0, 0, 0)
        rocket_layout.addWidget(QLabel("世界火箭"))
        self.rocket_selector = QComboBox()
        self.rocket_selector.currentIndexChanged.connect(self._rocket_changed)
        rocket_layout.addWidget(self.rocket_selector, 1)
        self.rocket_row.hide()
        outer.addWidget(self.rocket_row)
        self.batch_row = QWidget()
        batch_layout = QHBoxLayout(self.batch_row)
        batch_layout.setContentsMargins(0, 0, 0, 0)
        self.selection_label = QLabel("选中 0")
        self.lock_button = QPushButton("锁定选择")
        self.lock_button.setCheckable(True)
        self.lock_button.setToolTip("锁定后点击不会改变批量操作目标；Ctrl+Shift+L")
        self.lock_button.toggled.connect(self._selection_lock_toggled)
        self.copy_region_button = QPushButton("区域复制…")
        self.copy_region_button.setToolTip("按数量与位移复制选区；Ctrl+Shift+C")
        self.copy_region_button.clicked.connect(self._copy_region_dialog)
        self.link_button = QPushButton("建立关联")
        self.link_button.setToolTip("把当前选中零件设为动态关联")
        self.link_button.clicked.connect(lambda: self._run_command("link"))
        self.unlink_button = QPushButton("解除关联")
        self.unlink_button.clicked.connect(lambda: self._run_command("unlink"))
        self.link_status = QLabel("关联 0")
        batch_layout.addWidget(self.selection_label)
        batch_layout.addWidget(self.lock_button)
        batch_layout.addWidget(self.copy_region_button)
        batch_layout.addWidget(self.link_button)
        batch_layout.addWidget(self.unlink_button)
        batch_layout.addStretch(1)
        batch_layout.addWidget(self.link_status)
        outer.addWidget(self.batch_row)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.edit_splitter = splitter

        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.parts_label = QLabel("零件")
        left_layout.addWidget(self.parts_label)
        self.part_list = QListWidget()
        self.part_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.part_list.currentRowChanged.connect(self._part_row_changed)
        self.part_list.itemSelectionChanged.connect(self._part_selection_changed)
        left_layout.addWidget(self.part_list, 1)
        self.properties_label = QLabel("属性")
        left_layout.addWidget(self.properties_label)
        self.properties = PropertyEditor()
        self.properties.valueChanged.connect(self._property_changed)
        left_layout.addWidget(self.properties, 2)
        left_layout.addWidget(QLabel("动态关联"))
        self.link_panel = LinkPanel()
        self.link_panel.joinRequested.connect(self._link_join)
        self.link_panel.removeRequested.connect(self._link_remove)
        self.link_panel.dissolveRequested.connect(self._link_dissolve)
        left_layout.addWidget(self.link_panel, 1)
        self.generic_fields = JsonFieldTree()
        self.generic_fields.valueChanged.connect(self._generic_property_changed)
        self.generic_fields.hide()
        left_layout.addWidget(self.generic_fields, 3)

        center = QWidget()
        center_layout = QVBoxLayout(center)
        bar = QHBoxLayout()
        self.add_button = QPushButton("＋ 新建元素")
        self.add_button.clicked.connect(self._open_palette)
        bar.addWidget(self.add_button)
        bar.addStretch(1)
        fit_button = QPushButton("适应视图")
        fit_button.clicked.connect(lambda: self.canvas.fitInView(self.canvas.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio))
        bar.addWidget(fit_button)
        center_layout.addLayout(bar)
        self.canvas = PartCanvas()
        self.canvas.insertRequested.connect(self._insert_part)
        self.canvas.deleteRequested.connect(self._delete_indices)
        self.canvas.selectionChanged.connect(self._canvas_selection_changed)
        self.canvas.partMoved.connect(self._canvas_part_moved)
        self.canvas.partsMoved.connect(self._canvas_parts_moved)
        self.canvas.set_snap(self.settings.grid_snap)
        center_layout.addWidget(self.canvas, 1)
        self.command_bar = CommandBar()
        self.command_bar.commandRequested.connect(self._run_command)
        center_layout.addWidget(self.command_bar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        code_bar = QHBoxLayout()
        code_bar.addWidget(QLabel("实时 JSON"))
        code_bar.addStretch(1)
        format_button = QPushButton("格式化")
        format_button.clicked.connect(self._format_json)
        apply_button = QPushButton("应用")
        apply_button.clicked.connect(self._apply_code)
        code_bar.addWidget(format_button)
        code_bar.addWidget(apply_button)
        right_layout.addLayout(code_bar)
        self.code_edit = JsonCodeEdit()
        self.code_edit.textChanged.connect(self._code_changed)
        right_layout.addWidget(self.code_edit, 1)
        self.code_status = QLabel("JSON 有效")
        self.code_status.setStyleSheet("color:#16a34a;")
        right_layout.addWidget(self.code_status)

        splitter.addWidget(left)
        splitter.addWidget(center)
        splitter.addWidget(right)
        splitter.setSizes([300, 640, 500])
        outer.addWidget(splitter, 1)
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setMaximumHeight(110)
        self.diagnostics.setPlaceholderText("校验信息")
        outer.addWidget(self.diagnostics)
        self.tabs.addTab(page, "编辑")

    def _build_compile_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("编译结果"))
        toolbar.addStretch(1)
        compile_button = QPushButton("重新编译")
        compile_button.clicked.connect(self._compile)
        copy_button = QPushButton("复制原文")
        copy_button.clicked.connect(self._copy_compiled)
        image_button = QPushButton("导出效果图")
        image_button.clicked.connect(self._export_image)
        toolbar.addWidget(compile_button)
        toolbar.addWidget(copy_button)
        toolbar.addWidget(image_button)
        layout.addLayout(toolbar)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("原文本（可直接复制）"))
        self.compiled_text = QPlainTextEdit()
        self.compiled_text.setReadOnly(True)
        self.compiled_text.setFont(self.code_edit.font())
        left_layout.addWidget(self.compiled_text)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        preview_bar = QHBoxLayout()
        preview_bar.addWidget(QLabel("预览"))
        preview_bar.addStretch(1)
        zoom_out = QPushButton("−")
        zoom_out.clicked.connect(lambda: self.compile_canvas.scale(1 / 1.2, 1 / 1.2))
        zoom_in = QPushButton("+")
        zoom_in.clicked.connect(lambda: self.compile_canvas.scale(1.2, 1.2))
        fit = QPushButton("适应")
        fit.clicked.connect(lambda: self.compile_canvas.fitInView(self.compile_canvas.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio))
        preview_bar.addWidget(zoom_out)
        preview_bar.addWidget(zoom_in)
        preview_bar.addWidget(fit)
        right_layout.addLayout(preview_bar)
        self.compile_canvas = PartCanvas()
        self.compile_canvas.set_read_only(True)
        right_layout.addWidget(self.compile_canvas)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([650, 700])
        layout.addWidget(splitter)
        self.tabs.addTab(page, "编译 / 预览")

    def _build_help_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.help_browser = QTextBrowser()
        self.help_browser.setOpenExternalLinks(True)
        layout.addWidget(self.help_browser)
        self.tabs.addTab(page, "帮助 / 规范")

    def _build_actions(self) -> None:
        file_menu = self.menuBar().addMenu("文件(&F)")
        self._add_action(file_menu, "新建空白蓝图", self._new_blueprint, "Ctrl+N")
        self._add_action(file_menu, "复制当前蓝图", self._duplicate_blueprint, "Ctrl+Shift+N")
        self._add_action(file_menu, "导入 JSON / SFS…", self._import, "Ctrl+O")
        self._add_action(file_menu, "保存", self._save, "Ctrl+S")
        self._add_action(file_menu, "另存为…", self._save_as, "Ctrl+Shift+S")
        self._add_action(file_menu, "导出 JSON…", self._export_json, "Ctrl+E")
        self._add_action(file_menu, "导出 .sfs 包…", self._export_sfs, "Ctrl+Shift+E")
        file_menu.addSeparator()
        self._add_action(file_menu, "设置…", self._open_settings, "Ctrl+,")
        self._add_action(file_menu, "绑定 SFS 目录…", self._bind_directory, "Ctrl+B")
        self._add_action(file_menu, "退出", self.close, "Ctrl+Q")

        edit_menu = self.menuBar().addMenu("编辑(&E)")
        self._add_action(edit_menu, "复制", lambda: self._copy_selection(False), "Ctrl+C")
        self._add_action(edit_menu, "剪切", lambda: self._copy_selection(True), "Ctrl+X")
        self._add_action(edit_menu, "粘贴（可选关联）", lambda: self._paste_selection(False), "Ctrl+V")
        self._add_action(edit_menu, "关联粘贴", lambda: self._paste_selection(True), "Ctrl+Shift+V")
        self._add_action(edit_menu, "删除选中零件", self._delete_selected, "Delete")
        self._add_action(edit_menu, "复制选中零件", self._duplicate_selected, "Ctrl+D")
        self._add_action(edit_menu, "区域批量复制…", self._copy_region_dialog, "Ctrl+Shift+C")
        self._add_action(edit_menu, "锁定/解除选择", self._toggle_selection_lock, "Ctrl+Shift+L")
        self._add_action(edit_menu, "建立动态关联", lambda: self._run_command("link"), "Ctrl+Shift+K")
        self._add_action(edit_menu, "解除动态关联", lambda: self._run_command("unlink"), "Ctrl+Shift+U")
        self._add_action(edit_menu, "应用 JSON", self._apply_code, "Ctrl+Return")
        self._add_action(edit_menu, "聚焦命令栏", self._focus_command, "Ctrl+L")

        view_menu = self.menuBar().addMenu("视图(&V)")
        self._add_action(view_menu, "适应图形", lambda: self.canvas.fitInView(self.canvas.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio), "F")
        self._add_action(view_menu, "编译 / 预览", lambda: self._show_page(1), "Ctrl+1")
        self._add_action(view_menu, "编辑", lambda: self._show_page(0), "Ctrl+2")
        self._add_action(view_menu, "帮助", lambda: self._show_page(2), "F1")

        tools_menu = self.menuBar().addMenu("工具(&T)")
        self._add_action(tools_menu, "扫描 Mods 目录…", self._scan_mods)
        self._add_action(tools_menu, "重载自定义外观…", self._reload_custom_shapes)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        self._add_action(help_menu, "使用方法与快捷键", lambda: self._show_page(2), "F1")

        toolbar = self.addToolBar("主工具栏")
        toolbar.setObjectName("main")
        for text, callback in (
            ("导入", self._import),
            ("保存", self._save),
            ("编译", self._compile),
            ("命令", self._focus_command),
            ("设置", self._open_settings),
        ):
            toolbar.addAction(text, callback)

    def _add_action(self, menu, text: str, callback, shortcut: str | None = None) -> QAction:
        action = QAction(text, self)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        menu.addAction(action)
        return action

    def _apply_theme(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #111827; color: #dbe4f0; }
            QTabWidget::pane { border: 1px solid #263244; }
            QTabBar::tab { background: #172033; color: #9fb0c7; padding: 8px 16px; }
            QTabBar::tab:selected { background: #223049; color: #ffffff; border-bottom: 2px solid #f59e0b; }
            QTreeWidget, QListWidget, QPlainTextEdit, QTextBrowser { background: #0e141d; border: 1px solid #263244; selection-background-color: #274d7d; }
            QPushButton { background: #223049; border: 1px solid #34445e; padding: 5px 10px; }
            QPushButton:hover { background: #2c3d58; }
            QLineEdit, QComboBox, QSpinBox { background: #0e141d; border: 1px solid #34445e; padding: 4px; }
            QHeaderView::section { background: #172033; color: #b8c6d9; border: 1px solid #263244; padding: 4px; }
            QMenuBar { background: #172033; }
            QMenuBar::item:selected { background: #274d7d; }
            QToolBar { background: #172033; spacing: 4px; padding: 4px; }
            QStatusBar { background: #172033; color: #9fb0c7; }
        """)

    def _refresh_library(self) -> None:
        """资料库按单层文件列出，不再显示「蓝图>蓝图>具体蓝图」多级树。"""
        self.library.clear()
        mode = getattr(self, "work_mode", "blueprint")
        extra = getattr(self, "_resource_roots", [])
        root = LibraryScanner(self.settings).scan(mode, extra_roots=extra)
        files: list[tuple[str, Path, str]] = []

        def walk(node: ScanNode) -> None:
            if node.path and node.path.is_file():
                files.append((node.label, node.path, node.category))
            for child in node.children:
                walk(child)

        walk(root)
        # 同名文件（蓝图/世界里的 Blueprint.txt）带上父目录名以便区分。
        counts: dict[str, int] = {}
        for label, _, _ in files:
            counts[label] = counts.get(label, 0) + 1
        for label, path, category in files:
            text = f"{path.parent.name}/{label}" if counts[label] > 1 else label
            item = QTreeWidgetItem([text])
            item.setData(0, Qt.ItemDataRole.UserRole, str(path))
            item.setData(0, Qt.ItemDataRole.UserRole + 1, category)
            item.setToolTip(0, str(path))
            self.library.addTopLevelItem(item)
        self.library_dock.setWindowTitle(f"资料库 · {root.label} · {len(files)} 个文件")

    def _populate_tree(self, node: ScanNode, parent: QTreeWidgetItem | None) -> None:
        item = QTreeWidgetItem([node.label])
        item.setData(0, Qt.ItemDataRole.UserRole, str(node.path) if node.path else "")
        item.setData(0, Qt.ItemDataRole.UserRole + 1, node.category)
        item.setToolTip(0, str(node.path) if node.path else "")
        if parent:
            parent.addChild(item)
        else:
            self.library.addTopLevelItem(item)
        for child in node.children:
            self._populate_tree(child, item)

    def _library_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        raw = item.data(0, Qt.ItemDataRole.UserRole)
        if not raw:
            return
        path = Path(raw)
        if path.is_file():
            self._confirm_discard_then(lambda: self._open_path(path))

    def _open_path(self, path: Path) -> None:
        document = load_document(path)
        if document.kind == "rockets" and document.data:
            document.rocket_index = 0
        self._set_document(document)

    def _set_document(self, document: Document) -> None:
        self._loading = True
        self.document = document
        self.document.metadata["selected_parts"] = []
        self.document.metadata["active_part"] = 0
        self.document.metadata["selection_locked"] = self.selection_locked
        self.document.metadata.setdefault("link_groups", [])
        if document.path:
            self._last_directory = str(document.path.parent)
        self._refresh_rocket_selector()
        self._refresh_from_model()
        self._loading = False
        self._update_enabled()
        self._update_diagnostics()
        self._update_help()

    def _refresh_rocket_selector(self) -> None:
        self.rocket_selector.blockSignals(True)
        self.rocket_selector.clear()
        if self.document and self.document.kind == "rockets":
            for index, rocket in enumerate(self.document.data):
                self.rocket_selector.addItem(f"{index}: {rocket.get('rocketName', '<未命名>')}" if isinstance(rocket, dict) else f"{index}: <无效>")
            if self.document.rocket_index is None and self.document.data:
                self.document.rocket_index = 0
            self.rocket_selector.setCurrentIndex(self.document.rocket_index or 0)
            self.rocket_row.show()
        else:
            self.rocket_row.hide()
        self.rocket_selector.blockSignals(False)

    def _refresh_from_model(self) -> None:
        if not self.document:
            self.code_edit.clear()
            self.part_list.clear()
            self.properties.set_part(None)
            self.generic_fields.set_data(None)
            self.generic_fields.hide()
            self.parts_label.hide()
            self.part_list.hide()
            self.properties_label.hide()
            self.properties.hide()
            self.canvas.clear_canvas()
            self.compile_canvas.clear_canvas()
            self.compiled_text.clear()
            return
        self._loading = True
        parts = active_parts(self.document)
        is_part_document = self.document.kind in {"blueprint", "rockets"}
        self.parts_label.setVisible(is_part_document)
        self.part_list.setVisible(is_part_document)
        self.properties_label.setVisible(is_part_document)
        self.properties.setVisible(is_part_document)
        self.generic_fields.setVisible(not is_part_document)
        if not is_part_document:
            self.generic_fields.set_data(self.document.data)
        linked = sorted({index for group in clean_link_groups(self.document) for index in group})
        self.part_list.clear()
        for index, part in enumerate(parts):
            suffix = "  [链]" if index in linked else ""
            item = QListWidgetItem(f"{index:03d}  {part.get('n', '<未命名>')}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.part_list.addItem(item)
        selected = self.document.metadata.get("selected_parts", [])
        for index in selected:
            if 0 <= index < self.part_list.count():
                self.part_list.item(index).setSelected(True)
        active = self.document.metadata.get("active_part", 0)
        if parts:
            active = min(int(active), len(parts) - 1)
            self.part_list.setCurrentRow(active)
            self.properties.set_part(parts[active])
        else:
            self.properties.set_part(None)
        self.canvas.set_parts(parts, selected, linked)
        self.compile_canvas.set_parts(parts, [], linked)
        self.code_edit.setPlainText(serialize_json(self._editor_data(), self.settings.json_indent))
        self.code_edit.moveCursor(QTextCursor.MoveOperation.Start)
        self.code_status.setText("JSON 有效")
        self.code_status.setStyleSheet("color:#16a34a;")
        self._loading = False
        self._update_header()
        self._update_batch_state()
        self._compile()

    def _editor_data(self) -> Any:
        if not self.document:
            return {}
        if self.document.kind == "rockets" and self.document.rocket_index is not None:
            return self.document.data[self.document.rocket_index]
        return self.document.data

    def _update_header(self) -> None:
        if not self.document:
            self.setWindowTitle(f"hippo-SFSeditor v{read_version()}")
            self.version_label.setText("版本：—")
            self.dirty_label.setText("未修改")
            return
        required, unknown = required_version(self.document)
        source = self.document.version or "未标注"
        self.setWindowTitle(f"{self.document.title}{' *' if self.document.dirty else ''} — hippo-SFSeditor v{read_version()}")
        self.version_label.setText(f"文件版本 {source} · 最高需求 {required}" + (f" · 未知 {len(unknown)}" if unknown else ""))
        self.dirty_label.setText("已修改" if self.document.dirty else "未修改")

    def _update_enabled(self) -> None:
        enabled = self.document is not None
        for action in self.findChildren(QAction):
            if action.text() in {"保存", "另存为…", "导出 JSON…", "导出 .sfs 包…", "复制", "剪切", "粘贴（可选关联）", "关联粘贴", "删除选中零件", "复制选中零件", "区域批量复制…", "锁定/解除选择", "建立动态关联", "解除动态关联", "应用 JSON", "编译"}:
                action.setEnabled(enabled)

    def _update_batch_state(self) -> None:
        if not self.document:
            self.selection_label.setText("选中 0")
            self.link_status.setText("关联 0")
            self.link_panel.set_sets([])
            self.batch_row.setEnabled(False)
            return
        is_part_document = self.document.kind in {"blueprint", "rockets"}
        self.batch_row.setEnabled(is_part_document)
        selected = self.document.metadata.get("selected_parts", [])
        groups = clean_link_groups(self.document)
        linked = {index for group in groups for index in group}
        self.selection_label.setText(f"选中 {len(selected)}" + (" · 已锁定" if self.selection_locked else ""))
        self.link_status.setText(f"关联 {len(groups)} 组 / {len(linked)} 件")
        self.link_panel.set_sets(display_sets(self.document) if self.document else [])
        self.lock_button.blockSignals(True)
        self.lock_button.setChecked(self.selection_locked)
        self.lock_button.setText("解除锁定" if self.selection_locked else "锁定选择")
        self.lock_button.blockSignals(False)

    def _selection_lock_toggled(self, checked: bool) -> None:
        self.selection_locked = checked
        if self.document:
            self.document.metadata["selection_locked"] = checked
        self.canvas.set_selection_locked(checked)
        self._update_batch_state()
        self.statusBar().showMessage("选择已锁定；点击不会改变批量目标。" if checked else "选择已解除锁定。", 3000)

    def _toggle_selection_lock(self) -> None:
        self.lock_button.toggle()

    def _copy_region_dialog(self) -> None:
        if not self.document or not self.document.metadata.get("selected_parts"):
            QMessageBox.information(self, "区域复制", "先选中要复制的零件。")
            return
        dialog = CopyRegionDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        command = f"copyn {dialog.count.value()} {dialog.dx.value()} {dialog.dy.value()}" + (" link" if dialog.link.isChecked() else "")
        self._run_command(command)

    def _part_row_changed(self, row: int) -> None:
        if self._loading or not self.document:
            return
        parts = active_parts(self.document)
        if 0 <= row < len(parts):
            self.document.metadata["active_part"] = row
            self.properties.set_part(parts[row])

    def _part_selection_changed(self) -> None:
        if self._loading or not self.document:
            return
        if self.selection_locked:
            self._loading = True
            self.part_list.clearSelection()
            for index in self.document.metadata.get("selected_parts", []):
                if 0 <= index < self.part_list.count():
                    self.part_list.item(index).setSelected(True)
            self._loading = False
            self._update_batch_state()
            return
        selected = [self.part_list.row(item) for item in self.part_list.selectedItems()]
        self.document.metadata["selected_parts"] = selected
        linked = sorted({index for group in clean_link_groups(self.document) for index in group})
        self.canvas.set_parts(active_parts(self.document), selected, linked)
        self._update_batch_state()

    def _canvas_selection_changed(self, selected: list[int]) -> None:
        if self._loading or not self.document:
            return
        if self.selection_locked:
            locked = self.document.metadata.get("selected_parts", [])
            self.canvas.set_parts(active_parts(self.document), locked)
            self._update_batch_state()
            return
        self._loading = True
        self.part_list.clearSelection()
        for index in selected:
            if 0 <= index < self.part_list.count():
                self.part_list.item(index).setSelected(True)
        self.document.metadata["selected_parts"] = selected
        if selected:
            self.document.metadata["active_part"] = selected[0]
            self.part_list.setCurrentRow(selected[0])
            self.properties.set_part(active_parts(self.document)[selected[0]])
        self._loading = False
        self._update_batch_state()
        self._sync_float_panel(self.layout_combo.currentText() == "实时浮窗")

    def _canvas_part_moved(self, index: int, x: float, y: float) -> None:
        if not self.document:
            return
        parts = active_parts(self.document)
        if 0 <= index < len(parts):
            old_x = float(parts[index].get("p", {}).get("x", 0))
            old_y = float(parts[index].get("p", {}).get("y", 0))
            self._canvas_parts_moved([index], x - old_x, y - old_y)

    def _canvas_parts_moved(self, indices: list[int], dx: float, dy: float) -> None:
        if not self.document:
            return
        parts = active_parts(self.document)
        targets = linked_indices(self.document, indices)
        for index in targets:
            if 0 <= index < len(parts):
                pos = parts[index].setdefault("p", {})
                pos["x"] = float(pos.get("x", 0)) + dx
                pos["y"] = float(pos.get("y", 0)) + dy
        if targets:
            self._model_changed()

    def _property_changed(self, path: str, value: Any) -> None:
        if not self.document:
            return
        parts = active_parts(self.document)
        active = int(self.document.metadata.get("active_part", 0))
        if not 0 <= active < len(parts):
            return
        old_value = get_path(parts[active], path)
        targets = linked_indices(self.document, [active])
        try:
            for index in targets:
                if path in {"p.x", "p.y"} and isinstance(value, (int, float)) and isinstance(old_value, (int, float)):
                    current = get_path(parts[index], path, 0.0)
                    set_path(parts[index], path, float(current) + float(value) - float(old_value))
                else:
                    set_path(parts[index], path, copy.deepcopy(value))
        except (KeyError, TypeError) as exc:
            QMessageBox.warning(self, "字段错误", str(exc))
            self.properties.set_part(parts[active])
            return
        self._model_changed(refresh_properties=False)

    def _generic_property_changed(self, path: str, value: Any) -> None:
        if not self.document:
            return
        try:
            set_path(self.document.data, path, value)
        except (KeyError, IndexError, TypeError) as exc:
            QMessageBox.warning(self, "字段错误", str(exc))
            self.generic_fields.set_data(self.document.data)
            return
        self._model_changed(refresh_properties=False)
        self.generic_fields.set_data(self.document.data)

    def _model_changed(self, refresh_properties: bool = True) -> None:
        if not self.document:
            return
        self.document.touch()
        self._loading = True
        if refresh_properties:
            parts = active_parts(self.document)
            active = int(self.document.metadata.get("active_part", 0))
            self.properties.set_part(parts[active] if 0 <= active < len(parts) else None)
        self.code_edit.setPlainText(serialize_json(self._editor_data(), self.settings.json_indent))
        linked = sorted({index for group in clean_link_groups(self.document) for index in group})
        self._sync_canvas(self.canvas)
        self.canvas.set_parts(active_parts(self.document), self.document.metadata.get("selected_parts", []), linked)
        self._loading = False
        self._update_header()
        self._update_batch_state()
        self._update_diagnostics()
        self._compile()

    def _code_changed(self) -> None:
        if self._loading or not self.document:
            return
        QTimer.singleShot(300, self._apply_code_silent)

    def _apply_code_silent(self) -> None:
        if self._loading or not self.document:
            return
        try:
            data = parse_json_text(self.code_edit.toPlainText())
            self._install_editor_data(data)
        except SfsFormatError as exc:
            self.code_status.setText(str(exc))
            self.code_status.setStyleSheet("color:#ef4444;")
            return
        self.code_status.setText("JSON 有效 · 已同步")
        self.code_status.setStyleSheet("color:#16a34a;")
        self.document.touch()
        self._refresh_parts_preserving_selection()
        self._update_header()
        self._update_diagnostics()
        self._compile()

    def _install_editor_data(self, data: Any) -> None:
        if self.document.kind == "rockets" and self.document.rocket_index is not None:
            if not isinstance(data, dict) or not isinstance(data.get("parts"), list):
                raise SfsFormatError("火箭对象必须包含 parts 数组。")
            self.document.data[self.document.rocket_index] = data
        else:
            if self.document.kind == "blueprint" and (not isinstance(data, dict) or not isinstance(data.get("parts"), list)):
                raise SfsFormatError("蓝图必须包含 parts 数组。")
            if self.document.kind == "rockets" and not isinstance(data, list):
                raise SfsFormatError("Rockets.txt 顶层必须是数组。")
            self.document.data = data

    def _apply_code(self) -> None:
        if not self.document:
            return
        try:
            data = parse_json_text(self.code_edit.toPlainText())
            self._install_editor_data(data)
        except SfsFormatError as exc:
            self.code_status.setText(str(exc))
            self.code_status.setStyleSheet("color:#ef4444;")
            QMessageBox.warning(self, "JSON 无效", str(exc))
            return
        self.document.touch()
        self._refresh_from_model()
        self.statusBar().showMessage("JSON 已应用。", 3000)

    def _refresh_parts_preserving_selection(self) -> None:
        parts = active_parts(self.document)
        self._loading = True
        self.part_list.clear()
        linked = sorted({index for group in clean_link_groups(self.document) for index in group})
        for index, part in enumerate(parts):
            suffix = "  [链]" if index in linked else ""
            self.part_list.addItem(f"{index:03d}  {part.get('n', '<未命名>')}{suffix}")
        selected = [i for i in self.document.metadata.get("selected_parts", []) if i < len(parts)]
        self.document.metadata["selected_parts"] = selected
        for index in selected:
            self.part_list.item(index).setSelected(True)
        if parts:
            active = min(int(self.document.metadata.get("active_part", 0)), len(parts) - 1)
            self.part_list.setCurrentRow(active)
            self.properties.set_part(parts[active])
        else:
            self.properties.set_part(None)
        self.canvas.set_parts(parts, selected, linked)
        self._loading = False
        self._update_batch_state()

    def _format_json(self) -> None:
        if not self.document:
            return
        try:
            data = parse_json_text(self.code_edit.toPlainText())
        except SfsFormatError as exc:
            QMessageBox.warning(self, "JSON 无效", str(exc))
            return
        self._loading = True
        self.code_edit.setPlainText(serialize_json(data, self.settings.json_indent))
        self._loading = False

    def _run_command(self, command: str) -> None:
        if not self.document:
            return
        try:
            result = execute_command(self.document, command)
        except (SfsFormatError, ValueError, KeyError, IndexError) as exc:
            QMessageBox.warning(self, "命令失败", str(exc))
            return
        self._refresh_from_model()
        self.statusBar().showMessage(result.message, 5000)

    def _delete_selected(self) -> None:
        if not self.document:
            return
        selected = self.document.metadata.get("selected_parts", [])
        if not selected:
            self.statusBar().showMessage("先选中零件。", 3000)
            return
        self._run_command("delete")

    def _duplicate_selected(self) -> None:
        if self.document:
            self._run_command("duplicate")

    def _open_palette(self) -> None:
        """新建模块：网格对话框，每项显示真实贴图 + 中文名（按游戏分类分组）。"""
        from .palette import display_name
        from .catalog_sprite import variants as sprite_variants

        dialog = QDialog(self)
        dialog.setWindowTitle("新建模块 · 选择零件")
        dialog.resize(760, 560)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("点击零件进入放置模式，再到画布左键确定位置。"))

        tabs = QTabWidget()
        for category, names in PART_CATEGORIES.items():
            page = QWidget()
            grid = QListWidget()
            grid.setViewMode(QListWidget.ViewMode.IconMode)
            grid.setResizeMode(QListWidget.ResizeMode.Adjust)
            grid.setIconSize(QSize(56, 56))
            grid.setSpacing(12)
            grid.setMovement(QListWidget.Movement.Static)
            grid.itemDoubleClicked.connect(
                lambda item: (self._begin_placement(item.data(256)), dialog.accept())
            )
            for name in dict.fromkeys(names):
                item = QListWidgetItem(display_name(name))
                item.setData(256, name)
                refs = sprite_variants(name)
                if refs:
                    item.setIcon(QIcon(str(refs[0].path)))
                item.setToolTip(f"{name} · 双击选择")
                grid.addItem(item)
            page_layout = QVBoxLayout(page)
            page_layout.addWidget(grid)
            tabs.addTab(page, category)
        layout.addWidget(tabs)
        buttons = QHBoxLayout()
        choose = QPushButton("选择放置")
        cancel = QPushButton("取消")
        buttons.addStretch(1)
        buttons.addWidget(choose)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        def accept() -> None:
            current = tabs.currentWidget()
            grid = current.findChild(QListWidget) if current else None
            item = grid.currentItem() if grid else None
            if item:
                self._begin_placement(item.data(256))
                dialog.accept()
            else:
                self.statusBar().showMessage("先选中一个零件。", 2000)

        choose.clicked.connect(accept)
        cancel.clicked.connect(dialog.reject)
        dialog.exec()

    def _begin_placement(self, name: str) -> None:
        if not self.document or self.document.kind not in {"blueprint", "rockets"}:
            QMessageBox.information(self, "新建元素", "先打开蓝图或世界火箭快照。")
            return
        self.canvas.begin_placement(name)
        self.statusBar().showMessage(f"放置 {name}：在画布上左键点击确定位置，Esc 取消。", 5000)

    def _insert_part(self, name: str, x: float, y: float) -> None:
        from .commands import add_part_at
        from .catalog_sprite import anchor_y

        if not self.document:
            return
        # 画布点击位置是贴图可见中心；蓝图 p 要减去锚点，渲染时再加回来，
        # 否则放下零件后视觉位置会比点击位置偏移 anchor_y。
        py = y - anchor_y({"n": name})
        add_part_at(self.document, name, x, py)
        self._refresh_from_model()
        self.statusBar().showMessage(f"已添加 {name} 于 ({x:g}, {py:g})。", 3000)

    def _delete_indices(self, indices: list[int]) -> None:
        if not self.document:
            return
        self.document.metadata["selected_parts"] = list(indices)
        answer = QMessageBox.question(
            self, "删除零件", f"把 {len(indices)} 个零件拖进垃圾桶，确定删除？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._run_command("delete")

    def _copy_selection(self, cut: bool = False) -> None:
        if not self.document:
            return
        count = copy_parts(self.document, cut=cut)
        if cut:
            self._refresh_from_model()
        self.statusBar().showMessage(f"{'剪切' if cut else '复制'} {count} 个零件。", 3000)

    def _paste_selection(self, linked: bool = False) -> None:
        if not self.document:
            return
        if linked:
            link, dx, dy = True, 1.0, 0.0
        else:
            dialog = PasteDialog(self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            link, dx, dy = dialog.is_linked(), dialog.dx.value(), dialog.dy.value()
        try:
            count = paste_parts(self.document, link, dx, dy)
        except Exception as exc:
            QMessageBox.information(self, "粘贴", str(exc))
            return
        self._refresh_from_model()
        self.statusBar().showMessage(f"已粘贴 {count} 个零件" + ("并建立关联。" if link else "。"), 3000)

    def _link_join(self, set_index: int) -> None:
        selected = self.document.metadata.get("selected_parts", []) if self.document else []
        if not selected:
            QMessageBox.information(self, "加入链", "先选中要加入的零件。")
            return
        link_add_to_chains(self.document, set_index, selected)
        self._model_changed()

    def _link_remove(self, set_index: int) -> None:
        selected = self.document.metadata.get("selected_parts", []) if self.document else []
        if selected:
            unlink_indices(self.document, selected)
            self._model_changed()

    def _link_dissolve(self, set_index: int) -> None:
        answer = QMessageBox.question(
            self, "解散集合", "确定解散该关联合集？零件本身不会被删除。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            link_dissolve(self.document, set_index)
            self._model_changed()

    def _focus_command(self) -> None:
        self._show_page(0)
        self.command_bar.edit.setFocus()

    def _rocket_changed(self, index: int) -> None:
        if self._loading or not self.document or self.document.kind != "rockets":
            return
        self.document.rocket_index = index
        self.document.metadata["selected_parts"] = []
        self.document.metadata["active_part"] = 0
        self._refresh_from_model()

    def _connections(self) -> tuple[list[tuple[int, int]], dict[int, str]]:
        if not self.document:
            return [], {}
        data = self.document.data
        if self.document.kind == "rockets":
            index = self.document.rocket_index if self.document.rocket_index is not None else 0
            source = data[index] if 0 <= index < len(data) and isinstance(data[index], dict) else {}
        else:
            source = data
        joints: list[tuple[int, int]] = []
        for joint in source.get("joints", []):
            if isinstance(joint, dict) and isinstance(joint.get("a"), int) and isinstance(joint.get("b"), int):
                joints.append((joint["a"], joint["b"]))
        stages: dict[int, str] = {}
        for stage in source.get("stages", []):
            if not isinstance(stage, dict):
                continue
            color = stage_color(stage.get("stageId", 0))
            for part_index in stage.get("partIndexes", []):
                if isinstance(part_index, int):
                    stages[part_index] = color
        return joints, stages

    def _sync_canvas(self, canvas: PartCanvas) -> None:
        joints, stages = self._connections()
        canvas.set_connections(joints, stages)

    def _compile(self) -> None:
        if not self.document:
            return
        self.compiled_text.setPlainText(serialize_json(self.document.data, self.settings.json_indent))
        linked = sorted({index for group in clean_link_groups(self.document) for index in group})
        self._sync_canvas(self.compile_canvas)
        self.compile_canvas.set_parts(active_parts(self.document), [], linked)

    def _copy_compiled(self) -> None:
        QApplication.clipboard().setText(self.compiled_text.toPlainText())
        self.statusBar().showMessage("已复制编译原文。", 3000)

    def _update_diagnostics(self) -> None:
        if not self.document:
            self.diagnostics.clear()
            return
        diagnostics = validate_document(self.document, self.settings.minimum_version)
        diagnostics.extend(branch_reference_errors(self.document))
        if not self.settings.warn_unknown_parts:
            diagnostics = [d for d in diagnostics if not d.message.startswith("未知零件版本")]
        lines = []
        for diagnostic in diagnostics:
            prefix = {"error": "错误", "warning": "警告", "info": "提示"}.get(diagnostic.level, diagnostic.level)
            lines.append(f"[{prefix}] {diagnostic.message}" + (f"  ({diagnostic.path})" if diagnostic.path else ""))
        self.diagnostics.setPlainText("\n".join(lines) if lines else "校验通过，没有发现问题。")
        errors = sum(1 for d in diagnostics if d.level == "error")
        warnings = sum(1 for d in diagnostics if d.level == "warning")
        self.statusBar().showMessage(f"校验：{errors} 错误，{warnings} 警告。", 4000)

    def _update_help(self) -> None:
        required, unknown = required_version(self.document) if self.document else ("—", [])
        commands = "".join(f"<tr><td><code>{name}</code></td><td>{desc}</td></tr>" for name, desc in COMMAND_HELP)
        fields = "".join(
            f"<tr><td><code>{path}</code></td><td>{spec.label}</td><td>{spec.description}</td></tr>"
            for path, spec in FIELD_SPECS.items()
        )
        unknown_text = "、".join(unknown) if unknown else "无"
        custom_json = (
            '{&quot;parts&quot;: {&quot;你的零件名&quot;: {&quot;kind&quot;:&quot;tank&quot;,'
            '&quot;width_field&quot;:&quot;width_original&quot;,&quot;height_field&quot;:&quot;height&quot;,'
            '&quot;fill&quot;:&quot;#f97316&quot;,&quot;accent&quot;:&quot;#fde68a&quot;}}}'
        )
        html = f"""
        <style>
          body {{ background:#0e141d; color:#dbe4f0; font-family:'Microsoft YaHei UI',sans-serif; line-height:1.65; }}
          h1,h2 {{ color:#f59e0b; }} code {{ color:#7dd3fc; background:#172033; padding:2px 5px; }}
          table {{ border-collapse:collapse; width:100%; margin:12px 0; }}
          td,th {{ border:1px solid #263244; padding:7px; text-align:left; vertical-align:top; }}
          th {{ background:#172033; }} .warn {{ color:#fbbf24; }} .ok {{ color:#4ade80; }}
        </style>
        <h1>hippo-SFSeditor</h1>
        <p>面向 Spaceflight Simulator 存档的开发者工具。所有覆盖写游戏文件的操作都会先备份到 <code>data/backups</code>。</p>
        <p class="ok">单文件版：<code>hippo-SFSeditor.exe</code> 与 <code>run.py</code> 同目录即可；设置、备份、导出都写在该目录旁边的 <code>data/</code>，不受 PyInstaller 临时解压目录影响。</p>
        <h2>快速开始</h2>
        <ol>
          <li>在左侧资料库双击蓝图、世界快照或行星数据；「零件图鉴」里双击零件可直接进入放置模式。</li>
          <li>画布始终显示 0.5 单位格线，1 单位与 5 单位线逐级加深；保存时会提示占位重叠。</li>
          <li>左键点零件选中/取消，点已选中零件拖动整组；左键拖空白处平移画布；右键拖矩形框选。</li>
          <li>左上角“＋ 新建元素”按游戏分类选零件，随后在画布上左键确定位置；拖到右下角垃圾桶删除。</li>
          <li>右上角切换工作模式（蓝图 / 世界快照 / 模组 / 应用配置）与布局（横向 / 纵向 / 分屏 / 单屏 / 多窗口 / 实时浮窗）。</li>
          <li>点击“锁定选择”固定批量目标，然后连续执行移动、改属性或区域复制。</li>
          <li>“区域复制”可把选区复制 n 遍，每遍叠加 X/Y 位移；勾选动态关联后改一个会同步其他副本。</li>
          <li>输入命令做批量操作，例如 <code>select Fuel Tank</code> 后 <code>fuel 0.5</code>。</li>
          <li>到“编译 / 预览”复制原文、缩放查看或导出 PNG。</li>
          <li>保存会写回当前文件；另存为和导出不会覆盖原文件。</li>
        </ol>
        <h2>快捷键</h2>
        <table>
          <tr><th>按键</th><th>功能</th></tr>
          <tr><td>Ctrl+O / Ctrl+S</td><td>导入 / 保存</td></tr>
          <tr><td>Ctrl+Shift+S</td><td>另存为</td></tr>
          <tr><td>Ctrl+E / Ctrl+Shift+E</td><td>导出 JSON / .sfs 包</td></tr>
          <tr><td>Ctrl+L</td><td>聚焦命令栏</td></tr>
          <tr><td>Ctrl+C / Ctrl+X / Ctrl+V</td><td>复制 / 剪切 / 粘贴（弹出关联选项）</td></tr>
          <tr><td>Ctrl+Shift+V</td><td>关联粘贴：粘贴后改一个，其他对应项同步</td></tr>
          <tr><td>Ctrl+D / Delete</td><td>原地复制 / 删除选中零件</td></tr>
          <tr><td>Ctrl+Shift+C</td><td>区域批量复制</td></tr>
          <tr><td>Ctrl+Shift+L</td><td>锁定 / 解除选择</td></tr>
          <tr><td>Ctrl+Shift+K / Ctrl+Shift+U</td><td>建立 / 解除动态关联</td></tr>
          <tr><td>右键拖动 / Ctrl+右键拖动</td><td>矩形框选 / 追加框选</td></tr>
          <tr><td>Ctrl+Return</td><td>应用 JSON</td></tr>
          <tr><td>F / 0</td><td>图形适应视图 / 重置缩放</td></tr>
          <tr><td>滚轮 / 中键拖动 / Shift+拖动</td><td>缩放 / 平移</td></tr>
          <tr><td>F1</td><td>打开本页</td></tr>
        </table>
        <h2>命令</h2>
        <table><tr><th>命令</th><th>说明</th></tr>{commands}</table>
        <h2>超大型建造：选择集、区域复制与动态关联</h2>
        <ul>
          <li><b>框选：</b>右键拖出矩形，只有包围盒完全在矩形内的零件才会入选；按住 Ctrl 可追加。</li>
          <li><b>锁定选择：</b>锁定后点击图形或零件列表不会改变批量目标，避免误选。当前活动零件仍可查看属性。</li>
          <li><b>区域复制：</b>例如 <code>copyn 20 10 0 link</code> 表示把选区向右复制 20 遍，每次 X 位移 10，并建立动态关联。</li>
          <li><b>动态关联：</b>关联合集内可有多条链，每条链连接若干对应零件。属性栏每行显示如 <code>关联合集1: 475&476;477&478</code>；改其中一个，只同步同一行的对应项。位置按位移同步，保留各副本相对位置；角度、缩放、其他字段按相同值同步。</li>
          <li><b>集合操作：</b>选中零件后可在属性栏把选中项加入链、移出选中项，或确认后解散整个集合。</li>
          <li><b>连接处理：</b>世界火箭复制时会复制选区内部的 joints 并重映射索引；跨选区的连接不会自动生成。</li>
          <li><b>会话边界：</b>动态关联只保存在当前编辑会话，不写入游戏 JSON。保存后重新打开需要重新建立关联。</li>
        </ul>
        <h2>渲染与 Mod 定义</h2>
        <ul>
          <li>零件使用从 blue-example3 零件总览图抠出的透明 PNG：柱形/梯形油箱按 <code>N.width_a / width_b</code> 选择，整流罩有/无底部卡槽分别绘制，拼接器按 <code>N.force_percent</code> 画正弦透明度半透膜；其余零件仍按真实字段程序绘制。</li>
          <li>世界火箭预览会画 <code>joints</code> 虚线和分级颜色点；<b>蓝图文件本身没有 joints</b>，由游戏按几何位置重算。</li>
          <li><b>Mods 扫描：</b>工具菜单可登记游戏 <code>Mods/</code> 下的 .pack、贴图包、自定义太阳系与 .dll；<code>.pack</code> 是 Unity AssetBundle，本工具不改写它。</li>
          <li><b>编辑器侧自定义外观：</b>在 <code>data/mods/*.json</code> 写 <code>{custom_json}</code>，然后点“重载自定义外观”。kind 可选 tank/capsule/cone/fairing/engine/strut/separator/parachute/heatshield/probe/docking/leg/wheel/rcs/generic。</li>
        </ul>
        <h2>JSON 语义与规范</h2>
        <p class="warn">SFS 没有官方机器可读规范。以下语义来自社区资料和真实样本；未知字段始终保留。不要删除不认识的字段。</p>
        <table><tr><th>路径</th><th>名称</th><th>说明</th></tr>{fields}</table>
        <h2>版本与兼容性</h2>
        <p>当前文件检测到的最高零件/字段需求：<b>{required}</b>。设置的最低版本：<b>{self.settings.minimum_version}</b>。</p>
        <p>未知零件：{unknown_text}。未知不等于兼容，也不等于不可用。</p>
        <ul>
          <li>1.4 起开放行星文件编辑；Big Probe 在 1.5 后失效。</li>
          <li>1.5.x 蓝图通常可被 1.6 加载；1.6 蓝图通常不能回到 1.5。</li>
          <li>1.6 零件新增 density，并新增 Rings / Oceans / Front clouds 模块。</li>
          <li>Planet Data 的 version 通常写 <code>"1.5"</code> 或 <code>"1.6"</code>，不要写完整补丁号。</li>
          <li>位置 1 单位 = 2 格；半格 = 0.25。旋转 30° 写作 330。</li>
          <li>修改 Rockets.txt 的 branch 时必须与 Branches.txt 的字符串键同步。</li>
        </ul>
        <h2>资料与边界</h2>
        <p>参考：SFS 官方论坛、Steam 社区指南、SFS Wiki，bundled 0.5.5.7 样本，以及 1.5.10 新样本（blue-example、My World 29 火箭 / 7780 零件、Custom Solar Systems/Example）。世界字段没有完整官方 schema，工具只做结构校验和明确规则检查，不承诺游戏一定接受所有修改。</p>
        <p class="warn">实测纠正：游戏自己会写 360° / 450° / 630° 旋转，这些不再报错；<code>burns</code> 是运行时烧蚀数据，字段树只截断显示、JSON 原文保留。<code>heat_on__for_creative_use</code> 是双下划线，不控制点火。</p>
        <p class="warn">需要登录或代理抓不到的资料（1.6 新样本、Wiki 贴图、Discord 讨论等）列在 <code>require.md</code>。下载后放进 <code>resource/</code> 并勾选对应项，工具会在下一轮把这些规则转成已证实规则。</p>
        <p><a href="https://spaceflight-simulator.fandom.com/wiki/Blueprint_Editing">Blueprint Editing</a> ·
        <a href="https://sfsforum.com/index.php?goto/post&amp;id=302739">Rockets/Branches 迁移教程</a> ·
        <a href="https://spaceflight-simulator.fandom.com/wiki/Changelog">版本记录</a></p>
        """
        self.help_browser.setHtml(html)

    def _new_blueprint(self) -> None:
        """新建空白蓝图：只有 parts 空数组，保存时用另存为落盘。"""
        def create() -> None:
            from .core import Document
            data = {"parts": [], "version": getattr(self.settings, "minimum_version", "1.5")}
            doc = Document(path=None, data=data, kind="blueprint", dirty=True)
            self._set_document(doc)
            self.statusBar().showMessage("已新建空白蓝图：用「＋ 新建元素」放置零件，Ctrl+S 另存。", 4000)

        self._confirm_discard_then(create)

    def _duplicate_blueprint(self) -> None:
        """复制当前蓝图：深拷贝数据，路径清空（不覆盖原文件）。"""
        if not self.document or self.document.kind != "blueprint":
            QMessageBox.information(self, "复制蓝图", "先打开一个蓝图再复制。")
            return

        def create() -> None:
            from .core import Document
            doc = Document(path=None, data=self.document.clone_data(), kind="blueprint",
                           version=self.document.version, dirty=True)
            doc.metadata = dict(self.document.metadata)
            doc.metadata["selected_parts"] = []
            self._set_document(doc)
            self.statusBar().showMessage("已复制蓝图（未落盘）。Ctrl+S 另存为新文件。", 4000)

        self._confirm_discard_then(create)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入 JSON / SFS", self._last_directory, "SFS 文件 (*.json *.txt *.bp *.sfs);;所有文件 (*.*)")
        if not path:
            return
        self._confirm_discard_then(lambda: self._import_path(Path(path)))

    def _import_path(self, path: Path) -> None:
        try:
            document = import_sfs(path) if path.suffix.lower() == ".sfs" else load_document(path)
        except (OSError, SfsFormatError) as exc:
            QMessageBox.critical(self, "导入失败", str(exc))
            return
        if document.kind == "rockets" and document.data:
            document.rocket_index = 0
        self._set_document(document)
        self.statusBar().showMessage(f"已导入 {path.name}", 3000)

    def _save(self) -> None:
        if not self.document:
            return
        if self.document.path is None:
            self._save_as()
            return
        if not self._confirm_save_with_errors():
            return
        try:
            save_document(self.document, self.settings)
        except OSError as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self._update_header()
        self.statusBar().showMessage(f"已保存并备份：{self.document.path}", 5000)

    def _save_as(self) -> None:
        if not self.document:
            return
        suggested = self.document.title
        if self.document.kind == "blueprint" and not suggested.lower().endswith(".json"):
            suggested = str(Path(suggested).with_suffix(".json"))
        path, _ = QFileDialog.getSaveFileName(self, "另存为", str(Path(self._last_directory) / suggested), "JSON (*.json *.txt);;所有文件 (*.*)")
        if not path:
            return
        if not self._confirm_save_with_errors():
            return
        old_path = self.document.path
        self.document.path = Path(path)
        try:
            save_document(self.document, self.settings)
        except OSError as exc:
            self.document.path = old_path
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self._refresh_library()
        self._update_header()
        self.statusBar().showMessage(f"已另存为 {path}", 4000)

    def _confirm_save_with_errors(self) -> bool:
        if not self.document:
            return False
        diagnostics = validate_document(self.document, self.settings.minimum_version)
        diagnostics.extend(branch_reference_errors(self.document))
        errors = [d for d in diagnostics if d.level == "error"]
        if errors:
            text = "\n".join(d.message for d in errors[:8])
            answer = QMessageBox.question(self, "校验存在错误", "仍要保存吗？游戏可能拒绝加载。\n\n" + text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False

        # SFS 不强制零件互不重叠，但重叠时这里给一次明确提示
        parts = active_parts(self.document) if self.document else []
        pairs = footprint_overlaps(parts)
        if pairs:
            text = "\n".join(describe_overlap(parts, pair) for pair in pairs[:8])
            answer = QMessageBox.question(
                self, "占位重叠", f"检测到 {len(pairs)} 处占位重叠。SFS 仍会保存，但游戏内可能挤压/遮挡。\n\n{text}\n\n仍要保存吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        return True

    def _export_json(self) -> None:
        if not self.document:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 JSON", str(Path(self._last_directory) / "export.json"), "JSON (*.json);;所有文件 (*.*)")
        if not path:
            return
        try:
            Path(path).write_text(serialize_json(self.document.data, self.settings.json_indent), encoding="utf-8")
        except OSError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {path}", 4000)

    def _export_sfs(self) -> None:
        if not self.document:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出 .sfs 包", str(Path(self._last_directory) / "export.sfs"), "SFS 包 (*.sfs)")
        if not path:
            return
        preview = DATA_DIR / ".preview_temp.png"
        try:
            self.compile_canvas.export_image(preview, 1200)
            export_sfs(self.document, Path(path), preview.read_bytes())
        except (OSError, SfsFormatError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        finally:
            preview.unlink(missing_ok=True)
        self.statusBar().showMessage(f"已导出 {path}", 4000)

    def _export_image(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "导出效果图", str(Path(self._last_directory) / "preview.png"), "PNG (*.png)")
        if not path:
            return
        try:
            self.compile_canvas.export_image(Path(path))
        except (OSError, SfsFormatError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        self.statusBar().showMessage(f"已导出 {path}", 4000)

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.settings.save()
            except OSError as exc:
                QMessageBox.critical(self, "设置保存失败", str(exc))
                return
            self.canvas.set_snap(self.settings.grid_snap)
            self._refresh_library()
            self._update_help()
            self._update_diagnostics()
            self.statusBar().showMessage("设置已保存。", 3000)

    def _bind_directory(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择包含 Spaceflight Simulator.exe 的目录", self.settings.game_directory)
        if not path:
            return
        self.settings.game_directory = path
        self.settings.save()
        self._refresh_library()
        self._update_help()
        exe = Path(path) / "Spaceflight Simulator.exe"
        if not exe.exists():
            self.statusBar().showMessage("目录已绑定，但没找到 Spaceflight Simulator.exe；请确认选择的是主目录。", 6000)
        else:
            self.statusBar().showMessage("目录已绑定，存档与行星数据已扫描。", 4000)

    def _scan_mods(self, silent: bool = False) -> None:
        report = scan_game_mods(self.settings.game_directory)
        sources = scan_reference_sources(Path(__file__).resolve().parents[1])
        report.reference_sources = sources.reference_sources
        summary = report.summary()
        if hasattr(self, "mode_hint"):
            self.mode_hint.setPlainText(summary)
        if not silent:
            QMessageBox.information(self, "Mods 扫描", summary)

    def _reload_custom_shapes(self, silent: bool = False) -> None:
        self.custom_shapes = load_custom_shapes(DATA_DIR)
        self.canvas.set_custom_shapes(self.custom_shapes)
        self.compile_canvas.set_custom_shapes(self.custom_shapes)
        parts = active_parts(self.document) if self.document else []
        linked = sorted({index for group in clean_link_groups(self.document) for index in group}) if self.document else []
        self.canvas.set_parts(parts, self.document.metadata.get("selected_parts", []) if self.document else [], linked)
        self.compile_canvas.set_parts(parts, [], linked)
        if not silent:
            QMessageBox.information(self, "自定义外观", f"已加载 {len(self.custom_shapes)} 个自定义零件定义。")

    def _confirm_discard_then(self, callback) -> None:
        if self.document and self.document.dirty:
            answer = QMessageBox.question(self, "未保存的修改", "当前文档有未保存修改。继续会丢失这些修改。", QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Discard:
                return
        callback()

    def closeEvent(self, event: QCloseEvent) -> None:
        # 关闭独立窗口前先标记，避免事件过滤器把 page 移回标签引发重入
        self._closing = True
        for window in list(getattr(self, "_top_windows", {}).values()):
            try:
                window.close()
            except RuntimeError:
                pass
        self._top_windows = {}
        if self.document and self.document.dirty:
            answer = QMessageBox.question(self, "未保存的修改", "退出前有未保存修改。确定退出？", QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Save:
                self._save()
                if self.document and self.document.dirty:
                    event.ignore()
                    return
            elif answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        super().closeEvent(event)
