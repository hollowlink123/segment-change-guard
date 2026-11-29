# Local backup and comparison reference

Read this when carrying out the local part of a Segment Change Guard review. It supplements `SKILL.md`; all live-access and write gates still apply.

## Backup

For an authorized read-only review, back up `segment.rules`, the complete root rule object returned by the adapter. For a user-supplied local original, back up that exact root object. Do not describe this as the raw Flagsmith API rules array.

Resolve the actual Skill root from the host and import from its `scripts/` directory. Python 3.10+ is required:

```python
from rule_backup import create_verified_json_backup

verified_backup_path = create_verified_json_backup(
    segment.rules,
    absolute_backup_path,
)
```

`create_verified_json_backup(original_data, backup_path)` accepts JSON-compatible objects and arrays. It requires an existing parent directory, uses exclusive creation, rejects duplicate JSON keys during readback, and returns the path only after checking JSON equivalence. Use an absolute path. If the path exists, the parent is missing, or verification fails, stop. Do not overwrite or automatically delete a partial file.

Reload and validate the verified backup as the comparison source:

```python
from rule_compare import load_json_no_duplicate_keys
from flagsmith_cli_adapter import validate_segment_rules

with verified_backup_path.open("rb") as backup_file:
    verified_original_root = load_json_no_duplicate_keys(backup_file)
validate_segment_rules(verified_original_root, "Backed-up segment rules")
```

The helper verifies local JSON equality only. It does not prove that Flagsmith accepts the rules.

## Compare

Read the proposal once and retain the bytes throughout the review. The fingerprint, parsing, and any later approved request must all bind to these exact bytes:

```python
import hashlib
import io

from rule_compare import load_json_no_duplicate_keys
from flagsmith_cli_adapter import compare_segment_rules, validate_segment_rules

proposal_bytes = proposed_path.read_bytes()
proposal_sha256 = hashlib.sha256(proposal_bytes).hexdigest()
proposed_root = load_json_no_duplicate_keys(io.BytesIO(proposal_bytes))
validate_segment_rules(proposed_root, "Proposed segment rules")
result = compare_segment_rules(verified_original_root, proposed_root)
```

The proposal must be one root `SegmentRule` object. `compare_segment_rules` deep-copies both inputs and omits `$schema` only from root/nested rule objects in the copies; schemas in conditions or other values remain significant. Inputs are not mutated.

Results contain `scope`, `has_changes`, `per_rule_findings_available`, and `findings`. The findings include `added_conditions`, `removed_conditions`, `changed_fields`, `condition_order_changed`, and `has_changes`. The adapter reports a `root_rule_summary`; do not present it as per-rule analysis. Do not compare full segment metadata.

If a nested condition changes, report the old top-level condition as removed and the new top-level condition as added. The comparison does not locate or explain a nested edit. Local checks do not prove complete Flagsmith schema validity.

If a future approval process requires an original-rules fingerprint, deterministically serialize the verified standalone root object once using `sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`, and `allow_nan=False`; encode as UTF-8, retain the bytes, and SHA-256 them. This is a fingerprint of the CLI root-rule representation, not an API response, and it is not a server version token.

## Reporting

Report only facts established by the comparison and inspected inputs:

- Every added/removed top-level condition.
- Every changed top-level field, old/new values, and whether it was present on each side.
- Condition order within the root object's conditions; if changed, show both sequences.
- Any `Environment Name` condition actually present, or that none was found.
- Backup location as `created and verified` only after successful readback.

Do not infer actual identities, counts, membership, or environment impact. State that segment definitions are project-level and may affect Production, and that actual Production impact is undetermined. For offline inputs, label the result as an offline/local review, never a live inspection.
