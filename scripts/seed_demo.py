"""Seed the Phase 2C demo dataset (C4).

Produces two clearly-labeled, separate files under a target dir:

  events.jsonl           the default served dataset: ONE valid hash chain
                         whose timeline contains distinct, labeled
                         scenarios — a normal session, an observable
                         interface drift, and a probe result. It verifies
                         as valid, so the default "success" dataset is
                         unambiguous.

  events_tampered.jsonl  a SEPARATE copy of the same chain with one
                         record altered. It is NOT served by default and
                         exists only to demonstrate that a broken chain
                         fails verification visibly.

The tampered copy is intentionally a distinct file so the default demo
never mixes a valid chain with an invalid one.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running directly as a script (python scripts/seed_demo.py) by
# putting the repo root on the path when invoked outside `python -m`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from martyslog.store import WitnessLog  # noqa: E402

TS = [
    "2026-12-22T10:00:00.000Z",
    "2026-12-22T10:00:05.000Z",
    "2026-12-22T10:00:10.000Z",
    "2026-12-22T10:00:15.000Z",
    "2026-12-22T10:00:20.000Z",
    "2026-12-22T10:00:25.000Z",
]


def seed(out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    good = out_dir / "events.jsonl"
    tampered = out_dir / "events_tampered.jsonl"

    log = WitnessLog(good)
    # Scenario: normal session.
    log.append("agent.registered", "connector-local",
               {"type": "agent", "id": "demo-agent"},
               {"scenario": "normal-session"}, TS[0])
    log.append("tool.called", "demo-agent",
               {"type": "tool", "id": "web_search"},
               {"scenario": "normal-session", "ok": True}, TS[1])
    # Scenario: observable interface drift (a recorded difference).
    log.append("tool.drift_detected", "connector-local",
               {"type": "tool", "id": "web_search"},
               {"scenario": "observable-drift", "drift_kind": "version"}, TS[2])
    # Scenario: probe result (an observation in the test environment).
    log.append("probe.executed", "probe-runner",
               {"type": "probe", "id": "schema_conformance"},
               {"scenario": "probe-result", "probe_id": "schema_conformance",
                "probe_version": "v1"}, TS[3])
    log.append("tool.called", "demo-agent",
               {"type": "tool", "id": "file_read"},
               {"scenario": "normal-session", "ok": True}, TS[4])
    log.append("session.ended", "demo-agent",
               {"type": "session", "id": "demo-session"},
               {"scenario": "normal-session"}, TS[5])

    # Tampered COPY: alter one record so the chain breaks. Separate file.
    lines = good.read_text().splitlines()
    ev = json.loads(lines[2])
    ev["actor"] = "TAMPERED-ACTOR"
    lines[2] = json.dumps(ev, separators=(",", ":"), ensure_ascii=False)
    tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return good, tampered


def main(argv: list[str]) -> int:
    if len(argv) < 1:
        print("usage: seed_demo.py <out_dir>", file=sys.stderr)
        return 2
    good, tampered = seed(Path(argv[0]))
    print("seeded:", good)
    print("seeded (tampered copy, not served by default):", tampered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
