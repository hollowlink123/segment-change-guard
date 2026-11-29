"""Locally compare segment-rule JSON files without validating Flagsmith's full schema."""

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any


def _validate_json_value(value: Any, location: str, ancestors: set[int]) -> None:
    """Reject values that JSON cannot represent; this is not Flagsmith schema validation."""
    value_type = type(value)
    if value is None or value_type in (str, bool, int):
        return
    if value_type is float:
        if not math.isfinite(value):
            raise ValueError(f"{location} must not contain NaN or infinity.")
        return

    if value_type not in (dict, list):
        raise ValueError(f"{location} contains unsupported value type {value_type.__name__}.")

    object_id = id(value)
    if object_id in ancestors:
        raise ValueError(f"{location} contains a circular reference.")
    ancestors.add(object_id)
    try:
        if value_type is dict:
            for key, nested_value in value.items():
                if type(key) is not str:
                    raise ValueError(f"{location} contains a non-string object key.")
                _validate_json_value(nested_value, f"{location}.{key}", ancestors)
        else:
            for index, nested_value in enumerate(value):
                _validate_json_value(nested_value, f"{location}[{index}]", ancestors)
    finally:
        ancestors.remove(object_id)


def validate_rules(rules: Any, label: str = "Rules") -> dict[str, Any]:
    """Check JSON-compatible values and basic rule structure, not the full Flagsmith schema."""
    if type(rules) is not dict:
        raise ValueError(f"{label} must be a JSON object.")

    _validate_json_value(rules, label, set())

    conditions = rules.get("conditions")
    if type(conditions) is not list:
        raise ValueError(f"{label} must contain a conditions list.")
    if not all(type(condition) is dict for condition in conditions):
        raise ValueError(f"Every condition in {label} must be a JSON object.")

    return rules


def load_json_no_duplicate_keys(file_obj: Any) -> Any:
    """Load JSON and reject repeated keys in every object, including nested objects."""
    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON object key {key!r}.")
            result[key] = value
        return result

    return json.load(file_obj, object_pairs_hook=reject_duplicate_keys)


def _load_rules(path: str | Path) -> dict[str, Any]:
    """Load one rules JSON file and apply local structural and JSON-value checks."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8-sig") as rules_file:
        data = load_json_no_duplicate_keys(rules_file)
    return validate_rules(data, f"Rules in {file_path}")


def _canonical_json_value(value: Any) -> tuple[Any, ...]:
    """Return a hashable key with JSON-aware numeric and container semantics."""
    value_type = type(value)
    if value is None:
        return ("null",)
    if value_type is bool:
        return ("boolean", value)
    if value_type in (int, float):
        return ("number", value)
    if value_type is str:
        return ("string", value)
    if value_type is dict:
        return (
            "object",
            tuple(
                (key, _canonical_json_value(value[key]))
                for key in sorted(value)
            ),
        )
    if value_type is list:
        return ("array", tuple(_canonical_json_value(item) for item in value))
    raise TypeError(f"Unsupported JSON value type {value_type.__name__}.")


def _condition_key(condition: dict[str, Any]) -> tuple[Any, ...]:
    """Create a stable key that treats equal JSON numbers as equivalent."""
    return _canonical_json_value(condition)


def _lcs_length(
    original_keys: list[tuple[Any, ...]], proposed_keys: list[tuple[Any, ...]]
) -> int:
    """Return the longest common subsequence length for two condition-key lists."""
    lengths = [
        [0] * (len(proposed_keys) + 1) for _ in range(len(original_keys) + 1)
    ]
    for original_index, original_key in enumerate(original_keys, start=1):
        for proposed_index, proposed_key in enumerate(proposed_keys, start=1):
            if original_key == proposed_key:
                lengths[original_index][proposed_index] = (
                    lengths[original_index - 1][proposed_index - 1] + 1
                )
            else:
                lengths[original_index][proposed_index] = max(
                    lengths[original_index - 1][proposed_index],
                    lengths[original_index][proposed_index - 1],
                )
    return lengths[-1][-1]


def _json_values_equal(original: Any, proposed: Any) -> bool:
    """Compare JSON values recursively, ignoring object-key order but not types or list order."""
    if type(original) is bool or type(proposed) is bool:
        return type(original) is bool and type(proposed) is bool and original == proposed

    if isinstance(original, (int, float)) and isinstance(proposed, (int, float)):
        return original == proposed

    if type(original) is not type(proposed):
        return False

    if type(original) is dict:
        return original.keys() == proposed.keys() and all(
            _json_values_equal(original[key], proposed[key]) for key in original
        )

    if type(original) is list:
        return len(original) == len(proposed) and all(
            _json_values_equal(original_value, proposed_value)
            for original_value, proposed_value in zip(original, proposed)
        )

    return original == proposed


def compare_rules(original: dict[str, Any], proposed: dict[str, Any]) -> dict[str, Any]:
    """Compare locally checked rules; this does not establish Flagsmith schema validity or acceptance."""
    validate_rules(original, "Original rules")
    validate_rules(proposed, "Proposed rules")

    original_counts = Counter(_condition_key(item) for item in original["conditions"])
    proposed_counts = Counter(_condition_key(item) for item in proposed["conditions"])
    shared_counts = original_counts & proposed_counts
    original_order = [_condition_key(item) for item in original["conditions"]]
    proposed_order = [_condition_key(item) for item in proposed["conditions"]]
    shared_total = sum(shared_counts.values())
    condition_order_changed = _lcs_length(original_order, proposed_order) < shared_total

    # Keep only occurrences beyond the count present on the other side.
    seen_proposed: Counter[tuple[Any, ...]] = Counter()
    added = []
    for item in proposed["conditions"]:
        key = _condition_key(item)
        seen_proposed[key] += 1
        if seen_proposed[key] > original_counts[key]:
            added.append(item)

    seen_original: Counter[tuple[Any, ...]] = Counter()
    removed = []
    for item in original["conditions"]:
        key = _condition_key(item)
        seen_original[key] += 1
        if seen_original[key] > proposed_counts[key]:
            removed.append(item)

    original_other = {key: value for key, value in original.items() if key != "conditions"}
    proposed_other = {key: value for key, value in proposed.items() if key != "conditions"}
    changed_fields = {
        key: {
            "original": original_other.get(key),
            "original_present": key in original_other,
            "proposed": proposed_other.get(key),
            "proposed_present": key in proposed_other,
        }
        for key in sorted(original_other.keys() | proposed_other.keys())
        if key not in original_other
        or key not in proposed_other
        or not _json_values_equal(original_other[key], proposed_other[key])
    }

    return {
        "added_conditions": added,
        "removed_conditions": removed,
        "changed_fields": changed_fields,
        "condition_order_changed": condition_order_changed,
        "has_changes": bool(added or removed or changed_fields or condition_order_changed),
    }


def compare_rule_files(original_path: str | Path, proposed_path: str | Path) -> dict[str, Any]:
    """Read and locally check two rule files, then compare them without modifying either file."""
    original = _load_rules(original_path)
    proposed = _load_rules(proposed_path)
    return compare_rules(original, proposed)
