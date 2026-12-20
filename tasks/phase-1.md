# Phase 1 tasks — witness core

Owner-approved plan: approve Phase 1 once; owner reviews every commit before
push. Agents assist implementation; owner sets goals, makes decisions, and
approves merges. Nothing lands without owner review.

## Status board

| # | Task | Status | Notes |
|---|------|--------|-------|
| 1.1 | Canonicalization spec v0.1 (frozen) | DONE | spec/canonicalization-v0.1.md, rev.2 consultant-reviewed, owner-approved 2026-12-20 |
| 1.2 | Witness event JSON schema | DONE | spec/schemas/witness-event.schema.json |
| 1.3 | Fixture generator + fixtures 1-10 | DONE | scripts/generate-fixtures.mjs; hashes independently re-verified |
| 1.4 | Fixture 11: second-language reference implementation | DONE | reference/go/ — Go reference passes all fixture checks; caught a real JCS exponent bug on first run; CI job added. Third-party independence still gated on an external contributor (see reference/go/README.md) |
| 1.5 | Append-only event store + hash-chain writer | DONE | martyslog/store.py + canonicalization.py; fixture-conformant (29 tests) |
| 1.6 | Offline verifier CLI | DONE | python -m martyslog; stable reason codes; prints "what it cannot establish"; ed25519 checkpoint verification |
| 1.7 | CI: fixtures + verifier in GitHub Actions | DONE | tests.yml: pytest job + fixture-conformance job (Node, independent impl) |
| 1.8 | Phase-1 acceptance test | DONE | tests/test_acceptance.py: separate verifier process + exported bundle + trust material; tamper rejected; export refuses invalid logs |

## Phase 1 status: COMPLETE (1.1-1.8 all done)

Language-neutrality claim: earned for Python/Node/Go agreement on the frozen
fixtures; external-contributor verification still required before claiming
third-party independence.

## Acceptance criteria for Phase 1 (from owner-approved plan)

A separate verifier, given only an exported evidence bundle and its trust
material, can validate the format, hash chain, and signatures, and clearly
reports what it cannot establish. This makes the "witness, not judge"
promise testable.

## Rules in force

- One task at a time per role; role-played sequentially in one session.
- Owner is the human approval gate: no push without owner review.
- Task logs and agent notes are committed (public, factual, no secrets,
  no private documents).
- Fixture 11 gates any language-neutrality claim.
- Probes/connectors are Phase 2; do not start before owner approval.
