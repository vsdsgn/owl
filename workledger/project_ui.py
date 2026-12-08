"""Loopback-only, capability-limited browser shell for reviewed OWL project handoff.

Never contacts a model, runs a tool, or serves private files. Serves only local
HTML/CSS/JS. The one-time URL fragment token is moved into request headers
and cleared from browser history. Project roots are selected from an explicit
workspace directory; output is confined to a separate owner-private directory.
"""
import argparse
import json
import os
import secrets
import stat
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .portable import _decode
from .project_capsule import _name, BAD_PARTS, ALLOWED_TOP_DOT
from .project_source_bridge import FILE_LIMIT
from .project_user_flow import plan_project, prepare_project, inspect_package, next_project
from .vendor_requests import PROVIDERS

MAX_BODY = 96 * 1024
MAX_LISTED = 250
REVIEW_TTL = 600
DEFAULT_MODELS = {
    "openai": "gpt-4.1-mini",
    "openrouter": "google/gemini-3.1-flash-lite",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-2.5-flash",
}


def _directory(path):
    root = Path(path).absolute()
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("a real directory is required")
    return root


def _project(root, name):
    if not isinstance(name, str) or "/" in name or name.startswith("."):
        raise ValueError("select an ordinary project directory")
    if _name(name) != name:
        raise ValueError("invalid project name")
    path = root / name
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("project is missing or symlinked")
    if not stat.S_ISREG((path / "CLAUDE.md").lstat().st_mode):
        raise ValueError("project requires an ordinary CLAUDE.md")
    return path


def _project_names(workspace):
    names = []
    for path in sorted(workspace.iterdir(), key=lambda p: p.name.lower()):
        try:
            _project(workspace, path.name)
            names.append(path.name)
        except (ValueError, OSError):
            pass
    return names[:100]


def _source_files(root):
    names = []
    for base, dirs, files in os.walk(root, topdown=True, followlinks=False):
        current = Path(base)
        depth = len(current.relative_to(root).parts)
        dirs[:] = [
            d for d in sorted(dirs) if
            depth < 4 and d not in BAD_PARTS and
            (not d.startswith(".") or (depth == 0 and d in ALLOWED_TOP_DOT)) and
            stat.S_ISDIR((current / d).lstat().st_mode)
        ]
        for name in sorted(files):
            relative = (current / name).relative_to(root).as_posix()
            try:
                _name(relative)
                st = (current / name).lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_size > FILE_LIMIT or st.st_nlink != 1:
                    continue
            except (OSError, ValueError):
                continue
            names.append(relative)
            if len(names) >= MAX_LISTED:
                return names
    return names


class Application:
    def __init__(self, workspace, output_root):
        self.workspace = _directory(workspace)
        self.output_root = _directory(output_root)
        if self.output_root == self.workspace or self.output_root.is_relative_to(self.workspace):
            raise ValueError("output directory must be outside the project workspace")
        self.session = secrets.token_urlsafe(32)
        self.previews = {}
        self.port = None

    def execute(self, path, payload):
        if path == "/api/projects":
            return {"projects": _project_names(self.workspace),
                    "providers": DEFAULT_MODELS,
                    "network_calls": 0,
                    "scope": "reviewed static files; no native session or tools"}
        if path == "/api/files":
            project = _project(self.workspace, payload["project"])
            return {"files": _source_files(project), "project": project.name,
                    "required": "CLAUDE.md", "max_selected": 24}
        if path == "/api/preview":
            project = _project(self.workspace, payload["project"])
            selected = payload["files"]
            if (not isinstance(selected, list) or
                    not 1 <= len(selected) <= 24 or
                    len(set(selected)) != len(selected) or
                    "CLAUDE.md" not in selected or
                    payload["source_file"] not in selected):
                raise ValueError("select 1–24 unique files including CLAUDE.md and the source file")
            if any(f not in _source_files(project) for f in selected):
                raise ValueError("selected file is not in the approved project list")
            provider = payload["provider"]
            if provider not in PROVIDERS:
                raise ValueError("unknown provider")
            model = payload["model"]
            goal = payload["goal"]
            if not isinstance(model, str) or len(model) > 160:
                raise ValueError("invalid model")
            if not isinstance(goal, str) or len(goal) > 1024:
                raise ValueError("invalid goal")
            preview = plan_project(project, selected, payload["source_file"], goal, provider, model)
            key = secrets.token_urlsafe(24)
            self.previews = {k: v for k, v in self.previews.items()
                             if time.monotonic() - v["created_at"] < REVIEW_TTL}
            if len(self.previews) >= 8:
                self.previews.pop(next(iter(self.previews)))
            self.previews[key] = {
                "created_at": time.monotonic(), "preview": preview,
                "inputs": (project, selected, payload["source_file"], goal, provider, model)
            }
            return {"review_id": key, "preview": preview,
                    "expires_seconds": REVIEW_TTL}
        if path == "/api/prepare":
            if (payload.get("consent_plaintext") is not True or
                    payload.get("consent_provider") is not True):
                raise ValueError("both disclosure confirmations are required")
            review_id = payload.get("review_id")
            saved = self.previews.pop(review_id, None)
            if not saved or time.monotonic() - saved["created_at"] >= REVIEW_TTL:
                raise ValueError("preview missing or expired; review the project again")
            folder = "handoff-" + secrets.token_hex(8)
            target = self.output_root / folder
            prepared = prepare_project(
                *saved["inputs"], target, reviewed_preview=saved["preview"],
                acknowledge_plaintext=True, acknowledge_provider_disclosure=True)
            return {"package_id": folder, "package_path": str(target),
                    "result": prepared, "native_agent_migrated": False}
        if path == "/api/verify":
            folder = payload["package_id"]
            return inspect_package(self._package(folder))
        if path == "/api/next":
            if payload.get("acknowledge_unverified_response") is not True:
                raise ValueError("explicit response-origin acknowledgement required")
            previous = self._package(payload["package_id"])
            provider = payload["provider"]
            model = payload["model"]
            text = payload["response_json"]
            if not isinstance(text, str) or len(text.encode("utf-8")) > 64 * 1024:
                raise ValueError("response JSON too large")
            # Parse before saving; OWL bridge performs the strict provider parsing.
            parsed = _decode(text.encode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("expected provider JSON object")
            temporary = self.output_root / (".response-" + secrets.token_hex(12) + ".json")
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(text.encode("utf-8"))
                folder = "handoff-" + secrets.token_hex(8)
                target = self.output_root / folder
                result = next_project(previous, temporary, target, provider, model,
                                      acknowledge_unverified_response=True)
                return {"package_id": folder, "package_path": str(target),
                        "result": result}
            finally:
                temporary.unlink(missing_ok=True)
        raise ValueError("unknown application action")

    def _package(self, name):
        if (not isinstance(name, str) or len(name) != 24 or
                not name.startswith("handoff-") or
                any(ch not in "0123456789abcdef" for ch in name[8:])):
            raise ValueError("unknown package ID")
        root = self.output_root / name
        if not stat.S_ISDIR(root.lstat().st_mode):
            raise ValueError("package is unavailable")
        return root


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "OWL-Local"
        sys_version = ""

        def log_message(self, *_args):
            pass  # do not print session URL, request body, or selected paths

        def _headers(self, status, content_type, length):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self'; style-src 'self'; "
                             "connect-src 'self'; img-src 'self'; base-uri 'none'; "
                             "form-action 'none'; frame-ancestors 'none'")
            self.end_headers()

        def _send(self, status, payload):
            encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._headers(status, "application/json; charset=utf-8", len(encoded))
            self.wfile.write(encoded)

        def _good_host(self):
            host = self.headers.get("Host", "")
            return host in (f"127.0.0.1:{app.port}", f"localhost:{app.port}")

        def _authorized(self):
            return (self._good_host() and
                    self.headers.get("X-OWL-Session") == app.session and
                    self.headers.get("Origin") in
                    (f"http://127.0.0.1:{app.port}", f"http://localhost:{app.port}"))

        def do_GET(self):
            if not self._good_host():
                return self._send(403, {"error": "untrusted Host"})
            resources = {
                "/": ("project_ui.html", "text/html; charset=utf-8"),
                "/app.js": ("project_ui.js", "application/javascript; charset=utf-8"),
                "/app.css": ("project_ui.css", "text/css; charset=utf-8"),
            }
            route = urlsplit(self.path).path
            if route not in resources:
                return self._send(404, {"error": "not found"})
            filename, ctype = resources[route]
            data = Path(__file__).with_name(filename).read_bytes()
            self._headers(200, ctype, len(data))
            self.wfile.write(data)

        def do_POST(self):
            if not self._authorized():
                return self._send(403, {"error": "local session authorization required"})
            if self.headers.get("Content-Type") != "application/json":
                return self._send(415, {"error": "JSON content type required"})
            try:
                size = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                size = -1
            if size < 0 or size > MAX_BODY:
                self.close_connection = True
                return self._send(413, {"error": "request body is too large"})
            try:
                value = _decode(self.rfile.read(size))
                if not isinstance(value, dict):
                    raise ValueError("JSON object expected")
                response = app.execute(urlsplit(self.path).path, value)
                self._send(200, response)
            except (ValueError, KeyError, TypeError, FileNotFoundError,
                    FileExistsError, PermissionError) as exc:
                # These are local-owner UI errors, not provider errors.
                self._send(400, {"error": str(exc)[:300]})
            except Exception:
                self._send(500, {"error": "operation failed; no model calls made"})

    return Handler


def serve(workspace, output_root, port=8765):
    app = Application(workspace, output_root)
    if not 1024 <= port <= 65535:
        raise ValueError("use an unprivileged localhost port")
    server = HTTPServer(("127.0.0.1", port), make_handler(app))
    app.port = server.server_port
    print(f"OWL local project UI: http://127.0.0.1:{app.port}/#token={app.session}",
          flush=True)
    print("Loopback-only. Never publish or reverse-proxy this server.", flush=True)
    try:
        server.serve_forever(poll_interval=0.1)
    finally:
        server.server_close()


def main():
    parser = argparse.ArgumentParser(prog="owl-project-ui")
    parser.add_argument("--workspace", required=True, help="parent of explicit local project folders")
    parser.add_argument("--output-root", required=True, help="existing private output directory")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    serve(args.workspace, args.output_root, args.port)


if __name__ == "__main__":
    main()
