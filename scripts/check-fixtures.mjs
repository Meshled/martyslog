// CI fixture conformance check (Node crypto — independent of the Python impl).
// Verifies that committed fixtures are internally consistent:
//   - every valid event's hash matches recomputation per spec section 4
//   - expected canonical bytes and hash files match
//   - chain links and genesis sentinel are correct
//   - the signed export checkpoint signature verifies
// Exit 0 = all good, 1 = any mismatch. Run in CI and locally: node scripts/check-fixtures.mjs
import { createHash, createPublicKey, verify as edVerify } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const F = (p) => readFileSync(join(ROOT, "fixtures", p), "utf8");
const PREFIX = "martyslog-event-v1|";
const CHECKPOINT_PREFIX = "martyslog-checkpoint-v1|";
const GENESIS = "0".repeat(64);

function sortRec(v) {
  if (Array.isArray(v)) return v.map(sortRec);
  if (v && typeof v === "object") {
    const o = {};
    for (const k of Object.keys(v).sort()) o[k] = sortRec(v[k]);
    return o;
  }
  return v;
}
const jcs = (v) => JSON.stringify(sortRec(v));
const hashEvent = (ev) => {
  const { hash, ...rest } = ev;
  return createHash("sha256").update(Buffer.from(PREFIX + jcs(rest), "utf8")).digest("hex");
};

let failures = 0;
const check = (name, cond, detail = "") => {
  if (!cond) { failures++; console.error(`FAIL ${name} ${detail}`); }
};

// 1. valid events: hash + canonical + chain
const validDir = join(ROOT, "fixtures", "valid");
let prevHash = GENESIS;
let prevSeq = 0;
for (const name of readdirSync(validDir).sort()) {
  if (!name.endsWith(".event.json")) continue;
  const ev = JSON.parse(F(`valid/${name}`));
  check(name, hashEvent(ev) === ev.hash, `hash ${hashEvent(ev)} != ${ev.hash}`);
  const canonPath = `expected/${name.replace(".event.json", ".canonical.json")}`;
  try {
    const { hash, ...rest } = ev;
    check(name, F(canonPath).trim() === jcs(rest), "canonical bytes differ");
  } catch { /* no canonical file for this event — hash check above suffices */ }
  const hashPath = `expected/${name.replace(".event.json", ".hash.txt")}`;
  try { check(name, F(hashPath).trim() === ev.hash, "hash file differs"); } catch { /* optional */ }
}

// 2. chain fixture: links + genesis sentinel + contiguity
const chain = [1, 2, 3, 4, 5].map((i) => JSON.parse(F(`valid/02-chain-0${i}.event.json`)));
check("chain genesis", chain[0].previous_hash === GENESIS);
check("chain contiguity", chain.every((e, i) => e.sequence === i + 1));
check("chain links", chain.slice(1).every((e, i) => e.previous_hash === chain[i].hash));

// 3. signed export checkpoint
const cp = JSON.parse(F("expected/08-signed-export.checkpoint.json"));
const cpBytes = Buffer.from(CHECKPOINT_PREFIX + jcs({ sequence: cp.sequence, last_hash: cp.last_hash, created_at: cp.created_at }), "utf8");
check("checkpoint signature", edVerify(null, cpBytes, createPublicKey(cp.public_key_pem), Buffer.from(cp.signature, "hex")));

console.log(failures === 0 ? "ALL FIXTURE CHECKS PASSED" : `${failures} FAILURE(S)`);
process.exit(failures === 0 ? 0 : 1);
