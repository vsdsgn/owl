/** OWL v2 bundle producer in Node.js, interoperable with the Python reader.
 *
 * Dependency-free, offline, safe-integer-only canonical JSON subset.
 * Produces a stored ZIP with no compression and no executable content.
 * Does not overwrite existing files, fetch assets, replay tools or sign data.
 */
import {
  openSync, closeSync, writeSync, fsyncSync, linkSync, unlinkSync,
} from "node:fs";
import { basename, dirname, join } from "node:path";
import { randomUUID, createHash } from "node:crypto";
import { canonical, crc32, validateEnvelope, consumeBundle } from "./consumer.mjs";

const MAX_ASSETS = 32;
const MAX_ASSET_BYTES = 2 * 1024 * 1024;
const MAX_CONTEXT_BYTES = 4 * 1024 * 1024;
const MAX_MANIFEST_BYTES = 32768;
const MAX_TOTAL_BYTES = 12 * 1024 * 1024;
const MAX_ZIP_BYTES = MAX_TOTAL_BYTES + 65536;
const SHA = /^[0-9a-f]{64}$/;

function fail(message) {
  throw new Error(message);
}

function digest(data) {
  return createHash("sha256").update(data).digest("hex");
}

function encode(value) {
  return Buffer.from(canonical(value), "utf8");
}

function storedZip(entries) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const [name, data] of entries) {
    if (!Buffer.isBuffer(data)) fail("ZIP entries must be byte buffers");
    const nameBytes = Buffer.from(name, "utf8");
    if (!nameBytes.length || nameBytes.length > 0xffff || data.length > 0xffffffff) {
      fail("invalid ZIP entry");
    }
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);      // ZIP version 2.0
    local.writeUInt16LE(0x800, 6);   // UTF-8 filename, no data descriptor
    local.writeUInt16LE(0, 8);       // stored, no compression
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    locals.push(local, nameBytes, data);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE((3 << 8) | 20, 4); // Unix creator
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x800, 8);
    central.writeUInt16LE(0, 10);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE((0o100600 << 16) >>> 0, 38);
    central.writeUInt32LE(offset, 42);
    centrals.push(central, nameBytes);
    offset += local.length + nameBytes.length + data.length;
  }
  const centralLength = centrals.reduce((sum, chunk) => sum + chunk.length, 0);
  if (entries.length > 0xffff || offset > 0xffffffff ||
      centralLength > 0xffffffff) fail("ZIP64 unsupported");
  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0);
  eocd.writeUInt16LE(entries.length, 8);
  eocd.writeUInt16LE(entries.length, 10);
  eocd.writeUInt32LE(centralLength, 12);
  eocd.writeUInt32LE(offset, 16);
  const result = Buffer.concat([...locals, ...centrals, eocd]);
  if (result.length > MAX_ZIP_BYTES) fail("OWL ZIP exceeds size limit");
  return result;
}

function buildBytes(envelope, assets) {
  validateEnvelope(envelope);
  if (!(assets instanceof Map) || assets.size > MAX_ASSETS ||
      envelope.attachments.length !== assets.size) fail("invalid OWL asset map");
  const context = encode(envelope);
  if (context.length > MAX_CONTEXT_BYTES) fail("OWL context too large");
  const seen = new Set();
  const records = [];
  let total = context.length;
  for (const ref of envelope.attachments) {
    const sha = ref.sha256;
    if (!SHA.test(sha) || seen.has(sha) ||
        ref.uri !== "owl-asset:sha256:" + sha ||
        !assets.has(sha)) fail("missing, duplicate or nonlocal asset reference");
    const data = assets.get(sha);
    if (!Buffer.isBuffer(data) || data.length > MAX_ASSET_BYTES ||
        digest(data) !== sha) fail("invalid asset bytes or SHA256");
    total += data.length;
    seen.add(sha);
    records.push({
      sha256: sha, size: data.length,
      media_type: ref.media_type, path: "assets/" + sha,
    });
  }
  if (total > MAX_TOTAL_BYTES) fail("OWL payload too large");
  records.sort((a, b) => a.sha256 < b.sha256 ? -1 : a.sha256 > b.sha256 ? 1 : 0);
  const manifest = {
    format: "owl-asset-bundle", version: 2,
    context: { path: "context.json", sha256: digest(context), size: context.length },
    assets: records,
  };
  const manifestBytes = encode(manifest);
  if (manifestBytes.length > MAX_MANIFEST_BYTES) fail("OWL manifest too large");
  const entries = [
    ["bundle-manifest.json", manifestBytes],
    ["context.json", context],
    ...records.map(record => [record.path, assets.get(record.sha256)]),
  ];
  return { bytes: storedZip(entries), manifest };
}

export function packBundle(envelope, assets, destination) {
  if (typeof destination !== "string" || !destination ||
      basename(destination) === "." || basename(destination) === "..") {
    fail("invalid destination");
  }
  const { bytes, manifest } = buildBytes(envelope, assets);
  const folder = dirname(destination);
  const temporary = join(folder, "." + basename(destination) + "." + randomUUID() + ".tmp");
  let fd;
  let created = false;
  try {
    fd = openSync(temporary, "wx", 0o600);
    let written = 0;
    while (written < bytes.length) {
      const count = writeSync(fd, bytes, written, bytes.length - written);
      if (count <= 0) fail("short ZIP write");
      written += count;
    }
    fsyncSync(fd);
    closeSync(fd);
    fd = undefined;
    // Read back with the independent ZIP consumer before making it visible.
    consumeBundle(temporary);
    // link is atomic and fails if the destination already exists.
    linkSync(temporary, destination);
    created = true;
    unlinkSync(temporary);
    const dirfd = openSync(folder, "r");
    try {
      fsyncSync(dirfd);
    } finally {
      closeSync(dirfd);
    }
    return manifest;
  } catch (error) {
    if (fd !== undefined) closeSync(fd);
    try { unlinkSync(temporary); } catch { /* temporary absent */ }
    // If durability fsync failed after linking, the destination may exist.
    // Do not unlink a file the caller could already have observed.
    if (created) {
      throw new Error("bundle linked but directory sync failed; inspect destination", { cause: error });
    }
    throw error;
  }
}
