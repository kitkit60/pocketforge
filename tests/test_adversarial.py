"""Adversarial / regression tests for PocketForge.

Offline: no network, no model downloads, disposable temp data dirs.
Run with: python3 -m unittest discover -s tests -v
"""
import os
import random
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.main import MAX_REQUEST_BYTES, create_app
from app.models import ModelProfile
from app.resources import ResourceError
from app.runtimes import HostedRuntime, LlamaHttpRuntime, MockRuntime
from app.security import SecurityError, safe_join
from app.store import JsonStore
from app.workspaces import WorkspaceManager

STATIC = ROOT / "static"


class MockFactory:
    """Offline runtimes; records which adapter was used."""
    def __init__(self):
        self.used = []
        self.local_runtime = None
        self.hosted_runtime = None

    def local(self):
        self.used.append("local")
        self.local_runtime = self.local_runtime or MockRuntime()
        return self.local_runtime

    def hosted(self):
        self.used.append("hosted")
        self.hosted_runtime = self.hosted_runtime or MockRuntime()
        return self.hosted_runtime


class BaseApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.factory = MockFactory()

    def tearDown(self):
        self.tmp.cleanup()

    def client(self, **settings):
        cfg = dict(data_dir=self.data, llama_base_url="http://llama.invalid/v1",
                   hosted_base_url="http://host.invalid/v1",
                   hosted_key_env="PF_ADVERSARIAL_KEY", hosted_model="mock-model")
        cfg.update(settings)
        return TestClient(create_app(Settings(**cfg), self.factory),
                          raise_server_exceptions=False)


class SecurityRegressionTests(BaseApiTest):
    def test_frontend_never_uses_innerhtml(self):
        source = (STATIC / "app.js").read_text()
        self.assertNotIn(".innerHTML", source)
        self.assertNotIn("innerHTML =", source)
        self.assertIn("textContent", source)
        self.assertIn("replaceChildren", source)
        html = (STATIC / "index.html").read_text()
        self.assertIn('/static/app.js', html)  # script externalised for CSP

    def test_csp_and_clickjacking_headers_present(self):
        c = self.client()
        r = c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("default-src 'self'", r.headers["content-security-policy"])
        self.assertIn("script-src 'self'", r.headers["content-security-policy"])
        self.assertIn("frame-ancestors 'none'", r.headers["content-security-policy"])
        self.assertEqual(r.headers["x-frame-options"], "DENY")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(r.headers["referrer-policy"], "no-referrer")

    def test_malicious_filename_is_returned_as_data_not_executed(self):
        c = self.client()
        c.post("/api/workspaces", json={"name": "demo"})
        payload = 'evil<img src=x onerror=alert(1)>.txt'
        self.assertEqual(c.put("/api/workspaces/demo/file",
                               json={"path": payload, "content": "x"}).status_code, 200)
        files = c.get("/api/workspaces/demo/files").json()["files"]
        self.assertIn(payload, files)
        # The browser layer escapes it (test_frontend_never_uses_innerhtml).

    def test_error_detail_reflects_untrusted_name_as_json_string(self):
        c = self.client()
        payload = '<img src=x onerror=alert(1)>'
        r = c.get("/api/workspaces/" + payload + "/file", params={"path": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.headers["content-type"].split(";")[0], "application/json")
        self.assertIn(payload, r.json()["detail"])

    def test_requests_over_limit_are_rejected(self):
        c = self.client()
        c.post("/api/workspaces", json={"name": "demo"})
        huge = "A" * (MAX_REQUEST_BYTES + 1)
        r = c.put("/api/workspaces/demo/file", json={"path": "big", "content": huge})
        self.assertEqual(r.status_code, 413)
        self.assertEqual(r.json()["detail"], "request body too large")

    def test_oversized_declared_length_rejected_before_body_read(self):
        c = self.client()
        r = c.put("/api/workspaces/demo/file",
                  content=b"x", headers={"Content-Type": "application/json",
                                         "Content-Length": str(MAX_REQUEST_BYTES + 10)})
        self.assertIn(r.status_code, (413, 400))

    def test_symlink_escape_rejected(self):
        ws = self.data / "workspaces" / "demo"
        ws.mkdir(parents=True, exist_ok=True)
        target = self.data / "outside.txt"
        target.write_text("SECRET")
        (ws / "link").symlink_to(target)
        mgr = WorkspaceManager(self.data)
        with self.assertRaises(SecurityError):
            mgr.read("demo", "link")

    def test_null_byte_absolute_and_traversal_rejected(self):
        ws = self.data / "workspaces" / "demo"
        ws.mkdir(parents=True, exist_ok=True)
        for bad in ("a\x00b", "/etc/passwd", "../../outside"):
            with self.assertRaises(SecurityError):
                safe_join(ws, bad)
        # A literal backslash filename is valid on POSIX and must stay inside root.
        inside = safe_join(ws, "..\\..\\..\\etc\\passwd")
        self.assertEqual(inside.parent, ws.resolve())

    def test_fuzz_paths_never_escape_root(self):
        ws = self.data / "workspaces" / "demo"
        ws.mkdir(parents=True, exist_ok=True)
        alphabet = "abc./\\ \x00<>é中-_"
        rng = random.Random(1337)
        for _ in range(400):
            value = "".join(rng.choice(alphabet) for _ in range(rng.randint(1, 24)))
            try:
                resolved = safe_join(ws, value)
            except SecurityError:
                continue
            self.assertEqual(ws.resolve(), resolved.parent if resolved.parent == ws.resolve() else ws.resolve())
            self.assertTrue(resolved == ws.resolve() or ws.resolve() in resolved.parents)

    def test_token_required_on_every_api_route(self):
        c = self.client(api_token="secret-token")
        for path in ("/api/health", "/api/profiles", "/api/workspaces",
                     "/api/status", "/api/workspaces/demo/files"):
            self.assertEqual(c.get(path).status_code, 401, path)
        self.assertEqual(c.get("/api/health",
                               headers={"Authorization": "Bearer secret-token"}).status_code, 200)


class RuntimeFailureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.key = "PF_ADVERSARIAL_RUNTIME_KEY"
        os.environ[self.key] = "synthetic-key"

    def tearDown(self):
        os.environ.pop(self.key, None)
        self.tmp.cleanup()

    def _app(self, runtime, mode="hosted"):
        class Factory:
            def local(self): return runtime
            def hosted(self): return runtime
        settings = Settings(data_dir=Path(self.tmp.name),
                            llama_base_url="http://llama.invalid/v1",
                            hosted_base_url="http://host.invalid/v1",
                            hosted_key_env=self.key, hosted_model="m")
        return TestClient(create_app(settings, Factory()), raise_server_exceptions=False), mode

    def _post(self, client, mode="hosted"):
        return client.post("/api/tasks/run", json={
            "task": "completion", "prompt": "x", "mode": mode, "allow_escalation": True})

    def test_invalid_json_is_translated_to_502(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, text="NOT JSON"))
        rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
        rt._client = httpx.Client(transport=transport)
        c, _ = self._app(rt)
        r = self._post(c)
        self.assertEqual(r.status_code, 502)
        self.assertIn("invalid JSON", r.json()["detail"])

    def test_non_object_json_is_translated_to_502(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=[1, 2, 3]))
        rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
        rt._client = httpx.Client(transport=transport)
        c, _ = self._app(rt)
        r = self._post(c)
        self.assertEqual(r.status_code, 502)
        self.assertIn("unexpected response object", r.json()["detail"])

    def test_missing_choices_is_translated_to_502(self):
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json={}))
        rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
        rt._client = httpx.Client(transport=transport)
        c, _ = self._app(rt)
        r = self._post(c)
        self.assertEqual(r.status_code, 502)
        self.assertIn("no usable choice", r.json()["detail"])

    def test_provider_status_codes_become_502(self):
        for code in (401, 403, 404, 413, 429, 500, 503):
            def handler(req, code=code):
                return httpx.Response(code, json={"error": "x"}, headers={"Retry-After": "7"})
            rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
            rt._client = httpx.Client(transport=httpx.MockTransport(handler))
            c, _ = self._app(rt)
            r = self._post(c)
            self.assertEqual(r.status_code, 502, code)
            self.assertIn("inference failed", r.json()["detail"])
            if code == 429:
                self.assertIn("retry after 7", r.json()["detail"])

    def test_empty_output_is_valid_not_a_500(self):
        rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
        rt._client = httpx.Client(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})))
        c, _ = self._app(rt)
        r = self._post(c)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "")

    def test_hosted_client_is_closed_after_task(self):
        rt = HostedRuntime("http://host.invalid/v1", self.key, model="m")
        rt._client = httpx.Client(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})))
        closed = []
        original = rt.close
        def tracked_close():
            closed.append(1)
            original()
        rt.close = tracked_close
        c, _ = self._app(rt)
        r = self._post(c)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(closed), 1)

    def test_local_adapter_malformed_models_response_is_502(self):
        rt = LlamaHttpRuntime("http://llama.invalid/v1")
        rt._client = httpx.Client(transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="nope")))
        c, _ = self._app(rt)
        r = self._post(c, mode="local")
        self.assertEqual(r.status_code, 502)
        self.assertIn("invalid JSON", r.json()["detail"])


class ResourceConcurrencyTests(unittest.TestCase):
    def profile(self, mb=100, suffix=""):
        return ModelProfile(f"c{mb}{suffix}", "test", 0.5, "Q4", 4096, frozenset(), mb)

    def test_status_not_blocked_during_slow_load(self):
        from app.resources import ResourceManager
        rm = ResourceManager(500)
        started = threading.Event()
        release = threading.Event()

        def loader(p):
            started.set()
            release.wait(5)
            return MockRuntime()

        t = threading.Thread(target=lambda: rm.ensure_loaded(self.profile(), loader))
        t.start()
        self.assertTrue(started.wait(3))
        begin = time.monotonic()
        status = rm.status()
        elapsed = time.monotonic() - begin
        release.set()
        t.join(3)
        self.assertEqual(status["loaded"], [])
        self.assertLess(elapsed, 1.0, "status was blocked by in-flight load")

    def test_cancel_during_load_prevents_loaded_entry(self):
        from app.resources import ResourceManager
        rm = ResourceManager(500)
        started = threading.Event()
        release = threading.Event()

        def loader(p):
            started.set()
            release.wait(5)
            return MockRuntime()

        errors = []
        def worker():
            try:
                rm.ensure_loaded(self.profile(), loader)
            except Exception as e:
                errors.append(e)
        t = threading.Thread(target=worker)
        t.start()
        self.assertTrue(started.wait(3))
        rm.cancel("c100")
        release.set()
        t.join(3)
        self.assertEqual(len(errors), 1)
        self.assertEqual(rm.status()["loaded"], [])

    def test_concurrent_loads_of_same_profile_are_coalesced(self):
        from app.resources import ResourceManager
        rm = ResourceManager(500)
        calls = []
        lock = threading.Lock()
        def loader(p):
            with lock:
                calls.append(1)
            time.sleep(0.15)
            return MockRuntime()
        threads = [threading.Thread(target=lambda: rm.ensure_loaded(self.profile(), loader))
                   for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(3)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(rm.status()["loaded"]), 1)


class BudgetAndSecretTests(unittest.TestCase):
    def test_concurrent_loads_cannot_exceed_memory_budget(self):
        from app.resources import ResourceManager
        rm = ResourceManager(150)
        started = threading.Event()
        release = threading.Event()
        errors = []

        def loader(p):
            started.set()
            release.wait(5)
            return MockRuntime()

        def worker(pid):
            p = ModelProfile(pid, "test", 0.5, "Q4", 4096, frozenset(), 100)
            try:
                rm.ensure_loaded(p, loader)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(pid,)) for pid in ("p1", "p2")]
        for thread in threads:
            thread.start()
        self.assertTrue(started.wait(3))
        release.set()
        for thread in threads:
            thread.join(5)
        status = rm.status()
        self.assertEqual(len(status["loaded"]), 1, status)
        self.assertLessEqual(status["used_mb_est"], 150)
        self.assertTrue(any(isinstance(exc, ResourceError) for exc in errors), errors)

    def test_public_config_never_exposes_secret_names_or_values(self):
        os.environ["PF_SECRET_VALUE"] = "TOP-SECRET-PROVIDER-KEY"
        try:
            settings = Settings(hosted_key_env="PF_SECRET_VALUE", api_token="LOCAL-API-TOKEN")
            blob = str(settings.public_dict())
            self.assertNotIn("TOP-SECRET-PROVIDER-KEY", blob)
            self.assertNotIn("PF_SECRET_VALUE", blob)
            self.assertNotIn("LOCAL-API-TOKEN", blob)
        finally:
            os.environ.pop("PF_SECRET_VALUE", None)


class IntegrityTests(BaseApiTest):
    def test_failed_write_does_not_corrupt_existing_file(self):
        mgr = WorkspaceManager(self.data)
        mgr.create("demo")
        mgr.write("demo", "a.txt", "ORIGINAL")
        with patch("app.workspaces.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                mgr.write("demo", "a.txt", "CORRUPTED")
        self.assertEqual(mgr.read("demo", "a.txt"), "ORIGINAL")
        self.assertEqual(list((self.data / "workspaces" / "demo").glob("*.pf-tmp")), [])

    def test_corrupt_state_json_recovers_to_default(self):
        store = JsonStore(self.data / "state.json", {"jobs": []})
        (self.data / "state.json").write_text("{broken")
        self.assertEqual(store.load(), {"jobs": []})

    def test_concurrent_job_appends_do_not_lose_records(self):
        from app.main import create_app
        settings = Settings(data_dir=self.data)
        app = create_app(settings, MockFactory())
        c = TestClient(app, raise_server_exceptions=False)
        def worker():
            c.post("/api/tasks/run", json={"task": "completion", "prompt": "x", "mode": "local"})
        threads = [threading.Thread(target=worker) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        jobs = c.get("/api/status").json()["recent_jobs"]
        self.assertEqual(len(jobs), 12)

    def test_context_limit_rejected(self):
        c = self.client()
        r = c.post("/api/tasks/run", json={
            "task": "completion", "prompt": "word " * 9000, "mode": "local"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("context", r.json()["detail"])

    def test_invalid_json_and_wrong_types_are_422(self):
        c = self.client()
        self.assertEqual(c.post("/api/tasks/run", content=b"{broken",
                         headers={"Content-Type": "application/json"}).status_code, 422)
        self.assertEqual(c.post("/api/tasks/run", json=[]).status_code, 422)
        self.assertEqual(c.post("/api/tasks/run", json={
            "task": "completion", "prompt": None, "mode": "local"}).status_code, 422)

    def test_unicode_filename_roundtrip(self):
        c = self.client()
        c.post("/api/workspaces", json={"name": "unicode"})
        name = "নাম-🚀.txt"
        self.assertEqual(c.put("/api/workspaces/unicode/file",
                               json={"path": name, "content": "বাংলা"}).status_code, 200)
        self.assertEqual(c.get("/api/workspaces/unicode/file",
                               params={"path": name}).json()["content"], "বাংলা")

    def test_reinstall_style_data_preservation(self):
        mgr = WorkspaceManager(self.data)
        mgr.create("keep")
        mgr.write("keep", "nested/deep/file.txt", "survives")
        # Simulate a fresh app instance pointing at the same data dir.
        mgr2 = WorkspaceManager(self.data)
        self.assertEqual(mgr2.read("keep", "nested/deep/file.txt"), "survives")


if __name__ == "__main__":
    unittest.main()
