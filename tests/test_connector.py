"""Phase 2A conformance tests — acceptance additions 1-6 (proposal rev.2).

1. same declared interface -> same fingerprint across repeated runs
2. reordered equivalent tool declarations -> same fingerprint
3. schema change -> drift event; unchanged schema -> no drift event
4. timeout / restart / write-failure surfaced as incomplete, never silent
5. opt-in payload capture visibly marked; redaction tested
6. verifier reports exact chain failure and incomplete-session indication
"""

import json
from pathlib import Path

import pytest

from demo.mock_server import MockMCPServer
from martyslog.connector import digest as digest_mod
from martyslog.connector import redaction as redaction_mod
from martyslog.connector.fingerprint import (
    compute_fingerprint,
    diff_tools,
    drift_kind,
)
from martyslog.connector.proxy import ProxyConnector, ToolError, ToolTimeout
from martyslog.connector.registry import Registry
from martyslog.store import WitnessLog


@pytest.fixture
def env(tmp_path):
    server = MockMCPServer()
    conn = ProxyConnector(server, tmp_path / "events.jsonl",
                          tmp_path / "registry.json", tmp_path / "key")
    return server, conn


def _events(conn):
    return [json.loads(l) for l in conn.log.path.read_text(encoding="utf-8").splitlines() if l.strip()]


# -- acceptance 1 & 2: fingerprint reproducibility -------------------------
def test_same_interface_same_fingerprint_across_runs():
    t1 = compute_fingerprint(MockMCPServer().handle("tools/list", {})["tools"])
    t2 = compute_fingerprint(MockMCPServer().handle("tools/list", {})["tools"])
    assert t1 == t2
    assert t1["alg"] == "martyslog-fp-v1"


def test_reordered_declarations_same_fingerprint():
    tools = MockMCPServer().handle("tools/list", {})["tools"]
    reordered = list(reversed(tools))
    assert compute_fingerprint(tools)["fingerprint"] == compute_fingerprint(reordered)["fingerprint"]


def test_unknown_fields_do_not_perturb_fingerprint():
    tools = MockMCPServer().handle("tools/list", {})["tools"]
    noisy = [dict(t, internal_note="x") for t in tools]
    assert compute_fingerprint(tools)["fingerprint"] == compute_fingerprint(noisy)["fingerprint"]


# -- acceptance 3: drift on/off --------------------------------------------
def test_schema_change_produces_drift_event(env):
    server, conn = env
    agent = conn.register_client({"name": "a", "version": "1"})
    conn.list_tools(agent["local_id"])
    before = len(_events(conn))
    server.change_schema("ticket_lookup")
    conn.list_tools(agent["local_id"])
    events = _events(conn)
    assert len(events) == before + 1
    drift = events[-1]
    assert drift["event_type"] == "tool.drift_detected"
    assert drift["details"]["drift_kind"] == "schema"
    assert all({"path", "change_type", "before", "after"} <= set(c)
               for c in drift["details"]["observed_changes"])
    assert "does not establish intent" in drift["details"]["limitation"]


def test_unchanged_schema_no_drift_event(env):
    server, conn = env
    agent = conn.register_client({"name": "a", "version": "1"})
    conn.list_tools(agent["local_id"])
    before = len(_events(conn))
    conn.list_tools(agent["local_id"])  # same tools again
    assert len(_events(conn)) == before  # no drift event


def test_toolset_and_version_drift_kinds():
    tools = MockMCPServer().handle("tools/list", {})["tools"]
    assert drift_kind(diff_tools(tools, tools[:1])) == "toolset"
    changed = json.loads(json.dumps(tools))
    changed[0]["version"] = "2.0.0"
    assert drift_kind(diff_tools(tools, changed)) == "version"
    schema_only = json.loads(json.dumps(tools))
    schema_only[0]["inputSchema"]["properties"]["extra"] = {"type": "string"}
    assert drift_kind(diff_tools(tools, schema_only)) == "schema"


# -- acceptance 4: failure modes surfaced, never silent --------------------
def test_timeout_surfaces_as_incomplete_evidence(tmp_path):
    server = MockMCPServer(timeout_tools={"ticket_lookup"})
    d = tmp_path
    conn = ProxyConnector(server, d / "e.jsonl", d / "r.json", d / "k")
    agent = conn.register_client({"name": "a", "version": "1"})
    with pytest.raises(ToolTimeout):
        conn.call_tool(agent["local_id"], "ticket_lookup", {"ticket_id": "T"})
    events = _events(conn)
    assert events[-1]["event_type"] == "tool.timeout"
    assert "does not establish" in events[-1]["details"]["limitation"]


def test_restart_surfaces_interrupted_session(tmp_path):
    server = MockMCPServer()
    d = tmp_path
    conn = ProxyConnector(server, d / "e.jsonl", d / "r.json", d / "k")
    conn.resume_if_interrupted("corr-123")
    events = _events(conn)
    assert events[-1]["event_type"] == "session.interrupted"
    assert events[-1]["details"]["last_correlation_id"] == "corr-123"


def test_write_failure_not_silent(tmp_path, monkeypatch):
    server = MockMCPServer()
    d = tmp_path
    conn = ProxyConnector(server, d / "e.jsonl", d / "r.json", d / "k")
    agent = conn.register_client({"name": "a", "version": "1"})

    # break the store: make append fail for tool.called, succeed for markers
    real_append = conn.log.append
    calls = {"n": 0}

    def flaky_append(event_type, actor, subject, details=None, timestamp=None):
        if event_type == "tool.called":
            raise OSError("disk full (simulated)")
        return real_append(event_type, actor, subject, details, timestamp)

    monkeypatch.setattr(conn.log, "append", flaky_append)
    with pytest.raises(ToolError):
        server.fail_tools.add("kb_search")
        conn.call_tool(agent["local_id"], "kb_search", {"query": "x"})
    events = _events(conn)
    # the failure must be visible: a session.incomplete marker was written
    assert any(e["event_type"] == "session.incomplete" for e in events)


def test_error_outcome_recorded(env):
    server, conn = env
    server.fail_tools.add("ticket_lookup")
    agent = conn.register_client({"name": "a", "version": "1"})
    with pytest.raises(ToolError):
        conn.call_tool(agent["local_id"], "ticket_lookup", {"ticket_id": "T"})
    events = _events(conn)
    assert events[-1]["event_type"] == "tool.called"
    assert events[-1]["details"]["outcome"] == "error"


# -- acceptance 5: opt-in payload capture marked + redaction ---------------
def test_default_is_hashes_only(env):
    server, conn = env
    agent = conn.register_client({"name": "a", "version": "1"})
    conn.call_tool(agent["local_id"], "ticket_lookup", {"ticket_id": "T-1"})
    ev = [e for e in _events(conn) if e["event_type"] == "tool.called"][-1]
    assert ev["details"]["payload_capture"] == "hashes-only (default)"
    assert "payload_redacted" not in ev["details"]
    assert ev["details"]["hash_alg"] == digest_mod.HMAC_ALG


def test_optin_payload_capture_marked_and_redacted(tmp_path):
    server = MockMCPServer()
    d = tmp_path
    conn = ProxyConnector(server, d / "e.jsonl", d / "r.json", d / "k",
                          capture_payloads=True)
    agent = conn.register_client({"name": "a", "version": "1"})
    conn.call_tool(agent["local_id"], "ticket_lookup",
                   {"ticket_id": "T-1", "note": "email me at alice@example.com",
                    "token": "sk-ABCDEFGHIJKLMNOPQR"})
    ev = [e for e in _events(conn) if e["event_type"] == "tool.called"][-1]
    det = ev["details"]
    assert "PAYLOAD CAPTURE ENABLED" in det["payload_capture"]
    assert det["redaction_exhaustive"] is False
    captured = json.dumps(det["payload_redacted"])
    assert "alice@example.com" not in captured
    assert "sk-ABCDEFGHIJKLMNOPQR" not in captured


def test_redaction_is_best_effort_not_guarantee():
    out, modified = redaction_mod.redact_payload({"k": "v"})
    assert out == {"k": "v"} and modified is False
    # the warning text itself says not exhaustive — that's the point
    assert "not exhaustive" in redaction_mod.PAYLOAD_CAPTURE_WARNING


# -- acceptance 6: verifier reports exact failure + incomplete ------------
def test_verifier_reports_exact_chain_failure(tmp_path):
    import subprocess, sys
    server = MockMCPServer()
    d = tmp_path
    conn = ProxyConnector(server, d / "e.jsonl", d / "r.json", d / "k")
    agent = conn.register_client({"name": "a", "version": "1"})
    conn.call_tool(agent["local_id"], "ticket_lookup", {"ticket_id": "T"})
    conn.end_session(agent["local_id"], 1, 0)
    # tamper
    lines = (d / "e.jsonl").read_text(encoding="utf-8").splitlines()
    ev = json.loads(lines[1])
    ev["actor"] = "EVIL"
    lines[1] = json.dumps(ev, separators=(",", ":"))
    (d / "e.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "martyslog", str(d / "e.jsonl")],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    assert proc.returncode == 1
    assert '"hash_mismatch"' in proc.stdout
    assert '"at_sequence": 2' in proc.stdout


# -- registry identity model (point C) -------------------------------------
def test_registry_separates_local_id_from_claim(tmp_path):
    reg = Registry(tmp_path / "reg.json")
    rec = reg.register_agent({"name": "bot", "version": "2"})
    assert rec["local_id"].startswith("agent-")
    assert rec["claimed_identity"] == {"name": "bot", "version": "2"}
    assert rec["claim_source"] == "client-advertised"
    assert rec["baseline_status"] == "first-seen"
    # re-register same claim -> same local id
    again = reg.register_agent({"name": "bot", "version": "2"})
    assert again["local_id"] == rec["local_id"]


def test_baseline_is_first_seen_not_verified_good(tmp_path):
    reg = Registry(tmp_path / "reg.json")
    fp = compute_fingerprint(MockMCPServer().handle("tools/list", {})["tools"])
    rec = reg.enroll_toolset(fp, [{"name": "x"}])
    assert rec["baseline_status"] == "first-seen"
    assert "verified" not in json.dumps(rec)


# -- transparency (point E) -------------------------------------------------
def test_unobserved_method_forwarded_unaltered(env):
    server, conn = env
    agent = conn.register_client({"name": "a", "version": "1"})
    # mock server errors on resources/list; the error must be forwarded
    # UNALTERED and still recorded (transparency, not silent dropping)
    with pytest.raises(ToolError):
        conn.forward_unobserved(agent["local_id"], "resources/list", {})
    events = _events(conn)
    assert events[-1]["event_type"] == "tool.unobserved_type"
    assert events[-1]["details"]["error"] is not None
    assert "not a complete account" in events[-1]["details"]["note"]
