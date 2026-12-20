"""Append-only witness event store (JSONL) with hash-chain enforcement.

v0.1 storage is a JSON-lines file: one canonical-serialized event per line.
The writer enforces the chain rules from spec section 5; the reader re-verifies
from genesis. SQLite-backed storage and DB integrity checks are a later task
(Phase 1c); this module is the conformance-grade reference.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .canonicalization import (
    GENESIS_HASH,
    SCHEMA_ID,
    CanonicalizationError,
    event_hash,
    jcs_bytes,
)

# Frozen v0.1 field set (spec sections 3, 5a). Evolution = schema bump.
REQUIRED_FIELDS = {
    "schema", "event_id", "sequence", "timestamp", "actor",
    "event_type", "subject", "details", "previous_hash", "hash",
}
SUBJECT_FIELDS = {"type", "id"}


def validate_event(event: dict) -> str | None:
    """Strict v0.1 schema check. Returns a reason code string, or None if OK.

    Reason codes are stable (spec 5a): unsupported_schema, schema_violation,
    unknown_field:<name>, malformed:<name>.
    """
    if not isinstance(event, dict):
        return "malformed:not_object"
    for name in sorted(REQUIRED_FIELDS - set(event)):
        return f"schema_violation:missing_field:{name}"
    for name in sorted(set(event) - REQUIRED_FIELDS):
        return f"unknown_field:{name}"
    if event["schema"] != SCHEMA_ID:
        return "unsupported_schema"
    if not isinstance(event["sequence"], int) or event["sequence"] < 1:
        return "malformed:sequence"
    if not isinstance(event["actor"], str) or not event["actor"]:
        return "malformed:actor"
    if not isinstance(event["event_type"], str):
        return "malformed:event_type"
    subj = event["subject"]
    if not isinstance(subj, dict) or set(subj) != SUBJECT_FIELDS:
        return "schema_violation:subject_fields"
    if not isinstance(subj.get("type"), str) or not subj["type"]:
        return "malformed:subject.type"
    if subj.get("id") is not None and not isinstance(subj["id"], str):
        return "malformed:subject.id"
    if event["details"] is not None and not isinstance(event["details"], dict):
        return "malformed:details"
    for name in ("previous_hash", "hash"):
        v = event[name]
        if not isinstance(v, str) or len(v) != 64 or any(c not in "0123456789abcdef" for c in v):
            return f"malformed:{name}"
    return None


class ChainError(ValueError):
    """Chain/rule violation, with a stable reason code (spec section 5a)."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


def _utc_ms(dt: datetime | None = None) -> str:
    dt = dt or datetime.now(timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


class WitnessLog:
    """Append-only log of witness events with hash-chain verification."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    # -- writing ---------------------------------------------------------
    def append(
        self,
        event_type: str,
        actor: str,
        subject: dict,
        details: dict | None = None,
        timestamp: str | None = None,
    ) -> dict:
        """Create, chain, validate and append one event. Returns the event."""
        events = self.read()
        sequence = (events[-1]["sequence"] + 1) if events else 1
        previous_hash = events[-1]["hash"] if events else GENESIS_HASH
        event = {
            "schema": SCHEMA_ID,
            "event_id": str(uuid.uuid4()),
            "sequence": sequence,
            "timestamp": timestamp or _utc_ms(),
            "actor": actor,
            "event_type": event_type,
            "subject": subject,
            "details": details,
            "previous_hash": previous_hash,
            "hash": "",
        }
        event["hash"] = event_hash(event)
        self._validate_new(event, events)
        self._append_line(event)
        return event

    def _validate_new(self, event: dict, events: list[dict]) -> None:
        if not events:
            if event["previous_hash"] != GENESIS_HASH:
                raise ChainError("bad_genesis", "first event must use the 64-zero sentinel")
        else:
            if event["previous_hash"] != events[-1]["hash"]:
                raise ChainError("broken_link", "previous_hash != last stored hash")
        if event["sequence"] != len(events) + 1:
            raise ChainError("sequence_gap", "sequence must be contiguous from 1")

    def _append_line(self, event: dict) -> None:
        line = jcs_bytes(event).decode("utf-8")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")

    # -- reading ---------------------------------------------------------
    def read(self) -> list[dict]:
        if not self.path.exists():
            return []
        events = []
        for lineno, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ChainError("malformed_record", f"line {lineno}: {e}") from e
        return events

    def verify(self) -> dict:
        """Re-verify the whole chain from genesis. Returns a result dict."""
        events = self.read()
        if not events:
            return {"outcome": "valid", "verified_through": 0, "events": 0}
        expected_prev = GENESIS_HASH
        for i, event in enumerate(events, 1):
            reason = validate_event(event)
            if reason is not None:
                return {"outcome": "invalid", "reason": reason, "at_sequence": event.get("sequence")}
            if event.get("sequence") != i:
                return {"outcome": "invalid", "reason": "sequence_gap", "at_sequence": event.get("sequence")}
            if event.get("previous_hash") != expected_prev:
                return {"outcome": "invalid", "reason": "broken_link", "at_sequence": i}
            if event.get("sequence") == 1 and event.get("previous_hash") != GENESIS_HASH:
                return {"outcome": "invalid", "reason": "bad_genesis", "at_sequence": 1}
            recomputed = event_hash(event)
            if recomputed != event.get("hash"):
                return {"outcome": "invalid", "reason": "hash_mismatch", "at_sequence": i}
            expected_prev = event["hash"]
        return {"outcome": "valid", "verified_through": len(events), "events": len(events)}
