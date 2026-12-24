"""Read-only witness API (Phase 2C, C2).

Serves the hash-chained witness log to the dashboard and reviewers.

READ-ONLY, defined explicitly (consultant rev.2): this API does NOT
mutate the evidence store, does NOT trigger probes, and does NOT proxy
actions. Report generation is read-only because it changes no stored
records. Every endpoint is a GET. Appends happen only through
connectors, never here.

Exposure guards (consultant rev.2):
- Bind to loopback (127.0.0.1) by default; the Compose/runner config
  does this. If this API is reachable beyond the local machine, you MUST
  add authentication and TLS in front of it. Read-only reduces risk; it
  does NOT remove it, and read-only access still needs protection.
- CORS is restrictive by default (same-origin only); widen it only via
  MARTYSLOG_CORS_ORIGINS and only deliberately.
- Response limits: /events is paginated with a hard page-size cap.
- Event/report fields are returned as JSON; the dashboard renders them
  as TEXT (never innerHTML) so hostile-looking strings cannot inject.

Language: this API surfaces "recorded" and "observed" data. It makes no
safety, compliance, or truth claims.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from martyslog.report import NOT_OBSERVED, build_report, render_markdown
from martyslog.store import WitnessLog
from martyslog.verify import CANNOT_ESTABLISH, verify_log

DEFAULT_LOG_PATH = Path("data/events.jsonl")
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50

LIMITS_TEXT = (
    "This API surfaces recorded, observed witness data only. It does not "
    "establish truth, safety, or compliance. Read-only reduces risk; it "
    "does not remove it. If exposed beyond the local machine, add "
    "authentication and TLS."
)


def create_app(log_path: str | Path | None = None,
               max_page_size: int = MAX_PAGE_SIZE) -> FastAPI:
    store_path = Path(log_path or os.environ.get(
        "MARTYSLOG_LOG_PATH", str(DEFAULT_LOG_PATH)))
    log = WitnessLog(store_path)

    app = FastAPI(
        title="Martyslog witness API",
        description=LIMITS_TEXT,
        version="0.1.0",
    )

    # Restrictive CORS by default (same-origin only).
    origins = [o.strip() for o in
               os.environ.get("MARTYSLOG_CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins,
                           allow_methods=["GET"], allow_headers=["*"])

    def _events() -> list[dict]:
        return log.read()

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/events")
    def list_events(limit: int = Query(DEFAULT_PAGE_SIZE, ge=1),
                    offset: int = Query(0, ge=0),
                    type: str | None = None,
                    actor: str | None = None) -> dict:
        limit = min(limit, max_page_size)  # response limit
        events = _events()
        if type:
            events = [e for e in events if e["event_type"] == type]
        if actor:
            events = [e for e in events if e["actor"] == actor]
        page = events[offset:offset + limit]
        return {"total": len(events), "offset": offset, "limit": limit,
                "events": page}

    @app.get("/events/{sequence}")
    def get_event(sequence: int) -> dict:
        for e in _events():
            if e["sequence"] == sequence:
                return e
        raise HTTPException(status_code=404, detail="event not found")

    @app.get("/verify")
    def verify() -> dict:
        return verify_log(str(store_path))

    @app.get("/report")
    def report(format: str = Query("md", pattern="^(md|json)$")):
        rep = build_report(store_path)
        if format == "json":
            return rep
        # Markdown report; failure state is prominent inside the text.
        return PlainTextResponse(render_markdown(rep))

    @app.get("/drift")
    def drift() -> dict:
        events = [e for e in _events()
                  if e["event_type"] == "tool.drift_detected"]
        return {"count": len(events), "events": events}

    @app.get("/probes")
    def probes() -> dict:
        executed = [e for e in _events()
                    if e["event_type"] == "probe.executed"]
        failed = [e for e in _events()
                  if e["event_type"] in ("probe.failed",
                                         "probe.evidence_write_failed")]
        return {"executed": executed, "failed": failed}

    @app.get("/sessions")
    def sessions() -> dict:
        events = _events()
        return {
            "ended": [e for e in events if e["event_type"] == "session.ended"],
            "incomplete": [e for e in events
                           if e["event_type"] == "session.incomplete"],
            "interrupted": [e for e in events
                            if e["event_type"] == "session.interrupted"],
        }

    @app.get("/sources")
    def sources() -> dict:
        # "Connected sources" = agents seen in the log. Status is
        # records-based ("recording"), NOT a live-link claim: an offline
        # witness cannot verify a live connection. See footer note.
        events = _events()
        by_id: dict = {}
        for e in events:
            subj = e.get("subject") or {}
            if subj.get("type") != "agent":
                continue
            aid = subj.get("id") or "unknown"
            rec = by_id.setdefault(aid, {"id": aid, "connector": e["actor"],
                                         "last_observed": "", "types": set()})
            if e["timestamp"] > rec["last_observed"]:
                rec["last_observed"] = e["timestamp"]
            rec["types"].add(e["event_type"])
        out = [{"id": r["id"], "connector": r["connector"],
                "last_observed": r["last_observed"],
                "scope": sorted(r["types"]), "status": "recording"}
               for r in by_id.values()]
        return {"sources": out}

    @app.get("/limits")
    def limits() -> dict:
        return {"limits": LIMITS_TEXT, "not_observed": NOT_OBSERVED,
                "cannot_establish": CANNOT_ESTABLISH}

    # Dashboard (static, no build chain). Mounted last so API routes win.
    dash = Path(__file__).parent / "dashboard"
    if dash.is_dir():
        app.mount("/", StaticFiles(directory=str(dash), html=True),
                  name="dashboard")

    return app


app = create_app()
