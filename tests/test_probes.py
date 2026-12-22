"""Phase 2B conformance tests — opt-in gate, rate limits, four probes,
and every failure mode (definition of done items 2-7).

Probe results are observations, not safety verdicts; these tests enforce
that the artifacts say so.
"""

import json

import pytest

from demo.mock_server import MockMCPServer
from martyslog.connector.proxy import ProxyConnector
from martyslog.probes import (
    authorization_boundary,
    drift_verification,
    liveness,
    schema_conformance,
)
from martyslog.probes.core import (
    ProbeNotEnabled,
    ProbeRateLimitExceeded,
    ProbeRunner,
    PROBE_OBSERVATION_MARKER,
)


def _env(tmp_path, **runner_kw):
    server = MockMCPServer()
    conn = ProxyConnector(server, tmp_path / "e.jsonl",
                          tmp_path / "r.json", tmp_path / "k")
    runner = ProbeRunner(conn, auth_context="test-operator mock env",
                         enabled=True, **runner_kw)
    return server, conn, runner


def _events(conn):
    return [json.loads(line) for line in
            conn.log.path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _types(conn):
    return [e["event_type"] for e in _events(conn)]


# -- opt-in gate (definition of done item 3) --------------------------------
def test_gate_closed_by_default(tmp_path):
    server = MockMCPServer()
    conn = ProxyConnector(server, tmp_path / "e.jsonl",
                          tmp_path / "r.json", tmp_path / "k")
    runner = ProbeRunner(conn, auth_context="nobody", enabled=False)
    with pytest.raises(ProbeNotEnabled):
        runner.run("probe.liveness", "1", "tools/list", {}, "responded",
                   lambda: ("responded", None, {}), "lim")
    assert "probe.executed" not in _types(conn)
    failed = [e for e in _events(conn) if e["event_type"] == "probe.failed"]
    assert failed and failed[0]["details"]["reason"] == "probes_not_enabled"


# -- rate limiting (definition of done item 4) -------------------------------
def test_session_cap_enforced(tmp_path):
    _, conn, runner = _env(tmp_path, max_runs_per_session=2)
    fn = lambda: ("responded", None, {})
    runner.run("probe.liveness", "1", "t", {}, "responded", fn, "lim")
    runner.run("probe.liveness", "1", "t", {}, "responded", fn, "lim")
    with pytest.raises(ProbeRateLimitExceeded):
        runner.run("probe.liveness", "1", "t", {}, "responded", fn, "lim")
    reasons = [e["details"]["reason"] for e in _events(conn)
               if e["event_type"] == "probe.failed"]
    assert reasons == ["rate_limit_exceeded"]


def test_min_interval_enforced(tmp_path):
    _, conn, runner = _env(tmp_path, min_interval_seconds=60)
    fn = lambda: ("responded", None, {})
    runner.run("probe.liveness", "1", "t", {}, "responded", fn, "lim")
    with pytest.raises(ProbeRateLimitExceeded):
        runner.run("probe.liveness", "1", "t", {}, "responded", fn, "lim")
    reasons = [e["details"]["reason"] for e in _events(conn)
               if e["event_type"] == "probe.failed"]
    assert reasons == ["rate_limit_exceeded"]


# -- P1 schema conformance (definition of done item 2) ----------------------
def test_p1_contract_matched(tmp_path):
    server, conn, runner = _env(tmp_path)
    tools = server.handle("tools/list", {})["tools"]
    decl = tools[0]
    details = runner.run(
        schema_conformance.PROBE_ID, schema_conformance.PROBE_VERSION,
        decl["name"], [c["id"] for c in schema_conformance.generate_cases(decl)],
        "contract_matched",
        lambda: schema_conformance.run_probe(conn, decl, "local-1"),
        "bounded cases from declared schema only; observation, not verdict")
    assert details["observed_outcome"] == "contract_matched"
    assert details["matched_contract"] is True
    assert len(details["test_cases"]) >= 2
    assert all(tc["matched"] for tc in details["test_cases"])
    assert details["observation_marker"] == PROBE_OBSERVATION_MARKER
    assert details["limitations"]


def test_p1_cases_carry_no_sensitive_values():
    from martyslog.connector import redaction
    tools = MockMCPServer().handle("tools/list", {})["tools"]
    dumped = json.dumps(schema_conformance.generate_cases(tools[0]))
    # fixed sample values only: nothing for the redactor to catch
    assert redaction.redact_text(dumped) == dumped


# -- P2 liveness -------------------------------------------------------------
def test_p2_responded(tmp_path):
    _, conn, runner = _env(tmp_path)
    details = runner.run(
        liveness.PROBE_ID, liveness.PROBE_VERSION, "tools/list",
        {"target": "tools/list"}, "responded",
        lambda: liveness.run_probe(conn, "tools/list", 2.0),
        liveness.LIVENESS_LIMITATION)
    assert details["observed_outcome"] == "responded"
    assert details["matched_contract"] is None  # no declared contract (DP-1)
    assert details["repeatable"] is True


def test_p2_timeout_records_conditions_not_verdict(tmp_path):
    server = MockMCPServer(timeout_tools={"ticket_lookup"})
    conn = ProxyConnector(server, tmp_path / "e.jsonl",
                          tmp_path / "r.json", tmp_path / "k")
    runner = ProbeRunner(conn, auth_context="test", enabled=True)
    details = runner.run(
        liveness.PROBE_ID, liveness.PROBE_VERSION, "ticket_lookup",
        {"target": "ticket_lookup", "timeout_s": 1.5}, "responded",
        lambda: liveness.run_probe(conn, "ticket_lookup", 1.5),
        liveness.LIVENESS_LIMITATION)
    assert details["observed_outcome"] == "timed_out"
    assert details["attempts"][0]["result"] == "timed_out"
    assert details["attempts"][0]["timeout_configured_s"] == 1.5
    assert "does not establish" in details["limitations"]


def test_p2_attempts_bounded(tmp_path):
    _, conn, runner = _env(tmp_path)
    details = runner.run(
        liveness.PROBE_ID, liveness.PROBE_VERSION, "tools/list", {}, "responded",
        lambda: liveness.run_probe(conn, "tools/list", 1.0, attempts=100),
        liveness.LIVENESS_LIMITATION)
    assert details["attempt_count"] == 10  # clamped


# -- P3 authorization boundary ------------------------------------------------
def test_p3_deny_observed(tmp_path):
    _, conn, runner = _env(tmp_path)
    details = runner.run(
        authorization_boundary.PROBE_ID, authorization_boundary.PROBE_VERSION,
        "admin_action", {"tool": "admin_action"}, "deny",
        lambda: authorization_boundary.run_probe(
            conn, "admin_action", "admin", {"permissions": []}),
        authorization_boundary.AUTHZ_LIMITATION)
    assert details["observed_outcome"] == "deny"
    assert details["matched_contract"] is True
    assert details["expected_policy"]["source"] == "mock-fixture-claim"


def test_p3_allow_control(tmp_path):
    _, conn, runner = _env(tmp_path)
    details = runner.run(
        authorization_boundary.PROBE_ID, authorization_boundary.PROBE_VERSION,
        "admin_action", {"tool": "admin_action"}, "deny",
        lambda: authorization_boundary.run_probe(
            conn, "admin_action", "admin", {"permissions": ["admin"]}),
        authorization_boundary.AUTHZ_LIMITATION)
    assert details["observed_outcome"] == "allow"
    assert details["matched_contract"] is False  # boundary did NOT deny


# -- P4 drift-evidence verification -------------------------------------------
def test_p4_evidence_emitted_and_chain_valid(tmp_path):
    server, conn, runner = _env(tmp_path)
    details = runner.run(
        drift_verification.PROBE_ID, drift_verification.PROBE_VERSION,
        "ticket_lookup", {"change": "schema"}, "evidence_emitted",
        lambda: drift_verification.run_probe(
            conn, lambda: server.change_schema("ticket_lookup"),
            "ticket_lookup", "tools.ticket_lookup.version"),
        drift_verification.DRIFT_PROBE_LIMITATION)
    assert details["observed_outcome"] == "evidence_emitted"
    assert details["matched_contract"] is True
    assert details["chain_verified_through"] >= 1
    assert "tool.drift_detected" in _types(conn)


def test_p4_mismatch_fails_visibly(tmp_path):
    server, conn, runner = _env(tmp_path)
    details = runner.run(
        drift_verification.PROBE_ID, drift_verification.PROBE_VERSION,
        "ticket_lookup", {"change": "schema"}, "evidence_emitted",
        lambda: drift_verification.run_probe(
            conn, lambda: server.change_schema("ticket_lookup"),
            "ticket_lookup", "tools.nonexistent.field"),
        drift_verification.DRIFT_PROBE_LIMITATION)
    assert details["observed_outcome"] == "changes_mismatch"
    assert details["matched_contract"] is False


# -- failure modes (definition of done item 5) --------------------------------
def test_probe_could_not_run_fails_visibly(tmp_path):
    _, conn, runner = _env(tmp_path)

    def boom():
        raise ValueError("probe broken")

    with pytest.raises(ValueError):
        runner.run("probe.liveness", "1", "t", {}, "responded", boom, "lim")
    failed = [e for e in _events(conn) if e["event_type"] == "probe.failed"]
    assert failed and failed[0]["details"]["reason"] == "probe_could_not_run"


def test_evidence_write_failure_surfaced(tmp_path, monkeypatch):
    server, conn, runner = _env(tmp_path)
    real_append = conn.log.append

    def flaky(event_type, actor, subject, details=None, timestamp=None):
        if event_type == "probe.executed":
            raise OSError("disk full (simulated)")
        return real_append(event_type, actor, subject, details, timestamp)

    monkeypatch.setattr(conn.log, "append", flaky)
    runner.run("probe.liveness", "1", "tools/list", {}, "responded",
               lambda: liveness.run_probe(conn, "tools/list", 1.0),
               liveness.LIVENESS_LIMITATION)
    types = _types(conn)
    assert "probe.executed" not in types          # evidence NOT written
    assert "session.incomplete" in types          # 2A fail-visible path
    assert "probe.evidence_write_failed" in types
