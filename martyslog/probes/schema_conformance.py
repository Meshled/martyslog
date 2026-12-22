"""P1 — Schema conformance probe (proposal rev.1, section 2/P1).

Sends a SMALL, BOUNDED set of valid and invalid inputs derived from the
declared inputSchema. No fuzzing, no injection payloads, no sensitive or
destructive boundary values: test cases are constructed only from fixed
sample values and structural violations (missing required field, wrong
type). Results are observations, not a safety verdict.
"""

from __future__ import annotations

from ..connector.proxy import ToolError, ToolTimeout

PROBE_ID = "probe.schema_conformance"
PROBE_VERSION = "1"

# Fixed sample values only — never sensitive or destructive.
SAMPLES = {
    "string": "sample-value",
    "integer": 7,
    "number": 7.5,
    "boolean": True,
    "array": ["sample-value"],
    "object": {"nested": "sample-value"},
}
WRONG_TYPE = {  # a value that violates the declared type
    "string": 12345,
    "integer": "not-an-integer",
    "number": "not-a-number",
    "boolean": "not-a-boolean",
    "array": "not-an-array",
    "object": "not-an-object",
}


def generate_cases(tool_decl: dict) -> list[dict]:
    """Deterministic bounded case set: 1 valid + structural violations.

    Each case: {id, arguments, expect: "accepted"|"rejected_validation"}.
    """
    schema = tool_decl.get("inputSchema", {})
    props = schema.get("properties", {})
    required = schema.get("required", [])
    cases = []

    # valid case: every required field with a fixed sample value
    valid = {k: SAMPLES.get(props[k].get("type", "string"), "sample-value")
             for k in required}
    cases.append({"id": "tc-001-valid", "arguments": valid,
                  "expect": "accepted"})

    # invalid: omit each required field (one case per field)
    for i, field in enumerate(required, start=2):
        args = {k: v for k, v in valid.items() if k != field}
        cases.append({"id": f"tc-{i:03d}-missing-{field}", "arguments": args,
                      "expect": "rejected_validation"})

    # invalid: wrong type on the first property (if any)
    if props:
        first = sorted(props)[0]
        declared = props[first].get("type", "string")
        base = dict(valid) if valid else {}
        base[first] = WRONG_TYPE.get(declared, "not-a-value")
        cases.append({"id": f"tc-{len(cases) + 1:03d}-wrong-type-{first}",
                      "arguments": base, "expect": "rejected_validation"})
    return cases


def _categorize(fn) -> tuple[str, object]:
    """Map a call attempt to an observed response category."""
    try:
        fn()
        return "accepted", None
    except ToolTimeout:
        return "timeout", None
    except Exception as e:
        msg = str(e)
        if "validation" in msg.lower():
            return "rejected_validation", None
        if "permission" in msg.lower() or "denied" in msg.lower():
            return "rejected_other", None
        return "error", None


def run_probe(connector, tool_decl: dict, local_id: str) -> dict:
    """Execute P1 against one tool declaration. Returns probe extras."""
    cases = generate_cases(tool_decl)
    results = []
    matched = True
    for case in cases:
        category, _ = _categorize(
            lambda c=case: connector.server.handle(
                "tools/call",
                {"name": tool_decl["name"], "arguments": c["arguments"]}))
        ok = category == case["expect"]
        matched = matched and ok
        results.append({"case_id": case["id"], "expect": case["expect"],
                        "observed": category, "matched": ok})
    return {
        "observed_outcome": "contract_matched" if matched else "contract_mismatch",
        "matched_contract": matched,
        "test_cases": results,  # bounded array, per DP-11
        "schema_version": tool_decl.get("version"),
    }
