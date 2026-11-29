"""Tests for the fixture-based offline Segment Change Guard demo."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired
from unittest.mock import patch

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "segment-change-guard"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

from demo_segment_change_guard import (
    DemoError,
    ORIGINAL_RULES_PATH,
    PROPOSED_RULES_PATH,
    _render_report,
    _find_project_root,
    main,
    run_demo,
)


class OfflineDemoTests(unittest.TestCase):
    def _mock_backup_process(self, backup_data):
        def create_backup(arguments, **kwargs):
            backup_path = Path(arguments[2])
            backup_path.write_text(json.dumps(backup_data), encoding="utf-8")
            return CompletedProcess(
                args=arguments,
                returncode=0,
                stdout=str(backup_path) + os.linesep,
                stderr="",
            )

        return create_backup

    def test_default_backup_uses_and_creates_generated_demo_directory(self):
        repository_root = Path(__file__).resolve().parents[1]
        self.assertEqual(
            ORIGINAL_RULES_PATH,
            repository_root / "examples" / "segment-12" / "original-rules.json",
        )
        self.assertEqual(
            PROPOSED_RULES_PATH,
            repository_root / "examples" / "segment-12" / "proposed-rules.json",
        )

        with tempfile.TemporaryDirectory() as directory:
            project_root = Path(directory)
            generated_directory = project_root / "backups" / "generated-demo"
            expected_backup_path = (
                generated_directory / "segment-12-demo-0123456789abcdef0123456789abcdef.json"
            )
            self.assertFalse(generated_directory.exists())
            report = {
                "added_conditions": [],
                "removed_conditions": [],
                "changed_fields": {},
                "condition_order_changed": False,
                "has_changes": False,
            }

            def backup_succeeds(arguments, **kwargs):
                self.assertTrue(generated_directory.is_dir())
                self.assertEqual(Path(arguments[2]), expected_backup_path)
                self.assertEqual(kwargs["timeout"], 10)
                expected_backup_path.write_text(kwargs["input"], encoding="utf-8")
                return CompletedProcess(
                    args=arguments,
                    returncode=0,
                    stdout=str(expected_backup_path) + chr(10),
                    stderr="",
                )

            with (
                patch("demo_segment_change_guard.PROJECT_ROOT", project_root),
                patch("demo_segment_change_guard.uuid.uuid4") as uuid4,
                patch(
                    "demo_segment_change_guard.subprocess.run",
                    side_effect=backup_succeeds,
                ),
                patch(
                    "demo_segment_change_guard.compare_rules",
                    return_value=report,
                ) as compare,
            ):
                uuid4.return_value.hex = "0123456789abcdef0123456789abcdef"
                backup_path, actual_report, original_conditions, proposed_conditions = run_demo()

            self.assertEqual(backup_path, expected_backup_path)
            self.assertTrue(generated_directory.is_dir())
            self.assertIs(actual_report, report)
            self.assertEqual(len(original_conditions), 1)
            self.assertEqual(
                proposed_conditions,
                [
                    {"property": "plan", "operator": "EQUAL", "value": "trial"},
                    {
                        "property": "account_type",
                        "operator": "EQUAL",
                        "value": "startup",
                    },
                ],
            )
            compare.assert_called_once()

    def test_successful_backup_and_compare_flow_uses_fixture_paths_off_cwd(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "demo-backup.json"
            old_cwd = Path.cwd()
            try:
                os.chdir(directory)
                returned_path, report, original_conditions, proposed_conditions = run_demo(
                    backup_path
                )
            finally:
                os.chdir(old_cwd)

            self.assertEqual(returned_path, backup_path)
            self.assertEqual(
                json.loads(backup_path.read_text(encoding="utf-8")),
                {
                    "type": "ALL",
                    "conditions": [
                        {"property": "plan", "operator": "EQUAL", "value": "trial"}
                    ],
                },
            )
            self.assertEqual(
                report["added_conditions"],
                [{"property": "account_type", "operator": "EQUAL", "value": "startup"}],
            )
            self.assertEqual(report["removed_conditions"], [])
            self.assertEqual(report["changed_fields"], {})
            self.assertFalse(report["condition_order_changed"])
            self.assertTrue(report["has_changes"])
            self.assertEqual(len(original_conditions), 1)
            self.assertEqual(
                proposed_conditions,
                [
                    {"property": "plan", "operator": "EQUAL", "value": "trial"},
                    {
                        "property": "account_type",
                        "operator": "EQUAL",
                        "value": "startup",
                    },
                ],
            )

    def test_project_root_resolution_supports_canonical_and_discovery_directories(self):
        repository_root = Path(__file__).resolve().parents[1]
        script_directories = [
            repository_root
            / "skills"
            / "segment-change-guard"
            / "scripts",
            repository_root
            / ".agents"
            / "skills"
            / "segment-change-guard"
            / "scripts",
        ]

        for script_directory in script_directories:
            with self.subTest(script_directory=script_directory):
                self.assertEqual(_find_project_root(script_directory), repository_root)

    def test_comparison_is_not_attempted_when_backup_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "failed-backup.json"
            failure = CompletedProcess(
                args=[], returncode=1, stdout="", stderr="backup error"
            )
            with (
                patch("demo_segment_change_guard.subprocess.run", return_value=failure),
                patch("demo_segment_change_guard.compare_rules") as compare,
            ):
                with self.assertRaisesRegex(DemoError, "comparison was not run"):
                    run_demo(backup_path)

            compare.assert_not_called()

    def test_matching_backup_passes_original_readback_verification(self):
        original_rules = json.loads(ORIGINAL_RULES_PATH.read_text(encoding="utf-8"))
        report = {
            "added_conditions": [],
            "removed_conditions": [],
            "changed_fields": {},
            "condition_order_changed": False,
            "has_changes": False,
        }

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "matching-backup.json"
            with (
                patch(
                    "demo_segment_change_guard.subprocess.run",
                    side_effect=self._mock_backup_process(original_rules),
                ),
                patch(
                    "demo_segment_change_guard.compare_rules",
                    return_value=report,
                ) as compare,
            ):
                returned_path, returned_report, _, _ = run_demo(backup_path)

        self.assertEqual(returned_path, backup_path)
        self.assertIs(returned_report, report)
        compare.assert_called_once()
        self.assertEqual(compare.call_args.args[0], original_rules)

    def test_changed_backup_conditions_fail_verification_before_comparison(self):
        changed_backup = json.loads(ORIGINAL_RULES_PATH.read_text(encoding="utf-8"))
        changed_backup["conditions"] = []

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "changed-backup.json"
            with (
                patch(
                    "demo_segment_change_guard.subprocess.run",
                    side_effect=self._mock_backup_process(changed_backup),
                ),
                patch("demo_segment_change_guard.compare_rules") as compare,
            ):
                with self.assertRaisesRegex(DemoError, "does not match the original source rules"):
                    run_demo(backup_path)

            compare.assert_not_called()
            self.assertTrue(backup_path.is_file())
            self.assertEqual(
                json.loads(backup_path.read_text(encoding="utf-8")),
                changed_backup,
            )

    def test_backup_missing_original_field_fails_before_comparison(self):
        incomplete_backup = json.loads(ORIGINAL_RULES_PATH.read_text(encoding="utf-8"))
        del incomplete_backup["type"]

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "incomplete-backup.json"
            with (
                patch(
                    "demo_segment_change_guard.subprocess.run",
                    side_effect=self._mock_backup_process(incomplete_backup),
                ),
                patch("demo_segment_change_guard.compare_rules") as compare,
            ):
                with self.assertRaisesRegex(DemoError, "does not match the original source rules"):
                    run_demo(backup_path)

            compare.assert_not_called()
            self.assertTrue(backup_path.is_file())
            self.assertEqual(
                json.loads(backup_path.read_text(encoding="utf-8")),
                incomplete_backup,
            )

    def test_backup_timeout_stops_before_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "timed-out-backup.json"
            timeout = TimeoutExpired(cmd="backup helper", timeout=10)

            def timeout_after_partial_file(*args, **kwargs):
                backup_path.write_text("partial backup", encoding="utf-8")
                raise timeout

            with (
                patch(
                    "demo_segment_change_guard.subprocess.run",
                    side_effect=timeout_after_partial_file,
                ) as run_backup,
                patch("demo_segment_change_guard.compare_rules") as compare,
            ):
                with self.assertRaises(DemoError) as raised:
                    run_demo(backup_path)

            message = str(raised.exception)
            self.assertIn(str(backup_path.resolve()), message)
            self.assertIn("partial, unverified backup file may remain", message)
            self.assertIn("Comparison was not performed", message)
            self.assertIn("must not be deleted or modified automatically", message)
            self.assertEqual(run_backup.call_args.kwargs["timeout"], 10)
            compare.assert_not_called()
            self.assertEqual(backup_path.read_text(encoding="utf-8"), "partial backup")

    def test_existing_backup_filename_collision_does_not_overwrite_or_compare(self):
        with tempfile.TemporaryDirectory() as directory:
            project_root = Path(directory)
            generated_directory = project_root / "backups" / "generated-demo"
            generated_directory.mkdir(parents=True)
            backup_path = (
                generated_directory
                / "segment-12-demo-0123456789abcdef0123456789abcdef.json"
            )
            backup_path.write_text("keep this file", encoding="utf-8")

            with (
                patch("demo_segment_change_guard.PROJECT_ROOT", project_root),
                patch("demo_segment_change_guard.uuid.uuid4") as uuid4,
                patch("demo_segment_change_guard.compare_rules") as compare,
            ):
                uuid4.return_value.hex = "0123456789abcdef0123456789abcdef"
                with self.assertRaisesRegex(DemoError, "Backup failed.*already exists"):
                    run_demo()

            compare.assert_not_called()
            self.assertEqual(backup_path.read_text(encoding="utf-8"), "keep this file")

    def test_report_includes_findings_and_offline_limitations(self):
        report = {
            "added_conditions": [
                {"property": "account_type", "operator": "EQUAL", "value": "startup"}
            ],
            "removed_conditions": [],
            "changed_fields": {},
            "condition_order_changed": False,
            "has_changes": True,
        }

        backup_path = Path("/tmp/demo-backup.json")
        output = _render_report(backup_path, report, [], [])

        self.assertEqual(
            output,
            "\n".join(
                [
                    "Segment Change Guard - Offline Demo",
                    f"Verified backup: {backup_path}",
                    "Changes detected: Yes",
                    "Added conditions:",
                    '  - {"operator": "EQUAL", "property": "account_type", "value": "startup"}',
                    "Removed conditions:",
                    "  None",
                    "Changed fields:",
                    "  None",
                    "Condition order changed: No",
                    "Has changes: Yes",
                    "Validation performed: JSON-compatible value and basic local structure checks only; "
                    "complete Flagsmith schema validation and service acceptance were not checked.",
                    "Limitations: This offline comparison does not determine real user counts, "
                    "which identities match, actual membership changes, environment-specific "
                    "impact, or Production impact.",
                    "No Flagsmith service was contacted or modified by this demo.",
                ]
            ),
        )
        self.assertIn("Verified backup:", output)
        self.assertIn('"property": "account_type"', output)
        self.assertIn("Removed conditions:\n  None", output)
        self.assertIn("Changed fields:\n  None", output)
        self.assertIn("Condition order changed: No", output)
        self.assertIn("Has changes: Yes", output)
        self.assertIn("real user counts", output)
        self.assertIn("Production impact", output)
        self.assertIn("No Flagsmith service was contacted or modified", output)
        self.assertNotIn("Original condition sequence:", output)

    def test_main_prints_report_only_after_success(self):
        backup_path = Path("/tmp/demo-backup.json")
        report = {
            "added_conditions": [],
            "removed_conditions": [],
            "changed_fields": {},
            "condition_order_changed": False,
            "has_changes": False,
        }
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch(
                "demo_segment_change_guard.run_demo",
                return_value=(backup_path, report, [], []),
            ),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            status = main([])

        self.assertEqual(status, 0)
        self.assertIn("Segment Change Guard - Offline Demo", stdout.getvalue())
        self.assertEqual(stderr.getvalue(), "")

    def test_main_runs_complete_fixture_backup_compare_and_report_flow(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "verified-original.json"
            stdout = io.StringIO()
            stderr = io.StringIO()

            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = main(["--backup-path", str(backup_path)])

            output = stdout.getvalue()
            self.assertEqual(status, 0, stderr.getvalue())
            self.assertEqual(stderr.getvalue(), "")
            self.assertTrue(backup_path.is_file())
            self.assertEqual(
                json.loads(backup_path.read_text(encoding="utf-8")),
                json.loads(ORIGINAL_RULES_PATH.read_text(encoding="utf-8")),
            )
            self.assertIn(f"Verified backup: {backup_path}", output)
            self.assertIn(
                '{"operator": "EQUAL", "property": "account_type", '
                '"value": "startup"}',
                output,
            )
            self.assertIn("Validation performed:", output)
            self.assertIn("does not determine real user counts", output)
            self.assertIn("Production impact", output)
            self.assertIn("No Flagsmith service was contacted or modified", output)

    def test_main_reports_original_and_proposed_sequences_when_order_changes(self):
        original_rules = {
            "conditions": [
                {"property": "plan", "value": "trial"},
                {"property": "account_type", "value": "startup"},
            ]
        }
        proposed_rules = {
            "conditions": list(reversed(original_rules["conditions"]))
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original_path = root / "original.json"
            proposed_path = root / "proposed.json"
            backup_path = root / "verified-original.json"
            original_path.write_text(json.dumps(original_rules), encoding="utf-8")
            proposed_path.write_text(json.dumps(proposed_rules), encoding="utf-8")
            stdout = io.StringIO()
            stderr = io.StringIO()

            with (
                patch("demo_segment_change_guard.ORIGINAL_RULES_PATH", original_path),
                patch("demo_segment_change_guard.PROPOSED_RULES_PATH", proposed_path),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                status = main(["--backup-path", str(backup_path)])

        output = stdout.getvalue()
        self.assertEqual(status, 0, stderr.getvalue())
        self.assertIn("Condition order changed: Yes", output)
        self.assertIn("Original condition sequence:", output)
        self.assertLess(
            output.index('1. {"property": "plan", "value": "trial"}'),
            output.index('2. {"property": "account_type", "value": "startup"}'),
        )
        self.assertIn("Proposed condition sequence:", output)
        self.assertLess(
            output.index('1. {"property": "account_type", "value": "startup"}'),
            output.index('2. {"property": "plan", "value": "trial"}'),
        )

    def test_main_keeps_verified_backup_when_proposal_is_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "verified-original.json"
            invalid_proposal_path = Path(directory) / "invalid-proposal.json"
            invalid_proposal_path.write_text("{not json", encoding="utf-8")
            stdout = io.StringIO()
            stderr = io.StringIO()

            with (
                patch(
                    "demo_segment_change_guard.PROPOSED_RULES_PATH",
                    invalid_proposal_path,
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                status = main(["--backup-path", str(backup_path)])

            self.assertNotEqual(status, 0)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("Demo failed:", stderr.getvalue())
            self.assertTrue(backup_path.is_file())
            self.assertEqual(
                json.loads(backup_path.read_text(encoding="utf-8")),
                json.loads(ORIGINAL_RULES_PATH.read_text(encoding="utf-8")),
            )


if __name__ == "__main__":
    unittest.main()
