# Martyslog

**A local-first, tamper-evident witness log for AI agents and their tools.**

*Witness, not judge* — Martyslog records what agents and tools did, so you can
see what was observed and what changed. It does not decide whether that was
safe, true, or compliant.

Named from the Greek *martys* (μάρτυς, "witness") + *log* — a witness log for
what agents claim.

![Martyslog evidence overview dashboard](images/dashboard.jpeg)

[![CI](https://github.com/Meshled/martyslog/actions/workflows/tests.yml/badge.svg)](https://github.com/Meshled/martyslog/actions/workflows/tests.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

## What is this?

AI agents increasingly call tools (search, files, APIs). When a tool's
interface changes or an agent behaves differently, you often find out late and
without evidence. Martyslog keeps an **append-only, hash-chained log** of
observed events:

- which agent registered and which tools it called;
- when a tool's declared interface changed (**drift**, by comparing canonical
  fingerprints);
- the results of optional, opt-in **probes** (schema conformance, liveness,
  authorization boundary);
- session start/end and incomplete/interrupted markers.

Every entry contains the hash of the entry before it, so editing or deleting a
past record is **detectable** — tamper-*evident*, not tamper-*proof*. A
standalone CLI re-verifies the whole chain offline.

It is deliberately **not intelligent**: no LLM, no inference. It records what
systems *declare* and what the connector *observes*; it does not judge intent
or truth.

## What it does / what it does NOT establish

**Does:** record observed tool calls, registrations and sessions; detect
observable interface drift; run optional probes and record results as
observations; export Markdown + JSON reports; serve a read-only API and a
static dashboard; verify chains offline.

**Does NOT establish:** truth, safety, or compliance; intent; anything beyond
what configured connectors observed; a "verified-good" baseline (first-seen is
first-seen). See the **Limits** view and each report's "what this does NOT
establish" block.

## Current status

Early prototype; Phases 1–2C complete:

- **Phase 1** — frozen v0.1 witness format (JCS canonicalization + hash
  chain), Python & Go reference implementations, conformance fixtures, CI.
- **Phase 2A** — reference observer connector (proxy), registry, fingerprint +
  drift detection.
- **Phase 2B** — opt-in deterministic probes.
- **Phase 2C** — report exporter, read-only API, static dashboard, Docker
  Compose demo.

Not hardened for production. Read-only and local reduce risk; they do not
remove it. Do not expose to a network without auth + TLS.

## Quickstart (local demo)

```bash
# Seed a demo dataset (a valid chain + a separate tampered copy)
python scripts/seed_demo.py data

# Serve the read-only API + dashboard (loopback only)
uvicorn app.main:app --host 127.0.0.1 --port 8000
# open http://127.0.0.1:8000
```

Verify a chain offline, independent of the server (exit 0 = valid, 1 =
invalid):

```bash
python -m martyslog data/events.jsonl
python -m martyslog report data/events.jsonl   # Markdown / JSON report
```

Docker (loopback-only publish, no secrets):

```bash
docker compose up
```

## Read-only API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/events` | Paginated events (hard page-size cap) |
| GET | `/events/{sequence}` | One event |
| GET | `/verify` | Chain verification |
| GET | `/report` | Markdown or JSON report |
| GET | `/drift` | Drift events |
| GET | `/probes` | Probe results |
| GET | `/sessions` | Session summaries |
| GET | `/sources` | Observed sources (records-based, not live links) |
| GET | `/limits` | Limits & scope |

Read-only by definition: no store mutation, no probe triggering, no
proxying. CORS restricted by default; bind loopback; add auth + TLS if
exposed beyond localhost.

## Repository layout

- `spec/` — frozen v0.1 format + JSON schemas + details
- `fixtures/` — numbered valid/invalid conformance fixtures
- `martyslog/` — Python reference impl (canonicalization, store, verify,
  report, connector, probes)
- `reference/go/` — Go reference impl
- `app/` — read-only API + static dashboard (legacy catalog in
  `app/legacy_catalog.py`)
- `demo/` — mock MCP server + end-to-end demos
- `tests/` — pytest suite

## Tests / CI

```bash
pytest -q
node scripts/check-fixtures.mjs
cd reference/go && go run . -fixtures ../../fixtures
```

## Language

We say *recorded*, *observed*, *fingerprint changed*, *probe result*. We do
not claim *safe*, *compliant*, or *tamper-proof*. Read-only and static reduce
risk; they do not remove it.

## License

Apache License 2.0 — see [LICENSE](LICENSE). Deployment boundary and
vulnerability reporting: [SECURITY.md](SECURITY.md).
