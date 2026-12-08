import assert from "node:assert/strict";
import { test } from "node:test";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { mkdtempSync, openSync, ftruncateSync, closeSync, rmSync } from "node:fs";
import { consumeBundle } from "./consumer.mjs";
import { verifyBundleSignature } from "./signature.mjs";

const directory = process.env.OWL_JS_FIXTURE_DIR;
if (!directory) throw new Error("OWL_JS_FIXTURE_DIR must be set by the test runner");
const fixture = name => join(directory, name + ".owlpack");

test("Node independently reads Python-generated v2 binary and opaque evidence", () => {
  const received = consumeBundle(fixture("valid"));
  assert.equal(received.envelope.schema, "owl-context-envelope-1");
  assert.equal(received.envelope.source, "python-producer");
  assert.equal(received.envelope.messages[1].content, "Reviewed");
  assert.equal(received.envelope.messages[1].extensions.beta, "safe");
  assert.deepEqual(received.envelope.tool_events[0].payload, {
    score: 4, flags: [1, 2],
  });
  assert.equal(received.tool_replay_permitted, false);
  assert.equal(received.assets.size, 1);
  const asset = [...received.assets.values()][0];
  assert.equal(asset.toString("utf8"), "OWL cross-language synthetic asset\x00\x01");
});

test("Node accepts Python-generated empty v2 bundle", () => {
  const received = consumeBundle(fixture("empty"));
  assert.equal(received.assets.size, 0);
  assert.equal(received.envelope.attachments.length, 0);
  assert.equal(received.tool_replay_permitted, false);
});

for (const [name, message] of [
  ["tampered", /corrupt|CRC|digest|length/i],
  ["bad-media", /media type/i],
  ["noncanonical", /noncanonical/i],
  ["duplicate", /duplicate/i],
  ["traversal", /unexpected/i],
  ["float", /nonportable JSON number/i],
]) {
  test("Node rejects unsafe or unsupported Python fixture: " + name, () => {
    assert.throws(() => consumeBundle(fixture(name)), message);
  });
}


test("Node verifies Python-generated Ed25519 sidecar with trusted public key", () => {
  const receipt = verifyBundleSignature(
    fixture("valid"), join(directory, "valid.owlpack.sig"),
    join(directory, "signer.pub.pem")
  );
  assert.equal(receipt.verified, true);
  assert.equal(receipt.algorithm, "Ed25519");
  assert.match(receipt.archive_sha256, /^[0-9a-f]{64}$/);
});

test("Node rejects a valid archive with a signature for another archive", () => {
  assert.throws(() => verifyBundleSignature(
    fixture("empty"), join(directory, "valid.owlpack.sig"),
    join(directory, "signer.pub.pem")
  ), /digest mismatch/i);
});

test("Node rejects a valid archive with the wrong public key", () => {
  assert.throws(() => verifyBundleSignature(
    fixture("valid"), join(directory, "valid.owlpack.sig"),
    join(directory, "wrong.pub.pem")
  ), /not verified/i);
});

test("Node rejects a forged Ed25519 sidecar", () => {
  assert.throws(() => verifyBundleSignature(
    fixture("valid"), join(directory, "bad-signature.owlpack.sig"),
    join(directory, "signer.pub.pem")
  ), /not verified/i);
});


test("Node rejects oversized untrusted ZIP before reading into memory", () => {
  const root = mkdtempSync(join(tmpdir(), "owl-node-oversize-"));
  const file = join(root, "oversized.owlpack");
  try {
    const fd = openSync(file, "w");
    try {
      ftruncateSync(fd, 12 * 1024 * 1024 + 65537);
    } finally {
      closeSync(fd);
    }
    assert.throws(() => consumeBundle(file), /size limit/i);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
