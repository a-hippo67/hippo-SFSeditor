from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QLineF, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QStandardItemModel,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGraphicsItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .core import SfsFormatError, active_parts, parse_json_text
from .part_visual import PartVisual, visual_for
from .semantics import FIELD_SPECS, field_label, walk_fields
from .storage import Settings


class JsonHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.rules = []
        key_format = QTextCharFormat()
        key_format.setForeground(QColor("#2f6feb"))
        key_format.setFontWeight(QFont.Weight.Bold)
        string_format = QTextCharFormat()
        string_format.setForeground(QColor("#16794a"))
        number_format = QTextCharFormat()
        number_format.setForeground(QColor("#b45309"))
        literal_format = QTextCharFormat()
        literal_format.setForeground(QColor("#9f1239"))
        null_format = QTextCharFormat()
        null_format.setForeground(QColor("#6b7280"))
        import re
        self.rules = [
            (re.compile(r'(?P<key>"(?:\\.|[^"\\])*")(?=\s*:)'), key_format),
            (re.compile(r'"(?:\\.|[^"\\])*"'), string_format),
            (re.compile(r'(?<![\w"])-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?(?![\w"])'), number_format),
            (re.compile(r'\b(?:true|false)\b'), literal_format),
            (re.compile(r'\b(?:null|NaN|Infinity|-Infinity)\b'), null_format),
        ]

    def highlightBlock(self, text: str) -> None:
        key_ranges = [match.span(1) for pattern, fmt in self.rules[:1] for match in pattern.finditer(text)]
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                if any(start <= match.start() and match.end() <= end for start, end in key_ranges):
                    continue
                self.setFormat(match.start(), match.end() - match.start(), fmt)


class JsonCodeEdit(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFont("Cascadia Code", 11))
        self.setTabStopDistance(28)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.highlighter = JsonHighlighter(self.document())


def visual_path(visual: PartVisual, scale: float) -> QPainterPath:
    """Build the clickable silhouette for a part visual in scene pixels."""
    width = max(6.0, visual.width * scale)
    height = max(6.0, visual.height * scale)
    left, top = -width / 2, -height / 2
    path = QPainterPath()
    kind = visual.kind
    if kind == "capsule":
        path.moveTo(left, height / 2)
        path.lineTo(left, -height / 6)
        path.cubicTo(left, -height * 0.75, -left, -height * 0.75, -left, -height / 6)
        path.lineTo(-left, height / 2)
        path.closeSubpath()
    elif kind in {"cone", "fairing"}:
        path.moveTo(left, height / 2)
        path.lineTo(width * 0.18, -height / 2)
        path.lineTo(-width * 0.18, -height / 2)
        path.lineTo(-left, height / 2)
        path.closeSubpath()
    elif kind == "engine":
        path.moveTo(left, -height / 2)
        path.lineTo(-left, -height / 2)
        path.lineTo(width * 0.3, height / 2)
        path.lineTo(-width * 0.3, height / 2)
        path.closeSubpath()
    elif kind == "parachute":
        path.moveTo(left, height / 2)
        path.quadTo(0, -height * 0.95, -left, height / 2)
        path.closeSubpath()
    elif kind == "heatshield":
        path.moveTo(left, height / 6)
        path.quadTo(0, -height, -left, height / 6)
        path.lineTo(-left, height / 2)
        path.lineTo(left, height / 2)
        path.closeSubpath()
    elif kind == "probe":
        path.moveTo(left * 0.6, -height / 2)
        path.lineTo(-left * 0.6, -height / 2)
        path.lineTo(-left, 0)
        path.lineTo(-left * 0.6, height / 2)
        path.lineTo(left * 0.6, height / 2)
        path.lineTo(left, 0)
        path.closeSubpath()
    elif kind == "wheel":
        path.addEllipse(QRectF(left, top, width, height))
    else:
        path.addRect(QRectF(left, top, width, height))
    return path


_SPRITE_CACHE: dict[str, QPixmap] = {}


def sprite_pixmap(name: str) -> QPixmap | None:
    if not name:
        return None
    if name in _SPRITE_CACHE:
        pixmap = _SPRITE_CACHE[name]
        return pixmap if not pixmap.isNull() else None
    roots = [Path(os.environ.get("SFSEDITOR_APP_DIR", Path(__file__).resolve().parents[1]))]
    if getattr(sys, "frozen", False):
        roots.insert(0, Path(getattr(sys, "_MEIPASS", ".")))
    path = next((root / "assets" / "sprites" / f"{name}.png" for root in roots if (root / "assets" / "sprites" / f"{name}.png").exists()), None)
    pixmap = QPixmap(str(path)) if path else QPixmap()
    _SPRITE_CACHE[name] = pixmap
    return pixmap if not pixmap.isNull() else None


class PartCanvas(QGraphicsView):
    selectionChanged = Signal(list)
    partMoved = Signal(int, float, float)
    partsMoved = Signal(list, float, float)
    viewChanged = Signal()
    insertRequested = Signal(str, float, float)
    deleteRequested = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.scene.selectionChanged.connect(self._scene_selection_changed)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QBrush(QColor("#0e141d")))
        self._items: list[QGraphicsItem] = []
        self._parts: list[dict] = []
        self._selected: set[int] = set()
        self._panning = False
        self._pan_start = QPointF()
        self._drag_item: QGraphicsItem | None = None
        self._drag_start = QPointF()
        self._drag_origin = QPointF()
        self._drag_origins: dict[int, QPointF] = {}
        self._marquee_item: QGraphicsRectItem | None = None
        self._marquee_start = QPointF()
        self._selecting = False
        self._grid_step = 20.0
        self._snap = True
        self._read_only = False
        self._selection_locked = False
        self._linked: set[int] = set()
        self._custom_shapes: dict[str, dict] = {}
        self._joints: list[tuple[int, int]] = []
        self._stage_indexes: dict[int, str] = {}
        self._stacked_fairings: set[int] = set()
        self._empty_text = "导入蓝图或世界火箭快照后显示预览"
        self._place_name: str | None = None
        self._pan_click_pos: QPointF | None = None
        self._setup_trash()
        self.setMouseTracking(True)

    def _setup_trash(self) -> None:
        from PySide6.QtWidgets import QLabel

        self.trash_zone = QLabel("🗑 拖到此处删除", self.viewport())
        self.trash_zone.setObjectName("trashZone")
        self.trash_zone.setStyleSheet(
            "QLabel#trashZone { border:2px dashed #f87171; border-radius:8px; color:#fca5a5;"
            " background:rgba(80,20,25,170); padding:6px; font-size:12px; }"
        )
        self.trash_zone.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.trash_zone.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.trash_zone.hide()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        hint = self.trash_zone.sizeHint()
        self.trash_zone.setGeometry(QRect(self.viewport().width() - hint.width() - 14, self.viewport().height() - hint.height() - 14, hint.width(), hint.height()))

    def begin_placement(self, name: str) -> None:
        self._place_name = name
        self.setCursor(Qt.CursorShape.CrossCursor)

    def cancel_placement(self) -> None:
        self._place_name = None
        self.unsetCursor()

    def is_placing(self) -> bool:
        return self._place_name is not None

    def set_snap(self, enabled: bool) -> None:
        self._snap = enabled

    def set_read_only(self, read_only: bool) -> None:
        self._read_only = read_only

    def set_selection_locked(self, locked: bool) -> None:
        self._selection_locked = locked
        for item in self._items:
            item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, not locked)

    def set_linked(self, indices: list[int]) -> None:
        self._linked = set(indices)

    def set_custom_shapes(self, shapes: dict[str, dict]) -> None:
        self._custom_shapes = shapes

    def set_connections(self, joints: list[tuple[int, int]] | None = None, stages: dict[int, str] | None = None) -> None:
        self._joints = list(joints or [])
        self._stage_indexes = dict(stages or {})

    def set_parts(self, parts: list[dict], selected: list[int] | None = None, linked: list[int] | None = None) -> None:
        self._parts = parts
        self._selected = set(selected or [])
        self._linked = set(linked or [])
        # Fairings stacked on top of another same-diameter fairing hide the
        # bottom locating lip in game.
        fairings = {}
        for index, part in enumerate(parts):
            if str(part.get("n", "")) in {"Fairing", "Fairing Cone"}:
                pos = part.get("p", {}) if isinstance(part.get("p"), dict) else {}
                fairings[index] = (float(pos.get("x", 0) or 0), float(pos.get("y", 0) or 0))
        self._stacked_fairings = set()
        for index, (x, y) in fairings.items():
            if any(other != index and abs(ox - x) < 0.6 and 0 < oy - y < 4 for other, (ox, oy) in fairings.items()):
                self._stacked_fairings.add(index)
        self._rebuild()

    def clear_canvas(self, text: str | None = None) -> None:
        self._parts = []
        self._selected.clear()
        self._empty_text = text or self._empty_text
        self._rebuild()

    def selected_indices(self) -> list[int]:
        return sorted(self._selected)

    def _scene_selection_changed(self) -> None:
        self._selected = {item.index for item in self.scene.selectedItems() if isinstance(item, PartItem)}

    def _rebuild(self) -> None:
        self.scene.clear()
        self._items = []
        self._draw_grid()
        if not self._parts:
            self.scene.addText(self._empty_text).setDefaultTextColor(QColor("#6b7a90"))
            return
        bounds = QRectF()
        for index, part in enumerate(self._parts):
            item = self._make_part_item(index, part)
            item.stage_color = self._stage_indexes.get(index, "")
            self.scene.addItem(item)
            self._items.append(item)
            bounds = bounds.united(item.sceneBoundingRect())
        joint_pen = QPen(QColor("#475569"), 1.2, Qt.PenStyle.DashLine)
        for a, b in self._joints:
            if 0 <= a < len(self._items) and 0 <= b < len(self._items):
                line = self.scene.addLine(QLineF(self._items[a].pos(), self._items[b].pos()), joint_pen)
                line.setZValue(-1)
        if not bounds.isValid():
            bounds = QRectF(-100, -100, 200, 200)
        margin = max(bounds.width(), bounds.height()) * 0.18 + 60
        self.scene.setSceneRect(bects_adjusted(bounds, margin))
        if self.scene.views():
            self.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def _draw_grid(self) -> None:
        rect = QRectF(-4000, -4000, 8000, 8000)
        pen_minor = QPen(QColor("#182231"), 0)
        pen_major = QPen(QColor("#243247"), 0)
        step = self._grid_step
        for x in range(-4000, 4001, int(step)):
            self.scene.addLine(x, -4000, x, 4000, pen_major if x % (step * 5) == 0 else pen_minor)
        for y in range(-4000, 4001, int(step)):
            self.scene.addLine(-4000, y, 4000, y, pen_major if y % (step * 5) == 0 else pen_minor)

    def _make_part_item(self, index: int, part: dict) -> QGraphicsItem:
        name = str(part.get("n", "Part"))
        pos = part.get("p", {}) if isinstance(part.get("p"), dict) else {}
        orientation = part.get("o", {}) if isinstance(part.get("o"), dict) else {}
        x = float(pos.get("x", 0) or 0)
        y = float(pos.get("y", 0) or 0)
        angle = float(orientation.get("z", 0) or 0)
        visual = visual_for(part, self._custom_shapes)
        if index in self._stacked_fairings and visual.sprite == "fairing_notch":
            visual = PartVisual(
                visual.kind, visual.width, visual.height, visual.fill, visual.stroke,
                visual.accent, visual.fuel, visual.flame, visual.fragment, visual.custom,
                "fairing_plain", visual.membrane,
            )
        pixel_scale = self._grid_step
        path = visual_path(visual, pixel_scale)
        item = PartItem(index, name, path, visual, index in self._linked)
        item.setPos(x * pixel_scale, -y * pixel_scale)
        item.setRotation(-angle)
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, not self._selection_locked)
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not self._read_only)
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        item.setZValue(2 if index in self._selected else 1)
        item.setSelected(index in self._selected)
        return item

    def mousePressEvent(self, event) -> None:
        if self._place_name and event.button() == Qt.MouseButton.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            x = scene_pos.x() / self._grid_step
            y = -scene_pos.y() / self._grid_step
            if self._snap:
                x, y = round(x * 4) / 4, round(y * 4) / 4
            name, self._place_name = self._place_name, None
            self.unsetCursor()
            self.insertRequested.emit(name, x, y)
            event.accept()
            return
        middle_pan = event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton and event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        if middle_pan:
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton and not self._read_only:
            self._selecting = True
            self._marquee_start = self.mapToScene(event.position().toPoint())
            self._marquee_item = QGraphicsRectItem(QRectF(self._marquee_start, self._marquee_start).normalized())
            self._marquee_item.setBrush(QBrush(QColor(245, 158, 11, 45)))
            self._marquee_item.setPen(QPen(QColor("#f59e0b"), 1.5))
            self._marquee_item.setZValue(1000)
            self.scene.addItem(self._marquee_item)
            event.accept()
            return
        item = self.itemAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton:
            ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
            if not isinstance(item, PartItem):
                # Empty canvas: pan, and clear selection on click without movement.
                self._panning = True
                self._pan_click_pos = event.position()
                self._pan_start = event.position()
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
            if self._selection_locked and item.index not in self._selected:
                event.accept()
                return
            if item.index not in self._selected:
                if not ctrl:
                    self.scene.clearSelection()
                item.setSelected(True)
            elif ctrl:
                item.setSelected(False)
            if not self._read_only and item.isSelected():
                self._drag_item = item
                self._drag_start = self.mapToScene(event.position().toPoint())
                self._drag_origin = item.pos()
                indices = sorted(self._selected)
                self._drag_origins = {index: self._items[index].pos() for index in indices}
                self.trash_zone.show()
            self.selectionChanged.emit(self.selected_indices())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._selecting and self._marquee_item is not None:
            current = self.mapToScene(event.position().toPoint())
            self._marquee_item.setRect(QRectF(self._marquee_start, current).normalized())
            event.accept()
            return
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        if self._drag_item is not None and self._drag_origins:
            scene_pos = self.mapToScene(event.position().toPoint())
            delta = scene_pos - self._drag_start
            if self._snap:
                delta = QPointF(
                    round(delta.x() / self._grid_step * 4) / 4 * self._grid_step,
                    round(delta.y() / self._grid_step * 4) / 4 * self._grid_step,
                )
            for index, origin in self._drag_origins.items():
                self._items[index].setPos(origin + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._selecting and event.button() == Qt.MouseButton.RightButton:
            rect = self._marquee_item.rect() if self._marquee_item else QRectF()
            if self._marquee_item is not None:
                self.scene.removeItem(self._marquee_item)
                self._marquee_item = None
            self._selecting = False
            if not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.scene.clearSelection()
            for item in self._items:
                if rect.contains(item.sceneBoundingRect()):
                    item.setSelected(True)
            self.selectionChanged.emit(self.selected_indices())
            self.viewChanged.emit()
            event.accept()
            return
        if self._panning:
            self._panning = False
            self.unsetCursor()
            if self._pan_click_pos is not None and (event.position() - self._pan_click_pos).manhattanLength() < 3:
                self.scene.clearSelection()
                self.selectionChanged.emit([])
            self._pan_click_pos = None
            event.accept()
            return
        if self._drag_item is not None and event.button() == Qt.MouseButton.LeftButton:
            item = self._drag_item
            self._drag_item = None
            delta = item.pos() - self._drag_origin
            if self._snap:
                dx = round(delta.x() / self._grid_step * 4) / 4
                dy = round(delta.y() / self._grid_step * 4) / 4
                delta = QPointF(dx * self._grid_step, dy * self._grid_step)
            if self._snap and delta != QPointF():
                for index, origin in self._drag_origins.items():
                    self._items[index].setPos(origin + delta)
            indices = sorted(self._drag_origins)
            if self.trash_zone.isVisible() and self.trash_zone.geometry().contains(event.position().toPoint()):
                self.trash_zone.hide()
                for index, origin in self._drag_origins.items():
                    self._items[index].setPos(origin)
                self._drag_origins = {}
                self.deleteRequested.emit(indices)
                event.accept()
                return
            if delta != QPointF():
                dx = delta.x() / self._grid_step
                dy = -delta.y() / self._grid_step
                self.partsMoved.emit(indices, dx, dy)
            self._drag_origins = {}
            self.trash_zone.hide()
        super().mouseReleaseEvent(event)
        self.selectionChanged.emit(self.selected_indices())
        self.viewChanged.emit()

    def wheelEvent(self, event) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)
        self.viewChanged.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_F:
            self.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        elif event.key() == Qt.Key.Key_0:
            self.resetTransform()
        else:
            super().keyPressEvent(event)

    def export_image(self, target: Path, width: int = 1600) -> None:
        rect = self.scene.sceneRect()
        if rect.isEmpty():
            rect = QRectF(-100, -100, 200, 200)
        scale = width / max(1.0, rect.width())
        height = max(1, int(rect.height() * scale))
        image = QPixmap(width, height)
        image.fill(QColor("#0e141d"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        self.scene.render(painter, QRectF(0, 0, rect.width(), rect.height()), rect)
        painter.end()
        if not image.save(str(target), "PNG"):
            raise SfsFormatError(f"无法保存效果图：{target}")


class PartItem(QGraphicsItem):
    def __init__(self, index: int, name: str, path: QPainterPath, visual: PartVisual, linked: bool = False):
        super().__init__()
        self.index = index
        self.name = name
        self.path = path
        self.visual = visual
        self.linked = linked
        self.stage_color = ""
        self._label = None

    def boundingRect(self) -> QRectF:
        extra = 6.0 + (8.0 if self.visual.flame else 0.0)
        return self.path.boundingRect().adjusted(-extra, -extra, extra, extra)

    def shape(self) -> QPainterPath:
        return self.path

    def paint(self, painter: QPainter, option, widget=None) -> None:
        visual = self.visual
        bounds = self.path.boundingRect()
        fill = QColor(visual.fill)
        if self.isSelected():
            fill = fill.lighter(140)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(fill))
        painter.drawPath(self.path)

        if visual.kind == "tank" and visual.fuel is not None:
            fuel = max(0.0, min(1.2, visual.fuel))
            painter.save()
            painter.setClipPath(self.path)
            painter.setClipping(True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(visual.accent)))
            height = bounds.height() * min(1.0, fuel)
            painter.drawRect(QRectF(bounds.left(), bounds.bottom() - height, bounds.width(), height))
            painter.restore()
            painter.setPen(QPen(QColor("#0b1220"), 0.8))
            painter.drawLine(bounds.center().x(), bounds.top(), bounds.center().x(), bounds.bottom())

        if visual.kind == "engine":
            painter.setPen(QPen(QColor(visual.accent), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(bounds.adjusted(bounds.width() * 0.28, bounds.height() * 0.15, -bounds.width() * 0.28, -bounds.height() * 0.35))
            if visual.flame:
                painter.setPen(Qt.PenStyle.NoPen)
                flame_color = QColor("#fb923c")
                flame_color.setAlpha(190)
                painter.setBrush(QBrush(flame_color))
                flame = QPainterPath()
                flame.moveTo(bounds.center().x() - bounds.width() * 0.18, bounds.bottom())
                flame.lineTo(bounds.center().x() + bounds.width() * 0.18, bounds.bottom())
                flame.lineTo(bounds.center().x(), bounds.bottom() + bounds.height() * 0.55)
                flame.closeSubpath()
                painter.drawPath(flame)

        if visual.kind == "strut":
            painter.setPen(QPen(QColor(visual.accent), 1.6))
            for x in (bounds.left() + 2, bounds.right() - 2):
                painter.drawLine(x, bounds.top(), x, bounds.bottom())

        if visual.kind == "separator":
            painter.setPen(QPen(QColor(visual.accent), 1.8, Qt.PenStyle.DashLine))
            painter.drawLine(bounds.left(), bounds.center().y(), bounds.right(), bounds.center().y())
            if visual.membrane > 0:
                # SFS separator deploys a translucent film above the ring;
                # opacity follows a sine distribution over its height.
                strips = 24
                height = bounds.height() * 2.5
                left = bounds.left()
                width = bounds.width()
                for i in range(strips):
                    t = (i + 0.5) / strips
                    color = QColor("#93c5fd")
                    color.setAlpha(int(90 * visual.membrane * math.sin(math.pi * t)))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(color))
                    painter.drawRect(QRectF(left, bounds.top() - height * (1 - t), width, height / strips + 0.6))

        if visual.kind == "parachute":
            painter.setPen(QPen(QColor("#7f1d1d"), 1.0))
            painter.drawLine(bounds.left(), bounds.bottom(), bounds.center().x(), bounds.top() + 2)
            painter.drawLine(bounds.right(), bounds.bottom(), bounds.center().x(), bounds.top() + 2)

        if visual.kind == "probe":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(visual.accent)))
            painter.drawEllipse(bounds.center(), 2.5, 2.5)

        if self.stage_color:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(self.stage_color)))
            painter.drawEllipse(QRectF(bounds.left() - 1, bounds.top() - 1, 5, 5))

        pixmap = sprite_pixmap(visual.sprite)
        if pixmap is not None:
            painter.drawPixmap(bounds, pixmap, QRectF(pixmap.rect()))

        pen = QPen(QColor("#f8fafc") if self.isSelected() else QColor("#0b1220"), 1.5)
        if self.linked:
            pen = QPen(QColor("#22d3ee"), 2.0, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and self.scene() and self.scene().views():
            view = self.scene().views()[0]
            if isinstance(view, PartCanvas) and view._snap and view._drag_item is self:
                pos = value.toPointF()
                pos.setX(round(pos.x() / view._grid_step * 4) / 4 * view._grid_step)
                pos.setY(round(pos.y() / view._grid_step * 4) / 4 * view._grid_step)
                return pos
        return super().itemChange(change, value)


def bects_adjusted(rect: QRectF, amount: float) -> QRectF:
    return rect.adjusted(-amount, -amount, amount, amount)


class PropertyEditor(QTreeWidget):
    valueChanged = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(3)
        self.setHeaderLabels(["字段", "值", "语义 / 约束"])
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.setUniformRowHeights(True)
        self._part: dict | None = None
        self.itemChanged.connect(self._on_item_changed)

    def set_part(self, part: dict | None) -> None:
        self._part = part
        self.blockSignals(True)
        self.clear()
        if part is None:
            self.blockSignals(False)
            return
        rows: list[tuple[str, Any, str]] = [
            ("n", part.get("n", ""), FIELD_SPECS["n"].description),
            ("p.x", part.get("p", {}).get("x", 0.0), FIELD_SPECS["p.x"].description),
            ("p.y", part.get("p", {}).get("y", 0.0), FIELD_SPECS["p.y"].description),
            ("o.x", part.get("o", {}).get("x", 1.0), FIELD_SPECS["o.x"].description),
            ("o.y", part.get("o", {}).get("y", 1.0), FIELD_SPECS["o.y"].description),
            ("o.z", part.get("o", {}).get("z", 0.0), FIELD_SPECS["o.z"].description),
        ]
        for section in ("N", "T", "B"):
            values = part.get(section)
            if isinstance(values, dict):
                for key, value in values.items():
                    path = f"{section}.{key}"
                    spec = FIELD_SPECS.get(path)
                    rows.append((path, value, spec.description if spec else "零件原始字段；语义未完全确认。"))
        known = {"n", "p", "o", "N", "T", "B"}
        for key, value in part.items():
            if key not in known:
                rows.append((key, value, "额外字段；编辑器中保留且原样写回。"))
        for path, value, description in rows:
            item = QTreeWidgetItem(self, [field_label(path), json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value), description])
            item.setData(0, Qt.ItemDataRole.UserRole, path)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if isinstance(value, bool):
                combo = QComboBox()
                combo.addItems(["false", "true"])
                combo.setCurrentText(str(value).lower())
                combo.currentTextChanged.connect(lambda text, i=item: self._set_combo_value(i, text))
                self.setItemWidget(item, 1, combo)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                item.setData(1, Qt.ItemDataRole.UserRole + 1, value)
        self.expandAll()
        self.blockSignals(False)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 1 or self._part is None or self.signalsBlocked():
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        text = item.text(1)
        try:
            value = parse_json_text(text, path)
        except SfsFormatError:
            value = text.strip('"')
        original = item.data(1, Qt.ItemDataRole.UserRole + 1)
        item.setData(1, Qt.ItemDataRole.UserRole + 1, value)
        self.valueChanged.emit(path, value)

    def _set_combo_value(self, item: QTreeWidgetItem, text: str) -> None:
        path = item.data(0, Qt.ItemDataRole.UserRole)
        item.setText(1, text)
        self.valueChanged.emit(path, text == "true")


class LinkPanel(QWidget):
    """Lists every parallel link as one row: 0&3;1&4;2&5."""

    joinRequested = Signal(int)
    removeRequested = Signal(int)
    dissolveRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setToolTip("每一行是一个关联合集；& 连接对应模块，; 分隔不同模块")
        layout.addWidget(self.list)
        row = QHBoxLayout()
        self.join_button = QPushButton("选中项加入链")
        self.remove_button = QPushButton("移出选中项")
        self.dissolve_button = QPushButton("解散集合")
        row.addWidget(self.join_button)
        row.addWidget(self.remove_button)
        row.addWidget(self.dissolve_button)
        layout.addLayout(row)
        self.join_button.clicked.connect(lambda: self._emit(self.joinRequested))
        self.remove_button.clicked.connect(lambda: self._emit(self.removeRequested))
        self.dissolve_button.clicked.connect(lambda: self._emit(self.dissolveRequested))

    def _emit(self, signal: Signal) -> None:
        item = self.list.currentItem()
        if item is not None:
            signal.emit(int(item.data(Qt.ItemDataRole.UserRole)))

    def set_sets(self, lines: list[str]) -> None:
        self.list.clear()
        for index, line in enumerate(lines):
            item = QListWidgetItem(f"关联合集{index + 1}: {line}")
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setToolTip(line)
            self.list.addItem(item)


class JsonFieldTree(QTreeWidget):
    valueChanged = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setColumnCount(3)
        self.setHeaderLabels(["字段", "值", "语义 / 约束"])
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._data: Any = None
        self.itemChanged.connect(self._on_item_changed)

    def set_data(self, data: Any) -> None:
        self._data = data
        self.blockSignals(True)
        self.clear()
        count = 0
        for path, value in walk_fields(data):
            if isinstance(value, (dict, list)):
                continue
            spec = FIELD_SPECS.get(path)
            text = str(value).lower() if isinstance(value, bool) else str(value)
            if len(text) > 120:
                text = text[:120] + "…（原始值保留在 JSON 中）"
            item = QTreeWidgetItem(self, [field_label(path), text, spec.description if spec else "原始字段；语义未完全确认。"])
            item.setData(0, Qt.ItemDataRole.UserRole, path)
            item.setData(1, Qt.ItemDataRole.UserRole + 1, value)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            if isinstance(value, bool):
                combo = QComboBox()
                combo.addItems(["false", "true"])
                combo.setCurrentText(str(value).lower())
                combo.currentTextChanged.connect(lambda text, i=item: self._set_combo_value(i, text))
                self.setItemWidget(item, 1, combo)
            count += 1
            if count >= 500:
                break
        self.blockSignals(False)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 1 or self._data is None or self.signalsBlocked():
            return
        path = item.data(0, Qt.ItemDataRole.UserRole)
        text = item.text(1)
        try:
            value = parse_json_text(text, path)
        except SfsFormatError:
            value = text
        item.setData(1, Qt.ItemDataRole.UserRole + 1, value)
        self.valueChanged.emit(path, value)

    def _set_combo_value(self, item: QTreeWidgetItem, text: str) -> None:
        item.setText(1, text)
        self.valueChanged.emit(item.data(0, Qt.ItemDataRole.UserRole), text == "true")


class CommandBar(QWidget):
    commandRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel(">")
        self.label.setStyleSheet("color:#f59e0b;font-weight:bold;")
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("输入命令，例如 move 0 0.25；help 查看全部")
        self.edit.returnPressed.connect(self._submit)
        layout.addWidget(self.label)
        layout.addWidget(self.edit)

    def _submit(self) -> None:
        text = self.edit.text().strip()
        if text:
            self.commandRequested.emit(text)
            self.edit.clear()


class CopyRegionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("区域批量复制")
        self.resize(420, 260)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.count = QSpinBox()
        self.count.setRange(1, 10000)
        self.count.setValue(4)
        form.addRow("复制次数", self.count)
        self.dx = QDoubleSpinBox()
        self.dx.setRange(-1000000.0, 1000000.0)
        self.dx.setDecimals(4)
        self.dx.setSingleStep(0.25)
        self.dx.setValue(10.0)
        form.addRow("每次 X 位移", self.dx)
        self.dy = QDoubleSpinBox()
        self.dy.setRange(-1000000.0, 1000000.0)
        self.dy.setDecimals(4)
        self.dy.setSingleStep(0.25)
        self.dy.setValue(0.0)
        form.addRow("每次 Y 位移", self.dy)
        self.link = QCheckBox("建立动态关联（改一个，其他同步）")
        self.link.setChecked(True)
        form.addRow(self.link)
        layout.addLayout(form)
        note = QLabel("复制会保留选区内部连接；动态关联只在当前编辑会话内有效，不写入游戏 JSON。")
        note.setWordWrap(True)
        note.setStyleSheet("color:#94a3b8;")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class PasteDialog(QDialog):
    def __init__(self, parent=None, linked: bool = False):
        super().__init__(parent)
        self.setWindowTitle("粘贴选项")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItems(["不关联", "关联（改一个，其他同步）"])
        self.mode.setCurrentIndex(1 if linked else 0)
        form.addRow("粘贴方式", self.mode)
        self.dx = QDoubleSpinBox()
        self.dx.setDecimals(3)
        self.dx.setRange(-100000, 100000)
        self.dx.setValue(1.0)
        form.addRow("X 偏移", self.dx)
        self.dy = QDoubleSpinBox()
        self.dy.setDecimals(3)
        self.dy.setRange(-100000, 100000)
        form.addRow("Y 偏移", self.dy)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def is_linked(self) -> bool:
        return self.mode.currentIndex() == 1


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.settings = settings
        self.resize(560, 360)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.game_dir = QLineEdit(settings.game_directory)
        browse = QPushButton("选择…")
        browse.clicked.connect(self._browse)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.game_dir)
        dir_row.addWidget(browse)
        form.addRow("SFS 主目录", dir_row)
        self.minimum_version = QComboBox()
        self.minimum_version.setEditable(True)
        self.minimum_version.addItems(["1.0", "1.4", "1.5", "1.5.10.6", "1.6"])
        self.minimum_version.setCurrentText(settings.minimum_version)
        form.addRow("最低兼容版本", self.minimum_version)
        self.indent = QSpinBox()
        self.indent.setRange(0, 8)
        self.indent.setValue(settings.json_indent)
        form.addRow("JSON 缩进", self.indent)
        self.snap = QCheckBox("拖动时按 1/4 格吸附")
        self.snap.setChecked(settings.grid_snap)
        form.addRow(self.snap)
        self.backup = QCheckBox("覆盖游戏文件前自动备份")
        self.backup.setChecked(settings.autosave_backup)
        form.addRow(self.backup)
        self.max_backups = QSpinBox()
        self.max_backups.setRange(1, 200)
        self.max_backups.setValue(settings.max_backups)
        form.addRow("每目录保留备份数", self.max_backups)
        self.warn_unknown = QCheckBox("提醒未知零件版本")
        self.warn_unknown.setChecked(settings.warn_unknown_parts)
        form.addRow(self.warn_unknown)
        layout.addLayout(form)
        note = QLabel("版本提醒只基于已确认的社区规则；未知零件会单独列出，不代表一定兼容。")
        note.setWordWrap(True)
        note.setStyleSheet("color:#94a3b8;")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择包含 Spaceflight Simulator.exe 的目录", self.game_dir.text())
        if path:
            self.game_dir.setText(path)

    def accept(self) -> None:
        self.settings.game_directory = self.game_dir.text().strip()
        self.settings.minimum_version = self.minimum_version.currentText().strip() or "1.5"
        self.settings.json_indent = self.indent.value()
        self.settings.grid_snap = self.snap.isChecked()
        self.settings.autosave_backup = self.backup.isChecked()
        self.settings.max_backups = self.max_backups.value()
        self.settings.warn_unknown_parts = self.warn_unknown.isChecked()
        super().accept()
