"""SUPERSEDED — historical reference only. NOT the source of truth.

This is the pre-witness catalog scaffolding (SQLite agents/evidence/
audit_events). It is NOT wired to the hash-chained witness store and
makes NO integrity claims: its `audit_events` table is a plain, mutable
SQLite log, which is exactly what the martyslog witness format (v0.1)
replaces.

Do not use this as an audit trail. The live, read-only witness API is
`app/main.py` (serving from WitnessLog). This module is kept only so the
original catalog direction remains inspectable and nothing is silently
deleted. If catalog features are reintroduced, they must be rebuilt on
top of the hash-chained store, not on this SQLite schema.
"""
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_DB_PATH = Path("data/agents.db")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_db(db_path: Path) -> None:
    with connect_db(db_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS agents (
                agent_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                operator TEXT NOT NULL,
                environment TEXT NOT NULL,
                claimed_provider TEXT NOT NULL,
                claimed_model TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS evidence (
                evidence_id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                issuer TEXT NOT NULL,
                claim TEXT NOT NULL,
                reference TEXT,
                recorded_at TEXT NOT NULL,
                FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                event_id TEXT PRIMARY KEY,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                record_type TEXT NOT NULL,
                record_id TEXT NOT NULL,
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    operator: str = Field(min_length=1, max_length=200)
    environment: str = Field(min_length=1, max_length=100)
    claimed_provider: str = Field(min_length=1, max_length=200)
    claimed_model: str = Field(min_length=1, max_length=200)


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issuer: str = Field(min_length=1, max_length=200)
    claim: str = Field(min_length=1, max_length=2000)
    reference: str | None = Field(default=None, max_length=2000)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def create_app(db_path: Path | None = None) -> FastAPI:
    database_path = db_path or Path(
        os.environ.get("MARTYSLOG_DB_PATH", str(DEFAULT_DB_PATH))
    )
    initialize_db(database_path)

    app = FastAPI(
        title="Martyslog",
        description=(
            "Local-first catalog for AI-agent records and evidence claims. "
            "Claims are recorded, not independently verified."
        ),
        version="0.1.0",
    )

    def write_audit_event(
        connection: sqlite3.Connection,
        *,
        actor: str,
        action: str,
        record_type: str,
        record_id: str,
        details: dict[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events (
                event_id, actor, action, record_type,
                record_id, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                actor,
                action,
                record_type,
                record_id,
                json.dumps(details, sort_keys=True),
                utc_now(),
            ),
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/agents", status_code=201)
    def create_agent(payload: AgentCreate) -> dict[str, Any]:
        agent_id = str(uuid.uuid4())
        created_at = utc_now()
        agent = {
            "agent_id": agent_id,
            **payload.model_dump(),
            "status": "unverified",
            "created_at": created_at,
        }

        with connect_db(database_path) as connection:
            connection.execute(
                """
                INSERT INTO agents (
                    agent_id, name, operator, environment,
                    claimed_provider, claimed_model, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent["agent_id"],
                    agent["name"],
                    agent["operator"],
                    agent["environment"],
                    agent["claimed_provider"],
                    agent["claimed_model"],
                    agent["status"],
                    agent["created_at"],
                ),
            )
            write_audit_event(
                connection,
                actor="local-user",
                action="agent.created",
                record_type="agent",
                record_id=agent_id,
                details={"status": "unverified"},
            )

        return agent

    @app.get("/api/agents")
    def list_agents() -> list[dict[str, Any]]:
        with connect_db(database_path) as connection:
            rows = connection.execute(
                "SELECT * FROM agents ORDER BY created_at DESC"
            ).fetchall()
        return [row_to_dict(row) for row in rows]

    @app.get("/api/agents/{agent_id}")
    def get_agent(agent_id: str) -> dict[str, Any]:
        with connect_db(database_path) as connection:
            row = connection.execute(
                "SELECT * FROM agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Agent not found")

            agent = row_to_dict(row)
            evidence_rows = connection.execute(
                """
                SELECT evidence_id, issuer, claim, reference, recorded_at
                FROM evidence
                WHERE agent_id = ?
                ORDER BY recorded_at DESC
                """,
                (agent_id,),
            ).fetchall()

        agent["evidence"] = [row_to_dict(item) for item in evidence_rows]
        return agent

    @app.post("/api/agents/{agent_id}/evidence", status_code=201)
    def record_evidence(
        agent_id: str,
        payload: EvidenceCreate,
    ) -> dict[str, Any]:
        evidence_id = str(uuid.uuid4())
        recorded_at = utc_now()

        with connect_db(database_path) as connection:
            agent = connection.execute(
                "SELECT agent_id FROM agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()
            if agent is None:
                raise HTTPException(status_code=404, detail="Agent not found")

            connection.execute(
                """
                INSERT INTO evidence (
                    evidence_id, agent_id, issuer,
                    claim, reference, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    evidence_id,
                    agent_id,
                    payload.issuer,
                    payload.claim,
                    payload.reference,
                    recorded_at,
                ),
            )
            write_audit_event(
                connection,
                actor="local-user",
                action="agent.evidence_recorded",
                record_type="agent",
                record_id=agent_id,
                details={
                    "evidence_id": evidence_id,
                    "verification_status": "not_verified",
                },
            )

        return {
            "evidence_id": evidence_id,
            "agent_id": agent_id,
            **payload.model_dump(),
            "recorded_at": recorded_at,
            "verification_status": "not_verified",
        }

    @app.post("/api/agents/{agent_id}/revoke")
    def revoke_agent(agent_id: str) -> dict[str, Any]:
        with connect_db(database_path) as connection:
            row = connection.execute(
                "SELECT status FROM agents WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

            if row is None:
                raise HTTPException(status_code=404, detail="Agent not found")
            if row["status"] == "revoked":
                raise HTTPException(status_code=409, detail="Agent already revoked")

            connection.execute(
                "UPDATE agents SET status = 'revoked' WHERE agent_id = ?",
                (agent_id,),
            )
            write_audit_event(
                connection,
                actor="local-user",
                action="agent.revoked",
                record_type="agent",
                record_id=agent_id,
                details={"previous_status": row["status"], "status": "revoked"},
            )

        return {"agent_id": agent_id, "status": "revoked"}

    @app.get("/api/audit-events")
    def list_audit_events() -> list[dict[str, Any]]:
        with connect_db(database_path) as connection:
            rows = connection.execute(
                """
                SELECT event_id, actor, action, record_type,
                       record_id, details_json, created_at
                FROM audit_events
                ORDER BY created_at DESC
                """
            ).fetchall()

        events = []
        for row in rows:
            event = row_to_dict(row)
            event["details"] = json.loads(event.pop("details_json"))
            events.append(event)
        return events

    return app


app = create_app()
