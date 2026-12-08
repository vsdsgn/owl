// Verify every upstream module byte against a manifest derived from the
// SHA-256-pinned sessionport@0.3.2 npm archive BEFORE any dynamic import.
// Execute a private snapshot rather than a caller-controlled directory.
// Synthetic sandbox probe only; this is NOT a production dependency.
import { readFileSync, readdirSync, lstatSync, realpathSync, mkdtempSync,
         mkdirSync, writeFileSync, chmodSync, rmSync } from 'node:fs';
import { resolve, join, dirname, sep, isAbsolute } from 'node:path';
import { createHash } from 'node:crypto';

const manifest = JSON.parse(
  readFileSync(new URL('./sessionport_0.3.2_manifest.json', import.meta.url), 'utf8')
);
const hash = (data) => createHash('sha256').update(data).digest('hex');
function requireSafe(condition, reason) {
  if (!condition) throw new Error('SessionPort pinned snapshot refused: ' + reason);
}

function inventory(dir, base, paths) {
  for (const item of readdirSync(dir, { withFileTypes: true })) {
    const relative = base ? base + '/' + item.name : item.name;
    const full = join(dir, item.name);
    const state = lstatSync(full);
    requireSafe(!state.isSymbolicLink(), 'symlink source path ' + relative);
    if (state.isDirectory()) {
      inventory(full, relative, paths);
    } else {
      requireSafe(state.isFile(), 'nonregular source file ' + relative);
      paths.push(relative);
    }
  }
}

export function stagePinnedSessionPort(packagePath, sandboxParent) {
  const source = resolve(packagePath);
  requireSafe(isAbsolute(packagePath) && realpathSync(source) === source,
              'source must be an explicit canonical absolute path');
  requireSafe(lstatSync(source).isDirectory(), 'source is not a real directory');
  const root = resolve(sandboxParent);
  requireSafe(lstatSync(root).isDirectory() && realpathSync(root) === root,
              'sandbox parent must be a real directory');
  requireSafe(manifest.schema === 'owl-sessionport-pinned-files-v1' &&
              manifest.name === 'sessionport' && manifest.version === '0.3.2' &&
              manifest.archive_sha256 ===
                'b334911c06fdecdc7cbf978880a983ad404313cfd6b541c08025f04eded3a5fb',
              'unexpected committed manifest');
  const expected = Object.keys(manifest.files).sort();
  const observed = [];
  inventory(source, '', observed);
  observed.sort();
  requireSafe(observed.length === expected.length &&
              observed.every((p, i) => p === expected[i]),
              'unexpected or missing package files');
  const captured = [];
  let total = 0;
  for (const relative of expected) {
    const descriptor = manifest.files[relative];
    requireSafe(relative && !relative.startsWith('/') &&
                !relative.split('/').some(p => !p || p === '.' || p === '..' ),
                'unsafe manifest path');
    requireSafe(Number.isSafeInteger(descriptor.size) && descriptor.size >= 0 &&
                descriptor.size < 1024 * 1024, 'invalid manifest size');
    // Capture bytes once, verify, then write these exact bytes to the private
    // directory. Later replacements of the caller path cannot change them.
    const bytes = readFileSync(join(source, relative));
    total += bytes.length;
    requireSafe(total < 2 * 1024 * 1024 &&
                bytes.length === descriptor.size &&
                hash(bytes) === descriptor.sha256,
                'file digest mismatch: ' + relative);
    captured.push([relative, bytes]);
  }

  const stage = mkdtempSync(join(root, '.owl-pinned-sessionport-'));
  chmodSync(stage, 0o700);
  try {
    const privatePackage = join(stage, 'package');
    mkdirSync(privatePackage, { mode: 0o700 });
    for (const [relative, bytes] of captured) {
      const parts = relative.split('/');
      let folder = privatePackage;
      for (const segment of parts.slice(0, -1)) {
        folder = join(folder, segment);
        mkdirSync(folder, { recursive: true, mode: 0o700 });
      }
      writeFileSync(join(privatePackage, relative), bytes,
                    { mode: 0o600, flag: 'wx' });
    }
    return {
      packagePath: privatePackage,
      cleanup: () => rmSync(stage, { recursive: true, force: true }),
      verifiedArchiveSha256: manifest.archive_sha256,
      verifiedFiles: expected.length
    };
  } catch (error) {
    rmSync(stage, { recursive: true, force: true });
    throw error;
  }
}
