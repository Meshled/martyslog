// Martyslog fixture generator — v0.1
// Implements: JCS canonicalization (RFC 8785) + witness-event hashing per
// spec/canonicalization-v0.1.md, then emits all v0.1 fixtures.
// Test keys generated here are NON-PRODUCTION.
import { createHash, generateKeyPairSync, sign as edSign } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const PREFIX = "martyslog-event-v1|";
const CHECKPOINT_PREFIX = "martyslog-checkpoint-v1|";
const GENESIS = "0".repeat(64);

// --- JCS (RFC 8785) ---------------------------------------------------------
// Key ordering: UTF-16 code unit order. Node's default sort compares
// UTF-16 code units for strings, so plain sort() is correct here.
function jcsSort(value) {
  if (Array.isArray(value)) return value.map(jcsSort);
  if (value && typeof value === "object") {
    const out = {};
    for (const key of Object.keys(value).sort()) {
      if (value[key] !== undefined) out[key] = jcsSort(value[key]);
    }
    return out;
  }
  return value;
}
const jcs = (value) => JSON.stringify(jcsSort(value));

// --- Hashing ----------------------------------------------------------------
function eventHash(event) {
  const { hash, ...rest } = event; // hash excluded from own input
  return createHash("sha256")
    .update(Buffer.from(PREFIX + jcs(rest), "utf8"))
    .digest("hex");
}

// --- Event builder ----------------------------------------------------------
let seq = 0;
let prev = GENESIS;
function makeEvent(eventType, actor, subject, details, timestamp) {
  seq += 1;
  const event = {
    schema: "martyslog/event/0.1",
    event_id: crypto.randomUUID(),
    sequence: seq,
    timestamp: timestamp ?? new Date(Date.UTC(2026, 11, 20, 10, 0, seq)).toISOString().replace("Z", ".000Z"),
    actor,
    event_type: eventType,
    subject,
    details,
    previous_hash: prev,
    hash: "", // placeholder; filled below
  };
  event.hash = eventHash(event);
  prev = event.hash;
  return event;
}

function resetChain() {
  seq = 0;
  prev = GENESIS;
}

// --- Fixture writers ---------------------------------------------------------
function writeFixture(relPath, content) {
  const full = join(ROOT, "fixtures", relPath);
  mkdirSync(dirname(full), { recursive: true });
  writeFileSync(full, typeof content === "string" ? content : JSON.stringify(content, null, 2) + "\n");
}

const results = { verified: [], rejected: [] };

// 1. Valid genesis event
resetChain();
const genesis = makeEvent("agent.created", "system", { type: "agent", id: "agent-001" }, { status: "unverified" });
writeFixture("valid/01-genesis.event.json", genesis);
writeFixture("expected/01-genesis.canonical.json", jcs(Object.fromEntries(Object.entries(genesis).filter(([k]) => k !== "hash"))));
writeFixture("expected/01-genesis.hash.txt", genesis.hash + "\n");
results.verified.push("01-genesis");

// 2. Valid 5-event chain
resetChain();
const chain = [];
chain.push(makeEvent("agent.created", "system", { type: "agent", id: "agent-001" }, { status: "unverified" }));
chain.push(makeEvent("agent.evidence_recorded", "auditor-1", { type: "agent", id: "agent-001" }, { claim: "model claimed: gpt-x", verification_status: "not_verified" }));
chain.push(makeEvent("tool.called", "agent-001", { type: "tool", id: "ticket_lookup" }, { outcome: "success" }));
chain.push(makeEvent("human.approval", "user-318", { type: "action", id: "fund-transfer" }, { decision: "approved", policy_version: "policy-12" }));
chain.push(makeEvent("agent.revoked", "auditor-1", { type: "agent", id: "agent-001" }, { previous_status: "unverified", status: "revoked" }));
chain.forEach((e, i) => writeFixture(`valid/02-chain-${String(i + 1).padStart(2, "0")}.event.json`, e));
writeFixture("expected/02-chain.verification.json", { outcome: "valid", verified_through: 5, events: 5 });
results.verified.push("02-chain");

// 3. Invalid: altered field (broken link)
resetChain();
const brokenChain = [
  makeEvent("agent.created", "system", { type: "agent", id: "agent-001" }, null),
  makeEvent("tool.called", "agent-001", { type: "tool", id: "x" }, null),
];
const tampered = { ...brokenChain[1], actor: "EVIL-actor" }; // hash no longer matches
writeFixture("invalid/03-tampered.event.json", tampered);
writeFixture("expected/03-tampered.verification.json", { outcome: "invalid", reason: "hash_mismatch", at_sequence: 2 });
results.rejected.push("03-tampered");

// 4. Invalid: sequence gap
resetChain();
const gapChain = [
  makeEvent("agent.created", "system", { type: "agent", id: "a" }, null),
];
const gapped = { ...gapChain[0], sequence: 7 };
writeFixture("invalid/04-sequence-gap.event.json", gapped);
writeFixture("expected/04-sequence-gap.verification.json", { outcome: "invalid", reason: "sequence_gap", at_sequence: 7 });
results.rejected.push("04-sequence-gap");

// 5. Invalid: malformed record (missing required field)
resetChain();
const malformed = makeEvent("agent.created", "system", { type: "agent", id: "a" }, null);
delete malformed.actor;
writeFixture("invalid/05-missing-field.event.json", malformed);
writeFixture("expected/05-missing-field.verification.json", { outcome: "invalid", reason: "schema_violation", detail: "missing required field: actor" });
results.rejected.push("05-missing-field");

// 6. Invalid: unsupported schema version
resetChain();
const wrongSchema = { ...makeEvent("agent.created", "system", { type: "agent", id: "a" }, null), schema: "martyslog/event/0.2" };
writeFixture("invalid/06-unsupported-schema.event.json", wrongSchema);
writeFixture("expected/06-unsupported-schema.verification.json", { outcome: "invalid", reason: "unsupported_schema" });
results.rejected.push("06-unsupported-schema");

// 7. Invalid: unknown field
resetChain();
const unknownField = { ...makeEvent("agent.created", "system", { type: "agent", id: "a" }, null), extra_field: true };
writeFixture("invalid/07-unknown-field.event.json", unknownField);
writeFixture("expected/07-unknown-field.verification.json", { outcome: "invalid", reason: "unknown_field:extra_field" });
results.rejected.push("07-unknown-field");

// 8. Signed export (non-production test key)
resetChain();
const signedChain = [
  makeEvent("agent.created", "system", { type: "agent", id: "agent-001" }, null),
  makeEvent("agent.revoked", "auditor-1", { type: "agent", id: "agent-001" }, { status: "revoked" }),
];
const { publicKey, privateKey } = generateKeyPairSync("ed25519");
const lastHash = signedChain[signedChain.length - 1].hash;
const checkpoint = { sequence: 2, last_hash: lastHash, created_at: "2026-12-20T10:00:02.000Z" };
const sig = edSign(null, Buffer.from(CHECKPOINT_PREFIX + jcs(checkpoint), "utf8"), privateKey).toString("hex");
writeFixture("expected/08-signed-export.checkpoint.json", {
  ...checkpoint,
  alg: "ed25519",
  key_id: "test-key-NON-PRODUCTION",
  signature: sig,
  public_key_pem: publicKey.export({ type: "spki", format: "pem" }),
  note: "NON-PRODUCTION TEST KEY. Signature proves checkpoint matches this key only; it does not prove events are true, complete, or authored by the claimed actor.",
});
writeFixture("expected/08-signed-export.verification.json", { outcome: "valid", signature_valid: true });
results.verified.push("08-signed-export");

// 9. Unicode edge cases
resetChain();
const unicodeDetails = {
  combining: "e\u0301cole",            // e + combining acute
  emoji: "agent \u{1F680}\u{1F4DD}",
  nonBmp: "\u{10400}\u{10428}",        // Deseret
  cjk: "\u4E2D\u6587\u30C6\u30B9\u30C8",
  escape: 'quote" backslash\\ control\u0001',
};
const unicodeEvent = makeEvent("evidence.recorded", "auditor-1", { type: "agent", id: "a" }, unicodeDetails);
writeFixture("valid/09-unicode.event.json", unicodeEvent);
writeFixture("expected/09-unicode.canonical.json", jcs(Object.fromEntries(Object.entries(unicodeEvent).filter(([k]) => k !== "hash"))));
writeFixture("expected/09-unicode.hash.txt", unicodeEvent.hash + "\n");
results.verified.push("09-unicode");

// 10. Numeric edge cases
resetChain();
const numericDetails = {
  maxSafe: Number.MAX_SAFE_INTEGER,
  minSafe: Number.MIN_SAFE_INTEGER,
  negZero: -0,
  exp: 1e21,
  frac: 0.1 + 0.2, // 0.30000000000000004
  small: 5e-324,
};
const numericEvent = makeEvent("metrics.recorded", "system", { type: "run", id: "run-1" }, numericDetails);
writeFixture("valid/10-numeric.event.json", numericEvent);
writeFixture("expected/10-numeric.canonical.json", jcs(Object.fromEntries(Object.entries(numericEvent).filter(([k]) => k !== "hash"))));
writeFixture("expected/10-numeric.hash.txt", numericEvent.hash + "\n");
results.verified.push("10-numeric");

// 11. Second-language reference: deferred (see tasks/phase-1.md). The
// language-neutrality claim is only made once an independent implementation
// consumes these fixtures and produces identical hashes.

writeFixture("expected/verification-summary.json", results);
console.log(`Generated fixtures. Verified: ${results.verified.length}, Rejected: ${results.rejected.length}`);
console.log("Fixture 11 (second-language reference) deferred to tasks/phase-1.md");
