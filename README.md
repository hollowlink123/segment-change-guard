# Segment Change Guard

Segment Change Guard is a safety-focused Agent Skill and Python prototype for reviewing proposed [Flagsmith](https://flagsmith.com/) segment-rule changes before they are applied.

It helps developers preserve existing rules, back them up, compare them with a proposed version, and understand the differences before making a decision.

The project is designed around one principle: **reviewing and accepting a change must not automatically authorize a live update.**

## The problem

A small change to a segment rule can affect how Flagsmith evaluates that segment. Reviewing only the final JSON can make it difficult to identify exactly what changed.

A safer review process should preserve the original rules, identify changes clearly, and require human review before any action is considered.

Segment definitions are project-level. Selecting a Development environment does not, by itself, isolate a segment-rule update from Production.

## How it works

The review workflow:

1. Identify the organisation, project, and segment.
2. Retrieve the original segment definition using the read-only CLI workflow when permitted.
3. Create a local backup of the original rules.
4. Read the backup back and verify its contents.
5. Load and validate the proposed rules.
6. Compare the original and proposed rules.
7. Report added, removed, and modified conditions.
8. Present the findings for a human ACCEPT or REJECT decision.
9. Stop before live updates or recovery.

The complete Agent Skill review workflow, including the human decision step, was exercised during development.

## Features

**Rule comparison**

- Detects added and removed conditions.
- Detects changed fields.
- Detects condition-order changes.
- Handles nested JSON structures and duplicate conditions.

**Backup verification**

- Creates backups without overwriting existing files.
- Reads the backup back after writing.
- Verifies that the stored JSON matches the input.
- Identifies backup failures rather than reporting an unverified backup as successful.

**Flagsmith CLI adapter**

- Parses segment JSON responses.
- Checks basic rule structure.
- Constructs read-only segment retrieval commands with explicit organisation and project IDs.
- Handles malformed responses, process errors, and timeouts.

**Human review**

- Presents the comparison before a decision.
- Supports ACCEPT and REJECT decisions.
- Does not treat acceptance as permission to perform a live update.

## Repository structure

```text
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

The canonical Agent Skill is `skills/segment-change-guard/SKILL.md`.

## Getting started

### Requirements

- Python 3.10 or newer
- No third-party dependencies required for the offline demonstration or standard-library test suite

### Clone the repository

```powershell
git clone https://github.com/hollowlink123/segment-change-guard.git
cd segment-change-guard
```

### Run the offline demonstration

```powershell
python skills/segment-change-guard/scripts/demo_segment_change_guard.py
```

The demonstration uses the example JSON files. It creates and verifies a local backup, compares the original and proposed rules, and prints the detected changes.

It does not contact or modify a Flagsmith service.

### Run the tests

Using Python's standard-library test runner:

```powershell
python -B -m unittest discover -s tests -v
```

Or, with pytest installed:

```powershell
python -m pytest -v
```

The latest recorded test run completed successfully with **85 tests and 34 subtests**.

## Token efficiency experiment

During development, I tested filtering Flagsmith JSON output using `--jq` to reduce the amount of response data passed into the review workflow.

For the response used in the experiment:

| Measurement | Full JSON | Filtered JSON |
|---|---:|---:|
| Tokens | 111 | 67 |

This saved **44 tokens**, a **39.64% reduction**. The selected fields were retained in the filtered response.

The Agent Skill itself was also measured using `tiktoken` with the `o200k_base` encoding:

| Measurement | Result |
|---|---:|
| File | `skills/segment-change-guard/SKILL.md` |
| Characters | 32,905 |
| Tokens | 6,237 |

These are two separate measurements: one measures response filtering, and the other measures the size of the Skill instructions.

## Testing and development notes

The following work was completed during development:

- Exercised the complete Agent Skill review workflow.
- Tested the human ACCEPT/REJECT decision.
- Successfully tested a manual read-only Flagsmith CLI retrieval separately.
- Tested JSON output and `--jq` filtering.
- Measured token usage with `tiktoken`.
- Tested local backup creation and verification.
- Tested rule comparison and the offline demonstration.
- Tested the adapter using mocked subprocess calls.

The historical manual CLI retrieval is separate from the current automated adapter tests. The current adapter tests are mocked and do not contact Flagsmith. The updated adapter's explicit organisation/project argument handling has not been independently verified against a live service.

## Safety and limitations

This project is a review prototype, not an enabled live-update integration.

- The offline demonstration uses local fixtures only.
- Local validation checks JSON compatibility and basic structure; it does not establish complete Flagsmith schema validation.
- The current operational policy blocks live CLI/API invocation until the CLI's authentication and configuration behavior is established as safe.
- The comparison does not establish actual user counts, identities, membership changes, environment-specific effects, or Production impact.
- ACCEPT is a review decision, not authorization to write to Flagsmith.
- Live updates and recovery remain disabled because server-enforced conditional update protection has not been verified.

No live segment update or recovery operation has been performed.

