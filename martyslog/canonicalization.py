"""JCS (RFC 8785) canonicalization + witness-event hashing for Python.

Conformance is defined by the committed fixtures: for every event in
fixtures/valid/, jcs_bytes() output and event_hash() MUST equal the files
in fixtures/expected/. tests/test_canonicalization.py enforces this.

Number formatting follows ECMAScript Number::toString (RFC 8785 section 3.2.2):
shortest round-trip digits, then positional/exponential placement per the
k/n rules. Python's repr() already yields shortest round-trip digits, so we
reuse it via decimal and re-format per ES rules.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal

EVENT_PREFIX = b"martyslog-event-v1|"
CHECKPOINT_PREFIX = b"martyslog-checkpoint-v1|"
GENESIS_HASH = "0" * 64
SCHEMA_ID = "martyslog/event/0.1"


class CanonicalizationError(ValueError):
    """Raised when a value cannot be canonicalized under RFC 8785."""


def _es_number(x: float) -> str:
    """Format a float per ECMAScript Number::toString (finite values only)."""
    if x != x or x in (float("inf"), float("-inf")):
        raise CanonicalizationError("NaN/Infinity are not valid JSON numbers")
    if x == 0:
        return "0"  # covers -0: ES renders negative zero as "0"
    d = Decimal(repr(x))  # shortest round-trip digits
    sign, digits, exp = d.as_tuple()
    # strip trailing zeros (keep at least one digit)
    while len(digits) > 1 and digits[-1] == 0:
        digits = digits[:-1]
        exp += 1
    s = "".join(str(v) for v in digits)
    k = len(s)
    n = exp + k  # value == 0.s * 10**n
    if k <= n <= 21:
        body = s + "0" * (n - k)
    elif 0 < n <= 21:
        body = s[:n] + "." + s[n:]
    elif -6 < n <= 0:
        body = "0." + "0" * (-n) + s
    elif k == 1:
        body = f"{s}e{'+' if n - 1 >= 0 else '-'}{abs(n - 1)}"
    else:
        body = f"{s[0]}.{s[1:]}e{'+' if n - 1 >= 0 else '-'}{abs(n - 1)}"
    return ("-" + body) if sign else body


def _es_string(s: str) -> str:
    """Escape a string per ECMAScript QuoteJSONString / RFC 8785."""
    out = ['"']
    for ch in s:
        cp = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\f":
            out.append("\\f")
        elif ch == "\r":
            out.append("\\r")
        elif cp < 0x20:
            out.append(f"\\u{cp:04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _jcs(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return _es_number(value)
    if isinstance(value, str):
        return _es_string(value)
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_jcs(v) for v in value) + "]"
    if isinstance(value, dict):
        # RFC 8785: keys sorted by UTF-16 code unit; JS-style sort.
        keys = sorted(value.keys(), key=lambda k: k.encode("utf-16-le"))
        parts = []
        for k in keys:
            # Nulls are never omitted (spec DP-1): absent optional values
            # are present-and-null, so every key is always serialized.
            parts.append(f"{_es_string(k)}:{_jcs(value[k])}")
        return "{" + ",".join(parts) + "}"
    raise CanonicalizationError(f"cannot canonicalize type {type(value).__name__}")


def jcs_bytes(value) -> bytes:
    """Return the UTF-8 bytes of the JCS canonicalization of value."""
    return _jcs(value).encode("utf-8")


def event_hash(event: dict) -> str:
    """SHA-256(ASCII('martyslog-event-v1|') || UTF8(JCS(event minus hash))).

    The event's own `hash` field is excluded; `previous_hash` is included.
    """
    body = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(EVENT_PREFIX + jcs_bytes(body)).hexdigest()


def checkpoint_bytes(sequence: int, last_hash: str, created_at: str) -> bytes:
    """Exact signed bytes for a checkpoint (spec section 6)."""
    body = {"sequence": sequence, "last_hash": last_hash, "created_at": created_at}
    return CHECKPOINT_PREFIX + jcs_bytes(body)
