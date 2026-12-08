/**
 * Independent OWL v2 bundle receiver in Node.js (no npm dependencies).
 *
 * Deliberately does not call Python or the OWL producer. Strictly validates
 * a bounded ZIP and its content-addressed JSON/binary entries. Does not
 * extract files, execute tools, fetch URLs or contact any provider.
 *
 * Bootstrap limitation: canonical JSON numbers must be safe integers.
 * Python's current float serialization is not yet a cross-language standard.
 */
import { readFileSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { inflateRawSync } from "node:zlib";

const MAX_ZIP = 12 * 1024 * 1024 + 65536;
const MAX_MANIFEST = 32768;
const MAX_CONTEXT = 4 * 1024 * 1024;
const MAX_ASSET = 2 * 1024 * 1024;
const MAX_TOTAL = 12 * 1024 * 1024;
const SHA = /^[0-9a-f]{64}$/;
const decoder = new TextDecoder("utf-8", { fatal: true });
const ROLES = new Set(["system", "developer", "user", "assistant", "tool"]);
const STATES = new Set(["requested", "completed", "failed"]);

function fail(message) {
  throw new Error(message);
}

function u16(buffer, offset) {
  if (offset < 0 || offset + 2 > buffer.length) fail("truncated ZIP field");
  return buffer.readUInt16LE(offset);
}

function u32(buffer, offset) {
  if (offset < 0 || offset + 4 > buffer.length) fail("truncated ZIP field");
  return buffer.readUInt32LE(offset);
}

function codepointCompare(a, b) {
  const x = Array.from(a, ch => ch.codePointAt(0));
  const y = Array.from(b, ch => ch.codePointAt(0));
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    if (x[i] !== y[i]) return x[i] - y[i];
  }
  return x.length - y.length;
}

function assertUnicodeScalarString(value) {
  // Python's UTF-8 writer rejects lone surrogates. Do not serialize a value
  // which Python cannot round-trip without a lossy escape or replacement.
  for (let i = 0; i < value.length; i++) {
    const n = value.charCodeAt(i);
    if (n >= 0xd800 && n <= 0xdbff) {
      const next = value.charCodeAt(++i);
      if (!(next >= 0xdc00 && next <= 0xdfff)) fail("unpaired UTF-16 surrogate");
    } else if (n >= 0xdc00 && n <= 0xdfff) {
      fail("unpaired UTF-16 surrogate");
    }
  }
}

export function canonical(value) {
  if (value === null) return "null";
  if (typeof value === "string") {
    assertUnicodeScalarString(value);
    return JSON.stringify(value);
  }
  if (typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "number") {
    if (!Number.isSafeInteger(value) || Object.is(value, -0)) fail("nonportable JSON number");
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  if (typeof value === "object") {
    const keys = Object.keys(value).sort(codepointCompare);
    return "{" + keys.map(key => { assertUnicodeScalarString(key); return JSON.stringify(key) + ":" + canonical(value[key]); }).join(",") + "}";
  }
  fail("unsupported JSON type");
}

function parseCanonical(data) {
  const raw = decoder.decode(data);
  const value = JSON.parse(raw);
  if (canonical(value) !== raw) fail("noncanonical JSON");
  return value;
}

function hash(data) {
  return createHash("sha256").update(data).digest("hex");
}

const crcTable = new Uint32Array(256);
for (let i = 0; i < 256; i++) {
  let c = i;
  for (let j = 0; j < 8; j++) c = c & 1 ? (0xedb88320 ^ (c >>> 1)) : c >>> 1;
  crcTable[i] = c >>> 0;
}
export function crc32(data) {
  let crc = 0xffffffff;
  for (const byte of data) crc = crcTable[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

function readZip(buffer) {
  if (buffer.length > MAX_ZIP || buffer.length < 22) fail("ZIP outside size bounds");
  let eocd = -1;
  for (let p = buffer.length - 22; p >= Math.max(0, buffer.length - 22 - 65535); p--) {
    if (u32(buffer, p) === 0x06054b50 && p + 22 + u16(buffer, p + 20) === buffer.length) {
      eocd = p;
      break;
    }
  }
  if (eocd < 0) fail("missing ZIP end record");
  if (u16(buffer, eocd + 4) !== 0 || u16(buffer, eocd + 6) !== 0) fail("multi-disk ZIP unsupported");
  const count = u16(buffer, eocd + 10);
  if (count !== u16(buffer, eocd + 8) || count < 2 || count > 34 || count === 0xffff) {
    fail("invalid ZIP entry count");
  }
  const centralSize = u32(buffer, eocd + 12);
  const centralOffset = u32(buffer, eocd + 16);
  if (centralSize === 0xffffffff || centralOffset === 0xffffffff ||
      centralOffset + centralSize !== eocd) fail("invalid ZIP central directory");
  const members = new Map();
  const occupied = [];
  let p = centralOffset;
  for (let i = 0; i < count; i++) {
    if (u32(buffer, p) !== 0x02014b50 || p + 46 > eocd) fail("invalid ZIP directory record");
    const flags = u16(buffer, p + 8);
    const method = u16(buffer, p + 10);
    const expectedCrc = u32(buffer, p + 16);
    const compressed = u32(buffer, p + 20);
    const expanded = u32(buffer, p + 24);
    const nameLen = u16(buffer, p + 28);
    const extraLen = u16(buffer, p + 30);
    const commentLen = u16(buffer, p + 32);
    const externalMode = (u32(buffer, p + 38) >>> 16) & 0xffff;
    const localOffset = u32(buffer, p + 42);
    if ((flags & ~0x800) !== 0 || ![0, 8].includes(method) ||
        compressed === 0xffffffff || expanded === 0xffffffff ||
        localOffset === 0xffffffff || (externalMode & 0xf000) === 0xa000) {
      fail("unsafe or unsupported ZIP entry");
    }
    const next = p + 46 + nameLen + extraLen + commentLen;
    if (next > eocd) fail("truncated ZIP directory");
    const name = decoder.decode(buffer.subarray(p + 46, p + 46 + nameLen));
    if (!name || name.endsWith("/") || members.has(name)) fail("duplicate or directory ZIP member");
    const limit = name === "bundle-manifest.json" ? MAX_MANIFEST :
      name === "context.json" ? MAX_CONTEXT : MAX_ASSET;
    if (expanded > limit || compressed > MAX_ZIP) fail("ZIP member too large");
    if (localOffset + 30 > centralOffset || u32(buffer, localOffset) !== 0x04034b50) {
      fail("invalid ZIP local header");
    }
    if (u16(buffer, localOffset + 6) !== flags || u16(buffer, localOffset + 8) !== method ||
        u32(buffer, localOffset + 14) !== expectedCrc ||
        u32(buffer, localOffset + 18) !== compressed ||
        u32(buffer, localOffset + 22) !== expanded) {
      fail("ZIP local/central header mismatch");
    }
    const localNameLen = u16(buffer, localOffset + 26);
    const localExtraLen = u16(buffer, localOffset + 28);
    const localName = decoder.decode(buffer.subarray(localOffset + 30, localOffset + 30 + localNameLen));
    if (localName !== name) fail("ZIP entry name mismatch");
    const dataStart = localOffset + 30 + localNameLen + localExtraLen;
    const dataEnd = dataStart + compressed;
    if (dataEnd > centralOffset) fail("ZIP member overlaps central directory");
    for (const [start, end] of occupied) {
      if (localOffset < end && dataEnd > start) fail("overlapping ZIP entries");
    }
    occupied.push([localOffset, dataEnd]);
    const bytes = buffer.subarray(dataStart, dataEnd);
    let data;
    try {
      data = method === 0 ? bytes : inflateRawSync(bytes, { maxOutputLength: limit + 1 });
    } catch {
      fail("invalid or oversized compressed member");
    }
    if (data.length !== expanded || data.length > limit || crc32(data) !== expectedCrc) {
      fail("ZIP entry length or CRC mismatch");
    }
    members.set(name, data);
    p = next;
  }
  if (p !== eocd) fail("unexpected central directory bytes");
  return members;
}

function sameKeys(value, keys) {
  return value !== null && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(k => Object.hasOwn(value, k));
}

function boundedString(value, max) {
  return typeof value === "string" && value.trim().length > 0 && value.length <= max;
}

export function validateEnvelope(e) {
  if (!sameKeys(e, ["schema", "goal", "source", "messages", "tool_events", "attachments"]) ||
      e.schema !== "owl-context-envelope-1" || !boundedString(e.goal, 10000) ||
      !boundedString(e.source, 128) || !Array.isArray(e.messages) ||
      e.messages.length > 10000 || !Array.isArray(e.tool_events) ||
      e.tool_events.length > 1000 || !Array.isArray(e.attachments) ||
      e.attachments.length > 32) fail("invalid OWL envelope");
  for (const msg of e.messages) {
    if (!msg || typeof msg !== "object" || Array.isArray(msg) ||
        !Object.hasOwn(msg, "role") || !Object.hasOwn(msg, "content") ||
        Object.keys(msg).some(k => !["role", "content", "extensions"].includes(k)) ||
        !ROLES.has(msg.role) || typeof msg.content !== "string" ||
        msg.content.length > 100000 ||
        (Object.hasOwn(msg, "extensions") &&
         (msg.extensions === null || typeof msg.extensions !== "object" || Array.isArray(msg.extensions)))) {
      fail("invalid OWL message");
    }
  }
  const ids = new Set();
  for (const event of e.tool_events) {
    if (!sameKeys(event, ["call_id", "tool_name", "status", "payload"]) ||
        !boundedString(event.call_id, 128) || ids.has(event.call_id) ||
        !boundedString(event.tool_name, 128) || !STATES.has(event.status) ||
        event.payload === null || typeof event.payload !== "object" ||
        Array.isArray(event.payload)) fail("invalid OWL tool event");
    ids.add(event.call_id);
  }
}

export function consumeBundle(source) {
  // Reject huge untrusted files before loading them into process memory.
  if (statSync(source).size > MAX_ZIP) fail("OWL archive exceeds size limit");
  const zip = readZip(readFileSync(source));
  const manifestBytes = zip.get("bundle-manifest.json");
  const contextBytes = zip.get("context.json");
  if (!manifestBytes || !contextBytes) fail("missing OWL v2 bundle entries");
  const manifest = parseCanonical(manifestBytes);
  if (!sameKeys(manifest, ["format", "version", "context", "assets"]) ||
      manifest.format !== "owl-asset-bundle" || manifest.version !== 2 ||
      !sameKeys(manifest.context, ["path", "sha256", "size"]) ||
      manifest.context.path !== "context.json" ||
      manifest.context.sha256 !== hash(contextBytes) ||
      manifest.context.size !== contextBytes.length ||
      !Array.isArray(manifest.assets) || manifest.assets.length > 32) {
    fail("invalid OWL v2 manifest");
  }
  const envelope = parseCanonical(contextBytes);
  validateEnvelope(envelope);
  if (manifest.assets.length !== envelope.attachments.length) fail("missing asset references");
  const assets = new Map();
  const expected = new Set(["bundle-manifest.json", "context.json"]);
  for (const entry of manifest.assets) {
    if (!sameKeys(entry, ["sha256", "size", "path", "media_type"]) ||
        typeof entry.sha256 !== "string" || !SHA.test(entry.sha256) ||
        entry.path !== "assets/" + entry.sha256 ||
        !Number.isSafeInteger(entry.size) || entry.size < 0 || entry.size > MAX_ASSET ||
        !boundedString(entry.media_type, 128) || assets.has(entry.sha256)) {
      fail("invalid asset manifest record");
    }
    const bytes = zip.get(entry.path);
    if (!bytes || bytes.length !== entry.size || hash(bytes) !== entry.sha256) {
      fail("missing or corrupted OWL attachment");
    }
    assets.set(entry.sha256, bytes);
    expected.add(entry.path);
  }
  if (zip.size !== expected.size || [...zip.keys()].some(name => !expected.has(name))) {
    fail("unexpected OWL ZIP entries");
  }
  if ([...assets.keys()].join(",") !== [...assets.keys()].sort().join(",")) {
    fail("asset manifest not sorted");
  }
  const refs = new Set();
  for (const ref of envelope.attachments) {
    if (!sameKeys(ref, ["uri", "sha256", "media_type"]) ||
        typeof ref.sha256 !== "string" || !SHA.test(ref.sha256) ||
        ref.uri !== "owl-asset:sha256:" + ref.sha256 ||
        !boundedString(ref.media_type, 128) || refs.has(ref.sha256) ||
        !assets.has(ref.sha256)) fail("invalid attachment reference");
    const entry = manifest.assets.find(item => item.sha256 === ref.sha256);
    if (entry.media_type !== ref.media_type) fail("attachment media type mismatch");
    refs.add(ref.sha256);
  }
  const total = contextBytes.length + [...assets.values()].reduce((sum, b) => sum + b.length, 0);
  if (total > MAX_TOTAL) fail("OWL bundle payload too large");
  return { envelope, assets, tool_replay_permitted: false };
}
