"""Read segment rules from Flagsmith CLI output and compare local snapshots."""

from dataclasses import dataclass
import copy
import io
import json
import subprocess
from typing import Any

from rule_compare import (
    _validate_json_value,
    compare_rules,
    load_json_no_duplicate_keys,
    validate_rules,
)


class FlagsmithCliAdapterError(RuntimeError):
    """Raised when the read-only Flagsmith CLI response cannot be used safely."""


@dataclass(frozen=True)
class SegmentResponse:
    """Parsed segment metadata and its complete root SegmentRule object."""

    metadata: dict[str, Any]
    rules: dict[str, Any]


def validate_segment_rules(
    rules: Any,
    label: str = "Segment rules",
) -> dict[str, Any]:
    """Validate basic root/nested SegmentRule structure, not the full Flagsmith schema."""
    if type(rules) is not dict:
        raise ValueError(f"{label} must be a JSON object.")

    if "type" not in rules:
        raise ValueError(f"{label} is missing its type field.")

    validate_rules(rules, label)

    if "rules" in rules:
        nested_rules = rules["rules"]

        if type(nested_rules) is not list:
            raise ValueError(f"Nested rules in {label} must be a JSON array.")

        for index, nested_rule in enumerate(nested_rules):
            validate_segment_rules(
                nested_rule,
                f"Nested rule at index {index} in {label}",
            )

    return rules


def parse_segment_response(stdout: str | bytes) -> SegmentResponse:
    """Parse CLI JSON, retaining metadata and the complete root rule object."""
    if isinstance(stdout, bytes):
        source = io.BytesIO(stdout)
    elif isinstance(stdout, str):
        source = io.StringIO(stdout)
    else:
        raise TypeError("CLI output must be text or bytes.")

    try:
        response = load_json_no_duplicate_keys(source)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as error:
        raise FlagsmithCliAdapterError(
            f"Flagsmith segment response is invalid JSON or contains duplicate keys: {error}"
        ) from error

    if type(response) is not dict:
        raise FlagsmithCliAdapterError(
            "Flagsmith segment response must be a JSON object."
        )

    try:
        _validate_json_value(
            response,
            "Flagsmith segment response",
            set(),
        )
    except ValueError as error:
        raise FlagsmithCliAdapterError(
            f"Flagsmith segment response contains an invalid JSON value: {error}"
        ) from error

    if "rules" not in response:
        raise FlagsmithCliAdapterError(
            "Flagsmith segment response is missing the rules property."
        )

    try:
        rules = validate_segment_rules(response["rules"])
    except ValueError as error:
        raise FlagsmithCliAdapterError(
            f"Flagsmith segment rules are malformed: {error}"
        ) from error

    metadata = {key: value for key, value in response.items() if key != "rules"}

    return SegmentResponse(
        metadata=metadata,
        rules=rules,
    )


def get_segment_response(
    segment_identifier: str,
    organisation_id: str,
    project_id: str,
    timeout: float = 10,
) -> SegmentResponse:
    """Read one segment using explicitly supplied organisation and project IDs."""

    required_inputs = (
        ("segment identifier", segment_identifier),
        ("organisation ID", organisation_id),
        ("project ID", project_id),
    )

    for label, value in required_inputs:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"A non-empty {label} is required.")

    arguments = [
        "flagsmith",
        "--organisation",
        organisation_id,
        "--project",
        project_id,
        "segment",
        "get",
        segment_identifier,
        "--json",
        "--no-input",
    ]

    try:
        result = subprocess.run(
            arguments,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    except FileNotFoundError as error:
        raise FlagsmithCliAdapterError(
            "Flagsmith CLI executable was not found."
        ) from error

    except subprocess.TimeoutExpired as error:
        error.output = None
        error.stderr = None

        raise FlagsmithCliAdapterError("Flagsmith segment get timed out.") from error

    except OSError as error:
        raise FlagsmithCliAdapterError(
            "Could not start the Flagsmith CLI process."
        ) from error

    if result.returncode != 0:
        raise FlagsmithCliAdapterError(
            f"Flagsmith segment get failed with exit code {result.returncode}."
        )

    segment = parse_segment_response(result.stdout)

    if segment.metadata.get("name") != segment_identifier:
        raise FlagsmithCliAdapterError(
            "Flagsmith segment response did not match the requested segment."
        )

    return segment


def _copy_rule_without_schema(
    rule: dict[str, Any],
) -> dict[str, Any]:
    """Copy a rule tree while removing schema fields from SegmentRule objects."""

    copied = copy.deepcopy(rule)
    copied.pop("$schema", None)

    if "rules" in copied:
        copied["rules"] = [
            _copy_rule_without_schema(nested_rule) for nested_rule in copied["rules"]
        ]

    return copied


def compare_segment_rules(
    original_rules: dict[str, Any],
    proposed_rules: dict[str, Any],
) -> dict[str, Any]:
    """Compare root SegmentRule objects after ignoring rule-level schema fields."""

    original = validate_segment_rules(original_rules)
    proposed = validate_segment_rules(proposed_rules)

    original_comparable = _copy_rule_without_schema(original)
    proposed_comparable = _copy_rule_without_schema(proposed)

    findings = compare_rules(
        original_comparable,
        proposed_comparable,
    )

    return {
        "scope": "single_rule",
        "has_changes": findings["has_changes"],
        "per_rule_findings_available": True,
        "findings": findings,
    }
