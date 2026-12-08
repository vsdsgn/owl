import assert from "node:assert/strict";
import { test } from "node:test";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { mkdtempSync, rmSync, readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { packBundle } from "./producer.mjs";
import { consumeBundle } from "./consumer.mjs";

const sha = data => createHash("sha256").update(data).digest("hex");
const sample = () => ({
  schema: "owl-context-envelope-1",
  goal: "Synthetic portable work",
  source: "node-unit-test",
  messages: [{ role: "user", content: "hello" }],
  tool_events: [],
  attachments: [],
});
function isolated(run) {
  const dir = mkdtempSync(join(tmpdir(), "owl-node-writer-"));
  try { return run(dir); } finally { rmSync(dir, { recursive: true, force: true }); }
}

test("Node writes valid ZIP and independent Node consumer restores binary assets", () => {
  isolated(dir => {
    const binary = Buffer.from([0, 255, 0, 128]);
    const hash = sha(binary);
    const envelope = sample();
    envelope.attachments = [{
      uri: "owl-asset:sha256:" + hash, sha256: hash,
      media_type: "application/octet-stream",
    }];
    const path = join(dir, "new.owlpack");
    const manifest = packBundle(envelope, new Map([[hash, binary]]), path);
    assert.equal(manifest.format, "owl-asset-bundle");
    assert.equal(manifest.version, 2);
    const received = consumeBundle(path);
    assert.deepEqual(received.envelope, envelope);
    assert.deepEqual(received.assets.get(hash), binary);
    assert.equal(statSync(path).mode & 0o077, 0);
    assert.equal(received.tool_replay_permitted, false);
  });
});

test("Node refuses to overwrite existing bundle", () => {
  isolated(dir => {
    const path = join(dir, "new.owlpack");
    packBundle(sample(), new Map(), path);
    const first = readFileSync(path);
    assert.throws(() => packBundle(sample(), new Map(), path), /EEXIST/);
    assert.deepEqual(readFileSync(path), first);
  });
});

test("Node rejects unreferenced assets and forged asset hashes without output", () => {
  isolated(dir => {
    const bytes = Buffer.from("synthetic");
    const hash = sha(bytes);
    const unreferenced = join(dir, "unreferenced.owlpack");
    assert.throws(() => packBundle(sample(), new Map([[hash, bytes]]), unreferenced),
      /invalid OWL asset map/);
    assert.equal(statSync(dir).isDirectory(), true);
    const envelope = sample();
    envelope.attachments = [{
      uri: "owl-asset:sha256:" + hash, sha256: hash, media_type: "text/plain",
    }];
    assert.throws(() => packBundle(envelope, new Map([[hash, Buffer.from("other")]]),
      join(dir, "forged.owlpack")), /SHA256/);
  });
});

test("Node rejects unsafe JSON numeric values and malformed Unicode", () => {
  isolated(dir => {
    for (const bad of [0.5, -0, Number.MAX_SAFE_INTEGER + 1, NaN, Infinity]) {
      const envelope = sample();
      envelope.tool_events = [{
        call_id: "t", tool_name: "fixture", status: "completed",
        payload: { number: bad },
      }];
      assert.throws(() => packBundle(envelope, new Map(), join(dir, "bad.owlpack")),
        /nonportable JSON number/);
    }
    const envelope = sample();
    envelope.goal = "unpaired " + String.fromCharCode(0xd800);
    assert.throws(() => packBundle(envelope, new Map(), join(dir, "surrogate.owlpack")),
      /unpaired UTF-16 surrogate/);
  });
});

test("Node preserves Unicode scalar keys and nested opaque data", () => {
  isolated(dir => {
    const envelope = sample();
    envelope.messages[0].extensions = { "🦉": "owl", "ключ": "значение" };
    envelope.tool_events = [{
      call_id: "t", tool_name: "fixture", status: "completed",
      payload: { "🌍": 1, "é": "non-ascii" },
    }];
    const path = join(dir, "unicode.owlpack");
    packBundle(envelope, new Map(), path);
    assert.deepEqual(consumeBundle(path).envelope, envelope);
  });
});
