
---
name: segment-change-guard
description: Safely inspect, compare, and review Flagsmith segment rule changes using an offline workflow and, only when permitted, an authorized read-only retrieval workflow. Applying, verifying, and recovering changes are future-only and remain subject to the mandatory live-write gate.
---

# Segment Change Guard

Use this skill to manage changes to Flagsmith segment rule trees with a review and approval step before any live Flagsmith modification.

## Mandatory live-write gate - fail closed

**CURRENT STATUS: SERVER-ENFORCED CONDITIONAL UPDATE NOT VERIFIED.**

**RESULT: ALL LIVE SEGMENT RULE UPDATES AND RECOVERY OPERATIONS MUST STOP.**

Do not issue a live segment-rule update or recovery unless authoritative, version-matched Flagsmith documentation or source establishes every item below for the exact installed CLI/API operation:

- Reading the segment returns a version token or equivalent for that resource.
- The update accepts that token as a condition on the write.
- The server atomically checks that the resource is still at that version when applying the update.
- A stale condition is rejected without applying the update.
- The exact supported request and response behavior is documented.
- The protection is available to, and actually used by, the CLI/API operation the Skill intends to run.

Do not assume ETag, `If-Match`, HTTP 412, or any other token, flag, status, or behavior. A local hash, final re-read, delay, promise, file lock, backup, or explicit approval is not server-enforced concurrency protection.

If any required item is undocumented, unavailable, or unverified, stop before every live write; do not offer a best-effort fallback.

The offline demo and local comparison/backup scripts only work with local data. They cannot authorize or perform a live update or recovery, and they do not change this gate's status.

## Scope and activation

Activate when the user asks to inspect, compare, prepare, apply, verify, or recover a Flagsmith segment rule change. Do not use this workflow for unrelated feature flag value or enablement changes.

A request to review or prepare a change is not approval to apply it. A request to apply a change is not, by itself, approval for a specific rule tree until the exact target and proposed change have been shown and the user explicitly approves them.

## Safety rules

- Do not open, print, copy, or modify `flagsmith.json`. Do not access, read, open, retrieve, inspect, reveal, or request credentials, API tokens, secrets, credential files, or OS keychain contents.
- Do not run a Flagsmith CLI command or access the Flagsmith API until the user explicitly authorizes that access for the current task. Do not run login, config, or credential-inspection commands as part of this workflow.
- Before any live CLI/API use, establish from authoritative documentation or source that its authentication and configuration behavior can be used without accessing prohibited files or secrets. If that cannot be established, stop before live CLI/API use; authorization does not waive this restriction.
- **Current operational restriction:** The reviewed Flagsmith CLI configuration and authentication behavior has not been established as avoiding prohibited configuration files, credentials, and OS keychain access. Do not invoke the adapter or run Flagsmith CLI/API commands under the current operational policy. Explicit organisation and project IDs do not remove this restriction. Keep adapter tests mocked and offline until a compliant method is established.
- Treat a segment definition as project-level. A rule update can affect targeting across environments. Selecting Development does not isolate a segment update from Production.
- An `Environment Name` condition can restrict which identities match a segment, but do not assume such a condition exists. Inspect the actual current and proposed rules and explain any confirmed restriction and its limits.
- Local validation checks JSON-compatible values and basic rule structure only; it does not validate the complete Flagsmith segment-rule schema or prove that Flagsmith will accept the rules.
- Before any future live change, require authoritative validation matched to the relevant Flagsmith version. No suitable non-mutating validation method has been confirmed; do not assume one. If authoritative validation cannot be established, stop before requesting apply approval or making a live change.
- A verified local backup is a local recovery artifact and may be created before approval; it does not modify Flagsmith.
- Step 5 is the human review decision to accept or reject the proposed change; accepting it does not authorize a live write.
- Step 6 is separate, future-only execution approval and may be requested only if the live-write gate is later verified open. Under the current closed gate, do not request execution approval.
- Before any eligible future live modification, show the exact organisation, project, segment, full before/after rule change, backup location, and possible cross-environment effect, then ask for explicit approval of that exact operation and wait. Do not treat silence, an earlier approval, or a general request as approval.
- These instructions do not technically enforce human approval. The agent must stop and wait for the user's explicit approval before applying a change. Never continue on the assumption that the skill itself enforces this gate.
- These instructions also cannot stop a separate caller from invoking the CLI directly. The live-write gate is a required agent behavior, not a technical control over other callers.
- Never use the CLI `--yes` option to bypass an interactive confirmation.
- Recovery is a separate write and requires a separate explicit approval. Approval to apply the proposal does not approve restoring a backup.
- If the target, project context, rule tree, environment impact, backup, or CLI output cannot be identified reliably, stop and explain what is missing. Do not guess.
- Never silently delete, overwrite, or move a user's original proposal file. Preserve the exact proposal bytes used for comparison throughout the workflow.
- Temporary files created by this skill (such as files the skill writes to a system temp directory for its own use) may be cleaned up only when they are clearly identified as skill-created and when doing so is safe. Do not delete any file provided by the user.

## Required inputs

Before any future live inspection, identify:

- The organisation ID and project ID. Use explicit IDs on each relevant CLI operation where the installed version supports them; do not rely on previously selected context.
- The segment's ID, type, and feature ID when applicable, from confirmed output. The documented `segment get` syntax uses `<segment>` and its example uses a name; do not assume an ID is accepted as the command argument unless confirmed for the installed CLI. Confirm that the documented segment argument resolves to the inspected segment ID.
- The proposed rules JSON file.
- The intended impact and whether the change could affect Production.

If any item is unclear, ask the user before accessing Flagsmith. Do not read `flagsmith.json` to fill gaps.

These requirements do not authorize live access and do not override the current authentication restriction.

## Offline demo

Run `scripts/demo_segment_change_guard.py` for a local demonstration using the repository's original-rules and proposed-rules fixtures.

It creates a local verified backup and compares the fixtures. It does not contact or inspect live Flagsmith.

Its output demonstrates only this local workflow; it does not establish live membership, user counts, or Production impact.

The demo and local scripts cannot authorize or perform a live update or recovery and do not satisfy the live-write gate. This demo is not a substitute for a future live inspection workflow.

## Workflow

The currently available operational workflow is the offline demonstration and local backup, comparison, and explanation using local fixtures or user-supplied local files.

Live Flagsmith retrieval is currently blocked by the authentication and configuration restriction in Step 1. The adapter is retained for mocked tests and possible future use if a compliant authentication method is established. Do not invoke it against a live Flagsmith service under the current operational policy.

The scripts do not implement live segment updates, post-update verification, or automated recovery. Stop after the offline review workflow. The mandatory live-write gate prohibits all live updates and recovery operations. The later sections preserve future safety requirements; they are not evidence that those operations are currently implemented or permitted.

### 1. Inspect

Before any future live CLI access, obtain explicit authorization for that task and apply all Safety rules. The adapter is intended to invoke the read-only command internally; do not replace it with a guessed command or parse raw output separately.

The host must supply the actual Skill root and a supported way to run Python 3.10 or newer with the Skill's `scripts/` directory importable. Do not guess an installation path or fall back to the current working directory.

The intended adapter interface requires explicit organisation and project IDs:

```python
from flagsmith_cli_adapter import get_segment_response

segment = get_segment_response(
    segment_identifier,
    organisation_id,
    project_id,
)
```

The intended signature is:

`get_segment_response(segment_identifier: str, organisation_id: str, project_id: str, timeout: float = 10) -> SegmentResponse`

When permitted by the authentication restriction, the adapter passes the explicit IDs to the CLI as `--organisation` and `--project` arguments.

It parses JSON with duplicate-key rejection and returns `segment.metadata` plus `segment.rules`. It uses `parse_segment_response(stdout: str | bytes) -> SegmentResponse` internally. The adapter requires the returned metadata `name` to exactly match the requested identifier.

`segment.rules` is the complete root SegmentRule JSON object, including any `$schema` and nested `rules` arrays; it is not a top-level rules array.

`validate_segment_rules(rules: Any, label: str = "Segment rules") -> dict[str, Any]` checks the basic root and nested rule structure. These checks are not full Flagsmith JSON Schema validation.

**Critical authentication restriction:** Do not invoke the adapter or run Flagsmith CLI/API commands under the current operational policy. The reviewed CLI configuration and authentication behavior has not been established as avoiding prohibited configuration files, credentials, and OS keychain access. Explicit organisation and project IDs do not remove this restriction.

Before any future live retrieval, authoritative documentation or source must establish a supported authentication and configuration method that complies with all Safety rules. If that cannot be established, stop before live retrieval. User authorization does not waive this restriction.

Keep adapter tests mocked and offline. Continue with the offline demo and local comparison/backup tests only. Do not access `flagsmith.json` or secrets to discover context.

When a compliant live retrieval method is established in a future task, confirm the organisation, project, segment ID/type, and feature ID when applicable from authorized evidence.

The adapter's name check and basic rule validation do not independently prove all target metadata. If scope cannot be confirmed, stop. Do not guess a rules field path or claim a live inspection succeeded.

### 2. Back up

This step applies only when a valid original rule object is available from an authorized and compliant retrieval workflow, or when the user explicitly asks to back up a local rule object.

Before comparison or approval, create a new local backup of `segment.rules`, the complete root rule object returned by the adapter. This is the CLI's canonical rule-tree representation; do not describe it as the original Flagsmith API rules array.

Resolve the actual Skill root from the host and make its `scripts/` directory importable, then call the implemented generic JSON backup function in Python 3.10 or newer:

```python
from rule_backup import create_verified_json_backup

verified_backup_path = create_verified_json_backup(segment.rules, absolute_backup_path)
```

`create_verified_json_backup(original_data: Any, backup_path: str | Path) -> Path` accepts JSON-compatible objects and arrays.

It uses exclusive file creation, never overwrites an existing path, reads the new backup back with duplicate-key rejection, and returns the path only after JSON-equivalence verification.

The helper does not create parent directories: use an absolute destination whose parent already exists.

If creation or verification fails, stop; any partial file is unverified and must not be deleted automatically. A successful return confirms the helper's local readback check.

Keep the backup content as the actual root rule object, including `$schema` and nested rules.

For comparison, use the successfully verified backup as the original input. Load it in binary mode with `load_json_no_duplicate_keys(file_obj) -> Any` from `rule_compare.py`, then validate it with `validate_segment_rules`.

This ensures comparison starts from the saved root object that was just verified.

If a future approval workflow requires an original-rules fingerprint, serialize this verified standalone root object once with deterministic JSON encoding (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`, `allow_nan=False`), encode it as UTF-8, retain those bytes unchanged, and SHA-256 those bytes.

This is a fingerprint of the CLI root-rule representation, not of a raw API response or original API rules array.

`create_verified_backup(original_rules: dict[str, Any], backup_path: str | Path) -> Path` and the `rule_backup.py` CLI `main(argv: list[str] | None = None) -> int` remain available for rule-dictionary stdin workflows.

The CLI requires an absolute positional backup path and validates input as basic rules. For the adapter's complete CLI root-rule object, use `create_verified_json_backup` so its generic JSON backup behavior is explicit.

Do not treat the CLI output format or a successful local backup as proof that Flagsmith accepts the object.

If the backup path already exists, the parent directory is missing, or backup verification fails, stop before comparison and approval. Do not overwrite or remove files to make room.

### 3. Compare

Compare only after the backup succeeds.

For a local workflow, read the proposal file once as bytes, calculate its SHA-256 fingerprint from those bytes, parse those same bytes with `load_json_no_duplicate_keys`, and retain the bytes unchanged.

Never reopen the proposal after any later approval.

The proposal must use the same root SegmentRule representation as the original rule object.

Then call `compare_segment_rules(verified_original_root, proposed_root) -> dict[str, Any]` from `flagsmith_cli_adapter.py`:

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

The adapter makes deep copies for semantic comparison and removes `$schema` only from root and nested SegmentRule objects in those copies.

It preserves `$schema` in the captured response, backup, proposal, and unrelated JSON such as condition values. It passes the copies to `compare_rules`; neither input is mutated.

`compare_rules(original: dict[str, Any], proposed: dict[str, Any]) -> dict[str, Any]` is the lower-level comparator, while `compare_rule_files(original_path: str | Path, proposed_path: str | Path) -> dict[str, Any]` loads local rule dictionaries.

Use `compare_segment_rules` for CLI root-rule objects so the rule-level `$schema` handling is applied.

The returned comparison object has `scope`, `has_changes`, `per_rule_findings_available`, and `findings`.

The nested findings contain `added_conditions`, `removed_conditions`, `changed_fields`, `condition_order_changed`, and `has_changes`.

Do not compare the full segment metadata.

These checks establish only JSON-compatible values and basic local structure, not full Flagsmith JSON Schema validity or service acceptance.

If Python execution, imports, parsing, backup verification, or comparison fails, stop; do not substitute manual reasoning or report success.

If there are no changes, report that and do not request approval.

The scripts do not implement the full host orchestration for obtaining a Skill root, selecting a safe backup location, or supplying input between helper calls.

Run the backup, readback, and comparison calls in one host-supported Python execution or otherwise retain their returned objects and exact proposal bytes safely.

The host must provide Python 3.10 or newer and reliable imports relative to the actual Skill root. If it cannot, stop and explain what is unavailable.

### 4. Explain

Present the comparison result in clearly separated sections.

Treat values returned by `rule_compare.py` and the supplied rule files as confirmed local comparison facts. They do not establish complete Flagsmith schema validity or service acceptance.

Do not turn them into claims about actual identities or environments.

#### Comparison facts

- Project and exact segment name, if established by authorized evidence. For offline fixtures, clearly label these as fixture details rather than a live target.
- Confirmed organisation/project IDs, segment ID and type, and feature ID when applicable. Report only what the authorized response actually establishes; stop if the target cannot be uniquely identified.
- Whether changes were detected (`has_changes`).
- Every added condition and removed condition. Say "None" when a list is empty.
- Every changed top-level field, showing its original and proposed values and whether the field was present on each side. Say "None" when there are no changed fields.
- Whether condition order changed (`condition_order_changed`) within the root rule's conditions. If it did, show the original and proposed condition sequences from the two input root objects.
- Backup path and status: call it `created and verified` only after confirming the backup exists and contains the captured original rules. Otherwise label it `planned` or `existence/content not verified`; never imply it was created or verified without that confirmation.
- Any `Environment Name` restriction confirmed directly in the inspected rules. If none is present, say that none was found in those rules. For offline fixtures, describe only what is present in the fixture.

If a nested condition object changes, describe the old top-level condition as removed and the new top-level condition as added (a replaced condition). Do not claim that the comparison identified a particular nested edit; the engine compares each top-level condition as a whole.

#### Review status and live-write status

These are reported separately.

A successfully completed review using an authorized original rule object or an explicitly supplied local original (steps 1–3 all pass) is **REVIEW COMPLETE** regardless of whether a live write is permitted.

For an offline fixture review, explicitly label the result as an offline fixture review. Do not present it as a live Flagsmith inspection.

For a completed review, assign exactly one change-risk classification and state the specific comparison finding(s) and rationale supporting it:

- **LOW**: Sufficient evidence indicates no meaningful targeting risk.
- **MEDIUM**: A meaningful change exists, but its targeting consequences are uncertain or incompletely understood.
- **HIGH**: Available evidence and understood rule semantics support a potentially broader audience or weakened targeting restriction.

When conditions are removed, identify them and explain any consequence supported by understood rule semantics.

Removing a condition alone does not prove broader targeting.

Explain logic changes only when the comparison results identify the change and the relevant rule semantics are understood; otherwise state what remains uncertain.

Never assign LOW simply because evidence is missing.

Do not invent audience sizes, affected identities, segment membership, or Production impact; follow the cross-environment and unknown-impact disclosures above.

**REVIEW COMPLETE** when retrieval or valid local input, validation, backup creation, backup verification, comparison, and explanation all succeed.

For an offline review, state that the review is complete for the supplied local data only.

**Live-write status: BLOCKED — server-enforced conditional update not verified.**

This is a separate status from the review outcome. Report it alongside the completed review result, not as a replacement for it.

A completed read-only review is not a failed review.

**BLOCKED** as a workflow status applies when a required prerequisite fails (invalid inputs, failed comparison, unverified required backup) or when a safety gate prohibits a proposed operation.

If review prerequisites succeeded, report the risk assessment alongside the blocked live-write status.

If a review prerequisite failed, report why the workflow is BLOCKED and do not assign a risk classification from incomplete findings.

#### Possible consequences

Describe consequences only as possibilities, based on the rule structure and confirmed context.

State that segment definitions are project-level and may affect targeting across environments, potentially including Production.

Do not claim that actual Production impact, affected identities, or membership changes are established; the comparison determines local rule-structure differences only.

Do not imply that selecting Development isolates the segment change or that an environment restriction exists unless the inspected rules confirm it.

#### Not determined by this comparison

Explicitly say that the rule comparison did not determine:

- Actual user or identity counts.
- Which identities match.
- Actual membership changes.
- Environment-specific impact.
- Production impact.

Do not invent those values or present possible consequences as confirmed outcomes.

### 5. Human review decision

After presenting the comparison explanation, ask the user whether they accept or reject the proposed change as a review decision.

This is not an approval to execute a live write.

Under the current closed live-write gate, never ask for approval to execute a live write; ask only for the review decision.

**Accepting** means the user agrees the proposed change is the intended change and authorises proceeding to a live-write workflow if and when the gate opens.

It does not authorise or enable a live Flagsmith update now.

**Rejecting** means the user does not want the proposed change applied.

Record the rejection, the exact segment target when known, the original-rules SHA-256 fingerprint, and the proposal SHA-256 fingerprint.

For an offline fixture review, identify the target as fixture data rather than a live segment.

Confirm that no live change was made. Stop.

Do not treat a rejected proposal as approved by any later response. A fresh inspection, backup, comparison, and review decision are required before any new decision can be considered.

If the user accepts, acknowledge the decision.

State that the live-write gate is currently BLOCKED — server-enforced conditional update not verified — and that no live update will be applied.

Confirm that no live change was made. Stop without applying anything.

A future live-write operation would require the gate to be independently verified and a new explicit execution approval bound to the specific proposal fingerprint at that time.

Do not treat silence, an earlier decision, or a general request as a review decision.

Wait for an explicit reply before recording any decision.

A decision for one segment, proposal, or fingerprint does not authorise another.

### 6. Request live-write execution approval (future only)

Do not request execution approval for a live write unless the live-write gate and all other safety prerequisites have been verified and the user has completed the review decision in Step 5.

Under the current status above, stop; do not request execution approval.

If the gate is verified in a future task, request execution approval only after the backup is verified, the comparison and explanation are complete, and the user has accepted the review in Step 5.

The execution approval summary must identify:

- Organisation ID.
- Project ID.
- Segment ID.
- Segment type and feature ID when applicable.
- Original-rules SHA-256 fingerprint.
- Exact proposed-rules SHA-256 fingerprint.
- Change summary.
- Verified backup path.
- Cross-environment impact.
- Warning that the whole rule tree will be replaced.

The original fingerprint is from the retained UTF-8 bytes of the standalone rules object, never the full CLI response.

The proposal fingerprint is from the exact file bytes retained for comparison and to send to the CLI.

These local fingerprints bind the approval summary to content; they are not server version tokens and do not satisfy concurrency protection.

If the host cannot compute and retain these fingerprints reliably, stop.

Require explicit execution approval of that exact operation and target.

If Production could be affected, say so plainly and require explicit acknowledgement of that impact.

Approval for one organisation, project, segment, feature scope, or rules fingerprint does not authorize another.

Wait for the reply before any write.

If approval is ambiguous or changes any bound detail, stop and restart inspection, backup, comparison, explanation, review decision, and execution approval for the new operation.

### 7. Apply

No write is allowed under the current status.

For any future write that passes the live-write gate and receives separate explicit execution approval, first re-read the same segment from the same organisation and project.

Compare the current remote rules with the captured original.

If they differ, stop and restart inspection, backup, comparison, explanation, human review decision, and execution approval.

This final re-read is an additional check only: it does not close the race between the read and write.

Only a verified atomic server-side conditional update can satisfy the selected policy.

The proposal bytes and fingerprint must have been retained before comparison.

After approval, do not reopen the mutable proposal file.

For the update, pass the exact retained proposal bytes through stdin using the documented `--rules -` form.

If the host cannot guarantee byte-preserving input so the bytes applied are exactly the bytes approved, stop.

This content-binding check does not replace server-side concurrency protection.

Only after all of those conditions are met, an eligible future update would use the documented form with explicit target IDs and standard input:

```text
flagsmith --organisation <organisation-id> --project <project-id> segment update <documented-segment-reference> --rules - --json
```

For a feature-specific segment, require the documented `--feature <feature-id>` option and confirm it matches the approved feature scope.

If the installed CLI version does not support this option, or the exact feature scope cannot be confirmed, stop.

Do not pass `--feature` for an ordinary project-level segment.

Confirm that the command still targets the approved segment ID and type.

The CLI documentation says `--rules` replaces the whole rule tree.

Do not use `--yes`.

Never automatically retry a write after a timeout or lost response.

Re-inspect remote state read-only before deciding what happened.

Report one of:

- Verified success: readback matches the approved proposal.
- Verified failure: an authoritative outcome confirms the server rejected the request without applying the update.
- Uncertain outcome: the write result cannot be established.

A readback shows current state; by itself, it does not prove that no write occurred.

For an uncertain outcome, stop and do not write again.

Any recovery requires its own explicit approval and must pass the same live-write gate.

### 8. Verify

If a future write passes the live-write gate, read the segment again using the documented `segment get` command with explicit organisation and project IDs and `--json`.

Confirm it is the same segment ID, type, and feature scope.

Identify the returned rules tree from the actual response; do not guess its JSON path.

Compare the readback to the approved proposal bytes with `compare_rules` or `compare_rule_files`.

Report verified success only if they match.

If the result differs or is unclear, classify it as verified failure only when evidence establishes no write occurred; otherwise report an uncertain outcome.

Stop and inspect read-only before any further action.

### 9. Recover

Recovery means restoring the exact pre-change rules tree from the recorded backup.

Recovery is prohibited under the current live-write gate status.

If that status changes only after the required server-enforced protection is verified, require separate explicit execution approval for recovery.

Bind it to the same organisation ID, project ID, segment ID, type/feature scope, current remote state, and SHA-256 fingerprint of the exact recovery rules bytes.

Pass those same retained bytes through stdin with the documented `--rules -` form; do not reopen a mutable backup after approval.

Before recovery, re-read the same remote segment from the same organisation and project and compare it with the state captured for the recovery approval.

If it differs, stop and restart inspection, backup, comparison, explanation, human review decision, and execution approval.

This re-read does not close the read/write race; the same verified atomic server-side conditional update is mandatory.

Verify readback after any eligible future recovery.

Never automatically roll back, retry an uncertain write, or assume proposal review acceptance includes recovery execution approval.

## Official CLI documentation and command forms

Official references:

- [segment list](https://flagsmith.github.io/flagsmith-cli/segment/list/)
- [segment get](https://flagsmith.github.io/flagsmith-cli/segment/get/)
- [segment update](https://flagsmith.github.io/flagsmith-cli/segment/update/)

These references document that:

- `flagsmith segment list [flags]` lists segments in the current project; `--json` is inherited. Include `--include-feature-specific` to include feature-specific segments. The root CLI reference documents inherited `--organisation` and `--project` options; use exact IDs explicitly where the installed version supports them.
- `flagsmith segment get <segment> [flags]` displays a segment and its rule tree; `--json` is inherited and no `--feature` selector is documented for this command. The exact JSON field path for the rules tree and target identifiers is not specified here, so establish them from the actual response and stop if it cannot uniquely identify the segment and applicable feature scope.
- `flagsmith segment update <segment> [flags]` with `--rules` replaces the whole rule tree. `--rules` accepts `@file`, `-` for stdin, or an inline JSON string; `--json` is inherited. The documented update options include `--feature` for feature-specific scope.

Before any future CLI operation, verify the installed CLI version and its current help and reference documentation.

If the installed version or behavior differs from these references, stop and do not improvise commands.

Follow the safety rules above: do not access `flagsmith.json` or credentials, and run no CLI command or API access without explicit authorization for the current task and a compliant authentication/configuration method.

The reviewed update reference documents whole-tree replacement and the `--rules` input forms, while the reviewed root CLI reference documents organisation/project options.

The reviewed Management API overview points to its API Explorer but does not establish the required segment version token, conditional update, atomic stale-state rejection, or exact response behavior.

Therefore server-enforced concurrency protection remains unverified and the live-write gate remains closed.

Do not inspect the API or invoke a live service to fill this gap as part of an offline or documentation-only task.
