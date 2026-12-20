"""Offline verifier CLI for Martyslog witness logs (spec sections 5, 5a, 6).

Usage:
    python -m martyslog.verify <events.jsonl> [--checkpoint <checkpoint.json>]

Exit codes: 0 = valid, 1 = invalid, 2 = usage/IO error.

The verifier reports stable reason codes and always prints what it CANNOT
establish. It is a witness, not a judge.
"""

from __future__ import annotations

import argparse
import json
import sys

from .canonicalization import checkpoint_bytes
from .store import WitnessLog

CANNOT_ESTABLISH = """\
What this verification does NOT establish:
  - that the recorded events were truthful or complete
  - that events were produced by the claimed actor
  - that clock values are correct (timestamps are recorded, not trusted)
  - that the signing key is trustworthy (a valid signature proves the
    checkpoint matches its key, nothing more)
Martyslog is a witness, not a judge.
"""


def verify_log(path: str) -> dict:
    return WitnessLog(path).verify()


ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def _load_verify_key(pem: str):
    """Parse an ed25519 SPKI PEM into raw 32-byte key material (no extra deps)."""
    import base64

    from nacl.signing import VerifyKey

    lines = [l.strip() for l in pem.strip().splitlines()
             if l.strip() and not l.strip().startswith("-----")]
    der = base64.b64decode("".join(lines))
    if not der.startswith(ED25519_SPKI_PREFIX) or len(der) != len(ED25519_SPKI_PREFIX) + 32:
        raise ValueError("not an ed25519 SPKI public key")
    return VerifyKey(der[len(ED25519_SPKI_PREFIX):])


def verify_checkpoint(checkpoint: dict, events_path: str) -> dict:
    """Verify a checkpoint signature against the log's last event."""
    try:
        from nacl.exceptions import BadSignatureError
    except ImportError:
        return {"outcome": "invalid", "reason": "signature_check_unavailable",
                "detail": "PyNaCl not installed; signature not checked"}

    required = {"sequence", "last_hash", "created_at", "alg", "key_id", "signature", "public_key_pem"}
    missing = required - set(checkpoint)
    if missing:
        return {"outcome": "invalid", "reason": "schema_violation",
                "detail": f"checkpoint missing fields: {sorted(missing)}"}
    if checkpoint["alg"] != "ed25519":
        return {"outcome": "invalid", "reason": "unsupported_alg",
                "detail": f"alg={checkpoint['alg']!r}; v0.1 supports ed25519 only"}

    events = WitnessLog(events_path).read()
    if not events:
        return {"outcome": "invalid", "reason": "empty_log", "detail": "no events to anchor checkpoint"}
    last = events[-1]
    if last["sequence"] != checkpoint["sequence"] or last["hash"] != checkpoint["last_hash"]:
        return {"outcome": "invalid", "reason": "checkpoint_not_anchored",
                "detail": "checkpoint sequence/last_hash do not match the log's last event"}

    try:
        verify_key = _load_verify_key(checkpoint["public_key_pem"])
        verify_key.verify(
            checkpoint_bytes(checkpoint["sequence"], checkpoint["last_hash"], checkpoint["created_at"]),
            bytes.fromhex(checkpoint["signature"]),
        )
    except BadSignatureError:
        return {"outcome": "invalid", "reason": "bad_signature",
                "detail": "signature does not match the checkpoint bytes and public key"}
    except Exception as e:  # malformed key material etc.
        return {"outcome": "invalid", "reason": "bad_key_material", "detail": str(e)}
    return {"outcome": "valid", "signature_valid": True, "key_id": checkpoint["key_id"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="martyslog-verify", description=__doc__)
    parser.add_argument("events", help="path to events JSONL log")
    parser.add_argument("--checkpoint", help="path to checkpoint JSON (signed export)")
    args = parser.parse_args(argv)

    try:
        result = verify_log(args.events)
    except Exception as e:
        print(json.dumps({"outcome": "error", "reason": "read_error", "detail": str(e)}))
        return 2

    print(json.dumps(result, indent=2))
    if args.checkpoint:
        try:
            checkpoint = json.loads(open(args.checkpoint, encoding="utf-8").read())
        except (OSError, json.JSONDecodeError) as e:
            print(json.dumps({"outcome": "error", "reason": "checkpoint_read_error", "detail": str(e)}))
            return 2
        sig_result = verify_checkpoint(checkpoint, args.events)
        print(json.dumps(sig_result, indent=2))
        if result["outcome"] != "valid" or sig_result["outcome"] != "valid":
            return 1

    print(CANNOT_ESTABLISH, end="")
    return 0 if result["outcome"] == "valid" else 1


if __name__ == "__main__":
    sys.exit(main())
