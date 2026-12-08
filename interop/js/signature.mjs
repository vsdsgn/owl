/** Cross-language Ed25519 detached signature verification for OWL v2.
 * Verifies Python OpenSSL-generated OWL sidecars using Node crypto.
 * The public key MUST be trusted out of band. No signing keys are loaded.
 */
import { readFileSync, statSync } from "node:fs";
import { createHash, verify as verifyEd25519 } from "node:crypto";
import { consumeBundle } from "./consumer.mjs";

const DOMAIN = Buffer.from("OWL-OWLPACK-SIGN-V1\0", "utf8");
const SHA = /^[0-9a-f]{64}$/;

export function verifyBundleSignature(archivePath, signaturePath, trustedPublicKeyPath) {
  // Parse and validate the entire archive before any trust decision.
  consumeBundle(archivePath);
  if (statSync(signaturePath).size > 4096) throw new Error("signature sidecar too large");
  if (statSync(trustedPublicKeyPath).size > 8192) throw new Error("public key file too large");
  const raw = readFileSync(signaturePath).toString("utf8");
  let record;
  try {
    record = JSON.parse(raw);
  } catch {
    throw new Error("invalid signature JSON");
  }
  if (!record || typeof record !== "object" || Array.isArray(record) ||
      Object.keys(record).length !== 4 ||
      !["algorithm", "version", "archive_sha256", "signature_base64"]
        .every(key => Object.hasOwn(record, key)) ||
      record.algorithm !== "Ed25519" || record.version !== 1 ||
      typeof record.archive_sha256 !== "string" || !SHA.test(record.archive_sha256) ||
      typeof record.signature_base64 !== "string") {
    throw new Error("invalid signature sidecar fields");
  }
  const canonical = JSON.stringify({
    algorithm: record.algorithm,
    archive_sha256: record.archive_sha256,
    signature_base64: record.signature_base64,
    version: record.version,
  });
  if (canonical !== raw) throw new Error("noncanonical signature sidecar");
  const signature = Buffer.from(record.signature_base64, "base64");
  if (signature.length !== 64 || signature.toString("base64") !== record.signature_base64) {
    throw new Error("invalid Ed25519 signature encoding");
  }
  const archiveHash = createHash("sha256").update(readFileSync(archivePath)).digest("hex");
  if (archiveHash !== record.archive_sha256) throw new Error("signed archive digest mismatch");
  const message = Buffer.concat([DOMAIN, Buffer.from(archiveHash, "hex")]);
  const trustedPublicKey = readFileSync(trustedPublicKeyPath, "utf8");
  if (!verifyEd25519(null, message, trustedPublicKey, signature)) {
    throw new Error("Ed25519 signature not verified with trusted public key");
  }
  return { verified: true, algorithm: "Ed25519", archive_sha256: archiveHash };
}
