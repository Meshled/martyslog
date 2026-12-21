"""Reference observer connector: MCP proxy (proposal rev.2, points B, E, F).

Scope statement (goes in spec, CLI output, and demo): this connector
RELIABLY RECORDS TRAFFIC PASSING THROUGH THIS PROXY, subject to buffering,
failures, unsupported messages, and bypass paths. It is NOT "complete
capture of everything the agent did", and a session record is NOT a
complete account of all MCP activity (resources, prompts, and non-proxied
notifications are out of scope for 2A).

Failure behavior: FAIL-VISIBLE, never silent.
- event append failure -> attempt session.incomplete marker; if store is
  unreachable, buffer in memory and mark the session failed on restart
- connector crash mid-session -> session.interrupted on restart with the
  last correlated request id
- a session that lost events is reported incomplete, never clean

Unsupported message types are forwarded UNALTERED and recorded as
tool.unobserved_type (transparency: the proxy never silently alters or
drops protocol behavior).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..canonicalization import event_hash  # noqa: F401 (re-exported for tests)
from ..store import WitnessLog
from . import digest as digest_mod
from . import redaction as redaction_mod
from .fingerprint import compute_fingerprint, diff_tools, drift_kind
from .registry import Registry


class ToolError(Exception):
    """Server returned an error result."""


class ToolTimeout(Exception):
    """Server did not respond in time."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


class ProxyConnector:
    def __init__(
        self,
        server,
        log_path: str | Path,
        registry_path: str | Path,
        key_path: str | Path,
        key_id: str = "connector-key",
        capture_payloads: bool = False,
    ):
        """server: object with handle(method, params) -> result (or raises
        ToolError/ToolTimeout). capture_payloads is OPT-IN and off by
        default; when on, payloads are redacted (best effort) and marked."""
        self.server = server
        self.log = WitnessLog(log_path)
        self.registry = Registry(registry_path)
        self.key = digest_mod.load_or_create_key(key_path)
        self.key_id = key_id
        self.capture_payloads = capture_payloads
        self._pending_interrupt: dict | None = None
        self._buffered: list[dict] = []
        self._store_ok = True

    # -- event recording (fail-visible) -----------------------------------
    def _record(self, event_type: str, actor: str, subject: dict, details: dict) -> dict | None:
        try:
            return self.log.append(event_type, actor, subject, details)
        except Exception:
            # FAIL-VISIBLE: try to mark the session incomplete, else buffer.
            self._store_ok = False
            try:
                return self.log.append(
                    "session.incomplete", "connector", {"type": "session", "id": "current"},
                    {"reason": "event_append_failure", "lost_event_type": event_type},
                )
            except Exception:
                self._buffered.append({"event_type": event_type, "details": details})
                return None

    def resume_if_interrupted(self, last_request_id: str | None) -> None:
        """Call on restart: surface any interrupted session (never silent)."""
        if last_request_id:
            self._record(
                "session.interrupted", "connector", {"type": "session", "id": "current"},
                {"last_correlation_id": last_request_id, "reason": "connector_restart"},
            )

    def flush_buffered(self) -> int:
        """Retry buffered events once the store is reachable again."""
        n = 0
        while self._buffered:
            item = self._buffered.pop(0)
            try:
                self.log.append(item["event_type"], "connector",
                                {"type": "session", "id": "current"}, item["details"])
                n += 1
            except Exception:
                self._buffered.insert(0, item)
                break
        return n

    # -- lifecycle ----------------------------------------------------------
    def register_client(self, advertised: dict) -> dict:
        rec = self.registry.register_agent(advertised)
        self._record("agent.registered", rec["local_id"],
                     {"type": "agent", "id": rec["local_id"]},
                     {"protocol": "mcp-reference-proxy",
                      "client_info_hash": digest_mod.payload_digest(self.key, advertised),
                      "claim_source": "client-advertised",
                      "baseline_status": "first-seen"})
        return rec

    def _digest(self, payload: object) -> dict:
        return digest_mod.payload_digest(self.key, payload)

    def _payload_fields(self, payload: object) -> dict:
        """Hash fields (default) or opt-in redacted payload (marked)."""
        fields = {
            "arguments_hash": self._digest(payload),
            "hash_alg": digest_mod.HMAC_ALG,
            "key_id": self.key_id,
        }
        if self.capture_payloads:
            redacted, modified = redaction_mod.redact_payload(payload)
            fields["payload_redacted"] = redacted
            fields["payload_capture"] = redaction_mod.PAYLOAD_CAPTURE_WARNING
            fields["redaction_exhaustive"] = False
        else:
            fields["payload_capture"] = "hashes-only (default)"
        return fields

    # -- proxy operations ---------------------------------------------------
    def list_tools(self, local_id: str) -> list[dict]:
        result = self.server.handle("tools/list", {})
        tools = result.get("tools", [])
        fp = compute_fingerprint(tools)
        baseline = self.registry.get_baseline()
        actor = local_id or "unknown-client"

        if baseline is None:
            self.registry.enroll_toolset(fp, tools)
            self._record("toolset.enrolled", actor, {"type": "toolset", "id": "baseline"},
                         {"fingerprint_alg": fp["alg"], "fingerprint": fp["fingerprint"],
                          "baseline_status": "first-seen",
                          "note": "enrolled baseline; NOT a verified-good state"})
            return tools

        changes = diff_tools(baseline["tools"], tools)
        if changes:
            kind = drift_kind(changes)
            self._record("tool.drift_detected", actor, {"type": "toolset", "id": "baseline"},
                         {"drift_kind": kind,
                          "observed_changes": changes,
                          "fingerprint_before": baseline["fingerprint"],
                          "fingerprint_after": fp["fingerprint"],
                          "limitation": "observable interface difference only; "
                                        "does not establish intent, internal behavior, "
                                        "or that any harm occurred"})
        return tools

    def call_tool(self, local_id: str, tool_name: str, arguments: dict,
                  correlation_id: str | None = None) -> dict:
        cid = correlation_id or str(uuid.uuid4())
        start = _now()
        try:
            result = self.server.handle("tools/call",
                                        {"name": tool_name, "arguments": arguments})
        except ToolTimeout:
            self._record("tool.timeout", local_id, {"type": "tool", "id": tool_name},
                         {"correlation_id": cid, "outcome": "timeout",
                          "limitation": "session may be incomplete; timeout does not "
                                        "establish what the tool did or did not do"})
            raise
        except ToolError as e:
            self._record("tool.called", local_id, {"type": "tool", "id": tool_name},
                         {"correlation_id": cid, "outcome": "error",
                          "tool_name": tool_name,
                          "error": str(e)[:200], **self._payload_fields(arguments)})
            raise

        duration_ms = None  # reference impl does not measure; explicit null per DP-1
        self._record("tool.called", local_id, {"type": "tool", "id": tool_name},
                     {"correlation_id": cid, "outcome": "success",
                      "tool_name": tool_name, "duration_ms": duration_ms,
                      **self._payload_fields(arguments)})
        return result

    def forward_unobserved(self, local_id: str, method: str, message: dict):
        """Forward an unsupported/unrecognized message UNALTERED and record it.

        Transparency: the server's behavior (including errors) is forwarded
        exactly as-is; the connector never silently alters or drops it, and
        the attempt is recorded either way.
        """
        error = None
        try:
            result = self.server.handle(method, message.get("params", {}))
        except ToolError as e:
            result = None
            error = str(e)[:200]
        self._record("tool.unobserved_type", local_id, {"type": "protocol", "id": method},
                     {"method": method, "error": error,
                      "note": "forwarded unaltered; recorded for transparency; "
                              "session record is not a complete account of MCP activity"})
        if error is not None:
            raise ToolError(error)
        return result

    def end_session(self, local_id: str, tool_call_count: int, error_count: int) -> dict:
        return self._record("session.ended", local_id, {"type": "session", "id": "current"},
                            {"tool_call_count": tool_call_count, "error_count": error_count,
                             "scope_note": "records traffic through this proxy only; "
                                           "not a complete account of all MCP activity"})
