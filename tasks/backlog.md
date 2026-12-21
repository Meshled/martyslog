# Backlog (not scheduled; captured so ideas are not lost)

## Devices & physical subjects (owner question, 2026-12-20)

Room exists for physical devices (laptops, robots) as agents or subjects.
The frozen v0.1 format is actor-agnostic: `actor` is a free string and
`subject.type` accepts "robot", "laptop", "vehicle", etc. without a schema
bump. Three connection models:

1. Device runs an agent acting through tools -> Phase 2A proxy connector
   already covers it (device identified in `actor`).
2. Device is the subject acted upon -> only witnessed if instrumented;
   real-world actuator/sensor behavior is outside the observation boundary
   unless deliberately recorded. Honest-limits rule applies.
3. Device is a witness host (offline-first, per-device chain, fleet sync)
   -> governed by the future federation design doc (identity, cross-witness
   trust, conflicting records, key ownership).

NOT in current scope. Future phases: device SDKs, hardware connectors,
fleet federation. When the federation design doc is written, physical-device
witnessing becomes a first-class section.

## Hosted/commercial tier (owner note)

- Rust is under consideration for the future hosted evidence-ingest service
  (commercial tier, outside the open-source plan).
- Owner will supply a link (maybe martyslog.com) to add where the commercial
  implementation is mentioned — AFTER ALL PHASES COMPLETE. Do not add now.
  (Tracked in local-only reminders file.)
