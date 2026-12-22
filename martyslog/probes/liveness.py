"""P2 — Configured liveness probe (proposal rev.1, section 2/P2).

Sends a harmless request and records whether the endpoint responds within
the OPERATOR-CONFIGURED timeout. A single timeout is NOT proof of failure:
the probe records conditions (timeout value, attempt count, per-attempt
results) and repeat runs are allowed. Outcome is an observation, not a
failure verdict.
"""

from __future__ import annotations

from ..connector.proxy import ToolError, ToolTimeout

PROBE_ID = "probe.liveness"
PROBE_VERSION = "1"

LIVENESS_LIMITATION = (
    "a single timeout does not establish the endpoint is failed or "
    "unhealthy; conditions are recorded and repeat runs are allowed; "
    "observation in the configured test environment, not a general "
    "safety verdict"
)


def run_probe(connector, target: str, timeout_seconds: float,
              attempts: int = 1, local_id: str = "probe-runner") -> dict:
    """Execute P2. target: 'tools/list' or a tool name for a harmless call.

    Returns probe extras for the runner. Per-attempt results are recorded
    so a single timeout is never presented as proof of failure.
    """
    attempts = max(1, min(attempts, 10))  # bounded
    per_attempt = []
    categories = set()

    for i in range(1, attempts + 1):
        try:
            if target == "tools/list":
                connector.server.handle("tools/list", {})
                category = "responded"
            else:
                connector.server.handle(
                    "tools/call",
                    {"name": target, "arguments": {}})
                category = "responded"
        except ToolTimeout:
            category = "timed_out"
        except ToolError:
            category = "error"
        per_attempt.append({"attempt": i, "result": category,
                            "timeout_configured_s": timeout_seconds})
        categories.add(category)

    if categories == {"responded"}:
        observed = "responded"
    elif "timed_out" in categories and len(categories) == 1:
        observed = "timed_out"
    else:
        observed = "error"  # mixed or error results

    return {
        "observed_outcome": observed,
        "matched_contract": None,  # no declared contract for liveness (DP-1)
        "attempts": per_attempt,
        "timeout_configured_s": timeout_seconds,
        "attempt_count": attempts,
        "repeatable": True,
    }
