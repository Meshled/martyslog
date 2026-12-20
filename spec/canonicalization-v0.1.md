# Martyslog Witness Event Canonicalization — v0.1 (FROZEN)

Status: v0.1 frozen — rev.2 consultant-reviewed, owner-approved 2026-12-20.
Changes to this document require a schema version bump (martyslog/event/0.2).
Review history and rationale live in agent-notes/ and git history.

What this is: a versioned, cross-language evidence format with defined
integrity checks and stated limitations. It is NOT a claim that the format
makes a system "safe" or "compliant".

Purpose: freeze the rules that make a witness event hash identical in every
language implementation, BEFORE any implementation code is written.

## 1. Scope

v0.1 canonicalizes one record type: the **witness event** (append-only audit
log entry). Agent registry records and evidence payloads are canonicalized
with the same rules but are out of scope for v0.1 fixtures.

## 2. Wire format

- Events are JSON objects (RFC 8259 syntax).
- Canonical bytes = **JSON Canonicalization Scheme (JCS, RFC 8785)**.
  We adopt the standard rather than inventing rules. JCS already fixes:
  - key ordering (lexicographic by UTF-16 code unit)
  - whitespace (none)
  - number serialization (ECMAScript Number toString rules)
  - string escaping (minimal escaping set)
  - Unicode handling (ES Unicode serialization / NFC-equivalent output)
- Records MUST satisfy JCS input requirements (RFC 8785 Section 3.1):
  valid JSON values only, no NaN/Infinity, numbers within the IEEE-754
  double range representable per ECMAScript rules.
- Hashing operates on the **UTF-8 bytes of the JCS output** (never on any
  other encoding or on pretty-printed JSON).

## 3. Event structure (required fields)

```
schema          string  always "martyslog/event/0.1"
event_id        string  UUIDv4, assigned once at creation, immutable
sequence        integer >= 1, contiguous, no gaps
timestamp       string  RFC 3339 UTC, exactly milliseconds:
                        2026-12-20T10:00:00.000Z
actor           string  who/what caused the event (agent id, user, system)
event_type      string  dotted verb, e.g. "agent.created", "tool.called"
subject         object  {type, id} — what the event is about
details         object  event-type-specific typed evidence payload
previous_hash   string  lowercase hex SHA-256 of the previous event's
                        canonical bytes; genesis event uses 64 zeros
hash            string  lowercase hex SHA-256 of this event's canonical
                        bytes computed with the hash field EXCLUDED
```

Field-presence rule (DP-1, resolved): **all schema-defined fields are always
present; an absent optional value is JSON null, never a missing key.** The
v0.1 schema enumerates exactly which fields are optional; omission of any
schema-defined field — optional or required — is a validation error.

Null-semantics rule: null means only "absent". It MUST NOT be overloaded to
code "unknown", "not applicable", or "withheld". Where those distinctions
matter, the schema defines an explicit sibling field (e.g. `status`,
`reason`) instead. (Rationale: a verifier and an auditor must never have to
guess what a null was meant to mean.)

## 4. Hash computation (DP-3, resolved)

Exact byte-level definition:

```
h = SHA-256( ASCII("martyslog-event-v1|") || UTF8( JCS(event) ) )
```

where `event` is the event object with the `hash` field REMOVED and with
`previous_hash` INCLUDED (previous_hash is an ordinary field inside the
hashed event).

- Prefix is exactly the 19 ASCII bytes `martyslog-event-v1|`, prepended to
  the UTF-8 JCS bytes before a single SHA-256 pass. No other encoding step.
- The domain-separation prefix prevents cross-protocol hash collisions and
  allows future format changes without ambiguity.
- SHA-256 only in v0.1 (no alg negotiation; future algos get new schema ids).

## 5. Chain rules (DP-4, resolved)

- The first event has `sequence = 1` (first sequence number is defined).
- Genesis only: the sentinel `previous_hash` = 64 ASCII zeros ('0' x 64)
  is VALID ONLY on the event with sequence 1. Its presence on any later
  event is a validation error.
- Every later event's previous_hash MUST equal the stored hash of the
  preceding event. Sequence numbers are contiguous from 1.
- Append-only: a writer never modifies or reorders existing events.
- Verification = recompute every hash from genesis forward; first mismatch
  or gap is reported as "chain invalid at sequence N" with reason codes.

## 5a. Verifier strictness (frozen v0.1)

- **Unsupported schema version:** REJECT. Any `schema` value other than
  exactly "martyslog/event/0.1" fails with reason `unsupported_schema`.
  The verifier never guesses or partially interprets unknown versions.
- **Unknown fields:** REJECT. Unknown top-level fields fail with reason
  `unknown_field:<name>`. Unknown fields inside `details` fail because
  `details` is validated against the event_type's registered schema.
  Evolution happens by bumping the schema id, not by silent tolerance.
- **Null-semantics violations** (e.g. missing sibling status field where
  the schema requires one): reject with `schema_violation`.
- Reason codes are stable strings so CI and other verifiers can assert on
  them; the human-readable message may change, the code may not.

## 6. Signing (checkpoint level, v0.1 minimal)

- Optional: periodic checkpoint signs over the exact bytes:
  `ASCII("martyslog-checkpoint-v1|") || UTF8(JCS({sequence, last_hash, created_at}))`
- Checkpoint metadata MUST identify: `key_id` (string) and `alg`
  (v0.1: "ed25519" only). Signature is over the bytes above.
- Signatures attach to EXPORT bundles, not to individual events, in v0.1.
- **Key trust model (stated limit):** the spec defines key discovery but
  cannot define trust. Verifiers obtain public keys from (a) an explicit
  key file supplied out-of-band by the exporting organization, or (b) the
  bundle's `keys` metadata — which proves internal consistency only.
  A valid signature proves the checkpoint matches that key; it does NOT
  prove the underlying events are true, complete, or authored by the
  claimed actor. Trust establishment is the operator's responsibility
  and is documented as such in the spec's limitations section.
- Test keys in fixtures are clearly marked non-production.

## 7. Fixture requirements (committed with the spec once approved)

1. Valid genesis event + expected canonical bytes + expected hash.
2. Valid 5-event chain + expected verification outcome ("verified through 5").
3. Invalid: single field altered -> mismatch at that sequence (broken link).
4. Invalid: missing predecessor (sequence gap).
5. Invalid: malformed record (missing required field / bad schema id).
6. Invalid: unsupported schema version ("martyslog/event/0.2" pre-release)
   -> reason `unsupported_schema`.
7. Invalid: unknown field present -> reason `unknown_field:<name>`.
8. Signed export example with non-production test key + expected verify output.
9. **Unicode edge cases:** strings with combining marks, emoji, BMP and
   non-BMP characters, CJK — expected canonical bytes and hashes committed.
10. **Numeric edge cases:** integers at double-exact boundaries, negative
    zero, exponents, fractional values — expected canonical bytes committed.
11. A second-language reference implementation (any language) consuming the
    SAME fixtures and producing IDENTICAL hashes — the language-neutrality
    claim is only made once this passes.

## 8. Out of scope for v0.1 (explicitly)

- Merkle trees / checkpoint trees
- Multi-signature or key rotation mechanics
- Redaction/encryption of event payloads
- Clock synchronization guarantees (timestamps are recorded, not trusted)
- Compliance mapping (that lives in reporting, reviewed separately)

## Decision points — RESOLVED (consultant review, rev.2)

- DP-1: RESOLVED — null for absent optionals, consistently; optional fields
  enumerated in schema; omission prohibited; null never overloaded (explicit
  status/reason siblings instead).
- DP-2: RESOLVED — adopt RFC 8785 JCS; records must satisfy JCS input
  requirements; hash UTF-8 bytes of JCS output; Unicode/numeric edge-case
  fixtures required (see Section 7 items 9-10).
- DP-3: RESOLVED — prefix kept; exact byte definition in Section 4;
  previous_hash inside the hashed event; own hash field excluded.
- DP-4: RESOLVED — 64-zero sentinel; first sequence number defined as 1;
  sentinel valid only on the first event.

Remaining owner decision: none on format — this rev.2 is ready to freeze
pending owner approval.

## What this does not prove (mandatory section in the published spec)

A valid chain proves records were not altered after the fact relative to the
trusted starting point. It does NOT prove the recorded events were truthful,
complete, or produced by the claimed actor. A valid signature proves the
checkpoint matches its key; it does not prove the underlying events. Clock
values are recorded, not trusted. Martyslog is a witness, not a judge — and
this format makes no safety or compliance determination of any system that
uses it.
