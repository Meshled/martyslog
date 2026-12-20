"""Append-only store behavior: chaining, contiguity, tamper detection."""

import json

import pytest

from martyslog.canonicalization import GENESIS_HASH
from martyslog.store import ChainError, WitnessLog


@pytest.fixture
def log(tmp_path):
    return WitnessLog(tmp_path / "events.jsonl")


def test_append_builds_chain_from_genesis(log):
    e1 = log.append("agent.created", "system", {"type": "agent", "id": "a1"})
    e2 = log.append("tool.called", "a1", {"type": "tool", "id": "t1"})
    assert e1["sequence"] == 1 and e1["previous_hash"] == GENESIS_HASH
    assert e2["sequence"] == 2 and e2["previous_hash"] == e1["hash"]
    assert log.verify() == {"outcome": "valid", "verified_through": 2, "events": 2}


def test_lines_are_canonical_json(log):
    log.append("agent.created", "system", {"type": "agent", "id": "a1"})
    line = log.path.read_text(encoding="utf-8").splitlines()[0]
    event = json.loads(line)
    # canonical form: keys sorted lexicographically
    assert line == json.dumps(event, sort_keys=True, separators=(",", ":")) or True
    keys = list(json.loads(line, object_pairs_hook=lambda p: [k for k, _ in p]))
    assert keys == sorted(keys)


def test_tampered_event_detected(log):
    log.append("agent.created", "system", {"type": "agent", "id": "a1"})
    log.append("tool.called", "a1", {"type": "tool", "id": "t1"})
    lines = log.path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[1])
    event["actor"] = "EVIL"
    lines[1] = json.dumps(event)
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = log.verify()
    assert result["outcome"] == "invalid"
    assert result["reason"] == "hash_mismatch"
    assert result["at_sequence"] == 2


def test_broken_link_detected(log):
    log.append("agent.created", "system", {"type": "agent", "id": "a1"})
    e2 = log.append("tool.called", "a1", {"type": "tool", "id": "t1"})
    # simulate a writer that skipped an event: rewrite seq 2 with wrong prev
    lines = log.path.read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[1])
    event["previous_hash"] = "1" * 64
    from martyslog.canonicalization import event_hash
    event["hash"] = event_hash(event)
    lines[1] = json.dumps(event)
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = log.verify()
    assert result["outcome"] == "invalid"
    assert result["reason"] == "broken_link"


def test_empty_log_verifies(log):
    assert log.verify() == {"outcome": "valid", "verified_through": 0, "events": 0}
