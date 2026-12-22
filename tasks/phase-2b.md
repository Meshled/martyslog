# Phase 2B — Deterministic Probes

Basis: `drafts/phase-2b-proposal.md` (rev.1, local only) — owner-approved
2026-12-21 with consultant probe guidance. Owner approval gate: every
commit reviewed before push.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2B.1 | Probe core: runner, opt-in gate, rate limiter, record builder | DONE | `martyslog/probes/core.py`; gate closed by default; cap + interval fail visibly |
| 2B.2 | P1 schema conformance (bounded case generator) | DONE | `martyslog/probes/schema_conformance.py`; fixed sample values only; mock enforces declared schema |
| 2B.3 | P2 liveness (operator timeout, repeatable) | DONE | `martyslog/probes/liveness.py`; per-attempt conditions; single timeout != failure verdict |
| 2B.4 | P3 authorization boundary (mock policy fixture) | DONE | `martyslog/probes/authorization_boundary.py`; expected policy = fixture claim |
| 2B.5 | P4 drift-evidence verification (2A pipeline validator) | DONE | `martyslog/probes/drift_verification.py`; validates emitted evidence, does not re-detect drift |
| 2B.6 | Details schemas for probe events | DONE | `spec/schemas/details/v0.1-probe-details.json`; limits embedded in descriptions |
| 2B.7 | Tests (gate, rate limits, 4 probes, failure modes) | DONE | `tests/test_probes.py`; 14 tests; suite 63 passing |
| 2B.8 | Demo runner + limits-in-artifacts pass | DONE | `demo/run_probes.py`; all 4 probes + gate demo; chain verified; markers printed |

## Definition of done (rev.1) — status

1. Four probes, pure/deterministic, mock-only, zero network I/O — DONE
2. `probe.executed` schema with mandatory `limitations` + observation
   marker — DONE
3. Opt-in gate tested (default runs zero probes) — DONE
4. Rate limiting tested (cap + interval, visible failure) — DONE
5. Failure modes tested (`probe.failed`, `probe.evidence_write_failed`,
   session incomplete) — DONE
6. P4: known change -> evidence emitted, chain-valid, changes match;
   mismatch fails visibly — DONE
7. Demo: `demo/run_probes.py` runs all four, verifies, prints limits — DONE
8. Full suite green; fixtures + Go reference unaffected — VERIFIED
9. No compliance/safety claims; language rules enforced — VERIFIED

## Language rules in force

- Probe results are observations in the configured test environment,
  never a general safety verdict.
- "Matched the contract" = observed difference, never honesty.
- Expected policies/identity claims are claims, not verified truth.
- Baselines remain first-seen; probes add no trust claims.
