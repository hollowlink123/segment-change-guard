# Segment Change Guard

**Segment Change Guard** is a safety-focused Agent Skill and offline prototype for reviewing proposed changes to Flagsmith segment rules before anyone considers applying them.

It demonstrates how to preserve a local copy of original rules, compare that copy with proposed rules, and explain the differences to support safer human review.

A small rule edit, accidental deletion, changed operator, or reordered condition can alter how segment rules are evaluated. Flagsmith segment definitions are project-level, and choosing a Development environment alone does not isolate a segment-rule update from Production.

## Project status

- Offline rule comparison: implemented
- Verified local backups: implemented
- Change reporting: implemented
- Agent review workflow: implemented
- Human ACCEPT/REJECT review: demonstrated
- Real Flagsmith CLI experiments: demonstrated separately
- Automated tests: 84 tests passing
- Live segment updates: blocked
- Live recovery: blocked

This project is an offline prototype. The canonical offline demo does not contact or modify Flagsmith.

## What works today

- **Local rule comparison.** `rule_compare.py` reads JSON rules, rejects duplicate JSON object keys, performs JSON-compatible value and basic structure checks, and reports added and removed conditions, changed top-level fields, condition-order changes, and `has_changes`. Duplicate conditions are counted. Dictionary key order is ignored, array order matters, equal integer and float values match, and booleans remain distinct from numbers.

- **Verified local backups.** `rule_backup.py` reads rules JSON from standard input and accepts an absolute backup-file path. It creates the file exclusively, reads it back, and returns success only after confirming the saved JSON data matches the input. It does not overwrite an existing file.

- **Offline demonstration.** `demo_segment_change_guard.py` uses repository fixtures, invokes the backup helper, compares the verified backup with the proposal, and prints a human-readable report. The backup helper has a 10-second timeout.

- **Standard-library tests.** The project tests the comparator, backup helper and CLI, demo reporting, and failure cases using Python's `unittest` framework.

## Prerequisites

- Python 3.10 or newer
- No third-party Python dependencies required for the offline demo or test suite
- Windows, macOS, or Linux with a terminal

  ## Repository Structure

```
segment-change-guard/
├── README.md
├── .gitignore
├── examples/
│   └── segment-12/
│       ├── original-rules.json
│       └── proposed-rules.json
├── skills/
│   └── segment-change-guard/
│       ├── SKILL.md
│       └── scripts/
│           ├── demo_segment_change_guard.py
│           ├── flagsmith_cli_adapter.py
│           ├── rule_backup.py
│           └── rule_compare.py
└── tests/
    ├── test_demo_segment_change_guard.py
    ├── test_flagsmith_cli_adapter.py
    ├── test_rule_backup.py
    └── test_rule_compare.py
```              

The canonical Agent Skill and scripts are under `skills/segment-change-guard/`.

A Codex discovery copy also exists under `.agents/skills/segment-change-guard/`; that copy may be stale. Use the canonical runner below for the repository offline demo.

## Run the offline demo

Clone the repository and navigate into its root directory.

```powershell
git clone https://github.com/hollowlink123/segment-change-guard.git
cd segment-change-guard
```

Run the offline demo:

```powershell
python skills/segment-change-guard/scripts/demo_segment_change_guard.py
```

The default run creates a new backup file under `backups/generated-demo/` with a unique name.

To choose a different backup location, pass an absolute path whose parent directory already exists:

```powershell
python skills/segment-change-guard/scripts/demo_segment_change_guard.py --backup-path "C:\Temp\segment-original.json"
```

The backup helper refuses to overwrite an existing destination. If backup creation or readback verification fails, the demo stops before comparison. A partial file may remain; it is reported as unverified and is not deleted automatically. The default run creates the `backups/generated-demo/` directory when needed.

## Run the test suite

From the repository root:

```powershell
python -B -m unittest discover -s tests -v
```

`-B` prevents Python from writing bytecode cache files while running tests.

## Offline workflow

```mermaid
flowchart TD
    A[Original rules fixture] --> B[Backup helper reads JSON from stdin]
    B --> C[Exclusive local backup]
    C --> D[Read back and verify backup]
    D --> E[Compare verified backup with proposal fixture]
    E --> F[Print comparison facts and limitations]
    F --> G[Stop before any live write]
    B -. Backup or verification failure .-> H[Report failure; do not compare]
```

## Example demo output

With the checked-in fixtures, the proposal adds an `account_type EQUAL startup` condition. The demo reports no removed conditions, changed fields, or condition reordering.

```text
Segment Change Guard - Offline Demo
Verified backup: <repository>/backups/generated-demo/segment-12-demo-<uuid>.json
Changes detected: Yes
Added conditions:
  - {"operator": "EQUAL", "property": "account_type", "value": "startup"}
Removed conditions:
  None
Changed fields:
  None
Condition order changed: No
Has changes: Yes
Validation performed: JSON-compatible value and basic local structure checks only; complete Flagsmith schema validation and service acceptance were not checked.
Limitations: This offline comparison does not determine real user counts, which identities match, actual membership changes, environment-specific impact, or Production impact.
No Flagsmith service was contacted or modified by this demo.
```

## Safety design

- The backup helper uses exclusive file creation, so an existing backup is never replaced. It reports success only after reading the new file back and verifying its JSON data.
- Duplicate object keys are rejected while parsing, including duplicate keys inside nested objects.
- If writing or verification fails after creating a backup, the helper leaves the file untouched and identifies it as unverified and possibly incomplete. The demo does not automatically remove it.
- The comparator performs local JSON-value and basic structural checks. These checks do not validate the full Flagsmith segment-rule schema or prove service acceptance.
- The Skill's current live-write gate is closed because server-enforced conditional update protection has not been verified. Live segment updates and recovery must stop. The local scripts cannot authorize or perform them.
- The Skill requires explicit authorization before any future live CLI/API access and separate approval for any future apply or recovery. These are agent instructions, not technical controls that prevent another caller from invoking a CLI directly.

## Limitations

This is an **offline prototype, not a working live Flagsmith integration**. The demo reads local fixtures and does not inspect or contact a Flagsmith service. Its output cannot establish current remote state, actual audience sizes, which identities match, membership changes, environment-specific effects, or Production impact.

The local validator does not implement the complete Flagsmith rule schema. The project has not confirmed a safe, version-matched non-mutating service validation method.

The scripts do not implement live segment inspection, server-enforced concurrency protection, applying rules, post-apply remote verification, or recovery.

The current Skill deliberately blocks live updates and recovery until the concurrency requirement is verified.

## Future roadmap

These are possible future tasks, not current features:

1. Verify authoritative, version-matched Flagsmith documentation or source for atomic server-side conditional update support for the intended operation. Keep the live-write gate closed unless every required behavior is established.
2. Identify whether an authoritative, version-matched non-mutating validation method exists for complete segment-rule schema validation.
3. Only after those prerequisites are verified, design and test any live inspection, approval-bound apply, readback verification, and separately approved recovery workflow.

No roadmap item should be treated as implemented or as permission to modify a live segment.
