# Future-only live write protocol

This reference is dormant while `SKILL.md` reports the live-write gate closed. It does not authorize or permit an update or recovery.

## Gate and prerequisites

Before any live update or recovery, authoritative, version-matched Flagsmith documentation or source must verify all of the following for the exact installed CLI/API operation:

1. A read returns a resource version token or equivalent.
2. The update accepts that token as a write condition.
3. The server checks it atomically when applying the update.
4. A stale condition is rejected without applying the update.
5. Exact request/response behavior is documented.
6. The intended CLI/API operation supports and actually uses this protection.

Do not assume ETag, `If-Match`, HTTP 412, or any other token, option, status, or behavior. A final re-read, local hash, backup, lock, delay, or explicit approval is not concurrency protection.

Also require authorized, compliant read-only access; confirmed organisation, project, segment ID and type, and feature ID when applicable; the exact proposed root rule tree; authoritative schema validation for the relevant version; a verified backup; and a completed comparison/explanation. No suitable non-mutating Flagsmith schema validation method is currently confirmed, and the gate is currently closed.

## Review and execution approvals

First present the complete review and obtain an explicit ACCEPT/REJECT decision. ACCEPT is not execution approval. Only if the gate is later independently verified open and all prerequisites succeed may a separate execution approval be requested.

Bind that request to the exact organisation ID, project ID, segment ID, segment type, feature ID when applicable, original-rules SHA-256, proposal SHA-256, change summary, verified backup path, cross-environment risk, and the warning that the whole rule tree will be replaced. Original fingerprint bytes must be a deterministic UTF-8 serialization of the standalone verified original root object; proposal bytes and fingerprint must come from the single read used for comparison. These hashes are not server version tokens.

State plainly that Production could be affected and require explicit acknowledgement if that is possible. Wait for approval of that exact target and content. Ambiguity or any changed detail restarts inspection, backup, comparison, explanation, review, and approval. Do not treat silence or earlier approval as current approval.

## Apply (not permitted now)

No write is allowed under the current gate. For a future eligible operation:

- Re-read the same segment in the same organisation/project and compare it with the captured original. If it differs, restart review. This does not close the read/write race.
- Use only the exact retained proposal bytes, passed via documented `--rules -` stdin; never reopen a mutable proposal after approval. If byte preservation is uncertain, stop.
- Use explicit organisation/project IDs and a documented segment reference. For feature-specific segments, use `--feature <feature-id>` only if version-matched documentation confirms it and it matches approval. Do not use `--feature` for ordinary project segments. Confirm the segment ID/type/feature scope.
- The documented update replaces the whole rule tree. Never use `--yes`.

Illustrative syntax only, not permission to run:

```text
flagsmith --organisation <organisation-id> --project <project-id> segment update <documented-segment-reference> --rules - --json
```

Never automatically retry a timeout or lost response. Re-inspect read-only and report verified success, verified failure only when evidence confirms no write, or uncertain outcome. Stop after an uncertain outcome.

## Verify and recover (not permitted now)

After an eligible future write, read back the same segment and confirmed scope, identify the rules path from actual output, and compare with the approved proposal. Report success only when it matches. If it does not match or is unclear, report failure only if evidence proves no write occurred; otherwise report uncertainty and stop.

Recovery is a separate write. It requires the same verified atomic server-side protection and a separate explicit execution approval bound to the exact target, current remote state, and retained recovery bytes/fingerprint. Re-read before recovery; a difference restarts review. Pass those retained bytes without reopening a mutable backup. Never automatically roll back, retry an uncertain operation, or treat proposal approval as recovery approval.
