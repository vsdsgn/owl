/** Offline OWL v2 CLI for Node.js 22. No network or tool execution.
 *
 * inspect: metadata only (no private transcript printed).
 * verify: validate archive + Ed25519 signature against a trusted public key.
 * pack: require a canonical safe-integer OWL envelope and local hash-named assets.
 */
import {
  constants, lstatSync, openSync, closeSync, readFileSync, fstatSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { consumeBundle, canonical } from "./consumer.mjs";
import { verifyBundleSignature } from "./signature.mjs";
import { packBundle } from "./producer.mjs";

const decoder = new TextDecoder("utf-8", { fatal: true });
const MAX_CONTEXT = 4 * 1024 * 1024;
const MAX_ASSET = 2 * 1024 * 1024;

function usage() {
  throw new Error(
    "Usage: node interop/js/owl.mjs inspect <bundle.owlpack> | " +
    "verify <bundle.owlpack> <sidecar.sig> <trusted-public-key.pem> | " +
    "pack <canonical-envelope.json> <assets-directory> <new-bundle.owlpack>"
  );
}

function sha(data) {
  return createHash("sha256").update(data).digest("hex");
}

function safeReadRegular(path, max) {
  const info = lstatSync(path);
  if (!info.isFile() || info.size > max) throw new Error("unsafe or oversized input file");
  const fd = openSync(path, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0));
  try {
    const actual = fstatSync(fd);
    if (!actual.isFile() || actual.size > max) throw new Error("unsafe or oversized open file");
    const data = readFileSync(fd);
    if (data.length > max) throw new Error("input exceeded size limit");
    return data;
  } finally {
    closeSync(fd);
  }
}

export function run(argv) {
  const [command, ...args] = argv;
  if (command === "inspect" && args.length === 1) {
    const bundle = consumeBundle(args[0]);
    return {
      format: "owl-asset-bundle", version: 2,
      archive_sha256: sha(readFileSync(args[0])),
      messages: bundle.envelope.messages.length,
      tool_events: bundle.envelope.tool_events.length,
      attachments: bundle.assets.size,
      signature_verified: false,
      tool_replay_permitted: false,
    };
  }
  if (command === "verify" && args.length === 3) {
    return { ...verifyBundleSignature(...args), tool_replay_permitted: false };
  }
  if (command === "pack" && args.length === 3) {
    const [envelopePath, assetsDirectory, destination] = args;
    const bytes = safeReadRegular(envelopePath, MAX_CONTEXT);
    const raw = decoder.decode(bytes);
    const envelope = JSON.parse(raw);
    if (canonical(envelope) !== raw) {
      throw new Error("envelope JSON must be canonical UTF-8 with safe integers");
    }
    if (!Array.isArray(envelope.attachments) || envelope.attachments.length > 32) {
      throw new Error("invalid attachment count");
    }
    const assets = new Map();
    for (const ref of envelope.attachments) {
      if (!ref || typeof ref.sha256 !== "string" ||
          !/^[0-9a-f]{64}$/.test(ref.sha256)) {
        throw new Error("invalid attachment SHA256");
      }
      if (assets.has(ref.sha256)) throw new Error("duplicate asset hash");
      assets.set(ref.sha256, safeReadRegular(join(assetsDirectory, ref.sha256), MAX_ASSET));
    }
    const manifest = packBundle(envelope, assets, destination);
    return {
      format: manifest.format, version: manifest.version,
      attachments: manifest.assets.length, context_sha256: manifest.context.sha256,
      tool_replay_permitted: false,
    };
  }
  usage();
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  try {
    process.stdout.write(JSON.stringify(run(process.argv.slice(2))) + "\n");
  } catch (error) {
    process.stderr.write("OWL: " + error.message + "\n");
    process.exitCode = 1;
  }
}
