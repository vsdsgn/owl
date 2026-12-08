/** Generate synthetic Node-written OWL v2 bundles for independent Python CI. */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { packBundle } from "./producer.mjs";

const destination = process.argv[2];
if (!destination) throw new Error("destination directory required");
mkdirSync(destination, { recursive: true });

const binary = Buffer.from([0, 1, 2, 127, 128, 255]);
const unicode = Buffer.from("Привет, мир! 🦉\n", "utf8");
const sha = value => createHash("sha256").update(value).digest("hex");
const a = sha(binary);
const b = sha(unicode);
const attachments = [
  { uri: "owl-asset:sha256:" + b, sha256: b, media_type: "text/plain" },
  { uri: "owl-asset:sha256:" + a, sha256: a, media_type: "application/octet-stream" },
];
const envelope = {
  schema: "owl-context-envelope-1",
  goal: "Продолжить синтетическую задачу 🦉",
  source: "node-producer",
  messages: [
    { role: "user", content: "Line 1\nСтрока 2\t🌍" },
    { role: "assistant", content: "Checked", extensions: {
      "ключ": "значение", "😀": "emoji", nested: { "\u2028": "separator" },
    } },
  ],
  tool_events: [
    { call_id: "synthetic-2", tool_name: "fixture-only",
      status: "completed", payload: { count: 2, value: 9007199254740991 } },
  ],
  attachments,
};
const assets = new Map([[a, binary], [b, unicode]]);
packBundle(envelope, assets, join(destination, "node-valid.owlpack"));
const empty = { ...envelope, attachments: [], tool_events: [] };
packBundle(empty, new Map(), join(destination, "node-empty.owlpack"));
writeFileSync(join(destination, "node-expected.json"),
  JSON.stringify({ envelope, empty, assets: { [a]: binary.toString("base64"),
    [b]: unicode.toString("base64") } }), { flag: "wx", mode: 0o600 });
