"""Phase 2B demo: run all four deterministic probes against the mock MCP
server, verify the evidence chain, and print results WITH limitations.

Run: python -m demo.run_probes [workdir]

Probes are opt-in: this demo explicitly enables them with a recorded
authorization context. Results are observations in the configured test
environment, never a general safety verdict.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from demo.mock_server import MockMCPServer
from martyslog.connector.proxy import ProxyConnector
from martyslog.probes import (
    authorization_boundary,
    drift_verification,
    liveness,
    schema_conformance,
)
from martyslog.probes.core import ProbeNotEnabled, ProbeRunner


def main() -> int:
    workdir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        tempfile.mkdtemp(prefix="martyslog-probes-"))
    workdir.mkdir(parents=True, exist_ok=True)
    log_path = workdir / "events.jsonl"

    server = MockMCPServer()
    conn = ProxyConnector(server, log_path, workdir / "registry.json",
                          workdir / "correlation.key")

    print("== Phase 2B probes demo ==")
    print(f"workdir: {workdir}")

    # 0. fail-visible demo: the gate is CLOSED by default
    closed = ProbeRunner(conn, auth_context="none", enabled=False)
    try:
        closed.run("probe.liveness", "1", "tools/list", {}, "responded",
                   lambda: ("responded", None, {}), "lim")
    except ProbeNotEnabled:
        print("[gate] probes opt-in: default config runs zero probes "
              "(probe.failed recorded)")

    # enable explicitly with a recorded authorization context (a claim)
    runner = ProbeRunner(conn, auth_context="operator-authorized mock env "
                         "(claim, not verified)", enabled=True)

    # baseline for P4
    agent = conn.register_client({"name": "demo-agent", "version": "0.1.0"})
    conn.list_tools(agent["local_id"])

    tools = server.handle("tools/list", {})["tools"]
    decl = next(t for t in tools if t["name"] == "ticket_lookup")

    # P1 schema conformance
    d = runner.run(schema_conformance.PROBE_ID, schema_conformance.PROBE_VERSION,
                   decl["name"], ["tc-001-valid"], "contract_matched",
                   lambda: schema_conformance.run_probe(conn, decl, agent["local_id"]),
                   "bounded cases from declared schema only; observation, not verdict")
    print(f"[P1] {d['observed_outcome']} | matched={d['matched_contract']} | "
          f"cases={len(d['test_cases'])}")

    # P2 liveness (responded path)
    d = runner.run(liveness.PROBE_ID, liveness.PROBE_VERSION, "tools/list",
                   {"target": "tools/list"}, "responded",
                   lambda: liveness.run_probe(conn, "tools/list", 2.0),
                   liveness.LIVENESS_LIMITATION)
    print(f"[P2] {d['observed_outcome']} | attempts={d['attempt_count']} | "
          f"repeatable={d['repeatable']}")

    # P3 authorization boundary (identity lacking permission -> expect deny)
    d = runner.run(authorization_boundary.PROBE_ID,
                   authorization_boundary.PROBE_VERSION, "admin_action",
                   {"tool": "admin_action"}, "deny",
                   lambda: authorization_boundary.run_probe(
                       conn, "admin_action", "admin", {"permissions": []}),
                   authorization_boundary.AUTHZ_LIMITATION)
    print(f"[P3] expected=deny observed={d['observed_outcome']} | "
          f"matched={d['matched_contract']}")

    # P4 drift-evidence verification (known change -> evidence pipeline check)
    d = runner.run(drift_verification.PROBE_ID, drift_verification.PROBE_VERSION,
                   "ticket_lookup", {"change": "schema"}, "evidence_emitted",
                   lambda: drift_verification.run_probe(
                       conn, lambda: server.change_schema("ticket_lookup"),
                       "ticket_lookup", "tools.ticket_lookup.version"),
                   drift_verification.DRIFT_PROBE_LIMITATION)
    print(f"[P4] {d['observed_outcome']} | matched={d['matched_contract']} | "
          f"chain_through={d.get('chain_verified_through')}")

    # verify the evidence chain and print its limits
    print("\n== verifier output ==")
    proc = subprocess.run(
        [sys.executable, "-m", "martyslog", str(log_path)],
        capture_output=True, text=True,
        cwd=Path(__file__).resolve().parent.parent)
    print(proc.stdout)
    if proc.returncode != 0:
        print("DEMO FAILED: chain did not verify", file=sys.stderr)
        return 1

    # print observation marker + limitations from the probe events
    events = [json.loads(l) for l in log_path.read_text(encoding="utf-8")
              .splitlines() if l.strip()]
    probes = [e for e in events if e["event_type"] == "probe.executed"]
    print(f"== {len(probes)} probe.executed events; each carries: ==")
    if probes:
        det = probes[0]["details"]
        print("  marker:", det["observation_marker"])
        print("  limitations:", det["limitations"])

    print("\nDemo complete. Chain verified; probe results are observations, "
          "not safety verdicts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
