#!/usr/bin/env node
// Test-only native Codex artifact bridge through a pinned third-party SessionPort.
// Never selects a real Codex store, runs an agent or executes a tool.
import { readFileSync, writeFileSync, readdirSync, lstatSync, mkdirSync, chmodSync } from 'node:fs';
import { resolve, join, dirname, isAbsolute, sep } from 'node:path';
import { homedir } from 'node:os';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';
import { stagePinnedSessionPort } from './pinned_sessionport.mjs';

function fail(message) { throw new Error(message); }
function sha(bytes) { return createHash('sha256').update(bytes).digest('hex'); }
const [packagePath, inputPath, outputPath] = process.argv.slice(2);
if (!packagePath || !inputPath || !outputPath) {
  fail('usage: node sessionport_codex.mjs UNPACKED_PACKAGE CHAT_JSON NEW_SANDBOX_DIRECTORY');
}
const pkg = resolve(packagePath);
const source = resolve(inputPath);
const target = resolve(outputPath);
if (!isAbsolute(outputPath) || target === '/' || target === homedir() ||
    target === join(homedir(), '.codex') || target.startsWith(homedir() + sep)) {
  fail('output must be a new absolute directory outside the home directory');
}
if (lstatSync(source).isSymbolicLink() || lstatSync(pkg).isSymbolicLink())
  fail('symlink source or third party package rejected');
if (lstatSync(dirname(target)).isSymbolicLink())
  fail('symlink parent rejected');
const parsed = JSON.parse(readFileSync(source, 'utf8'));
if (JSON.stringify(Object.keys(parsed).sort()) !== JSON.stringify(['messages', 'model']))
  fail('only canonical text chat shape is accepted');
if (typeof parsed.model !== 'string' || !parsed.model || !Array.isArray(parsed.messages) ||
    parsed.messages.length === 0 || parsed.messages.length > 1000)
  fail('invalid source model or messages');
for (const msg of parsed.messages) {
  if (JSON.stringify(Object.keys(msg).sort()) !== JSON.stringify(['content', 'role']) ||
      !['user', 'assistant'].includes(msg.role) ||
      typeof msg.content !== 'string' || !msg.content.trim() ||
      msg.content.length > 100000)
    fail('no system/developer, nontext, tool, empty, or hidden source content permitted');
}
const pkgInfo = JSON.parse(readFileSync(join(pkg, 'package.json'), 'utf8'));
if (pkgInfo.name !== 'sessionport' || pkgInfo.version !== '0.3.2')
  fail('unexpected SessionPort version');
const pinned = stagePinnedSessionPort(pkg, dirname(target));
process.once('exit', pinned.cleanup);
const { CodexImporter } = await import(pathToFileURL(join(pinned.packagePath, 'dist/importers/codex.js')).href);
const { CodexReader } = await import(pathToFileURL(join(pinned.packagePath, 'dist/readers/codex.js')).href);
mkdirSync(target, { mode: 0o700 });
const codexRoot = join(target, 'codex');
const now = Date.now();
const session = {
  id: 'owl-source-synthetic',
  sourceTool: 'codex',
  title: 'OWL synthetic portable session',
  cwd: target,
  createdAt: now,
  updatedAt: now,
  model: { provider: 'openai', id: parsed.model },
  messages: parsed.messages.map((msg, i) => ({
    id: 'owl-message-' + (i + 1),
    role: msg.role, timestamp: now + i, parts: [{ kind: 'text', text: msg.content }]
  }))
};
const created = new CodexImporter(codexRoot).importSession(session);
if (!created.path.startsWith(codexRoot + sep) || lstatSync(created.path).isSymbolicLink())
  fail('third-party importer wrote outside sandbox');
const reader = new CodexReader(codexRoot);
const original = reader.readSession(created.sessionId);
const projected = original.messages.map(m => ({
  role: m.role, content: m.parts.filter(p => p.kind === 'text').map(p => p.text).join('')
}));
if (JSON.stringify(projected) !== JSON.stringify(parsed.messages.map(m => ({role:m.role, content:m.content}))))
  fail('native third-party writer/reader roundtrip mismatch');
// SessionPort 0.3.2 currently emits assistant input_text instead of output_text.
// Normalize only that verified plain-text subset; reject other record types.
const raw = readFileSync(created.path, 'utf8');
let rewritten = 0;
const events = raw.split('\n').filter(Boolean).map(line => {
  const row = JSON.parse(line);
  if (row.type === 'response_item') {
    const msg = row.payload;
    if (msg?.type !== 'message' || !['user', 'assistant'].includes(msg.role) ||
        !Array.isArray(msg.content) || msg.content.length !== 1 ||
        typeof msg.content[0].text !== 'string')
      fail('unsupported upstream response event');
    if (msg.role === 'assistant') {
      if (msg.content[0].type !== 'input_text') fail('upstream assistant output changed');
      msg.content[0].type = 'output_text';
      rewritten++;
    } else if (msg.content[0].type !== 'input_text') fail('unexpected user input');
  } else if (!['turn_context', 'session_meta'].includes(row.type)) {
    fail('unexpected upstream record type: ' + row.type);
  }
  if (row.type === 'turn_context') {
    row.payload.approval_policy = 'on-request';
    row.payload.sandbox_policy = { type: 'read-only' };
  }
  return row;
});
if (rewritten !== parsed.messages.filter(m => m.role === 'assistant').length)
  fail('assistant content normalization mismatch');
const finalData = events.map(row => JSON.stringify(row)).join('\n') + '\n';
writeFileSync(created.path, finalData, { mode: 0o600, flag: 'w' });
chmodSync(created.path, 0o600);
const verified = reader.readSession(created.sessionId);
const after = verified.messages.map(m => ({
  role: m.role, content: m.parts.filter(p => p.kind === 'text').map(p => p.text).join('')
}));
if (JSON.stringify(after) !== JSON.stringify(parsed.messages.map(m => ({role:m.role, content:m.content}))))
  fail('roundtrip mismatch after normalization');
const manifest = {
  schema: 'owl-native-sandbox-evidence-1',
  source_sha256: sha(readFileSync(source)),
  native_jsonl_sha256: sha(readFileSync(created.path)),
  sessionport_version: pkgInfo.version,
  native_target: 'codex-sandbox-jsonl',
  source_messages: parsed.messages.length,
  recovered_messages: after.length,
  assistant_output_type_normalized: rewritten,
  native_reader_verified: true,
  native_agent_process_invoked: false,
  real_runtime_resumption_verified: false,
  network_permitted: false,
  tool_execution_permitted: false,
  codex_session_id: created.sessionId,
  native_jsonl: created.path
};
writeFileSync(join(target, 'evidence.json'), JSON.stringify(manifest, null, 2) + '\n', { mode: 0o600, flag: 'wx' });
console.log(JSON.stringify({status: 'native_artifact_verified', source_messages: manifest.source_messages,
  recovered_messages: manifest.recovered_messages,
  sessionport_version: pkgInfo.version, native_agent_process_invoked: false,
  real_runtime_resumption_verified: false, network_permitted: false,
  codex_session_id: created.sessionId, native_jsonl: created.path }));
