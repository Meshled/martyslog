"""Tool-set fingerprinting (martyslog-fp-v1) and structured drift diffing.

Reproducibility rules (proposal rev.2, point D):
- tools sorted by name before hashing -> reordering alone yields the same
  fingerprint
- each declaration canonicalized with JCS (schema keys sorted)
- algorithm id stored WITH the fingerprint
- drift changes are structured records {path, change_type, before, after},
  never free text; "different" is never reported as "unsafe"
"""

from __future__ import annotations

import hashlib
from typing import Any

from ..canonicalization import jcs_bytes

FINGERPRINT_ALG = "martyslog-fp-v1"
FP_PREFIX = b"martyslog-fp-v1|"

# Fields of a tool declaration that participate in the fingerprint.
# Descriptions ARE included: a description change is an observable
# interface change (recorded as drift_kind "schema").
FP_FIELDS = ("name", "version", "description", "inputSchema", "outputSchema")


def _canonical_declaration(decl: dict) -> dict:
    """Keep only fingerprint-relevant fields; drop unknown metadata."""
    return {k: decl[k] for k in FP_FIELDS if k in decl}


def compute_fingerprint(tools: list[dict]) -> dict:
    """Return {alg, fingerprint} for a tool declaration list.

    Reordering equivalent declarations produces the same fingerprint
    (tools are sorted by name). Unknown fields are excluded so that
    non-interface metadata cannot perturb the fingerprint.
    """
    canonical = sorted(
        (_canonical_declaration(t) for t in tools),
        key=lambda d: d.get("name", ""),
    )
    digest = hashlib.sha256(FP_PREFIX + jcs_bytes(canonical)).hexdigest()
    return {"alg": FINGERPRINT_ALG, "fingerprint": digest}


def _schema_diff(path: str, before: Any, after: Any, out: list[dict]) -> None:
    if before == after:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            _schema_diff(f"{path}.{key}", before.get(key), after.get(key), out)
        return
    out.append({
        "path": path,
        "change_type": "changed",
        "before": before,
        "after": after,
    })


def diff_tools(baseline: list[dict], current: list[dict]) -> list[dict]:
    """Structured change records between baseline and current tool sets.

    change_type is one of: added | removed | changed. before/after carry
    the observed values (null when absent). Empty list = no observable
    interface difference.
    """
    changes: list[dict] = []
    base = {t.get("name", ""): t for t in baseline}
    cur = {t.get("name", ""): t for t in current}

    for name in sorted(set(base) - set(cur)):
        changes.append({"path": f"tools.{name}", "change_type": "removed",
                        "before": _canonical_declaration(base[name]), "after": None})
    for name in sorted(set(cur) - set(base)):
        changes.append({"path": f"tools.{name}", "change_type": "added",
                        "before": None, "after": _canonical_declaration(cur[name])})
    for name in sorted(set(base) & set(cur)):
        for field in FP_FIELDS:
            if field == "name":
                continue
            _schema_diff(
                f"tools.{name}.{field}",
                base[name].get(field), cur[name].get(field), changes,
            )
    return changes


def drift_kind(changes: list[dict]) -> str:
    """Classify a change list: toolset membership vs schema vs version."""
    kinds = set()
    for c in changes:
        if c["change_type"] in ("added", "removed"):
            kinds.add("toolset")
        elif c["path"].endswith(".version"):
            kinds.add("version")
        else:
            kinds.add("schema")
    if not kinds:
        return "none"
    if "toolset" in kinds:
        return "toolset"
    if "version" in kinds and len(kinds) == 1:
        return "version"
    return "schema"
