"""Keyed digests for payload correlation (proposal rev.2, point A).

A plain SHA-256 of a low-entropy value (email, short id, common command)
can be guessed and compared by anyone who suspects the value. We therefore
use HMAC-SHA-256 with a LOCAL correlation key.

Documented consequence: verifying or correlating payload hashes requires
access to that key. The key is local, never exported in bundles by default;
export includes it only under the same opt-in as payload capture.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

from ..canonicalization import jcs_bytes

HMAC_ALG = "martyslog-hmac-sha256-v1"
KEY_FILE_MAGIC = "martyslog-correlation-key-v1"


def generate_key(path: str | Path) -> bytes:
    """Create a local correlation key file (non-production default)."""
    key = secrets.token_bytes(32)
    Path(path).write_bytes(key)
    return key


def load_or_create_key(path: str | Path) -> bytes:
    p = Path(path)
    if p.exists():
        return p.read_bytes()
    return generate_key(p)


def payload_digest(key: bytes, payload: object) -> str:
    """HMAC-SHA-256 over the JCS canonical bytes of the payload."""
    return hmac.new(key, FP_PREFIX_BYTES + jcs_bytes(payload), hashlib.sha256).hexdigest()


FP_PREFIX_BYTES = b"martyslog-payload-v1|"


def digest_meta(key_id: str) -> dict:
    """Metadata recorded alongside a digest (alg + key id, never the key)."""
    return {"alg": HMAC_ALG, "key_id": key_id}
