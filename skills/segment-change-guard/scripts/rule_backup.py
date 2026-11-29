"""Create local JSON backups of segment rules and verify them by reading back."""

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rule_compare import _validate_json_value, load_json_no_duplicate_keys, validate_rules


class BackupVerificationError(RuntimeError):
    """Raised when saved JSON data does not match the original input."""


class BackupUnverifiedError(RuntimeError):
    """Raised when a newly-created backup could not be fully verified."""

    def __init__(self, backup_path: Path, reason: Exception) -> None:
        self.backup_path = backup_path
        super().__init__(
            f"Backup at {backup_path} is unverified and may be incomplete: {reason}"
        )


def _canonical_json(value: Any) -> str:
    """Serialize JSON values consistently for an exact round-trip comparison."""
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _write_backup_content(backup_file: Any, content: str) -> None:
    """Write and flush serialized JSON data to the newly-created file."""
    backup_file.write(content)
    backup_file.flush()


def create_verified_backup(
    original_rules: dict[str, Any], backup_path: str | Path
) -> Path:
    """Exclusively save rules and return the path only after exact read-back verification."""
    validate_rules(original_rules, "Original rules")
    return _create_verified_json_backup(
        original_rules,
        backup_path,
        readback_validator=lambda saved_data: validate_rules(
            saved_data, "Saved backup"
        ),
        verification_detail="saved rules differ from the captured rules.",
    )


def create_verified_json_backup(original_data: Any, backup_path: str | Path) -> Path:
    """Exclusively back up any JSON value and verify it by reading it back."""
    return _create_verified_json_backup(original_data, backup_path)


def _create_verified_json_backup(
    original_data: Any,
    backup_path: str | Path,
    readback_validator: Callable[[Any], Any] | None = None,
    verification_detail: str = "saved JSON data differs from the original data.",
) -> Path:
    _validate_json_value(original_data, "Backup data", set())
    expected = _canonical_json(original_data)
    serialized = json.dumps(
        original_data,
        ensure_ascii=True,
        indent=2,
        allow_nan=False,
    ) + "\n"

    path = Path(backup_path)
    created = False

    try:
        with path.open("x", encoding="utf-8", newline="\n") as backup_file:
            created = True
            _write_backup_content(backup_file, serialized)

        with path.open("r", encoding="utf-8-sig") as backup_file:
            saved_data = load_json_no_duplicate_keys(backup_file)

        if readback_validator is not None:
            readback_validator(saved_data)
        else:
            _validate_json_value(saved_data, "Saved backup", set())
        if _canonical_json(saved_data) != expected:
            raise BackupVerificationError(
                f"Backup verification failed for {path}: {verification_detail}"
            )

        return path
    except Exception as error:
        if created:
            raise BackupUnverifiedError(path, error) from error
        raise


def main(argv: list[str] | None = None) -> int:
    """Read rules from stdin and create a verified backup at an absolute path."""
    parser = argparse.ArgumentParser(
        description="Create and verify a local backup from rules JSON on stdin."
    )
    parser.add_argument("backup_path", help="absolute path for the new backup file")
    arguments = parser.parse_args(argv)
    backup_path = Path(arguments.backup_path)

    if not backup_path.is_absolute():
        print("Error: backup path must be absolute.", file=sys.stderr)
        return 2

    try:
        original_rules = load_json_no_duplicate_keys(sys.stdin)
        validate_rules(original_rules, "Original rules from stdin")
        verified_path = create_verified_backup(original_rules, backup_path)
    except json.JSONDecodeError as error:
        print(f"Error: stdin does not contain valid JSON: {error}", file=sys.stderr)
        return 1
    except BackupUnverifiedError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except FileExistsError:
        print(f"Error: backup path already exists: {backup_path}", file=sys.stderr)
        return 1
    except (UnicodeDecodeError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Error: backup operation failed: {error}", file=sys.stderr)
        return 1

    print(verified_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
