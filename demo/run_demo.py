"""Phase 2A end-to-end demo: proxy a mock MCP session, show drift, verify.

Run: python demo/run_demo.py [workdir]

Produces a witness log + registry in workdir, then runs the offline
verifier over the log and prints the result INCLUDING its limits block.
Deterministic mock server; the connector records traffic through the proxy.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from demo.mock_server import MockMCPServer
from martyslog.connector.proxy import ProxyConnector


def main() -> int:
    workdir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="martyslog-demo-"))
    workdir.mkdir(parents=True, exist_ok=True)
    log_path = workdir / "events.jsonl"
    registry_path = workdir / "registry.json"
    key_path = workdir / "correlation.key"

    server = MockMCPServer()
    connector = ProxyConnector(server, log_path, registry_path, key_path)

    print("== Phase 2A demo ==")
    print(f"workdir: {workdir}")

    # 1. client registers (advertised identity = claim, not proof)
    agent = connector.register_client({"name": "demo-agent", "version": "0.1.0"})
    print(f"agent registered: local_id={agent['local_id']} "
          f"baseline_status={agent['baseline_status']}")

    # 2. first tools/list enrolls the first-seen baseline
    tools = connector.list_tools(agent["local_id"])
    print(f"enrolled baseline: {[t['name'] for t in tools]}")

    # 3. normal tool calls (hashes only by default)
    connector.call_tool(agent["local_id"], "ticket_lookup", {"ticket_id": "T-1"})
    connector.call_tool(agent["local_id"], "kb_search", {"query": "refund policy"})
    print("recorded 2 tool calls (hashes-only payload policy)")

    # 4. drift: server changes a schema -> drift event, structured changes
    server.change_schema("ticket_lookup")
    connector.list_tools(agent["local_id"])
    print("schema changed on server; drift event recorded")

    # 5. session end with scope note
    connector.end_session(agent["local_id"], tool_call_count=2, error_count=0)
    print("session ended (scope note recorded)")

    # 6. verify the chain and print limits
    print("\n== verifier output ==")
    proc = subprocess.run(
        [sys.executable, "-m", "martyslog", str(log_path)],
        capture_output=True, text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    print(proc.stdout)
    if proc.returncode != 0:
        print("DEMO FAILED: chain did not verify", file=sys.stderr)
        return 1

    # 7. show the drift event
    events = [json.loads(l) for l in log_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    drift = [e for e in events if e["event_type"] == "tool.drift_detected"]
    if drift:
        print("== drift event (structured) ==")
        print(json.dumps(drift[0]["details"]["observed_changes"], indent=2))
        print("limitation:", drift[0]["details"]["limitation"])
    else:
        print("DEMO FAILED: no drift event recorded", file=sys.stderr)
        return 1

    print("\nDemo complete. Chain verified; limits reported above.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
