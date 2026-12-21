"""Redaction pass for opt-in full-payload capture (proposal rev.2, point A).

Full payloads are NEVER captured by default. When explicitly enabled, a
redaction pass runs first and the event carries a visible marker that
payloads may still contain credentials or personal data.

Redaction is best-effort pattern matching, not a guarantee. The event and
docs must say so — overclaiming redaction completeness is exactly the kind
of limit violation this project avoids.
"""

from __future__ import annotations

import re

# Credential-shaped patterns (keys/values that look like secrets)
CREDENTIAL_PATTERNS = [
    re.compile(r"(?i)\b(api[_-]?key|apikey|token|secret|password|passwd|credential|authorization|bearer)\b\s*[:=]\s*\S+"),
    re.compile(r"\b(sk|pk|ghp|gho|ghu|ghs|ghr|github_pat|xox[baprs]|AKIA|ASIA)[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]

# PII-shaped patterns (best effort; not exhaustive)
PII_PATTERNS = [
    re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),  # email
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),  # US SSN shape
    re.compile(r"\b(?:\d[ \-]?){13,19}\b"),  # card-shaped digit runs
]

REDACTED = "[REDACTED]"


def redact_text(text: str) -> str:
    out = text
    for pat in CREDENTIAL_PATTERNS + PII_PATTERNS:
        out = pat.sub(REDACTED, out)
    return out


def redact_payload(payload: object) -> tuple[object, bool]:
    """Recursively redact string values. Returns (payload, was_modified).

    Best-effort: structure is preserved, string contents are pattern-scrubbed.
    """
    modified = False
    if isinstance(payload, str):
        scrubbed = redact_text(payload)
        return scrubbed, scrubbed != payload
    if isinstance(payload, dict):
        out = {}
        for k, v in payload.items():
            rv, m = redact_payload(v)
            out[k] = rv
            modified = modified or m
        return out, modified
    if isinstance(payload, list):
        out = []
        for v in payload:
            rv, m = redact_payload(v)
            out.append(rv)
            modified = modified or m
        return out, modified
    return payload, False


PAYLOAD_CAPTURE_WARNING = (
    "PAYLOAD CAPTURE ENABLED (opt-in). Payloads were pattern-redacted "
    "(best effort, not exhaustive) and may still contain credentials or "
    "personal data. Handle per your retention and access-control policy."
)
