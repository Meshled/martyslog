# Phase 2A tasks — reference connector & drift detection

Pattern: proposal → owner review → approval → code with owner commit-review
before each push. Proposal rev.2 at drafts/phase-2a-proposal.md incorporates
consultant feedback; owner delegated final call and said "after coding I
will approve."

## Status board

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2A.1 | Connector core: fingerprint, keyed digest, redaction | DONE | martyslog/connector/{fingerprint,digest,redaction}.py; martyslog-fp-v1; HMAC-SHA-256 keyed digests |
| 2A.2 | Registry: local IDs vs advertised claims, first-seen baselines | DONE | martyslog/connector/registry.py; baseline_status always "first-seen" |
| 2A.3 | Proxy connector: correlation IDs, fail-visible, session lifecycle | DONE | martyslog/connector/proxy.py; session.incomplete/interrupted markers; transparent forwarding |
| 2A.4 | Details schemas for new event types | DONE | spec/schemas/details/v0.1-details.json; limits embedded in descriptions |
| 2A.5 | Demo: mock MCP server + client + drift mode | DONE | demo/mock_server.py + demo/run_demo.py; end-to-end verified |
| 2A.6 | Tests: fingerprint stability, reorder, drift on/off, failure modes, payload opt-in | DONE | tests/test_connector.py; 17 connector tests; suite 49 passing |
| 2A.7 | Limits-in-artifacts: schema descriptions, verifier output, demo, report | DONE | limits in schema descriptions, event details, demo output, verifier output |

## Definition of done (rev.2)

Recorded demo session verifies end-to-end; drift demo produces correct
structured drift events; fingerprint stability + reorder tests pass;
failure-mode tests pass (timeout/restart/write-failure surfaced); opt-in
payload capture marked + redacted; verifier reports limits and incomplete
sessions; conformance tests for all new details schemas; CI green; no
compliance/safety claims anywhere.

## Language rules in force

- "reliably records what passed through this proxy" — never "deterministic
  capture" or "complete capture of everything the agent did."
- Drift = "observable interface difference" — never "unsafe" or "rug pull
  proven."
- Baseline = "first-seen/enrolled" — never "verified-good."
- Payload hashes are keyed digests; verification depends on key access.
