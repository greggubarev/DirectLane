import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import app_routing


class ApplicationRoutingTests(unittest.TestCase):
    def test_running_programs_group_by_executable_and_prioritize_windows(self):
        records = [
            {"Name": "browser.exe", "ProcessId": 12, "ExecutablePath": "C:\\Apps\\browser.exe", "MainWindowTitle": ""},
            {"Name": "browser.exe", "ProcessId": 13, "ExecutablePath": "C:\\Apps\\BROWSER.exe", "MainWindowTitle": "Browser"},
            {"Name": "worker.exe", "ProcessId": 14, "ExecutablePath": "C:\\Apps\\worker.exe", "MainWindowTitle": ""},
            {"Name": "TrafikRuler.exe", "ProcessId": 15, "ExecutablePath": "C:\\Apps\\TrafikRuler.exe", "MainWindowTitle": ""},
        ]
        rows = app_routing.group_running_programs(records)
        self.assertEqual([row["name"] for row in rows], ["browser.exe", "worker.exe"])
        self.assertEqual(rows[0]["pids"], [12, 13])
        self.assertEqual(rows[0]["title"], "Browser")

    def test_add_and_remove_app_preserves_rule_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / "Browser.exe"
            exe.write_bytes(b"MZ")
            state = {}
            app_routing.add_app(state, str(exe))
            rule_id = state["apps"][str(exe)]
            app_routing.add_app(state, str(exe))
            self.assertEqual(state["apps"][str(exe)], rule_id)
            self.assertEqual(state["managed_rule_ids"], [rule_id])
            app_routing.remove_app(state, str(exe))
            self.assertFalse(state["apps"])
            self.assertEqual(state["managed_rule_ids"], [rule_id])

    def test_only_managed_rules_are_replaced(self):
        original = {"Language": "ru", "Rules": [
            {"Id": "owned", "ProgramPath": "old.exe"},
            {"Id": "other", "ProgramPath": "other.exe"},
        ]}
        result = app_routing.configured_rules(
            original, {"C:\\App\\New.exe": "owned"}, ["owned"], "{adapter}", "Ethernet")
        self.assertEqual(original["Rules"][0]["ProgramPath"], "old.exe")
        self.assertEqual(result["Language"], "ru")
        self.assertEqual([r["Id"] for r in result["Rules"]], ["other", "owned"])
        self.assertEqual(result["Rules"][1]["AdapterId"], "{adapter}")
        self.assertEqual(result["Rules"][1]["ProgramPath"], "C:\\App\\New.exe")

    def test_unknown_settings_format_is_rejected(self):
        with self.assertRaises(ValueError):
            app_routing.configured_rules({"Rules": {}}, {}, [], "{adapter}", "Ethernet")

    def test_bundled_engine_extracts_verified_files(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(app_routing, "ENGINE_DIR", Path(directory) / "engine"):
            executable = Path(app_routing.ensure_engine())
            self.assertTrue(executable.is_file())
            self.assertEqual(app_routing.hashlib.sha256(executable.read_bytes()).hexdigest(),
                             app_routing.ENGINE_FILES["TrafikRuler.exe"])
            self.assertEqual(app_routing.ensure_engine(), str(executable))

    def test_sync_preserves_unrelated_rules_and_starts_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / "TrafikRuler.exe"
            program = root / "Browser.exe"
            helper.write_bytes(b"MZ")
            program.write_bytes(b"MZ")
            settings_path = root / "settings.json"
            settings_path.write_text('{"Language":"ru","Rules":[{"Id":"other","ProgramPath":"other.exe"}]}', encoding="utf-8")
            state = {"apps": {str(program): "owned"},
                     "managed_rule_ids": ["owned"]}
            adapter = {"interface_guid": "{physical}", "interface_name": "Ethernet"}
            with patch.object(app_routing, "SETTINGS_PATH", settings_path), \
                 patch.object(app_routing, "ensure_engine", return_value=str(helper)), \
                 patch.object(app_routing, "_running_engines", return_value=[]), \
                 patch.object(app_routing.subprocess, "Popen", return_value=Mock(poll=lambda: None)) as start, \
                 patch.object(app_routing.time, "sleep"):
                app_routing.sync_rules(state, adapter)
            saved = app_routing.json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["Language"], "ru")
            self.assertEqual([rule["Id"] for rule in saved["Rules"]], ["other", "owned"])
            self.assertEqual(saved["Rules"][1]["AdapterId"], "{physical}")
            self.assertTrue(settings_path.with_suffix(".json.directlane-backup").exists())
            start.assert_called_once()

    def test_foreign_engine_instance_is_not_stopped(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            helper = root / "TrafikRuler.exe"
            helper.write_bytes(b"MZ")
            settings_path = root / "settings.json"
            state = {"apps": {}, "managed_rule_ids": []}
            adapter = {"interface_guid": "{physical}", "interface_name": "Ethernet"}
            with patch.object(app_routing, "SETTINGS_PATH", settings_path), \
                 patch.object(app_routing, "ensure_engine", return_value=str(helper)), \
                 patch.object(app_routing, "_running_engines", return_value=[
                     {"ProcessId": 1234, "ExecutablePath": str(root / "other" / "TrafikRuler.exe")}
                 ]), patch.object(app_routing.subprocess, "Popen") as start:
                with self.assertRaises(RuntimeError):
                    app_routing.sync_rules(state, adapter)
            self.assertFalse(settings_path.exists())
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
