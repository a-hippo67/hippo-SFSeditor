from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sfseditor.commands import clean_link_groups, copy_region, execute_command, linked_indices
from sfseditor.core import Document, SfsFormatError, branch_reference_errors, load_document, parse_json_text, required_version, serialize_json, validate_document
from sfseditor.storage import LibraryScanner, Settings, export_sfs, import_sfs, save_document


SAMPLE = ROOT / "data" / "sample_saving"
FIXTURE = ROOT / "tests" / "fixtures"


class CoreTests(unittest.TestCase):
    def test_all_sample_blueprints_parse(self):
        files = list(SAMPLE.rglob("Blueprint.txt")) if SAMPLE.exists() else [FIXTURE / "Blueprint" / "Blueprint.txt"]
        self.assertGreaterEqual(len(files), 1)
        for path in files:
            document = load_document(path)
            self.assertEqual(document.kind, "blueprint")
            self.assertIsInstance(document.data["parts"], list)
            self.assertTrue(document.data["parts"])

    def test_round_trip_preserves_fields(self):
        path = SAMPLE / "Blueprints" / "super hippo" / "Blueprint.txt" if SAMPLE.exists() else FIXTURE / "Blueprint" / "Blueprint.txt"
        document = load_document(path)
        encoded = serialize_json(document.data)
        decoded = parse_json_text(encoded)
        self.assertEqual(decoded, document.data)

    def test_nonfinite_floats_are_strings(self):
        value = {"a": float("inf"), "b": float("-inf"), "c": float("nan")}
        text = serialize_json(value)
        self.assertEqual(json.loads(text), {"a": "Infinity", "b": "-Infinity", "c": "NaN"})

    def test_validation_accepts_game_rotations(self):
        # Real 1.5.x world saves contain negative, 360, 450 and 630 degree values.
        # Treating them as errors produced 207 false positives on a 29-rocket save.
        for angle in (-30, 360, 450, 630):
            data = {"parts": [{"n": "Fuel Tank", "p": {"x": 0, "y": 0}, "o": {"x": 1, "y": 1, "z": angle}}]}
            diagnostics = validate_document(Document(None, data, "blueprint"), "1.5")
            self.assertFalse(any(d.level == "error" and "旋转" in d.message for d in diagnostics), angle)
        bad = {"parts": [{"n": "Fuel Tank", "p": {"x": 0, "y": 0}, "o": {"x": 1, "y": 1, "z": "abc"}}]}
        diagnostics = validate_document(Document(None, bad, "blueprint"), "1.5")
        self.assertFalse(any(d.level == "error" and "旋转" in d.message for d in diagnostics))

    def test_commands_edit_selected_parts(self):
        data = {"parts": [
            {"n": "Fuel Tank", "p": {"x": 0, "y": 0}, "o": {"x": 1, "y": 1, "z": 0}, "N": {"fuel_percent": 1}},
            {"n": "Fuel Tank", "p": {"x": 2, "y": 0}, "o": {"x": 1, "y": 1, "z": 0}, "N": {"fuel_percent": 1}},
        ]}
        document = Document(None, data, "blueprint")
        document.metadata["selected_parts"] = [0, 1]
        result = execute_command(document, "move 0 0.25")
        self.assertTrue(result.changed)
        self.assertEqual(data["parts"][0]["p"]["y"], 0.25)
        result = execute_command(document, "fuel 0.5")
        self.assertTrue(result.changed)
        self.assertEqual(data["parts"][1]["N"]["fuel_percent"], 0.5)
        result = execute_command(document, "align x 平均值")
        self.assertTrue(result.changed)
        self.assertEqual(data["parts"][0]["p"]["x"], 1.0)

    def test_big_probe_requires_1_4(self):
        data = {"parts": [{"n": "Big Probe", "p": {"x": 0, "y": 0}, "o": {"x": 1, "y": 1, "z": 0}}]}
        document = Document(None, data, "blueprint")
        required, unknown = required_version(document)
        self.assertEqual(required, "1.4")
        self.assertEqual(unknown, [])
        self.assertTrue(any("1.4" in d.message for d in validate_document(document, "1.0")))

    def test_save_backups_old_content(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Blueprint.txt"
            path.write_text('{"parts": [], "old": true}\n', encoding="utf-8")
            document = load_document(path)
            document.data["new"] = True
            settings = Settings(autosave_backup=True, max_backups=5)
            # Redirect backup root for an isolated test.
            import sfseditor.storage as storage
            old_backup = storage.BACKUP_DIR
            storage.BACKUP_DIR = Path(temp) / "backups"
            try:
                backup = save_document(document, settings)
            finally:
                storage.BACKUP_DIR = old_backup
            self.assertIsNotNone(backup)
            self.assertIn('"old": true', backup.read_text(encoding="utf-8"))
            self.assertIn('"new": true', path.read_text(encoding="utf-8"))
            self.assertFalse(document.dirty)

    def test_sfs_package_round_trip(self):
        path = SAMPLE / "Blueprints" / "1.00 rocket" / "Blueprint.txt" if SAMPLE.exists() else FIXTURE / "Blueprint" / "Blueprint.txt"
        document = load_document(path)
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "test.sfs"
            export_sfs(document, target, b"png")
            loaded = import_sfs(target)
            self.assertEqual(loaded.kind, "blueprint")
            self.assertEqual(loaded.data, document.data)
            self.assertEqual(loaded.version, document.version)

    def test_world_branch_references_are_checked(self):
        document = load_document(FIXTURE / "World" / "Persistent" / "Rockets.txt")
        self.assertEqual(branch_reference_errors(document), [])
        document.data[0]["branch"] = 99
        errors = branch_reference_errors(document)
        self.assertTrue(any("缺少引用" in error.message for error in errors))

    def test_scanner_finds_samples_and_worlds(self):
        if not SAMPLE.exists():
            self.skipTest("private sample library is not installed")
        settings = Settings()
        root = LibraryScanner(settings).scan()
        texts = []

        def visit(node):
            texts.append(node.label)
            for child in node.children:
                visit(child)

        visit(root)
        self.assertIn("蓝图", texts)
        self.assertIn("世界", texts)
        self.assertIn("快照", texts)


    def test_copy_region_keeps_linked_group_in_sync(self):
        data = {"parts": [
            {"n": "Fuel Tank", "p": {"x": 0.0, "y": 0.0}, "N": {"fuel_percent": 1.0}},
            {"n": "Fuel Tank", "p": {"x": 2.0, "y": 0.0}, "N": {"fuel_percent": 1.0}},
        ]}
        document = Document(None, data, "blueprint")
        document.metadata["selected_parts"] = [0]
        new_indices, joints = copy_region(document, 2, 3.0, 0.0, link=True)
        self.assertEqual(new_indices, [2, 3])
        self.assertEqual(joints, 0)
        self.assertEqual([part["p"]["x"] for part in data["parts"]], [0.0, 2.0, 3.0, 6.0])
        self.assertEqual(clean_link_groups(document), [[0, 2, 3]])
        execute_command(document, "set N.fuel_percent 0.25")
        self.assertEqual([part["N"]["fuel_percent"] for part in data["parts"]], [0.25, 1.0, 0.25, 0.25])
        execute_command(document, "move 1 0")
        # The selection after copying is [2, 3]; linked expansion must move 0 as well.
        self.assertEqual([part["p"]["x"] for part in data["parts"]], [1.0, 2.0, 4.0, 7.0])
        self.assertEqual(linked_indices(document, [2]), [0, 2, 3])

    def test_copy_region_remaps_joints_in_rocket_snapshots(self):
        document = load_document(FIXTURE / "World" / "Persistent" / "Rockets.txt")
        rocket = document.data[0]
        rocket["joints"] = [{"a": 0, "b": 1}]
        document.metadata["selected_parts"] = [0, 1]
        new_indices, joints = copy_region(document, 1, 5.0, 0.0, link=True)
        self.assertEqual(new_indices, [2, 3])
        self.assertEqual(joints, 1)
        self.assertEqual(rocket["joints"], [{"a": 0, "b": 1}, {"a": 2, "b": 3}])
        self.assertEqual(clean_link_groups(document), [[0, 1, 2, 3]])
        self.assertEqual(branch_reference_errors(document), [])

    def test_selection_lock_blocks_reselection(self):
        data = {"parts": [{"n": "Capsule", "p": {"x": 0, "y": 0}}, {"n": "Engine", "p": {"x": 0, "y": 0}}]}
        document = Document(None, data, "blueprint")
        document.metadata["selected_parts"] = [0]
        document.metadata["selection_locked"] = True
        result = execute_command(document, "select Engine")
        self.assertFalse(result.changed)
        self.assertEqual(document.metadata["selected_parts"], [0])
        document.metadata["selection_locked"] = False
        execute_command(document, "select Engine")
        self.assertEqual(document.metadata["selected_parts"], [1])


    def test_stage_indexes_follow_delete_and_sort(self):
        data = {"parts": [
            {"n": "Fuel Tank", "p": {"x": 0, "y": 0}},
            {"n": "Separator", "p": {"x": 0, "y": 2}},
            {"n": "Fuel Tank", "p": {"x": 0, "y": 4}},
        ], "stages": [{"partIndexes": [0, 1]}, {"partIndexes": [2]}]}
        document = Document(None, data, "blueprint")
        document.metadata["selected_parts"] = [0]
        execute_command(document, "delete")
        self.assertEqual(data["stages"][0]["partIndexes"], [0])
        self.assertEqual(data["stages"][1]["partIndexes"], [1])
        execute_command(document, "sort y")
        self.assertEqual(len(data["stages"][0]["partIndexes"]), 1)
        self.assertEqual(len(data["stages"][1]["partIndexes"]), 1)

    def test_visual_fields_and_custom_shapes(self):
        from sfseditor.part_visual import visual_for
        tank = {"n": "Fuel Tank", "N": {"width_original": 3.0, "height": 4.0, "fuel_percent": 0.25}, "T": {"color_tex": "Color_Orange"}}
        visual = visual_for(tank)
        self.assertEqual(visual.kind, "tank")
        self.assertEqual((visual.width, visual.height, visual.fuel), (3.0, 4.0, 0.25))
        self.assertEqual(visual.fill, "#f97316")
        engine = {"n": "Engine", "B": {"engine_on": True, "heat_on_for_creative_use": True}}
        self.assertTrue(visual_for(engine).flame)
        custom = visual_for({"n": "My Part", "N": {"w": 2.5, "h": 1.5}}, {"My Part": {"kind": "engine", "width_field": "w", "height_field": "h", "fill": "#ff0000"}})
        self.assertTrue(custom.custom)
        self.assertEqual((custom.kind, custom.width, custom.height, custom.fill), ("engine", 2.5, 1.5, "#ff0000"))

    def test_mod_scan_and_custom_shape_loading(self):
        from sfseditor.modding import load_custom_shapes, scan_game_mods
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pack = root / "Mods" / "Custom Assets" / "Parts" / "demo.pack"
            pack.parent.mkdir(parents=True)
            pack.write_bytes(b"bundle")
            (root / "Mods" / "Custom Solar Systems" / "LSS").mkdir(parents=True)
            (root / "Mods" / "code.dll").write_bytes(b"dll")
            report = scan_game_mods(root)
            self.assertEqual(report.part_packs, ["demo.pack"])
            self.assertEqual(report.solar_systems, ["LSS"])
            self.assertEqual(report.code_mods, ["code.dll"])
            data_dir = root / "data"
            (data_dir / "mods").mkdir(parents=True)
            (data_dir / "mods" / "parts.json").write_text('{"parts": {"Probe": {"kind": "probe", "fill": "#fff"}}}', encoding="utf-8")
            self.assertEqual(load_custom_shapes(data_dir)["Probe"]["fill"], "#fff")


if __name__ == "__main__":
    unittest.main()
