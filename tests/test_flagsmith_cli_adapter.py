"""Tests for the mocked, read-only Flagsmith CLI adapter."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1] / "skills" / "segment-change-guard" / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

from flagsmith_cli_adapter import (
    FlagsmithCliAdapterError,
    compare_segment_rules,
    get_segment_response,
    parse_segment_response,
)
from rule_backup import create_verified_json_backup


SEGMENT_IDENTIFIER = "scg-demo-trial-users"
ORGANISATION_ID = "org-123"
PROJECT_ID = "project-456"
TEST_API_KEY = "test-key-not-a-secret"


def make_rule(property_name="plan", value="trial", nested_rules=None, schema=None):
    rule = {
        "type": "ALL",
        "conditions": [
            {"property": property_name, "operator": "EQUAL", "value": value}
        ],
    }

    if nested_rules is not None:
        rule["rules"] = nested_rules

    if schema is not None:
        rule["$schema"] = schema

    return rule


def make_response(rule):
    return json.dumps(
        {
            "id": 12,
            "name": SEGMENT_IDENTIFIER,
            "feature": 34,
            "rules": rule,
        }
    )


class ParseSegmentResponseTests(unittest.TestCase):
    def test_parses_root_rule_metadata_and_preserves_schema_and_nested_rules(self):
        nested = make_rule("account_type", "startup", schema="nested-schema")
        root = make_rule(nested_rules=[nested], schema="root-schema")

        parsed = parse_segment_response(make_response(root))

        self.assertEqual(
            parsed.metadata,
            {"id": 12, "name": SEGMENT_IDENTIFIER, "feature": 34},
        )
        self.assertEqual(parsed.rules, root)
        self.assertEqual(parsed.rules["$schema"], "root-schema")
        self.assertEqual(parsed.rules["rules"][0]["$schema"], "nested-schema")

    def test_parses_synthetic_all_root_with_multiple_nested_rules(self):
        root = make_rule(
            nested_rules=[
                make_rule("plan", "trial"),
                make_rule("account_type", "startup"),
            ]
        )

        parsed = parse_segment_response(make_response(root))

        self.assertEqual(parsed.rules, root)
        self.assertEqual(len(parsed.rules["rules"]), 2)

    def test_missing_rules_property_is_not_treated_as_empty(self):
        with self.assertRaisesRegex(
            FlagsmithCliAdapterError, "missing the rules property"
        ):
            parse_segment_response(json.dumps({"id": 12, "name": SEGMENT_IDENTIFIER}))

    def test_non_object_rules_property_is_rejected(self):
        for malformed in ([], "not an object", None):
            with self.subTest(malformed=malformed):
                with self.assertRaisesRegex(
                    FlagsmithCliAdapterError, "must be a JSON object"
                ):
                    parse_segment_response(
                        json.dumps(
                            {
                                "name": SEGMENT_IDENTIFIER,
                                "rules": malformed,
                            }
                        )
                    )

    def test_malformed_root_rules_and_conditions_are_rejected(self):
        malformed_rules = [
            {"conditions": []},
            {"type": "ALL"},
            {"type": "ALL", "conditions": "not an array"},
            {"type": "ALL", "conditions": ["not an object"]},
        ]

        for rules in malformed_rules:
            with self.subTest(rules=rules):
                with self.assertRaises(FlagsmithCliAdapterError):
                    parse_segment_response(
                        json.dumps(
                            {
                                "name": SEGMENT_IDENTIFIER,
                                "rules": rules,
                            }
                        )
                    )

    def test_malformed_nested_rules_are_rejected(self):
        malformed_rules = [
            make_rule(nested_rules="not an array"),
            make_rule(nested_rules=[{"conditions": []}]),
            make_rule(nested_rules=[{"type": "ALL", "conditions": "bad"}]),
        ]

        for rules in malformed_rules:
            with self.subTest(rules=rules):
                with self.assertRaisesRegex(FlagsmithCliAdapterError, "malformed"):
                    parse_segment_response(make_response(rules))

    def test_malformed_json_is_rejected(self):
        with self.assertRaisesRegex(FlagsmithCliAdapterError, "invalid JSON"):
            parse_segment_response('{"rules": {')

    def test_duplicate_top_level_and_nested_json_keys_are_rejected(self):
        duplicate_inputs = [
            '{"rules": {"type":"ALL","conditions":[]}, "rules": {}}',
            '{"rules": {"type":"ALL","conditions":[],"type":"ANY"}}',
            '{"rules": {"type":"ALL","conditions":[{"property":"plan",'
            '"property":"account_type","operator":"EQUAL","value":"trial"}]}}',
            '{"rules": {"type":"ALL","conditions":[],"rules":[{"type":"ALL",'
            '"conditions":[],"rules":[],"type":"ANY"}]}}',
        ]

        for raw_response in duplicate_inputs:
            with self.subTest(raw_response=raw_response):
                with self.assertRaisesRegex(FlagsmithCliAdapterError, "duplicate keys"):
                    parse_segment_response(raw_response)


class GetSegmentResponseTests(unittest.TestCase):
    def test_constructs_documented_read_only_command_with_explicit_target_ids(self):
        root = make_rule(schema="root-schema")
        segment_output = make_response(root)

        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=segment_output,
            stderr="",
        )

        inherited_flagsmith_settings = {
            "FLAGSMITH_ACCESS_TOKEN": "ambient-value-must-not-pass",
            "FLAGSMITH_API_URL": "https://unexpected.example",
            "FLAGSMITH_CONFIG_PATH": "unexpected-config.json",
            "FLAGSMITH_PROJECT": "unexpected-project",
        }
        with patch.dict(os.environ, inherited_flagsmith_settings):
            with patch(
                "flagsmith_cli_adapter.subprocess.run",
                return_value=completed,
            ) as run:
                parsed = get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key=TEST_API_KEY,
                )

        self.assertEqual(parsed.rules, root)
        self.assertEqual(parsed.metadata["id"], 12)
        self.assertEqual(parsed.metadata["feature"], 34)

        self.assertEqual(
            run.call_args.args[0],
            [
                "flagsmith",
                "--organisation",
                ORGANISATION_ID,
                "--project",
                PROJECT_ID,
                "--config-path=",
                "segment",
                "get",
                SEGMENT_IDENTIFIER,
                "--jq",
                "{id: .id, name: .name, feature: .feature, rules: .rules}",
                "--json",
                "--no-input",
            ],
        )

        environment = run.call_args.kwargs["env"]
        self.assertEqual(environment["FLAGSMITH_API_KEY"], TEST_API_KEY)
        self.assertFalse(
            any(
                key.startswith("FLAGSMITH_")
                for key in environment
                if key != "FLAGSMITH_API_KEY"
            )
        )
        self.assertNotIn(TEST_API_KEY, run.call_args.args[0])
        workdir = Path(run.call_args.kwargs["cwd"])
        self.assertNotEqual(workdir, Path.cwd())
        self.assertFalse(workdir.exists())
        for key in ("APPDATA", "HOME", "LOCALAPPDATA", "TEMP", "TMP", "USERPROFILE"):
            self.assertEqual(environment[key], str(workdir))

        self.assertEqual(run.call_args.kwargs["timeout"], 10)
        self.assertTrue(run.call_args.kwargs["capture_output"])
        self.assertTrue(run.call_args.kwargs["text"])
        self.assertFalse(run.call_args.kwargs["check"])
        self.assertNotIn("shell", run.call_args.kwargs)

    def test_rejects_blank_inputs_before_invoking_cli(self):
        invalid_arguments = [
            ("", ORGANISATION_ID, PROJECT_ID, TEST_API_KEY),
            (" ", ORGANISATION_ID, PROJECT_ID, TEST_API_KEY),
            (SEGMENT_IDENTIFIER, "", PROJECT_ID, TEST_API_KEY),
            (SEGMENT_IDENTIFIER, " ", PROJECT_ID, TEST_API_KEY),
            (SEGMENT_IDENTIFIER, ORGANISATION_ID, "", TEST_API_KEY),
            (SEGMENT_IDENTIFIER, ORGANISATION_ID, " ", TEST_API_KEY),
            (SEGMENT_IDENTIFIER, ORGANISATION_ID, PROJECT_ID, ""),
            (SEGMENT_IDENTIFIER, ORGANISATION_ID, PROJECT_ID, " "),
        ]

        with patch("flagsmith_cli_adapter.subprocess.run") as run:
            for arguments in invalid_arguments:
                with self.subTest(arguments=arguments):
                    with self.assertRaisesRegex(ValueError, "non-empty"):
                        get_segment_response(*arguments[:3], api_key=arguments[3])

        run.assert_not_called()

    def test_rejects_api_key_with_null_character_before_invoking_cli(self):
        with patch("flagsmith_cli_adapter.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "null character"):
                get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key="invalid\x00key",
                )

        run.assert_not_called()

    def test_rejects_a_response_for_a_different_segment_name(self):
        response = json.loads(make_response(make_rule()))
        response["name"] = "another-segment"

        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps(response),
            stderr="",
        )

        with patch(
            "flagsmith_cli_adapter.subprocess.run",
            return_value=completed,
        ):
            with self.assertRaisesRegex(
                FlagsmithCliAdapterError,
                "did not match the requested segment",
            ):
                get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key=TEST_API_KEY,
                )

    def test_reports_missing_cli_without_exposing_process_output(self):
        with patch(
            "flagsmith_cli_adapter.subprocess.run",
            side_effect=FileNotFoundError("missing executable"),
        ):
            with self.assertRaisesRegex(
                FlagsmithCliAdapterError, "executable was not found"
            ):
                get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key=TEST_API_KEY,
                )

    def test_reports_timeout_without_exposing_process_output(self):
        timeout_error = subprocess.TimeoutExpired(
            cmd="flagsmith",
            timeout=10,
            output=f"{TEST_API_KEY} partial stdout",
            stderr=f"{TEST_API_KEY} partial stderr",
        )

        with patch(
            "flagsmith_cli_adapter.subprocess.run",
            side_effect=timeout_error,
        ):
            with self.assertRaisesRegex(
                FlagsmithCliAdapterError, "timed out"
            ) as raised:
                get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key=TEST_API_KEY,
                )

        self.assertIs(raised.exception.__cause__, timeout_error)
        self.assertIsNone(timeout_error.output)
        self.assertIsNone(timeout_error.stderr)
        self.assertNotIn(TEST_API_KEY, repr(raised.exception))
        self.assertNotIn(
            "partial sensitive",
            repr(raised.exception.__cause__),
        )

    def test_reports_nonzero_exit_without_including_raw_output(self):
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=3,
            stdout=f"{TEST_API_KEY} sensitive raw stdout",
            stderr=f"{TEST_API_KEY} sensitive raw stderr",
        )

        with patch(
            "flagsmith_cli_adapter.subprocess.run",
            return_value=completed,
        ):
            with self.assertRaisesRegex(
                FlagsmithCliAdapterError, "exit code 3"
            ) as raised:
                get_segment_response(
                    SEGMENT_IDENTIFIER,
                    ORGANISATION_ID,
                    PROJECT_ID,
                    api_key=TEST_API_KEY,
                )

        self.assertNotIn("sensitive raw", str(raised.exception))
        self.assertNotIn(TEST_API_KEY, str(raised.exception))


class CompareSegmentRulesTests(unittest.TestCase):
    def test_schema_is_ignored_on_root_and_nested_rule_objects(self):
        original = make_rule(
            nested_rules=[make_rule("account_type", "startup", schema="v1")],
            schema="root-v1",
        )
        proposed = make_rule(
            nested_rules=[make_rule("account_type", "startup", schema="v2")],
            schema="root-v2",
        )

        result = compare_segment_rules(original, proposed)

        self.assertFalse(result["has_changes"])
        self.assertEqual(result["findings"]["changed_fields"], {})

    def test_actual_condition_changes_are_still_detected(self):
        original = make_rule(schema="schema-v1")
        proposed = make_rule(value="paid", schema="schema-v2")

        result = compare_segment_rules(original, proposed)

        self.assertTrue(result["has_changes"])
        self.assertEqual(
            result["findings"]["removed_conditions"],
            [
                {
                    "property": "plan",
                    "operator": "EQUAL",
                    "value": "trial",
                }
            ],
        )
        self.assertEqual(
            result["findings"]["added_conditions"],
            [
                {
                    "property": "plan",
                    "operator": "EQUAL",
                    "value": "paid",
                }
            ],
        )

    def test_multiple_nested_rule_changes_are_reported_without_mutating_inputs(self):
        original = make_rule(
            nested_rules=[
                make_rule("plan", "trial", schema="nested-v1"),
                make_rule("account_type", "startup", schema="nested-v1"),
            ],
            schema="root-v1",
        )
        proposed = make_rule(
            nested_rules=[
                make_rule("plan", "paid", schema="nested-v2"),
                make_rule("account_type", "startup", schema="nested-v2"),
            ],
            schema="root-v2",
        )

        original_before = copy.deepcopy(original)
        proposed_before = copy.deepcopy(proposed)

        result = compare_segment_rules(original, proposed)

        self.assertTrue(result["has_changes"])
        self.assertEqual(result["scope"], "root_rule_summary")
        self.assertFalse(result["per_rule_findings_available"])
        self.assertIn("rules", result["findings"]["changed_fields"])
        self.assertEqual(original, original_before)
        self.assertEqual(proposed, proposed_before)

    def test_schema_inside_condition_values_is_not_removed(self):
        original = make_rule()
        proposed = make_rule()

        original["conditions"][0]["value"] = {"$schema": "condition-v1"}
        proposed["conditions"][0]["value"] = {"$schema": "condition-v2"}

        result = compare_segment_rules(original, proposed)

        self.assertTrue(result["has_changes"])

    def test_verified_backup_preserves_complete_root_rule_including_schema(self):
        root = make_rule(
            nested_rules=[
                make_rule(
                    "account_type",
                    "startup",
                    schema="nested-schema",
                )
            ],
            schema="root-schema",
        )

        with tempfile.TemporaryDirectory() as directory:
            backup_path = Path(directory) / "original-segment-rules.json"
            verified_path = create_verified_json_backup(root, backup_path)
            saved_rule = json.loads(verified_path.read_text(encoding="utf-8"))

        self.assertEqual(verified_path, backup_path)
        self.assertEqual(saved_rule, root)
        self.assertEqual(saved_rule["$schema"], "root-schema")
        self.assertEqual(
            saved_rule["rules"][0]["$schema"],
            "nested-schema",
        )


if __name__ == "__main__":
    unittest.main()
