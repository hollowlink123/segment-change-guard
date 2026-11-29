"""Run a local structural-check and comparison demo without Flagsmith access."""

import argparse
import io
import json
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from rule_compare import compare_rules, load_json_no_duplicate_keys


SCRIPT_DIR = Path(__file__).resolve().parent
class DemoError(RuntimeError):
    """Raised when the local backup-and-compare demo cannot finish safely."""


def _find_project_root(script_dir: str | Path) -> Path:
    """Find the ancestor containing both known demo fixtures."""
    resolved_script_dir = Path(script_dir).resolve()
    for candidate in (resolved_script_dir, *resolved_script_dir.parents):
        original_fixture = candidate / "examples" / "segment-12" / "original-rules.json"
        proposed_fixture = candidate / "examples" / "segment-12" / "proposed-rules.json"
        if original_fixture.is_file() and proposed_fixture.is_file():
            return candidate

    raise DemoError(
        "Could not locate the project root containing the original and proposed rule fixtures."
    )


PROJECT_ROOT = _find_project_root(SCRIPT_DIR)
ORIGINAL_RULES_PATH = PROJECT_ROOT / "examples" / "segment-12" / "original-rules.json"
PROPOSED_RULES_PATH = PROJECT_ROOT / "examples" / "segment-12" / "proposed-rules.json"
BACKUP_CLI_PATH = SCRIPT_DIR / "rule_backup.py"


def _new_backup_path() -> Path:
    """Choose a unique filename inside the generated-demo backup directory."""
    return (
        PROJECT_ROOT
        / "backups"
        / "generated-demo"
        / f"segment-12-demo-{uuid.uuid4().hex}.json"
    )


def _canonical_json_data(data: Any) -> str:
    """Serialize parsed JSON consistently for type-aware structural comparison."""
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def run_demo(
    backup_path: str | Path | None = None,
) -> tuple[Path, dict[str, Any], list[Any], list[Any]]:
    """Create a verified fixture backup, then compare it with the proposal fixture."""
    original_json = ORIGINAL_RULES_PATH.read_text(encoding="utf-8")
    original_rules = load_json_no_duplicate_keys(io.StringIO(original_json))
    if not PROPOSED_RULES_PATH.is_file():
        raise DemoError(f"Proposal fixture is missing: {PROPOSED_RULES_PATH}")

    destination = _new_backup_path() if backup_path is None else Path(backup_path)
    if not destination.is_absolute():
        raise DemoError("Backup path must be absolute.")
    destination = destination.resolve()
    if backup_path is None:
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise DemoError(
                f"Could not create generated demo backup directory: {destination.parent}"
            ) from error
    if not destination.parent.is_dir():
        raise DemoError(f"Backup directory does not exist: {destination.parent}")

    try:
        backup_result = subprocess.run(
            [sys.executable, str(BACKUP_CLI_PATH), str(destination)],
            input=original_json,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except subprocess.TimeoutExpired as error:
        raise DemoError(
            f"Backup timed out after 10 seconds at {destination}; "
            "a partial, unverified backup file may remain at that path. "
            "Comparison was not performed. Any partial file was left untouched "
            "and must not be deleted or modified automatically."
        ) from error
    except OSError as error:
        raise DemoError(f"Could not start the backup helper: {error}") from error

    if backup_result.returncode != 0:
        detail = backup_result.stderr.strip() or "The backup helper returned an error."
        raise DemoError(f"Backup failed; comparison was not run. {detail}")

    returned_path = backup_result.stdout.strip()
    if returned_path != str(destination):
        raise DemoError(
            "Backup helper did not return the expected verified backup path; "
            "comparison was not run."
        )

    with destination.open("rb") as original_file:
        backup_rules = load_json_no_duplicate_keys(original_file)

    if _canonical_json_data(backup_rules) != _canonical_json_data(original_rules):
        raise DemoError(
            f"Backup verification failed: the saved backup at {destination} "
            "does not match the original source rules. The backup was left untouched."
        )

    with PROPOSED_RULES_PATH.open("rb") as proposed_file:
        proposed_rules = load_json_no_duplicate_keys(proposed_file)

    report = compare_rules(original_rules, proposed_rules)
    return (
        destination,
        report,
        original_rules["conditions"],
        proposed_rules["conditions"],
    )


def _render_report(
    backup_path: Path,
    report: dict[str, Any],
    original_conditions: list[Any],
    proposed_conditions: list[Any],
) -> str:
    """Format local comparison findings and validation limits as a readable report."""
    lines = [
        "Segment Change Guard - Offline Demo",
        f"Verified backup: {backup_path}",
        f"Changes detected: {'Yes' if report['has_changes'] else 'No'}",
        "Added conditions:",
    ]

    for condition in report["added_conditions"]:
        lines.append(f"  - {json.dumps(condition, sort_keys=True)}")
    if not report["added_conditions"]:
        lines.append("  None")

    lines.append("Removed conditions:")
    for condition in report["removed_conditions"]:
        lines.append(f"  - {json.dumps(condition, sort_keys=True)}")
    if not report["removed_conditions"]:
        lines.append("  None")

    lines.append("Changed fields:")
    if report["changed_fields"]:
        for name, values in sorted(report["changed_fields"].items()):
            lines.append(f"  - {name}: {json.dumps(values, sort_keys=True)}")
    else:
        lines.append("  None")

    lines.extend(
        [
            "Condition order changed: "
            + ("Yes" if report["condition_order_changed"] else "No"),
            "Has changes: " + ("Yes" if report["has_changes"] else "No"),
            "Validation performed: JSON-compatible value and basic local structure checks only; "
            "complete Flagsmith schema validation and service acceptance were not checked.",
            "Limitations: This offline comparison does not determine real user counts, "
            "which identities match, actual membership changes, environment-specific "
            "impact, or Production impact.",
            "No Flagsmith service was contacted or modified by this demo.",
        ]
    )
    if report["condition_order_changed"]:
        lines.append("Original condition sequence:")
        lines.extend(
            f"  {index}. {json.dumps(condition, sort_keys=True)}"
            for index, condition in enumerate(original_conditions, start=1)
        )
        lines.append("Proposed condition sequence:")
        lines.extend(
            f"  {index}. {json.dumps(condition, sort_keys=True)}"
            for index, condition in enumerate(proposed_conditions, start=1)
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the offline demo and write its report to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backup-path",
        help="optional absolute path for a new backup; an existing file is never overwritten",
    )
    arguments = parser.parse_args(argv)

    try:
        backup_path, report, original_conditions, proposed_conditions = run_demo(
            arguments.backup_path
        )
    except Exception as error:
        print(f"Demo failed: {error}", file=sys.stderr)
        return 1

    print(
        _render_report(
            backup_path,
            report,
            original_conditions,
            proposed_conditions,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
