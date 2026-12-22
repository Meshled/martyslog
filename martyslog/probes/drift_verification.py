"""P4 — Drift-evidence verification (proposal rev.1, section 2/P4).

EXPLICIT 2A OVERLAP HANDLING: this probe does NOT re-detect drift. It
triggers a KNOWN observable change, runs the 2A observation path, and
verifies end-to-end that:
  (a) a tool.drift_detected event was emitted,
  (b) the chain verifies (evidence is hash-chain valid),
  (c) the structured observed_changes match the known change.

Purpose: validate that the observation->evidence pipeline works. If it
cannot run, it fails visibly. The result is a pipeline observation, not
a drift verdict about any real system.
"""

from __future__ import annotations

PROBE_ID = "probe.drift_verification"
PROBE_VERSION = "1"

DRIFT_PROBE_LIMITATION = (
    "validates the observation/evidence pipeline in the configured test "
    "environment only; a passing result does not establish that drift "
    "detection is correct in general, and a failing result does not "
    "establish that any real system changed"
)


def run_probe(connector, apply_change, tool_name: str,
              expected_change_path: str, local_id: str = "probe-runner") -> dict:
    """Execute P4.

    apply_change: zero-arg callable making a KNOWN observable change on
    the server (e.g. lambda: server.change_schema('ticket_lookup')).
    expected_change_path: the structured path the drift event must
    contain (e.g. 'tools.ticket_lookup.version').
    """
    # 1. ensure a baseline exists (enroll if first run)
    connector.list_tools(local_id)

    events_before = len(connector.log.read())

    # 2. trigger the known change, then run the 2A observation path
    apply_change()
    connector.list_tools(local_id)

    events_after = connector.log.read()
    new_events = events_after[events_before:]
    drift_events = [e for e in new_events
                    if e["event_type"] == "tool.drift_detected"]

    # 3a. was evidence emitted?
    if not drift_events:
        return {
            "observed_outcome": "evidence_missing",
            "matched_contract": False,
            "tool_name": tool_name,
            "expected_change_path": expected_change_path,
        }

    drift = drift_events[-1]

    # 3b. does the chain verify?
    chain = connector.log.verify()
    if chain.get("outcome") != "valid":
        return {
            "observed_outcome": "chain_invalid",
            "matched_contract": False,
            "tool_name": tool_name,
            "expected_change_path": expected_change_path,
            "chain_outcome": chain.get("outcome"),
            "chain_reason": chain.get("reason"),
        }

    # 3c. do the structured changes match the known change?
    changes = drift["details"].get("observed_changes", [])
    paths = {c["path"] for c in changes}
    matched = expected_change_path in paths

    return {
        "observed_outcome": "evidence_emitted" if matched else "changes_mismatch",
        "matched_contract": matched,
        "tool_name": tool_name,
        "expected_change_path": expected_change_path,
        "observed_change_paths": sorted(paths),
        "chain_verified_through": chain.get("verified_through"),
    }
