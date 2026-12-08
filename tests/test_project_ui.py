"""Local browser shell: end-to-end HTTP, drift and browser-origin isolation."""
import http.client
import json
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

from workledger.project_ui import Application, make_handler
from workledger.portable import canonical


class ProjectUITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-ui-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.out = self.root / "output"
        self.out.mkdir(mode=0o700)
        self.project = self.workspace / "Synthetic"
        self.project.mkdir()
        (self.project / "CLAUDE.md").write_text("# Approved synthetic fixture\n")
        (self.project / "spec.json").write_text('{"goal":"offline tasks"}')
        (self.project / "notes.md").write_text("hello")
        (self.project / ".env").write_text("DONT_EXPORT=1")
        self.app = Application(self.workspace, self.out)
        self.server = HTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.app.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, payload=None, *, token=None, origin=None, host=None,
                raw=None, ctype="application/json"):
        conn = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=4)
        headers = {}
        if payload is not None or raw is not None:
            headers["Content-Type"] = ctype
            headers["X-OWL-Session"] = self.app.session if token is None else token
            headers["Origin"] = origin or ("http://127.0.0.1:" + str(self.app.port))
        if host:
            headers["Host"] = host
        body = (canonical(payload) if payload is not None else raw) or None
        conn.request("POST" if (payload is not None or raw is not None) else "GET",
                     path, body=body, headers=headers)
        response = conn.getresponse()
        data = response.read()
        result = (json.loads(data) if response.getheader("Content-Type", "").startswith(
            "application/json") else data.decode("utf-8"))
        status = response.status
        headers = dict(response.getheaders())
        conn.close()
        return status, result, headers

    def start_payload(self):
        return {
            "project": "Synthetic", "files": ["CLAUDE.md", "spec.json", "notes.md"],
            "source_file": "spec.json", "goal": "Preserve these requirements",
            "provider": "gemini", "model": "gemini-2.5-flash",
        }

    def test_server_host_origin_and_session_isolation(self):
        status, _, _ = self.request("/api/projects", {}, token="wrong")
        self.assertEqual(status, 403)
        status, _, _ = self.request("/api/projects", {},
                                    origin="http://evil.example")
        self.assertEqual(status, 403)
        status, _, _ = self.request("/api/projects", {},
                                    host="owl.attacker.example")
        self.assertEqual(status, 403)
        status, _, _ = self.request("/", host="owl.attacker.example")
        self.assertEqual(status, 403)
        status, body, headers = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Перенос проекта", body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn(self.app.session, body)
        for asset in ("/app.js", "/app.css"):
            status, body, _ = self.request(asset)
            self.assertEqual(status, 200)
            self.assertNotIn(self.app.session, body)

    def test_list_projects_and_candidates_is_scoped(self):
        (self.workspace / "SecretOutside").symlink_to(self.project, target_is_directory=True)
        status, body, _ = self.request("/api/projects", {})
        self.assertEqual(status, 200)
        self.assertEqual(body["projects"], ["Synthetic"])
        status, body, _ = self.request("/api/files", {"project": "Synthetic"})
        self.assertEqual(status, 200)
        self.assertEqual(body["files"], ["CLAUDE.md", "notes.md", "spec.json"])
        status, _, _ = self.request("/api/files", {"project": "../Synthetic"})
        self.assertEqual(status, 400)

    def test_full_preview_confirm_verify_and_continuation(self):
        status, preview, _ = self.request("/api/preview", self.start_payload())
        self.assertEqual(status, 200)
        self.assertEqual(preview["preview"]["file_count"], 3)
        self.assertNotIn("offline tasks", json.dumps(preview))
        status, _, _ = self.request("/api/prepare", {
            "review_id": preview["review_id"],
            "consent_plaintext": False,
            "consent_provider": True,
        })
        self.assertEqual(status, 400)
        status, prepared, _ = self.request("/api/prepare", {
            "review_id": preview["review_id"],
            "consent_plaintext": True, "consent_provider": True,
        })
        self.assertEqual(status, 200)
        self.assertEqual(prepared["result"]["status"], "PROJECT_REQUEST_READY_OFFLINE")
        self.assertEqual(prepared["result"]["provider_calls"], 0)
        self.assertTrue(Path(prepared["package_path"]).is_relative_to(self.out))
        identifier = prepared["package_id"]
        status, verified, _ = self.request("/api/verify", {"package_id": identifier})
        self.assertEqual(status, 200)
        self.assertEqual(verified["verification"]["status"],
                         "VERIFIED_PROJECT_SOURCE_IN_DESTINATION_REQUEST")
        reply = {"candidates": [{"finishReason": "STOP", "content": {
            "role": "model", "parts": [{"text": "Synthetic offline continuation"}]}}]}
        status, _, _ = self.request("/api/next", {
            "package_id": identifier, "response_json": json.dumps(reply),
            "provider": "openai", "model": "gpt-4.1-mini",
            "acknowledge_unverified_response": False,
        })
        self.assertEqual(status, 400)
        status, further, _ = self.request("/api/next", {
            "package_id": identifier, "response_json": json.dumps(reply),
            "provider": "openai", "model": "gpt-4.1-mini",
            "acknowledge_unverified_response": True,
        })
        self.assertEqual(status, 200)
        self.assertEqual(further["result"]["completed_hops"], 1)
        self.assertFalse(further["result"]["model_response_origin_authenticated"])
        status, checked, _ = self.request(
            "/api/verify", {"package_id": further["package_id"]})
        self.assertEqual(status, 200)
        self.assertEqual(checked["verification"]["status"],
                         "VERIFIED_OFFLINE_PROJECT_FLOW")
        self.assertFalse(list(self.out.glob(".response-*.json")))

    def test_changed_secondary_file_cannot_use_old_preview(self):
        _, preview, _ = self.request("/api/preview", self.start_payload())
        (self.project / "notes.md").write_text("tampered after preview")
        status, response, _ = self.request("/api/prepare", {
            "review_id": preview["review_id"],
            "consent_plaintext": True, "consent_provider": True,
        })
        self.assertEqual(status, 400)
        self.assertIn("re-preview", response["error"])
        self.assertFalse(list(self.out.glob("handoff-*")))

    def test_invalid_package_and_json_are_denied(self):
        status, _, _ = self.request(
            "/api/verify", {"package_id": "../../etc/passwd"})
        self.assertEqual(status, 400)
        status, _, _ = self.request(
            "/api/projects", raw=b'{"test":1,"test":2}')
        self.assertEqual(status, 400)
        status, _, _ = self.request("/api/projects", raw=b"x" * 100000)
        self.assertEqual(status, 413)

    def test_session_url_not_in_http_body_and_secrets_not_exported(self):
        _, preview, _ = self.request("/api/preview", self.start_payload())
        data = json.dumps(preview)
        self.assertNotIn("DONT_EXPORT", data)
        self.assertNotIn(self.app.session, data)


if __name__ == "__main__":
    unittest.main()
