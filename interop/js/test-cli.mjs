import assert from "node:assert/strict";
import { test } from "node:test";
import { join } from "node:path";
import { tmpdir } from "node:os";
import {
  mkdtempSync, mkdirSync, rmSync, writeFileSync, symlinkSync, readFileSync,
} from "node:fs";
import { createHash } from "node:crypto";
import { canonical } from "./consumer.mjs";
import { run } from "./owl.mjs";

const fixtureDirectory = process.env.OWL_JS_FIXTURE_DIR;
if (!fixtureDirectory) throw new Error("OWL_JS_FIXTURE_DIR missing");

function isolated(fn) {
  const dir = mkdtempSync(join(tmpdir(), "owl-node-cli-"));
  try { return fn(dir); } finally { rmSync(dir, { recursive: true, force: true }); }
}

function sample(sha) {
  return {
    schema: "owl-context-envelope-1", goal: "Continue synthetic task",
    source: "node-cli-test",
    messages: [{ role: "user", content: "Hello" }],
    tool_events: [],
    attachments: sha ? [{
      uri: "owl-asset:sha256:" + sha, sha256: sha,
      media_type: "application/octet-stream",
    }] : [],
  };
}

test("Node CLI inspects a bundle without revealing transcript", () => {
  const summary = run(["inspect", join(fixtureDirectory, "valid.owlpack")]);
  assert.equal(summary.format, "owl-asset-bundle");
  assert.equal(summary.signature_verified, false);
  assert.equal(summary.tool_replay_permitted, false);
  assert.equal(summary.attachments, 1);
  assert.equal(Object.hasOwn(summary, "goal"), false);
  assert.equal(Object.hasOwn(summary, "messages_content"), false);
});

test("Node CLI verifies a signed Python bundle using a trusted key", () => {
  const result = run(["verify", join(fixtureDirectory, "valid.owlpack"),
    join(fixtureDirectory, "valid.owlpack.sig"),
    join(fixtureDirectory, "signer.pub.pem")]);
  assert.equal(result.verified, true);
  assert.equal(result.tool_replay_permitted, false);
});

test("Node CLI packs canonical JSON and hash-named local asset only", () => {
  isolated(dir => {
    const assets = join(dir, "assets");
    mkdirSync(assets);
    const binary = Buffer.from([0, 1, 255]);
    const hash = createHash("sha256").update(binary).digest("hex");
    writeFileSync(join(assets, hash), binary);
    const envelope = join(dir, "envelope.json");
    writeFileSync(envelope, canonical(sample(hash)));
    const destination = join(dir, "packed.owlpack");
    const result = run(["pack", envelope, assets, destination]);
    assert.equal(result.attachments, 1);
    assert.equal(run(["inspect", destination]).attachments, 1);
    const previous = readFileSync(destination);
    assert.throws(() => run(["pack", envelope, assets, destination]), /EEXIST/);
    assert.deepEqual(readFileSync(destination), previous);
  });
});

test("Node CLI rejects noncanonical input and asset symlinks", () => {
  isolated(dir => {
    const assets = join(dir, "assets");
    mkdirSync(assets);
    const binary = Buffer.from("secret-free synthetic bytes");
    const hash = createHash("sha256").update(binary).digest("hex");
    const actual = join(dir, "real.bin");
    writeFileSync(actual, binary);
    symlinkSync(actual, join(assets, hash));
    const envelope = join(dir, "envelope.json");
    writeFileSync(envelope, JSON.stringify(sample(hash), null, 2));
    const destination = join(dir, "packed.owlpack");
    assert.throws(() => run(["pack", envelope, assets, destination]), /canonical/);
    writeFileSync(envelope, canonical(sample(hash)));
    assert.throws(() => run(["pack", envelope, assets, destination]), /unsafe or oversized/);
  });
});
