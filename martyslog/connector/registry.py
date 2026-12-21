"""Local registry: durable local IDs vs client-advertised claims (point C).

Identity model:
- LOCAL registry ID (assigned by martyslog) is the durable handle.
- Client-reported name/version are CLAIMS, recorded with source and time;
  they are not authenticated identity.
- The first observed tool fingerprint is an ENROLLED / FIRST-SEEN baseline,
  explicitly NOT a verified-good state. Drift is measured against it; the
  baseline itself is not trusted.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


class Registry:
    """JSON-file registry of observed agents and tool baselines."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._data = {"agents": {}, "tools": {}}
        if self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=2) + "\n", encoding="utf-8")

    # -- agents -----------------------------------------------------------
    def register_agent(self, advertised: dict) -> dict:
        """Register an agent; returns its LOCAL registry record.

        advertised: {name, version, ...} — claims, recorded as such.
        """
        # match on advertised name+version to reuse a local id
        for lid, rec in self._data["agents"].items():
            if rec["claimed_identity"] == advertised:
                rec["last_seen"] = _now()
                self._save()
                return rec
        local_id = f"agent-{uuid.uuid4().hex[:12]}"
        rec = {
            "local_id": local_id,
            "claimed_identity": advertised,  # claim, not proof
            "claim_source": "client-advertised",
            "first_seen": _now(),
            "last_seen": _now(),
            "baseline_status": "first-seen",  # never "verified-good"
        }
        self._data["agents"][local_id] = rec
        self._save()
        return rec

    def get_agent(self, local_id: str) -> dict | None:
        return self._data["agents"].get(local_id)

    # -- tool baselines ---------------------------------------------------
    def enroll_toolset(self, fingerprint: dict, tools: list[dict]) -> dict:
        """Record the FIRST-SEEN baseline for a tool set (not verified-good)."""
        rec = {
            "fingerprint_alg": fingerprint["alg"],
            "fingerprint": fingerprint["fingerprint"],
            "tools": tools,
            "baseline_status": "first-seen",  # enrolled, not trusted-good
            "enrolled_at": _now(),
        }
        self._data["tools"]["baseline"] = rec
        self._save()
        return rec

    def get_baseline(self) -> dict | None:
        return self._data["tools"].get("baseline")

    def update_baseline(self, fingerprint: dict, tools: list[dict]) -> dict:
        """Re-enroll baseline after an accepted drift event (explicit action)."""
        return self.enroll_toolset(fingerprint, tools)
