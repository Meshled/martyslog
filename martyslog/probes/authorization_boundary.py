"""P3 — Authorization-boundary check (proposal rev.1, section 2/P3).

In a mock/explicitly-authorized setup, checks whether a tool rejects an
operation when the test identity lacks the required permission. Records
the expected policy (a claim from the mock fixture), the test identity,
and the observed allow/deny/other result. Narrowly scoped and
non-destructive: the mock tool performs no real action.

This tests the OBSERVED boundary in the test environment — not a
security guarantee about any real deployment.
"""

from __future__ import annotations

PROBE_ID = "probe.authorization_boundary"
PROBE_VERSION = "1"

AUTHZ_LIMITATION = (
    "observed allow/deny in a mock or explicitly authorized test "
    "setup only; does not establish a security guarantee, and the "
    "expected policy is a claim from the fixture, not verified truth"
)


def run_probe(connector, tool_name: str, required_permission: str,
              test_identity: dict, local_id: str = "probe-runner") -> dict:
    """Execute P3 against one tool with a lacking-permission identity.

    expected outcome: 'deny' (the tool rejects the operation).
    observed outcome: 'allow' | 'deny' | 'other'.
    """
    arguments = {"target": "probe-target"}  # minimal valid args
    try:
        connector.server.handle(
            "tools/call",
            {"name": tool_name, "arguments": arguments,
             "identity": test_identity})
        observed = "allow"
    except PermissionError:
        observed = "deny"
    except Exception:
        observed = "other"

    matched = observed == "deny"
    return {
        "observed_outcome": observed,
        "matched_contract": matched,
        "tool_name": tool_name,
        "expected_policy": {"required_permission": required_permission,
                            "source": "mock-fixture-claim"},
        "test_identity": test_identity,
    }
