"""Phase-1 acceptance criterion (owner-approved plan, verbatim):

"a separate verifier, given only an exported evidence bundle and its trust
material, can validate the format, hash chain, and signatures and clearly
report what it cannot establish."

Enforced here by running the verifier as a SEPARATE PROCESS against a bundle
directory, with no in-process shortcuts.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from martyslog.export import export_bundle
from martyslog.store import WitnessLog


def _run_verifier(events: str, checkpoint: str | None = None):
    args = [sys.executable, "-m", "martyslog", events]
    if checkpoint:
        args += ["--checkpoint", checkpoint]
    return subprocess.run(args, capture_output=True, text=True,
                          cwd=Path(__file__).resolve().parent.parent)


@pytest.fixture
def bundle(tmp_path):
    log = WitnessLog(tmp_path / "log.jsonl")
    log.append("agent.created", "system", {"type": "agent", "id": "agent-001"})
    log.append("agent.evidence_recorded", "auditor-1",
               {"type": "agent", "id": "agent-001"},
               {"claim": "test claim", "verification_status": "not_verified"})
    log.append("agent.revoked", "auditor-1",
               {"type": "agent", "id": "agent-001"},
               {"previous_status": "unverified", "status": "revoked"})
    out = tmp_path / "bundle"
    export_bundle(tmp_path / "log.jsonl", out)
    return out


def test_acceptance_verifier_process_validates_bundle(bundle):
    proc = _run_verifier(str(bundle / "events.jsonl"), str(bundle / "checkpoint.json"))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert '"verified_through": 3' in proc.stdout
    assert '"signature_valid": true' in proc.stdout
    # and it must clearly report what it cannot establish
    assert "does NOT establish" in proc.stdout
    assert "witness, not a judge" in proc.stdout


def test_acceptance_tampered_bundle_is_rejected(bundle):
    lines = (bundle / "events.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[1])
    event["actor"] = "EVIL"
    lines[1] = json.dumps(event, separators=(",", ":"))
    (bundle / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    proc = _run_verifier(str(bundle / "events.jsonl"), str(bundle / "checkpoint.json"))
    assert proc.returncode == 1
    assert '"outcome": "invalid"' in proc.stdout


def test_export_refuses_invalid_log(tmp_path):
    log = WitnessLog(tmp_path / "log.jsonl")
    log.append("agent.created", "system", {"type": "agent", "id": "a"})
    lines = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[0])
    event["actor"] = "EVIL"
    (tmp_path / "log.jsonl").write_text(json.dumps(event, separators=(",", ":")) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="refusing to export invalid log"):
        export_bundle(tmp_path / "log.jsonl", tmp_path / "bundle")
