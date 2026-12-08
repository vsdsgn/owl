// Explicit opt-in bridge to the installed Gemini CLI's native key loader.
// The key never goes through stdout, argv, generated files, or OWL archives.
import { spawn } from 'node:child_process';
import { pathToFileURL } from 'node:url';

const [coreModule, authHome, executable, ...args] = process.argv.slice(2);
if (!coreModule || !authHome || !executable) {
  process.stderr.write('Native Gemini key loader requires module, auth home and command.\n');
  process.exit(2);
}
const childEnv = { ...process.env };
// Only the trusted native loader sees the original credential-storage location.
process.env.HOME = authHome;
delete process.env.GEMINI_CLI_HOME;
try {
  const { loadApiKey } = await import(pathToFileURL(coreModule).href);
  const key = await loadApiKey();
  if (typeof key !== 'string' || !key.trim()) {
    throw new Error('Native key unavailable');
  }
  childEnv.GEMINI_API_KEY = key;
  const child = spawn(executable, args, { env: childEnv, stdio: 'inherit' });
  child.once('error', () => {
    process.stderr.write('Could not start isolated Gemini process.\n');
    process.exitCode = 1;
  });
  child.once('exit', (code) => { process.exitCode = code ?? 1; });
} catch {
  process.stderr.write('Native Gemini API-key loader failed; no model call started.\n');
  process.exitCode = 1;
}
