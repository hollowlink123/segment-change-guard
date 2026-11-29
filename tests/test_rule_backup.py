"""Tests for local segment-rule backup creation and verification."""

import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "segment-change-guard"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

from rule_backup import (
    BackupUnverifiedError,
    BackupVerificationError,
    create_verified_backup,
    create_verified_json_backup,
    main,
)


class CreateVerifiedBackupTests(unittest.TestCase):
    def test_saves_and_verifies_exact_rules(self):
        first = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        second = {"property": "account_type", "operator": "EQUAL", "value": "startup"}
        original = {
            "type": "ALL",
            "conditions": [first, second, first.copy()],
            "metadata": {"enabled": True, "threshold": 1.0},
        }

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "original-rules.json"

            returned_path = create_verified_backup(original, backup_path)
            saved_rules = json.loads(backup_path.read_text(encoding="utf-8"))

            self.assertEqual(returned_path, backup_path)
            self.assertEqual(saved_rules, original)
            self.assertEqual(saved_rules["conditions"], [first, second, first])
            self.assertIs(type(saved_rules["metadata"]["enabled"]), bool)
            self.assertIs(type(saved_rules["metadata"]["threshold"]), float)

    def test_generic_backup_saves_and_verifies_array_root_exactly(self):
        first_rule = {
            "type": "ALL",
            "conditions": [{"property": "score", "value": 1.0}],
            "rules": [{"type": "ANY", "conditions": []}],
        }
        original = [first_rule, first_rule.copy()]

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "segment-rules.json"

            returned_path = create_verified_json_backup(original, backup_path)
            saved_rules = json.loads(backup_path.read_text(encoding="utf-8"))

            self.assertEqual(returned_path, backup_path)
            self.assertTrue(backup_path.read_text(encoding="utf-8").lstrip().startswith("["))
            self.assertEqual(saved_rules, original)
            self.assertEqual(saved_rules, [first_rule, first_rule])
            self.assertIs(type(saved_rules[0]["conditions"][0]["value"]), float)

    def test_generic_backup_accepts_object_and_scalar_json_roots(self):
        json_roots = [{"arbitrary": {"enabled": True}}, "text", 7, False, None]

        with tempfile.TemporaryDirectory() as directory:
            for index, original in enumerate(json_roots):
                with self.subTest(index=index):
                    backup_path = Path(directory) / f"root-{index}.json"
                    create_verified_json_backup(original, backup_path)

                    saved = json.loads(backup_path.read_text(encoding="utf-8"))
                    self.assertEqual(saved, original)
                    self.assertIs(type(saved), type(original))

    def test_generic_backup_does_not_overwrite_existing_path(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "existing-array.json"
            backup_path.write_text('["keep"]', encoding="utf-8")

            with self.assertRaises(FileExistsError):
                create_verified_json_backup([], backup_path)

            self.assertEqual(backup_path.read_text(encoding="utf-8"), '["keep"]')

    def test_generic_backup_rejects_non_json_values_before_file_creation(self):
        invalid_values = [[{1: "numeric key"}], [("tuple",)], [math.nan]]

        with tempfile.TemporaryDirectory() as directory:
            for index, value in enumerate(invalid_values):
                with self.subTest(index=index):
                    backup_path = Path(directory) / f"invalid-{index}.json"
                    with self.assertRaises(ValueError):
                        create_verified_json_backup(value, backup_path)
                    self.assertFalse(backup_path.exists())

    def test_generic_backup_readback_mismatch_is_unverified_and_left_in_place(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "mismatch-array.json"

            with patch("rule_backup.json.load", return_value=["different"]):
                with self.assertRaises(BackupUnverifiedError) as raised:
                    create_verified_json_backup(["original"], backup_path)

            self.assertEqual(raised.exception.backup_path, backup_path)
            self.assertIn("unverified", str(raised.exception))
            self.assertTrue(backup_path.exists())
            self.assertEqual(json.loads(backup_path.read_text(encoding="utf-8")), ["original"])

    def test_existing_path_is_not_overwritten(self):
        original = {"conditions": []}
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "existing.json"
            backup_path.write_text("keep this file", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                create_verified_backup(original, backup_path)

            self.assertEqual(backup_path.read_text(encoding="utf-8"), "keep this file")

    def test_invalid_rule_structure_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "invalid.json"

            with self.assertRaises(ValueError):
                create_verified_backup({"conditions": "not a list"}, backup_path)

            self.assertFalse(backup_path.exists())

    def test_non_json_values_and_keys_are_rejected_before_file_creation(self):
        invalid_rules = [
            {"conditions": [], "extra": {1: "numeric key"}},
            {"conditions": [], "extra": ("tuple",)},
            {"conditions": [], "extra": {"unsupported", "set"}},
            {"conditions": [], "extra": math.nan},
        ]

        with tempfile.TemporaryDirectory() as directory:
            for index, rules in enumerate(invalid_rules):
                with self.subTest(index=index):
                    backup_path = Path(directory) / f"invalid-{index}.json"
                    with self.assertRaises(ValueError):
                        create_verified_backup(rules, backup_path)
                    self.assertFalse(backup_path.exists())

    def test_circular_value_is_rejected_before_file_creation(self):
        circular = []
        circular.append(circular)
        original = {"conditions": [], "extra": circular}

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "circular.json"

            with self.assertRaises(ValueError):
                create_verified_backup(original, backup_path)

            self.assertFalse(backup_path.exists())

    def test_write_failure_leaves_partial_file_and_reports_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "partial.json"

            with patch("rule_backup._write_backup_content", side_effect=OSError("disk full")):
                with self.assertRaises(BackupUnverifiedError) as raised:
                    create_verified_backup({"conditions": []}, backup_path)

            self.assertEqual(raised.exception.backup_path, backup_path)
            self.assertIn("unverified", str(raised.exception))
            self.assertIn("incomplete", str(raised.exception))
            self.assertIn("disk full", str(raised.exception))
            self.assertTrue(backup_path.exists())

    def test_readback_mismatch_leaves_file_and_reports_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "mismatch.json"
            different_rules = {"conditions": [{"property": "plan"}]}

            with patch("rule_backup.json.load", return_value=different_rules):
                with self.assertRaises(BackupUnverifiedError) as raised:
                    create_verified_backup({"conditions": []}, backup_path)

            self.assertEqual(raised.exception.backup_path, backup_path)
            self.assertIn("unverified", str(raised.exception))
            self.assertIn("incomplete", str(raised.exception))
            self.assertIsInstance(raised.exception.__cause__, BackupVerificationError)
            self.assertTrue(backup_path.exists())
            self.assertEqual(json.loads(backup_path.read_text(encoding="utf-8")), {"conditions": []})

    def test_readback_duplicate_keys_leaves_backup_and_reports_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "duplicate-keys.json"

            def write_duplicate_keys(backup_file, content):
                backup_file.write('{"conditions":[],"conditions":[]}' + "\n")
                backup_file.flush()

            with patch("rule_backup._write_backup_content", side_effect=write_duplicate_keys):
                with self.assertRaises(BackupUnverifiedError) as raised:
                    create_verified_backup({"conditions": []}, backup_path)

            self.assertEqual(raised.exception.backup_path, backup_path)
            self.assertIn("unverified", str(raised.exception))
            self.assertIn("Duplicate JSON object key 'conditions'", str(raised.exception))
            self.assertTrue(backup_path.exists())
            self.assertEqual(
                backup_path.read_text(encoding="utf-8"),
                '{"conditions":[],"conditions":[]}' + "\n",
            )

    def test_missing_parent_directory_fails_without_creating_it(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_directory = Path(directory) / "not-created"
            backup_path = missing_directory / "backup.json"

            with self.assertRaises(FileNotFoundError):
                create_verified_backup({"conditions": []}, backup_path)

            self.assertFalse(missing_directory.exists())


class RuleBackupCLITests(unittest.TestCase):
    def run_cli(self, backup_path: Path, rules_json: str) -> subprocess.CompletedProcess[str]:
        script_path = SCRIPTS_DIR / "rule_backup.py"
        return subprocess.run(
            [sys.executable, str(script_path), str(backup_path)],
            input=rules_json,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_success_prints_verified_path_only(self):
        rules = {"type": "ALL", "conditions": [{"property": "plan"}]}
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "backup.json"

            result = self.run_cli(backup_path, json.dumps(rules))

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, f"{backup_path}\n")
            self.assertEqual(result.stderr, "")
            self.assertEqual(json.loads(backup_path.read_text(encoding="utf-8")), rules)
            self.assertNotIn("plan", result.stdout)

    def test_cli_invalid_json_reports_error_without_creating_file(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "invalid.json"

            result = self.run_cli(backup_path, "{bad json")

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("valid JSON", result.stderr)
            self.assertFalse(backup_path.exists())

    def test_cli_invalid_rules_report_error_without_creating_file(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "invalid-rules.json"

            result = self.run_cli(backup_path, json.dumps({"conditions": "no"}))

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("conditions list", result.stderr)
            self.assertFalse(backup_path.exists())

    def test_cli_rejects_duplicate_key_stdin_without_creating_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "duplicate-keys.json"
            duplicate_rules_json = '{"conditions":[],"type":"ALL","type":"ANY"}'

            result = self.run_cli(backup_path, duplicate_rules_json)

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("Duplicate JSON object key 'type'", result.stderr)
            self.assertFalse(backup_path.exists())

    def test_cli_rejects_relative_backup_path(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "rule_backup.py"), "relative.json"],
            input='{"conditions": []}',
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("must be absolute", result.stderr)

    def test_cli_existing_backup_path_is_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "existing.json"
            backup_path.write_text("keep this file", encoding="utf-8")

            result = self.run_cli(backup_path, '{"conditions": []}')

            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("already exists", result.stderr)
            self.assertEqual(backup_path.read_text(encoding="utf-8"), "keep this file")

    def test_cli_readback_verification_failure_is_reported_without_success_path(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "unverified.json"
            stdout = io.StringIO()
            stderr = io.StringIO()
            stdin = io.StringIO('{"conditions": []}')
            real_json_load = json.load

            def return_mismatched_backup(file_obj, *args, **kwargs):
                if file_obj is stdin:
                    return real_json_load(file_obj, *args, **kwargs)
                return {"conditions": [{"property": "different"}]}

            with (
                patch("rule_backup.sys.stdin", stdin),
                patch("rule_backup.json.load", side_effect=return_mismatched_backup),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                return_code = main([str(backup_path)])

            self.assertNotEqual(return_code, 0)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("unverified", stderr.getvalue())
            self.assertIn(str(backup_path), stderr.getvalue())
            self.assertTrue(backup_path.exists())

if __name__ == "__main__":
    unittest.main()
