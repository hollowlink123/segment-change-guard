"""Tests for the local, read-only segment rule comparison component."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "segment-change-guard"
    / "scripts"
)
sys.path.insert(0, str(SCRIPTS_DIR))

from rule_compare import (
    compare_rule_files,
    compare_rules,
    load_json_no_duplicate_keys,
)


class LoadJsonNoDuplicateKeysTests(unittest.TestCase):
    def test_loads_valid_json_bytes_from_bytes_io(self):
        source = io.BytesIO(b'{"conditions": [], "metadata": {"enabled": true}}')

        rules = load_json_no_duplicate_keys(source)

        self.assertEqual(
            rules,
            {"conditions": [], "metadata": {"enabled": True}},
        )

    def test_rejects_duplicate_top_level_key_from_bytes_io(self):
        source = io.BytesIO(b'{"conditions": [], "type": "ALL", "type": "ANY"}')

        with self.assertRaisesRegex(ValueError, "Duplicate JSON object key 'type'"):
            load_json_no_duplicate_keys(source)

    def test_rejects_nested_duplicate_key_from_bytes_io(self):
        source = io.BytesIO(
            b'{"conditions": [{"property": "plan", '
            b'"property": "account_type"}]}'
        )

        with self.assertRaisesRegex(
            ValueError, "Duplicate JSON object key 'property'"
        ):
            load_json_no_duplicate_keys(source)


class CompareRulesTests(unittest.TestCase):
    def test_reports_added_condition(self):
        original = {
            "type": "ALL",
            "conditions": [{"property": "plan", "operator": "EQUAL", "value": "trial"}],
        }
        added = {"property": "account_type", "operator": "EQUAL", "value": "startup"}
        proposed = {"type": "ALL", "conditions": original["conditions"] + [added]}

        report = compare_rules(original, proposed)

        self.assertEqual(report["added_conditions"], [added])
        self.assertEqual(report["removed_conditions"], [])
        self.assertTrue(report["has_changes"])

    def test_reports_removed_condition(self):
        removed = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        report = compare_rules(
            {"type": "ALL", "conditions": [removed]},
            {"type": "ALL", "conditions": []},
        )

        self.assertEqual(report["removed_conditions"], [removed])
        self.assertEqual(report["added_conditions"], [])

    def test_reports_extra_duplicate_condition_as_added(self):
        condition = {"property": "plan", "operator": "EQUAL", "value": "trial"}

        report = compare_rules(
            {"conditions": [condition]},
            {"conditions": [condition, condition.copy()]},
        )

        self.assertEqual(report["added_conditions"], [condition])
        self.assertEqual(report["removed_conditions"], [])
        self.assertTrue(report["has_changes"])

    def test_reports_missing_duplicate_condition_as_removed(self):
        condition = {"property": "plan", "operator": "EQUAL", "value": "trial"}

        report = compare_rules(
            {"conditions": [condition, condition.copy()]},
            {"conditions": [condition]},
        )

        self.assertEqual(report["removed_conditions"], [condition])
        self.assertEqual(report["added_conditions"], [])
        self.assertTrue(report["has_changes"])

    def test_removing_duplicate_without_reordering_does_not_report_order_change(self):
        condition_a = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        condition_b = {
            "property": "account_type",
            "operator": "EQUAL",
            "value": "startup",
        }

        report = compare_rules(
            {"conditions": [condition_a, condition_b, condition_a.copy()]},
            {"conditions": [condition_b, condition_a.copy()]},
        )

        self.assertFalse(report["condition_order_changed"])
        self.assertEqual(report["removed_conditions"], [condition_a])
        self.assertEqual(report["added_conditions"], [])

    def test_reports_order_only_change(self):
        first = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        second = {"property": "account_type", "operator": "EQUAL", "value": "startup"}

        report = compare_rules(
            {"conditions": [first, second]},
            {"conditions": [second, first]},
        )

        self.assertEqual(report["added_conditions"], [])
        self.assertEqual(report["removed_conditions"], [])
        self.assertTrue(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_reports_reordering_when_another_condition_is_added(self):
        first = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        second = {"property": "account_type", "operator": "EQUAL", "value": "startup"}
        added = {"property": "region", "operator": "EQUAL", "value": "west"}

        report = compare_rules(
            {"conditions": [first, second]},
            {"conditions": [second, first, added]},
        )

        self.assertEqual(report["added_conditions"], [added])
        self.assertEqual(report["removed_conditions"], [])
        self.assertTrue(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_reports_operator_change_as_removed_and_added(self):
        original = {"property": "plan", "operator": "EQUAL", "value": "trial"}
        proposed = {"property": "plan", "operator": "NOT_EQUAL", "value": "trial"}

        report = compare_rules(
            {"conditions": [original]},
            {"conditions": [proposed]},
        )

        self.assertEqual(report["removed_conditions"], [original])
        self.assertEqual(report["added_conditions"], [proposed])
        self.assertFalse(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_reports_nested_condition_change(self):
        original_nested = {
            "type": "ALL",
            "conditions": [
                {"property": "plan", "operator": "EQUAL", "value": "trial"}
            ],
        }
        proposed_nested = {
            "type": "ALL",
            "conditions": [
                {"property": "plan", "operator": "NOT_EQUAL", "value": "trial"}
            ],
        }

        report = compare_rules(
            {"conditions": [original_nested]},
            {"conditions": [proposed_nested]},
        )

        self.assertEqual(report["removed_conditions"], [original_nested])
        self.assertEqual(report["added_conditions"], [proposed_nested])
        self.assertFalse(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_reports_rule_type_and_other_field_changes(self):
        report = compare_rules(
            {"type": "ALL", "conditions": [], "note": "before"},
            {"type": "ANY", "conditions": [], "note": "after"},
        )

        self.assertEqual(
            report["changed_fields"],
            {
                "note": {
                    "original": "before",
                    "original_present": True,
                    "proposed": "after",
                    "proposed_present": True,
                },
                "type": {
                    "original": "ALL",
                    "original_present": True,
                    "proposed": "ANY",
                    "proposed_present": True,
                },
            },
        )
        self.assertTrue(report["has_changes"])

    def test_reports_added_other_field_even_when_value_is_null(self):
        report = compare_rules(
            {"conditions": []},
            {"conditions": [], "note": None},
        )

        self.assertEqual(
            report["changed_fields"]["note"],
            {
                "original": None,
                "original_present": False,
                "proposed": None,
                "proposed_present": True,
            },
        )

    def test_reports_top_level_true_to_number_change(self):
        report = compare_rules(
            {"conditions": [], "enabled": True},
            {"conditions": [], "enabled": 1},
        )

        self.assertIs(report["changed_fields"]["enabled"]["original"], True)
        self.assertIs(type(report["changed_fields"]["enabled"]["proposed"]), int)
        self.assertTrue(report["has_changes"])

    def test_reports_top_level_false_to_number_change(self):
        report = compare_rules(
            {"conditions": [], "enabled": False},
            {"conditions": [], "enabled": 0},
        )

        self.assertIs(report["changed_fields"]["enabled"]["original"], False)
        self.assertIs(type(report["changed_fields"]["enabled"]["proposed"]), int)
        self.assertTrue(report["has_changes"])

    def test_reports_nested_boolean_to_number_change(self):
        report = compare_rules(
            {"conditions": [], "metadata": {"enabled": True}},
            {"conditions": [], "metadata": {"enabled": 1}},
        )

        changed_metadata = report["changed_fields"]["metadata"]
        self.assertIs(changed_metadata["original"]["enabled"], True)
        self.assertIs(type(changed_metadata["proposed"]["enabled"]), int)
        self.assertTrue(report["has_changes"])

    def test_ignores_dictionary_key_order_in_other_fields(self):
        report = compare_rules(
            {
                "conditions": [],
                "metadata": {"first": 1, "nested": {"left": True, "right": 2}},
            },
            {
                "conditions": [],
                "metadata": {"nested": {"right": 2, "left": True}, "first": 1},
            },
        )

        self.assertEqual(report["changed_fields"], {})
        self.assertFalse(report["has_changes"])

    def test_ignores_unchanged_ordinary_numeric_values(self):
        report = compare_rules(
            {"conditions": [], "whole": 7, "fraction": 2.5},
            {"conditions": [], "whole": 7, "fraction": 2.5},
        )

        self.assertEqual(report["changed_fields"], {})
        self.assertFalse(report["has_changes"])

    def test_ignores_object_key_order(self):
        report = compare_rules(
            {"conditions": [{"property": "plan", "operator": "EQUAL"}]},
            {"conditions": [{"operator": "EQUAL", "property": "plan"}]},
        )

        self.assertFalse(report["has_changes"])

    def test_treats_integer_and_float_condition_values_as_equivalent(self):
        report = compare_rules(
            {"conditions": [{"property": "score", "value": 1}]},
            {"conditions": [{"property": "score", "value": 1.0}]},
        )

        self.assertEqual(report["added_conditions"], [])
        self.assertEqual(report["removed_conditions"], [])
        self.assertFalse(report["condition_order_changed"])
        self.assertFalse(report["has_changes"])

    def test_treats_nested_integer_and_float_values_as_equivalent(self):
        report = compare_rules(
            {
                "conditions": [
                    {"property": "metadata", "value": {"scores": [1, {"x": 2}]}}
                ]
            },
            {
                "conditions": [
                    {"value": {"scores": [1.0, {"x": 2.0}]}, "property": "metadata"}
                ]
            },
        )

        self.assertEqual(report["added_conditions"], [])
        self.assertEqual(report["removed_conditions"], [])
        self.assertFalse(report["condition_order_changed"])
        self.assertFalse(report["has_changes"])

    def test_keeps_nested_boolean_distinct_from_number_in_conditions(self):
        original = {"property": "metadata", "value": {"enabled": True}}
        proposed = {"property": "metadata", "value": {"enabled": 1}}

        report = compare_rules(
            {"conditions": [original]},
            {"conditions": [proposed]},
        )

        self.assertEqual(report["removed_conditions"], [original])
        self.assertEqual(report["added_conditions"], [proposed])
        self.assertFalse(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_counts_duplicate_conditions_with_equivalent_numeric_values(self):
        original = {"property": "score", "value": 1}
        proposed = {"property": "score", "value": 1.0}

        report = compare_rules(
            {"conditions": [original]},
            {"conditions": [proposed, proposed.copy()]},
        )

        self.assertEqual(report["removed_conditions"], [])
        self.assertEqual(report["added_conditions"], [proposed])
        self.assertFalse(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_preserves_array_order_in_condition_matching(self):
        original = {"property": "scores", "value": [1, 2]}
        proposed = {"property": "scores", "value": [2, 1]}

        report = compare_rules(
            {"conditions": [original]},
            {"conditions": [proposed]},
        )

        self.assertEqual(report["removed_conditions"], [original])
        self.assertEqual(report["added_conditions"], [proposed])
        self.assertFalse(report["condition_order_changed"])
        self.assertTrue(report["has_changes"])

    def test_compares_files_read_only(self):
        original = {"type": "ALL", "conditions": []}
        proposed = {
            "type": "ALL",
            "conditions": [{"property": "plan", "operator": "EQUAL", "value": "trial"}],
        }
        with tempfile.TemporaryDirectory() as directory:
            original_path = Path(directory) / "original.json"
            proposed_path = Path(directory) / "proposed.json"
            original_path.write_text(json.dumps(original), encoding="utf-8")
            proposed_path.write_text(json.dumps(proposed), encoding="utf-8")

            report = compare_rule_files(original_path, proposed_path)

            self.assertEqual(report["added_conditions"], proposed["conditions"])
            self.assertEqual(json.loads(original_path.read_text(encoding="utf-8")), original)
            self.assertEqual(json.loads(proposed_path.read_text(encoding="utf-8")), proposed)

    def test_rejects_duplicate_top_level_json_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            original_path = Path(directory) / "original.json"
            proposed_path = Path(directory) / "proposed.json"
            original_path.write_text(
                '{"conditions":[],"type":"ALL","type":"ANY"}',
                encoding="utf-8",
            )
            proposed_path.write_text('{"conditions":[]}', encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Duplicate JSON object key 'type'"):
                compare_rule_files(original_path, proposed_path)

    def test_rejects_duplicate_keys_inside_condition(self):
        with tempfile.TemporaryDirectory() as directory:
            original_path = Path(directory) / "original.json"
            proposed_path = Path(directory) / "proposed.json"
            original_path.write_text(
                '{"conditions":[{"property":"plan","property":"account_type",'
                '"operator":"EQUAL","value":"trial"}]}',
                encoding="utf-8",
            )
            proposed_path.write_text('{"conditions":[]}', encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Duplicate JSON object key 'property'"):
                compare_rule_files(original_path, proposed_path)

    def test_missing_file_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            compare_rule_files("missing-original.json", "missing-proposed.json")

    def test_invalid_json_raises_decode_error(self):
        with tempfile.TemporaryDirectory() as directory:
            invalid_path = Path(directory) / "invalid.json"
            invalid_path.write_text("{not json", encoding="utf-8")
            valid_path = Path(directory) / "valid.json"
            valid_path.write_text('{"conditions": []}', encoding="utf-8")

            with self.assertRaises(json.JSONDecodeError):
                compare_rule_files(invalid_path, valid_path)

    def test_invalid_rule_structure_raises_value_error(self):
        with tempfile.TemporaryDirectory() as directory:
            invalid_path = Path(directory) / "invalid.json"
            invalid_path.write_text('{"conditions": "not a list"}', encoding="utf-8")
            valid_path = Path(directory) / "valid.json"
            valid_path.write_text('{"conditions": []}', encoding="utf-8")

            with self.assertRaises(ValueError):
                compare_rule_files(invalid_path, valid_path)


if __name__ == "__main__":
    unittest.main()
