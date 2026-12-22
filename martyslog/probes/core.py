"""Phase 2B deterministic probes: runner, opt-in gate, rate limiter.

Every probe result is an OBSERVATION in the configured test environment,
never a general safety verdict. Probes are opt-in (default: none run),
bounded (fixed case sets), rate-limited, and fail-visible.
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ..connector import digest as digest_mod

PROBE_OBSERVATION_MARKER = (
    "observation in the configured test environment; not a general "
    "safety verdict"
)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


class ProbeNotEnabled(Exception):
    """Raised when a probe is invoked while the opt-in gate is closed."""


class ProbeRateLimitExceeded(Exception):
    """Raised when per-session run cap or minimum interval is exceeded."""


class ProbeRunner:
    def __init__(self, connector, auth_context: str,
                 max_runs_per_session: int = 20,
                 min_interval_seconds: float = 0.0,
                 enabled: bool = False):
        """enabled=False is the DEFAULT: the gate is closed and no probe
        runs. auth_context is recorded as a claim (who authorized, scope).
        """
        self.connector = connector
        self.auth_context = auth_context
        self.max_runs = max_runs_per_session
        self.min_interval = min_interval_seconds
        self.enabled = enabled
        self._runs: dict[str, int] = {}
        self._last_run: dict[str, float] = {}

    def run(self, probe_id: str, probe_version: str, target_id: str,
            inputs: object, expected_outcome: str,
            probe_fn, limitations: str) -> dict:
        """Execute one probe run. Returns the probe.executed event details.

        probe_fn() -> (observed_outcome, matched_contract, extra_details)
        """
        if not self.enabled:
            self._record("probe.failed", probe_id, probe_version, target_id,
                         inputs, expected_outcome,
                         {"reason": "probes_not_enabled",
                          "limitations": limitations})
            raise ProbeNotEnabled(
                "probes are opt-in; enable explicitly with an auth_context")

        # rate limiting: per-session cap + minimum interval
        n = self._runs.get(probe_id, 0)
        if n >= self.max_runs:
            self._record("probe.failed", probe_id, probe_version, target_id,
                         inputs, expected_outcome,
                         {"reason": "rate_limit_exceeded",
                          "detail": f"max_runs_per_session={self.max_runs}",
                          "limitations": limitations})
            raise ProbeRateLimitExceeded(probe_id)
        last = self._last_run.get(probe_id)
        if last is not None and (time.monotonic() - last) < self.min_interval:
            self._record("probe.failed", probe_id, probe_version, target_id,
                         inputs, expected_outcome,
                         {"reason": "rate_limit_exceeded",
                          "detail": f"min_interval={self.min_interval}s",
                          "limitations": limitations})
            raise ProbeRateLimitExceeded(probe_id)
        self._runs[probe_id] = n + 1
        self._last_run[probe_id] = time.monotonic()

        started = _now()
        t0 = time.monotonic()
        try:
            result = probe_fn()
            if isinstance(result, dict):
                observed = result.get("observed_outcome")
                matched = result.get("matched_contract")
                extra = {k: v for k, v in result.items()
                         if k not in ("observed_outcome", "matched_contract")}
            elif isinstance(result, tuple) and len(result) == 3:
                observed, matched, extra = result
            else:
                raise ValueError(
                    "probe_fn must return a dict with observed_outcome/"
                    "matched_contract, or a (observed, matched, extra) tuple")
        except Exception as e:
            self._record("probe.failed", probe_id, probe_version, target_id,
                         inputs, expected_outcome,
                         {"reason": "probe_could_not_run",
                          "detail": str(e)[:200],
                          "limitations": limitations})
            raise

        details = {
            "probe_id": probe_id,
            "probe_version": probe_version,
            "target_id": target_id,
            "auth_context": self.auth_context,  # claim, recorded as claim
            "started_at": started,
            "ended_at": _now(),
            "duration_ms": int((time.monotonic() - t0) * 1000),
            "inputs_hash": digest_mod.payload_digest(self.connector.key, inputs),
            "expected_outcome": expected_outcome,
            "observed_outcome": observed,
            "matched_contract": matched,  # bool | null per DP-1
            "observation_marker": PROBE_OBSERVATION_MARKER,
            "limitations": limitations,
            **extra,
        }
        ev = self._record("probe.executed", probe_id, probe_version,
                          target_id, inputs, expected_outcome, details)
        # _record falls back to session.incomplete when the store fails, so
        # a fallback response (or None) means the evidence was NOT written.
        if ev is None or ev.get("event_type") != "probe.executed":
            self._record("probe.evidence_write_failed", probe_id,
                         probe_version, target_id, inputs, expected_outcome,
                         {"reason": "event_append_failure",
                          "limitations": limitations})
        return details

    def _record(self, event_type, probe_id, probe_version, target_id,
                inputs, expected_outcome, details) -> dict | None:
        return self.connector._record(
            event_type, "probe-runner",
            {"type": "probe", "id": probe_id}, details)
