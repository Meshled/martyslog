"""Phase 2C report exporter (proposal rev.2, C1).

Turns a witness log into a human-readable (Markdown) and machine-readable
(JSON) report. Design rules from the consultant review:

- FAIL-VISIBLE: if verification fails, the report carries a prominent
  failure state and the CLI exits non-success. We never produce a
  normal-looking report with a buried warning.
- Header block near the top: verification status, source range, spec
  version, generation time, applicable limitations.
- States which evidence was available, which probes ran, and which areas
  were NOT observed or tested.
- Mandatory "What this report does NOT establish" block.

The report is a witness summary, never a judgment. No compliance or
safety claims.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .canonicalization import SCHEMA_ID
from .store import WitnessLog
from .verify import CANNOT_ESTABLISH, verify_log

REPORT_VERSION = "martyslog-report-v1"

# Areas this system does not observe or test (limits-in-artifacts).
NOT_OBSERVED = [
    "activity that bypassed the proxy (other clients, direct connections)",
    "internal behavior or intent of any recorded actor",
    "real-world effects of any recorded action beyond what passed through the proxy",
    "truthfulness of recorded claims (client-advertised identity, expected policies)",
    "whether a first-seen baseline was ever a 'good' state (baselines are first-seen, not verified-good)",
    "any general safety, compliance, or security verdict",
]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_report(events_path: str | Path,
                 checkpoint_path: str | Path | None = None) -> dict:
    """Build the report dict. Does NOT decide success; caller checks
    report['verification_failed'] and exits non-zero accordingly."""
    events_path = Path(events_path)
    verification = verify_log(str(events_path))
    log = WitnessLog(events_path)
    events = log.read()

    seq_range = ([events[0]["sequence"], events[-1]["sequence"]]
                 if events else [0, 0])
    by_type: dict[str, int] = {}
    for e in events:
        by_type[e["event_type"]] = by_type.get(e["event_type"], 0) + 1

    probes = [e for e in events if e["event_type"] == "probe.executed"]
    probe_failures = [e for e in events
                      if e["event_type"] in ("probe.failed",
                                             "probe.evidence_write_failed")]
    drift = [e for e in events if e["event_type"] == "tool.drift_detected"]
    incomplete = [e for e in events if e["event_type"] == "session.incomplete"]
    interrupted = [e for e in events
                   if e["event_type"] == "session.interrupted"]

    checkpoint_result = None
    if checkpoint_path:
        from .verify import verify_checkpoint
        try:
            cp = json.loads(Path(checkpoint_path).read_text(encoding="utf-8"))
            checkpoint_result = verify_checkpoint(cp, str(events_path))
        except (OSError, json.JSONDecodeError) as e:
            checkpoint_result = {"outcome": "error", "reason": "checkpoint_read_error",
                                 "detail": str(e)}

    verification_failed = (verification.get("outcome") != "valid"
                           or (checkpoint_result is not None
                               and checkpoint_result.get("outcome") != "valid"))

    return {
        "report_version": REPORT_VERSION,
        "spec_version": SCHEMA_ID,
        "generated_at": _now(),
        "source": {"path": str(events_path), "events": len(events),
                   "sequence_range": seq_range},
        "verification": verification,
        "checkpoint_verification": checkpoint_result,
        "verification_failed": verification_failed,
        "evidence_summary": {"by_event_type": by_type},
        "probes_run": [
            {"probe_id": p["details"].get("probe_id"),
             "observed_outcome": p["details"].get("observed_outcome"),
             "matched_contract": p["details"].get("matched_contract"),
             "marker": p["details"].get("observation_marker")}
            for p in probes],
        "probe_failures": len(probe_failures),
        "drift_events": [
            {"sequence": d["sequence"],
             "drift_kind": d["details"].get("drift_kind"),
             "observed_changes": d["details"].get("observed_changes"),
             "limitation": d["details"].get("limitation")}
            for d in drift],
        "sessions": {"incomplete": len(incomplete),
                     "interrupted": len(interrupted),
                     "incomplete_events": [i["sequence"] for i in incomplete],
                     "interrupted_events": [i["sequence"] for i in interrupted]},
        "not_observed": NOT_OBSERVED,
        "cannot_establish": CANNOT_ESTABLISH,
    }


def render_markdown(report: dict) -> str:
    v = report["verification"]
    lines = []
    if report["verification_failed"]:
        lines.append("> **REPORT GENERATION: VERIFICATION FAILED.** "
                     "The chain or signature did NOT verify. This report "
                     "describes an evidence set that failed integrity "
                     "checks. Do not treat it as valid.\n")
    lines.append(f"# Martyslog witness report ({report['report_version']})")
    lines.append("")
    lines.append(f"- **Verification status:** `{v.get('outcome')}`"
                 + (f" (reason: `{v.get('reason')}`)" if v.get("reason") else ""))
    sr = report["source"]["sequence_range"]
    lines.append(f"- **Source range:** sequences {sr[0]}–{sr[1]} "
                 f"({report['source']['events']} events)")
    lines.append(f"- **Spec version:** `{report['spec_version']}`")
    lines.append(f"- **Generated:** {report['generated_at']}")
    if report["checkpoint_verification"]:
        cv = report["checkpoint_verification"]
        lines.append(f"- **Checkpoint verification:** `{cv.get('outcome')}`")
    lines.append("")
    lines.append("## Evidence available")
    for t, n in sorted(report["evidence_summary"]["by_event_type"].items()):
        lines.append(f"- `{t}`: {n}")
    lines.append("")
    lines.append("## Probes run")
    if report["probes_run"]:
        for p in report["probes_run"]:
            lines.append(f"- `{p['probe_id']}`: observed=`{p['observed_outcome']}`, "
                         f"matched_contract={p['matched_contract']}")
    else:
        lines.append("- none recorded")
    if report["probe_failures"]:
        lines.append(f"- probe failures: {report['probe_failures']}")
    lines.append("")
    lines.append("## Drift (observable interface differences)")
    if report["drift_events"]:
        for d in report["drift_events"]:
            lines.append(f"- seq {d['sequence']}: kind=`{d['drift_kind']}`, "
                         f"{len(d['observed_changes'] or [])} structured change(s)")
    else:
        lines.append("- none recorded")
    lines.append("")
    s = report["sessions"]
    lines.append("## Sessions")
    lines.append(f"- incomplete: {s['incomplete']} "
                 f"(sequences {s['incomplete_events']})")
    lines.append(f"- interrupted: {s['interrupted']} "
                 f"(sequences {s['interrupted_events']})")
    lines.append("")
    lines.append("## Not observed or tested")
    for n in report["not_observed"]:
        lines.append(f"- {n}")
    lines.append("")
    lines.append("## What this report does NOT establish")
    lines.append(report["cannot_establish"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="martyslog-report",
                                     description=__doc__)
    parser.add_argument("events", help="path to events JSONL log")
    parser.add_argument("--format", choices=["md", "json"], default="md")
    parser.add_argument("--checkpoint", help="path to checkpoint JSON")
    args = parser.parse_args(argv)

    try:
        report = build_report(args.events, args.checkpoint)
    except Exception as e:
        print(json.dumps({"outcome": "error", "reason": "report_error",
                          "detail": str(e)}))
        return 2

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(render_markdown(report))

    # FAIL-VISIBLE: non-success exit when verification failed.
    return 1 if report["verification_failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
