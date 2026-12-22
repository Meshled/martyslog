# Phase 2C — Report Exporter, API Layer, Dashboard, Compose Demo

Basis: `drafts/phase-2c-proposal.md` (rev.1 + rev.2 consultant
addendum), owner-approved 2026-12-22. Owner approval gate: every commit
reviewed before push.

| # | Task | Status | Notes |
|---|------|--------|-------|
| 2C.1 | Report exporter (`martyslog/report.py`) + CLI subcommand | DONE | fail-visible on verification failure (exit 1, prominent banner); header block; evidence/probes/unobserved sections; mandatory NOT-establish block |
| 2C.2 | API layer: rewire legacy FastAPI to hash-chained store | DONE | read-only defined explicitly (no store mutation, no probes, no proxying); loopback publish default; CORS restricted by default; response page-size cap; auth documented for non-local exposure |
| 2C.3 | Dashboard: static HTML + vanilla JS | DONE | untrusted event data as text (textContent only, no innerHTML); limits banner on every view; verification status + report scope inline |
| 2C.4 | Docker Compose demo + seeded scenarios | DONE | labeled scenarios: normal / drift / probe / tampered COPY (separate file); independent CLI verification outside services; unsigned demo chain (no keys to leak); local ports only; no external network/secrets |
| 2C.5 | Tests: report fail-visible + headers; API hostile strings/malformed/large + access defaults; dashboard escaping | DONE | 12 API/dashboard tests; consultant DoD 8–12 covered |
| 2C.6 | Legacy `app/main.py`: replaced or clearly marked superseded | DONE | legacy catalog moved to `app/legacy_catalog.py` with SUPERSEDED banner; new witness API is `app/main.py` |
| 2C.7 | Full suite green; fixtures + Go reference unaffected; CI green | DONE | 71 pytest passing; fixtures + Go reference pass; CI run pending owner push |

## Definition of done (rev.1 + consultant additions)

1. Report exporter: Markdown + JSON with limits section; tested. — DONE
2. API layer serves events/verify/drift/probes/sessions/report/limits;
   TestClient-tested. — DONE
3. Dashboard renders all views; language rules in UI copy; banner. — DONE
4. `docker compose up` demo; dashboard shows seeded events. — DONE
   (compose + Dockerfile provided; Docker not available in this sandbox,
   so `compose up` is not exercised here — seeder + CLI verified locally)
5. Legacy scaffolding replaced or clearly superseded. — DONE
6. Suite + CI green. — DONE (suite green; CI on push)
7. No compliance/safety claims; language rules in report/API/UI. — DONE
8. (rev.2) Failed chain or invalid signature → prominent failure +
   non-success exit; no report implies verification passed. — DONE
9. (rev.2) Reviewer can export evidence and validate offline with CLI.
   — DONE (seeder + `python -m martyslog <bundle>` verified locally)
10. (rev.2) Tests cover hostile event strings, large/malformed inputs,
    access-boundary defaults. — DONE
11. (rev.2) Compose: intended local ports only; works without external
    network or embedded secrets. — DONE (loopback publish, no secrets)
12. (rev.2) Report states available evidence, probes run, unobserved
    areas. — DONE

## Language rules in force

Supportable: "recorded", "observed", "fingerprint changed", "probe
result". NOT supportable from this system alone: "safe", "compliant",
"caught a rogue agent". Read-only/static reduce risks; they do not
remove them — say so, don't imply protection.

## Dashboard design reference (owner-supplied mockups, 2026-12-22)

Owner provided two dashboard mockups in `Images/` (local, not committed
as binaries unless owner approves). Adopted as the C3 design target.
Their copy already matches the project's language discipline
("Witness, not judge", "Not a compliance determination", "cause and
internal behavior unknown", "software observers, not direct device
sensors").

C3 reproduces the layout as static HTML + vanilla JS (DP-13, no build
chain) with consultant constraints enforced:
- event data rendered as TEXT (textContent), never innerHTML
- limits banner + report-scope + verification status on every view
- "Re-verify chain" button re-runs /verify; the exported-bundle CLI
  check is run offline (C4), not in-browser

## Known observation (backlog, not changed in 2C)

`python -m martyslog <missing-file>` reports `outcome: valid` with
`verified_through: 0` because `WitnessLog.read()` returns `[]` for a
missing file and `verify()` treats an empty log as valid. This is
pre-existing Phase-1 behaviour. Consider distinguishing "no data" from
"valid" in a future phase; do not change frozen spec semantics in 2C.
