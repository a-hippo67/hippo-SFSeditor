from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from sfseditor.core import Document, load_document
from sfseditor.main_window import MainWindow
from sfseditor.widgets import PartCanvas


SAMPLE = ROOT / "data" / "sample_saving"
FIXTURE = ROOT / "tests" / "fixtures"


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        # Headless runs must never block on the "unsaved changes" modal.
        QMessageBox.question = staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Discard)

    def test_open_edit_compile_export(self):
        window = MainWindow()
        window.show()
        self.app.processEvents()
        first_blueprint = SAMPLE / "Blueprints" / "1.00 rocket" / "Blueprint.txt" if SAMPLE.exists() else FIXTURE / "Blueprint" / "Blueprint.txt"
        document = load_document(first_blueprint)
        window._set_document(document)
        self.app.processEvents()
        self.assertGreater(window.part_list.count(), 0)
        self.assertIn('"parts"', window.code_edit.toPlainText())
        self.assertIn('"parts"', window.compiled_text.toPlainText())
        fixture_document = load_document(FIXTURE / "Blueprint" / "Blueprint.txt")
        window._set_document(fixture_document)
        window.code_edit.setPlainText(window.code_edit.toPlainText().replace('"fuel_percent": 1.0', '"fuel_percent": 0.25'))
        window._apply_code()
        self.app.processEvents()
        self.assertEqual(fixture_document.data["parts"][0]["N"]["fuel_percent"], 0.25)
        self.assertIn('"fuel_percent": 0.25', window.compiled_text.toPlainText())
        # Render every bundled blueprint to cover all known part shapes and values.
        blueprints = sorted((SAMPLE / "Blueprints").glob("*/Blueprint.txt")) if SAMPLE.exists() else [FIXTURE / "Blueprint" / "Blueprint.txt"]
        self.assertGreaterEqual(len(blueprints), 1)
        for path in blueprints:
            window._set_document(load_document(path))
            self.app.processEvents()
            self.assertGreater(window.part_list.count(), 0, path.name)
        # Planet data exposes a semantic field tree instead of an empty part list.
        if window.settings.game_directory:
            earth = Path(window.settings.game_directory) / "Spaceflight Simulator_Data" / "Custom Solar Systems" / "Example" / "Planet Data" / "Earth.txt"
            if earth.exists():
                window._open_path(earth)
                self.app.processEvents()
                self.assertTrue(window.generic_fields.isVisible())
                self.assertGreater(window.generic_fields.topLevelItemCount(), 10)
        # World snapshots use the same part editor but compile the full rocket array.
        rockets_path = SAMPLE / "Worlds" / "My World" / "Persistent" / "Rockets.txt" if SAMPLE.exists() else FIXTURE / "World" / "Persistent" / "Rockets.txt"
        window._open_path(rockets_path)
        self.app.processEvents()
        self.assertTrue(window.rocket_row.isVisible())
        self.assertGreater(window.rocket_selector.count(), 0)
        self.assertIsInstance(window.compiled_text.toPlainText(), str)
        self.assertIn('"rocketName"', window.compiled_text.toPlainText())
        window.tabs.setCurrentIndex(1)
        self.app.processEvents()
        with tempfile.TemporaryDirectory() as temp:
            image = Path(temp) / "preview.png"
            window.compile_canvas.export_image(image, 800)
            self.assertGreater(image.stat().st_size, 1000)
        window.close()
        self.app.processEvents()


    def test_right_drag_selects_only_fully_contained_parts(self):
        canvas = PartCanvas()
        parts = [
            {"n": "Fuel Tank", "p": {"x": x, "y": 0.0}, "N": {"width_original": 1.0, "height": 1.0}}
            for x in (0.0, 2.0, 4.0)
        ]
        canvas.set_parts(parts, [], [])
        canvas.show()
        self.app.processEvents()
        start = canvas.mapFromScene(QPointF(-22, -22))
        end = canvas.mapFromScene(QPointF(62, 22))
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.RightButton, pos=start)
        QTest.mouseMove(canvas.viewport(), pos=end)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.RightButton, pos=end)
        self.app.processEvents()
        self.assertEqual(canvas.selected_indices(), [0, 1])
        canvas.close()

    def test_single_drag_emits_one_move(self):
        canvas = PartCanvas()
        canvas.set_snap(False)
        canvas.set_parts([{"n": "Fuel Tank", "p": {"x": 0.0, "y": 0.0}, "N": {"width_original": 1.0, "height": 1.0}}], [0], [])
        canvas.show()
        self.app.processEvents()
        moved = []
        canvas.partsMoved.connect(lambda indices, dx, dy: moved.append((indices, dx, dy)))
        start = canvas.mapFromScene(QPointF(0, 0))
        end = canvas.mapFromScene(QPointF(20, 0))
        QTest.mousePress(canvas.viewport(), Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(canvas.viewport(), pos=end)
        QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        self.assertEqual(len(moved), 1, moved)
        self.assertEqual(moved[0][0], [0])
        self.assertAlmostEqual(moved[0][1], 1.0, places=3)
        canvas.close()

    def test_linked_property_edits_propagate_in_window(self):
        window = MainWindow()
        window.show()
        self.app.processEvents()
        data = {"parts": [
            {"n": "Fuel Tank", "p": {"x": 0.0, "y": 0.0}, "N": {"fuel_percent": 1.0}},
            {"n": "Fuel Tank", "p": {"x": 3.0, "y": 0.0}, "N": {"fuel_percent": 1.0}},
            {"n": "Fuel Tank", "p": {"x": 6.0, "y": 0.0}, "N": {"fuel_percent": 1.0}},
        ]}
        document = Document(None, data, "blueprint")
        window._set_document(document)
        document.metadata["link_groups"] = [[0, 2]]
        document.metadata["active_part"] = 0
        window._property_changed("N.fuel_percent", 0.25)
        self.app.processEvents()
        self.assertEqual([part["N"]["fuel_percent"] for part in data["parts"]], [0.25, 1.0, 0.25])
        window._canvas_parts_moved([0], 1.0, 0.0)
        self.assertEqual([part["p"]["x"] for part in data["parts"]], [1.0, 3.0, 7.0])
        window.close()
        self.app.processEvents()


    def test_real_1_5_10_samples_load_without_false_rotation_errors(self):
        from sfseditor.core import validate_document
        resource = ROOT / "resource"
        blueprint = resource / "blueprints" / "blue-example" / "Blueprint.txt"
        world = resource / "world" / "My World" / "Persistent" / "Rockets.txt"
        if not blueprint.exists() or not world.exists():
            self.skipTest("1.5.10 sample resources are not installed")
        bp = load_document(blueprint)
        self.assertEqual(len(bp.data["parts"]), 95)
        self.assertIn("stages", bp.data)
        bp_errors = [d.message for d in validate_document(bp, "1.5") if d.level == "error"]
        self.assertEqual(bp_errors, [])
        rockets = load_document(world)
        self.assertEqual(len(rockets.data), 29)
        errors = [d.message for d in validate_document(rockets, "1.5") if d.level == "error"]
        self.assertFalse(any("旋转" in message for message in errors), errors[:3])
        window = MainWindow()
        window._set_document(bp)
        self.assertEqual(window.part_list.count(), 95)
        self.assertGreater(len(window.canvas._items), 0)
        window.close()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
