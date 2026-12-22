from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import MAX_PAGE_SIZE, create_app
from martyslog.store import WitnessLog

HOSTILE = '"><script>alert(1)</script> & "quoted" \\'


def seeded(tmp_path: Path) -> Path:
    log = WitnessLog(tmp_path / "events.jsonl")
    log.append("agent.registered", "connector-local",
               {"type": "agent", "id": "agent-1"}, {"note": "registered"})
    log.append("tool.called", "agent-1",
               {"type": "tool", "id": "web_search"}, {"ok": True})
    log.append("tool.drift_detected", "connector-local",
               {"type": "tool", "id": "web_search"},
               {"drift_kind": "version"})
    log.append("probe.executed", "probe-runner",
               {"type": "probe", "id": "schema_conformance"},
               {"probe_id": "schema_conformance", "probe_version": "v1"})
    log.append("session.ended", "agent-1",
               {"type": "session", "id": "s1"}, {})
    # A hostile-looking actor string; the API returns it as a plain JSON
    # string and the dashboard must render it as text, never HTML.
    log.append("tool.called", HOSTILE, {"type": "tool", "id": "t"}, {})
    return tmp_path / "events.jsonl"


def client_for(tmp_path: Path) -> TestClient:
    return TestClient(create_app(seeded(tmp_path)))


def test_health(tmp_path):
    assert client_for(tmp_path).get("/health").json() == {"status": "ok"}


def test_events_pagination_and_cap(tmp_path):
    c = client_for(tmp_path)
    body = c.get("/events", params={"limit": 100000}).json()
    assert body["limit"] == MAX_PAGE_SIZE  # response limit enforced
    assert body["total"] == 6
    page = c.get("/events", params={"limit": 2, "offset": 2}).json()
    assert len(page["events"]) == 2
    assert page["events"][0]["sequence"] == 3


def test_event_by_sequence_and_404(tmp_path):
    c = client_for(tmp_path)
    assert c.get("/events/2").json()["event_type"] == "tool.called"
    assert c.get("/events/99").status_code == 404


def test_verify_and_report(tmp_path):
    c = client_for(tmp_path)
    assert c.get("/verify").json()["outcome"] == "valid"
    md = c.get("/report", params={"format": "md"}).text
    assert "martyslog-report-v1" in md
    assert "Verification status" in md
    rep = c.get("/report", params={"format": "json"}).json()
    assert rep["verification_failed"] is False
    assert rep["source"]["events"] == 6


def test_drift_probes_sessions_limits(tmp_path):
    c = client_for(tmp_path)
    assert c.get("/drift").json()["count"] == 1
    assert len(c.get("/probes").json()["executed"]) == 1
    assert len(c.get("/sessions").json()["ended"]) == 1
    lim = c.get("/limits").json()
    assert "read-only" in lim["limits"].lower() or "READ-ONLY" in lim["limits"]


def test_hostile_string_returned_as_plain_json(tmp_path):
    c = client_for(tmp_path)
    body = c.get("/events", params={"actor": HOSTILE}).json()
    assert body["total"] == 1
    # Returned as a JSON string value, not interpolated into markup.
    assert body["events"][0]["actor"] == HOSTILE


def test_large_and_malformed_inputs(tmp_path):
    c = client_for(tmp_path)
    assert c.get("/events", params={"limit": 10**7}).json()["limit"] == MAX_PAGE_SIZE
    assert c.get("/events", params={"offset": -1}).status_code == 422
    assert c.get("/report", params={"format": "xml"}).status_code == 422


def test_corrupt_log_fails_visibly(tmp_path):
    path = seeded(tmp_path)
    lines = path.read_text().splitlines()
    ev = json.loads(lines[2])
    ev["actor"] = "TAMPERED"
    lines[2] = json.dumps(ev, separators=(",", ":"), ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    c = TestClient(create_app(path))
    assert c.get("/verify").json()["outcome"] == "invalid"
    md = c.get("/report", params={"format": "md"}).text
    assert "VERIFICATION FAILED" in md  # prominent, not buried


def test_read_only_no_write_endpoints(tmp_path):
    c = client_for(tmp_path)
    assert c.post("/events").status_code == 405
    assert c.post("/verify").status_code == 405
    assert c.delete("/events/1").status_code == 405


def test_cors_restricted_by_default(tmp_path):
    c = client_for(tmp_path)
    resp = c.get("/events", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in {
        k.lower() for k in resp.headers}


def test_dashboard_served_with_limits_banner(tmp_path):
    c = client_for(tmp_path)
    resp = c.get("/")
    assert resp.status_code == 200
    # Limits banner is present on the served page, not buried in help.
    assert "Witness, not judge" in resp.text


def test_dashboard_js_has_no_innerhtml_assignment():
    js = (Path(__file__).resolve().parents[1]
          / "app" / "dashboard" / "app.js").read_text(encoding="utf-8")
    # No `.innerHTML` property assignment anywhere; text only.
    assert ".innerHTML" not in js
    assert "textContent" in js
