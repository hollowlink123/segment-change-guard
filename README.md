# Segment Change Guard

Segment Change Guard is a safety-focused Agent Skill and Python prototype for reviewing proposed [Flagsmith](https://flagsmith.com/) segment-rule changes before they are applied.

It helps developers preserve existing rules, back them up, compare them with a proposed version, and understand the differences before making a decision.

The project is designed around one principle: **reviewing and accepting a change must not automatically authorize a live update.**

## Demo Video

Watch the project demonstration:

[▶ Watch Segment Change Guard Demo on YouTube](https://youtu.be/8oCCBdsg-R8)

The demo covers the segment-rule review workflow, local comparison, validation, safety controls, and token-efficiency measurement.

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

The offline Agent Skill review workflow, including the human decision step, was exercised during development.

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
- Requires a host-injected API key and isolates the CLI's configuration context.
- Uses supported `--jq` output filtering while preserving the complete rule tree.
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
│       ├── references/
│       │   ├── local-review.md
│       │   └── future-write-protocol.md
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

The latest recorded test run completed successfully with **86 tests and 36 subtests**.

## Token-efficient CLI response

Segment Change Guard uses two techniques to reduce unnecessary context passed to the agent:

**1. CLI output filtering**

The Flagsmith CLI's `--jq` option filters the response to retain the segment ID, name, feature ID, and complete rules tree. This removes unrelated response data without discarding rule information needed for comparison or backup.

**2. Progressive disclosure**

The core instructions remain in `skills/segment-change-guard/SKILL.md`. Detailed backup, comparison, and future-operation procedures are kept in separate reference files and consulted when needed.

### Sample token measurement

During development, a sample CLI response was measured before and after filtering:

| Measurement | Tokens |
|---|---:|
| Full JSON response | 111 |
| Filtered JSON response | 67 |
| Tokens saved | 44 |
| Reduction | 39.64% |

This is a measurement of one sample response, not a guaranteed reduction for every Flagsmith segment or an end-to-end measurement of the complete Agent Skill workflow. Actual savings depend on the response content.

## Testing and development notes

The following work was completed during development:

- Exercised the offline Agent Skill review workflow.
- Tested the human ACCEPT/REJECT decision.
- Verified the installed CLI's embedded version metadata and checked v2.0.0 source/documentation for `--jq`, authentication precedence, and config-path behavior.
- Tested local backup creation and verification.
- Tested rule comparison and the offline demonstration.
- Tested the adapter using mocked subprocess calls.

The adapter tests are mocked and do not contact Flagsmith. The adapter's CLI command, API-key environment, and configuration isolation have not been tested against a live service.

## Safety and limitations

This project is a review prototype, not an enabled live-update integration.

- The offline demonstration uses local fixtures only.
- The read-only adapter targets the default Flagsmith API URL; custom/self-hosted instances are not supported.
- Local validation checks JSON compatibility and basic structure; it does not establish complete Flagsmith schema validation.
- The adapter is designed to isolate explicit API-key authentication and CLI configuration context. This behavior has been tested with mocked subprocess calls, not against a live Flagsmith service. Live reads still require explicit user authorization and trusted host-side secret injection.
- The comparison does not establish actual user counts, identities, membership changes, environment-specific effects, or Production impact.
- ACCEPT is a review decision, not authorization to write to Flagsmith.
- Live updates and recovery remain disabled because server-enforced conditional update protection has not been verified.

No live segment update or recovery operation has been performed.

