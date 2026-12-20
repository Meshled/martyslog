# Martyslog — Go reference implementation

Second-language reference for the witness event format v0.1
(`spec/canonicalization-v0.1.md`). Consumes the committed fixtures in
`fixtures/` and MUST produce identical hashes and canonical bytes.

    go run . -fixtures ../../fixtures

Zero external dependencies (crypto/sha256, crypto/ed25519, encoding/json).

## Honesty note (provenance)

This reference was written by the same agent team as the Python reference,
in a different language and toolchain. It therefore catches implementation
bugs (it has: an exponent-scaling error in the JCS number path was found
and fixed during its first run), but it is NOT third-party independence.
The language-neutrality claim remains gated until an external contributor
runs these fixtures against their own implementation. See
`agent-notes/`.

## What it checks

- every valid event: recomputed hash == stored hash
- canonical bytes and hash files match where committed
- no unknown top-level fields (strict v0.1)
- chain fixture: genesis sentinel, contiguous sequences, intact links
- signed export: ed25519 checkpoint signature verifies (SPKI PEM)
