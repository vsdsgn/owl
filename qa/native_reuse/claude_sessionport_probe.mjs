#!/usr/bin/env node
// Synthetic, offline Claude Code artifact probe using pinned SessionPort.
// Never invokes Claude, accesses credentials, or touches real session stores.
import {readFileSync, writeFileSync, mkdirSync, lstatSync, chmodSync} from 'node:fs';
import {resolve, join, dirname, sep} from 'node:path';
import {stagePinnedSessionPort} from './pinned_sessionport.mjs';
import {homedir} from 'node:os';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';

function requireTruth(condition, message) { if (!condition) throw new Error(message); }
const [packagePath, chatPath, outputDir] = process.argv.slice(2);
requireTruth(packagePath && chatPath && outputDir, 'usage: node claude_sessionport_probe.mjs PACKAGE CHAT_JSON NEW_SANDBOX');
const pkg = resolve(packagePath), source = resolve(chatPath), root = resolve(outputDir);
requireTruth(root === outputDir && root.startsWith('/opt/owl-isolated/staging/native-bridge-sandbox/'),
  'explicit isolated absolute destination required');
requireTruth(!root.startsWith(homedir() + sep), 'home directory target forbidden');
requireTruth(!lstatSync(source).isSymbolicLink() && !lstatSync(pkg).isSymbolicLink(), 'symlink input forbidden');
const pkgMeta = JSON.parse(readFileSync(join(pkg,'package.json'),'utf8'));
requireTruth(pkgMeta.name === 'sessionport' && pkgMeta.version === '0.3.2', 'pin SessionPort 0.3.2');
const chatRaw = readFileSync(source);
requireTruth(chatRaw.length < 1024*1024, 'bounded synthetic text fixture required');
const chat = JSON.parse(chatRaw);
requireTruth(Object.keys(chat).sort().join(',') === 'messages,model' &&
  typeof chat.model === 'string' && Array.isArray(chat.messages) &&
  chat.messages.length > 0 && chat.messages.length <= 50, 'unsupported generic chat');
for (const msg of chat.messages) requireTruth(
  Object.keys(msg).sort().join(',') === 'content,role' &&
  ['user','assistant'].includes(msg.role) &&
  typeof msg.content === 'string' && msg.content.length > 0,
  'not a strictly supported synthetic text chat');
const pinned = stagePinnedSessionPort(pkg, dirname(root));
process.once('exit', pinned.cleanup);
const {ClaudeImporter} = await import(pathToFileURL(join(pinned.packagePath, 'dist/importers/claude.js')).href);
const {ClaudeReader} = await import(pathToFileURL(join(pinned.packagePath, 'dist/readers/claude.js')).href);
mkdirSync(root, {mode:0o700});
const projects = join(root,'projects');
const now=Date.now();
const session = {id:'owl-synthetic-source',sourceTool:'claude',title:'OWL synthetic Claude transfer',
  cwd:root,createdAt:now,updatedAt:now,messages:chat.messages.map((m,i) => ({
    id:'synthetic-'+i,role:m.role,timestamp:now+i,parts:[{kind:'text',text:m.content}]
  }))};
const created = new ClaudeImporter(projects).importSession(session);
requireTruth(created.path.startsWith(projects+sep) && !lstatSync(created.path).isSymbolicLink(),
  'native output escaped isolated directory');
chmodSync(created.path,0o600);
const reader = new ClaudeReader(projects);
const found = reader.listSessions().filter(s=>s.id === created.sessionId);
const recovered = reader.readSession(created.sessionId);
const content = recovered.messages.map(m=>({
  role:m.role,content:m.parts.filter(p=>p.kind==='text').map(p=>p.text).join('')
}));
const expected = chat.messages.map(m=>({role:m.role,content:m.content}));
requireTruth(JSON.stringify(content) === JSON.stringify(expected) && found.length===1,
  'upstream native file roundtrip differs');
const result={schema:'owl-thirdparty-claude-native-evidence-1',status:'third_party_claude_file_roundtrip_verified',
  source_sha256:createHash('sha256').update(chatRaw).digest('hex'),
  generated_sha256:createHash('sha256').update(readFileSync(created.path)).digest('hex'),
  source_messages:expected.length,recovered_messages:content.length,
  sessionport_version:pkgMeta.version,native_agent_invoked:false,
  official_claude_runtime_acceptance:false,owl_reimport_verified:false,
  provider_network_used:false,native_jsonl:created.path};
writeFileSync(join(root,'evidence.json'),JSON.stringify(result,null,2)+'\n',{mode:0o600,flag:'wx'});
console.log(JSON.stringify(result));
