# Agent note — 2026-12-20 — Phase 1 start

## What happened

- Repo renamed to martyslog (was Meshledger); formatting repair landed
  earlier same day (see git history); CI green.
- Owner brought a four-agent pipeline design (consultant-sourced). Adopted
  in adapted form: one pi session role-playing spec/implementation/test/
  review; owner is the human approval gate. Parallel worktrees deferred
  (tasks are sequential in Phase 1).
- Canonicalization spec drafted (rev.1), consultant-reviewed, rev.2 applied,
  owner-approved, frozen as v0.1.
- JSON schema + fixture generator written; fixtures 1-10 generated; hashes
  independently re-verified with a separate throwaway script (all MATCH;
  chain links and genesis sentinel correct).

## Decisions made (and why)

- Adopt RFC 8785 JCS instead of custom canonicalization (standard beats
  bespoke; auditors recognize it).
- Hash = SHA-256(ASCII("martyslog-event-v1|") || UTF8(JCS(event minus hash))).
  previous_hash included; own hash excluded.
- Null means only "absent"; distinctions use explicit sibling fields.
- Verifier rejects unknown fields and unsupported schema versions (frozen
  v0.1; evolution = version bump).
- Checkpoint signatures carry key_id + alg; trust model stated as a limit.
- Fixture 11 (second-language reference) gates the language-neutrality claim.

## Open items / next

- Task 1.5: Python reference implementation (event store + chain writer)
  consuming the fixtures.
- Task 1.6: offline verifier CLI with stable reason codes.
- Context-management strategy: persistent state lives in tasks/ and
  agent-notes/; summarize here at each milestone before context limits.

## Honesty ledger

- Private consultant/vision documents are NOT committed and must never be.
- No safety or compliance claims anywhere in committed material.
- Fixtures use NON-PRODUCTION test keys, clearly marked.
