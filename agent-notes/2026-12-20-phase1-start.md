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

## Update — tasks 1.5/1.6 landed (same day)

- Python reference implementation: martyslog/canonicalization.py (JCS +
  ECMAScript number formatting), martyslog/store.py (append-only JSONL
  store, strict v0.1 validation), martyslog/verify.py (offline CLI).
- 29 tests pass. Python reproduces the Node-generated fixture hashes and
  canonical bytes exactly — first cross-language agreement evidence
  (fixture 11's independent second-language check still pending as a
  separately maintained reference, not this repo's own code).
- Verifier reason codes verified against every invalid fixture:
  sequence_gap, schema_violation:missing_field:*, unsupported_schema,
  unknown_field:*, hash_mismatch, broken_link, bad_signature.
- Checkpoint signing: ed25519 via PyNaCl; PEM/SPKI parsed without extra
  deps; raw-hex keys rejected as bad_key_material.
- Added missing expected/02-chain-0*.hash.txt files (generator gap).

## Update — tasks 1.7/1.8 landed (same day)

- CI now has two jobs: pytest (Python conformance) and fixture-conformance
  (Node crypto, scripts/check-fixtures.mjs). The two implementations are
  independent: a JCS bug in one cannot silently pass both.
- Evidence bundle export (martyslog/export.py): events.jsonl +
  checkpoint.json with alg/key_id/signature/public_key_pem; refuses to
  export an invalid log; ephemeral NON-PRODUCTION keys clearly marked.
- Acceptance test (tests/test_acceptance.py) runs the verifier as a SEPARATE
  PROCESS against a bundle dir: valid bundle -> rc 0 + "what it cannot
  establish"; tampered bundle -> rc 1. This is the owner-approved Phase-1
  acceptance criterion, enforced by test.
- Suite: 32 tests passing.

## Update — task 1.4 landed (same day): Go reference

- reference/go/ : second-language reference (Go 1.23, zero external deps).
  Passes all fixture checks: hashes, canonical bytes, strict fields, chain
  rules, ed25519 checkpoint signature.
- It earned its keep immediately: first run FAILED on 10-numeric — the Go
  JCS number path had an exponent-scaling bug (fraction length not
  subtracted). Fixed; now all pass. This is the concrete value of a second
  implementation: it catches bugs the first language's own tests missed.
- CI: third job (go-reference) runs go vet + the fixture check.
- Provenance honesty (recorded in reference/go/README.md): same agent team,
  different language/toolchain — catches implementation bugs but is NOT
  third-party independence. The independence claim stays gated until an
  external contributor runs the fixtures.
- Owner decision recorded: Rust is under consideration for the future
  hosted evidence-ingest service (commercial tier, outside the open-source
  plan); the open-source reference stack stays Python + Go + Node.

## Phase 1 status: COMPLETE

Tasks 1.1-1.8 all DONE. Three implementations (Python, Node, Go) agree on
the frozen v0.1 fixtures. Acceptance criterion enforced by test
(tests/test_acceptance.py). Next: owner decision on Phase 2 scope.

## Open items / next

- Owner review + push of the 1.7/1.8 commit.
- Task 1.4: second-language reference (gates language-neutrality claim).
- Then owner decision on Phase 2 (connectors/probes) per roadmap.
- Context-management strategy: persistent state lives in tasks/ and
  agent-notes/; summarize here at each milestone before context limits.

## Honesty ledger

- Private consultant/vision documents are NOT committed and must never be.
- No safety or compliance claims anywhere in committed material.
- Fixtures use NON-PRODUCTION test keys, clearly marked.
