"""PocketForge behaviour tests: no network, no model downloads, temp data dir."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings
from app.main import create_app
from app.models import ModelProfile
from app.registry import PROFILES, list_profiles
from app.resources import ResourceError, ResourceManager
from app.router import choose
from app.runtimes import HostedRuntime, LlamaHttpRuntime, MockRuntime
from app.security import SecurityError, safe_join, token_ok
from app.workspaces import WorkspaceManager


class Factory:
    """Inject offline runtimes and record which one was used."""
    def __init__(self):
        self.used = []

    def local(self):
        self.used.append("local")
        return MockRuntime()

    def hosted(self):
        self.used.append("hosted")
        return MockRuntime()


class RegistryTests(unittest.TestCase):
    def test_profiles_cover_small_models_and_quantizations(self):
        self.assertEqual({p.quantization for p in PROFILES.values()}, {"Q4", "Q5"})
        self.assertEqual({p.params_b for p in PROFILES.values()}, {0.5, 1.0, 3.0})
        self.assertTrue(all(p.est_memory_mb > 0 for p in PROFILES.values()))
        self.assertTrue(all(p.context >= 4096 for p in PROFILES.values()))

    def test_task_routing_is_differentiated(self):
        self.assertEqual(choose("classification").params_b, 0.5)
        self.assertEqual(choose("reasoning").params_b, 3.0)
        self.assertEqual(choose("classification", model_id="mid-q5").id, "mid-q5")
        self.assertEqual(choose("classification", mode="hosted").id, "hosted:auto")


class ResourceTests(unittest.TestCase):
    def profile(self, mb=100, suffix=""):
        return ModelProfile(f"p{mb}{suffix}", "test", 0.5, "Q4", 4096, frozenset(), mb)

    def test_budget_rejects_oversized_model(self):
        rm = ResourceManager(50)
        with self.assertRaises(ResourceError):
            rm.ensure_loaded(self.profile(100), lambda p: MockRuntime().load(p))
        self.assertEqual(rm.status()["loaded"], [])

    def test_lru_unloads_oldest_and_reports_memory(self):
        rm = ResourceManager(300, max_loaded=2)
        for mb, suffix in ((100, "a"), (100, "b"), (150, "")):
            rm.ensure_loaded(self.profile(mb, suffix), lambda p: MockRuntime().load(p))
        loaded = [x["id"] for x in rm.status()["loaded"]]
        self.assertNotIn("p100a", loaded)
        self.assertIn("p150", loaded)
        self.assertLessEqual(rm.status()["used_mb_est"], 300)
        rm.unload_all()
        self.assertEqual(rm.status()["used_mb_est"], 0)

    def test_cancel_marks_pending_and_unloads_loaded(self):
        rm = ResourceManager(500)
        p = self.profile(100)
        self.assertFalse(rm.cancel(p.id))     # not loaded yet: mark pending
        with self.assertRaises(ResourceError):
            rm.ensure_loaded(p, lambda p: MockRuntime().load(p))
        p2 = self.profile(101)
        rm.ensure_loaded(p2, lambda p: MockRuntime().load(p2))
        self.assertTrue(rm.cancel(p2.id))


class SecurityTests(unittest.TestCase):
    def test_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            safe_join(root, "a/b.txt")
            for bad in ("../outside", "/etc/passwd", "../../x"):
                with self.assertRaises(SecurityError):
                    safe_join(root, bad)

    def test_token_compare(self):
        self.assertTrue(token_ok("abc", ""))
        self.assertTrue(token_ok("abc", "abc"))
        self.assertFalse(token_ok("", "abc"))
        self.assertFalse(token_ok("wrong", "abc"))


class RuntimeTests(unittest.TestCase):
    def test_hosted_adapter_uses_env_key_never_returns_it(self):
        os.environ["PF_TEST_KEY"] = "super-secret"
        try:
            rt = HostedRuntime("https://host.example/v1", "PF_TEST_KEY")
            seen = {}

            def handler(request):
                seen["auth"] = request.headers.get("authorization")
                return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

            rt._client = httpx.Client(transport=httpx.MockTransport(handler))
            self.assertEqual(rt.generate("hello", 32), "ok")
            self.assertEqual(seen["auth"], "Bearer super-secret")
        finally:
            os.environ.pop("PF_TEST_KEY", None)

    def test_local_llama_adapter_reads_completion(self):
        rt = LlamaHttpRuntime("https://llama.example/v1")
        def handler(request):
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "gguf"}]})
            return httpx.Response(200, json={"choices": [{"text": "local answer"}]})
        rt._client = httpx.Client(transport=httpx.MockTransport(handler))
        profile = PROFILES["tiny-q4"]
        self.assertIs(rt.load(profile), rt)
        self.assertEqual(rt.generate("q", 32), "local answer")

    def test_base_url_normalization_prevents_double_v1(self):
        paths = []
        def handler(request):
            paths.append(request.url.path)
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "gguf"}]})
            return httpx.Response(200, json={"choices": [{"text": "ok"}]})
        for base in ("https://llama.example/v1", "https://llama.example"):
            rt = LlamaHttpRuntime(base)
            rt._client = httpx.Client(transport=httpx.MockTransport(handler))
            rt.load(PROFILES["tiny-q4"])
            rt.generate("q", 8)
        self.assertTrue(all(not p.startswith("//") and p.count("/v1/v1") == 0 for p in paths))
        self.assertEqual(paths[0], "/v1/models")
        self.assertEqual(paths[2], "/v1/models")

    def test_local_adapter_sends_configured_model_name(self):
        seen = {}
        rt = LlamaHttpRuntime("https://llama.example/v1", model="qwen3.5:0.8b")

        def handler(request):
            if request.url.path.endswith("/models"):
                return httpx.Response(200, json={"data": [{"id": "qwen3.5:0.8b"}]})
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"choices": [{"text": "ok"}]})

        rt._client = httpx.Client(transport=httpx.MockTransport(handler))
        rt.load(PROFILES["tiny-q4"])
        self.assertEqual(rt.generate("q", 8), "ok")
        self.assertEqual(seen["body"]["model"], "qwen3.5:0.8b")

    def test_hosted_adapter_sends_configured_model_name(self):
        os.environ["PF_TEST_MODEL_KEY"] = "synthetic"
        try:
            seen = {}
            rt = HostedRuntime("https://host.example/v1", "PF_TEST_MODEL_KEY",
                               model="provider-model")

            def handler(request):
                seen["body"] = json.loads(request.content)
                return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

            rt._client = httpx.Client(transport=httpx.MockTransport(handler))
            rt.load(PROFILES["hosted:auto"] if "hosted:auto" in PROFILES else PROFILES["tiny-q4"])
            self.assertEqual(rt.generate("q", 8), "ok")
            self.assertEqual(seen["body"]["model"], "provider-model")
        finally:
            os.environ.pop("PF_TEST_MODEL_KEY", None)

    def test_settings_expose_model_names_without_keys(self):
        with patch.dict(os.environ, {"POCKETFORGE_LLAMA_MODEL": "local-model",
                                     "POCKETFORGE_HOSTED_MODEL": "remote-model"}, clear=False):
            public = Settings().public_dict()
        self.assertEqual(public["local_model"], "local-model")
        self.assertEqual(public["hosted_model"], "remote-model")
        self.assertNotIn("key_env", public)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = Settings(data_dir=Path(self.tmp.name) / "data",
                                 memory_budget_mb=2048,
                                 llama_base_url="https://llama.example/v1")
        self.factory = Factory()
        self.client = TestClient(create_app(self.settings, self.factory))

    def tearDown(self):
        self.tmp.cleanup()

    def test_health_profiles_and_workspace_crud(self):
        h = self.client.get("/api/health").json()
        self.assertEqual(h["status"], "ok")
        self.assertFalse(h["settings"]["hosted_available"])
        self.assertTrue(h["settings"]["local_available"])
        self.assertEqual(len(self.client.get("/api/profiles").json()["profiles"]), 6)
        r = self.client.post("/api/workspaces", json={"name": "demo"})
        self.assertEqual(r.status_code, 201)
        files = self.client.get("/api/workspaces/demo/files").json()["files"]
        self.assertIn("README.md", files)
        w = self.client.put("/api/workspaces/demo/file",
                            json={"path": "src/main.py", "content": "print(1)"})
        self.assertEqual(w.status_code, 200)
        self.assertEqual(self.client.get("/api/workspaces/demo/file",
                                          params={"path": "src/main.py"}).json()["content"],
                         "print(1)")
        self.assertEqual(self.client.get("/api/workspaces",
                                         ).json()["workspaces"][0]["name"], "demo")
        self.assertTrue(self.client.delete("/api/workspaces/demo/file",
                                           params={"path": "src/main.py"}).json()["removed"])

    def test_path_traversal_is_rejected_by_api(self):
        self.client.post("/api/workspaces", json={"name": "demo"})
        r = self.client.put("/api/workspaces/demo/file",
                            json={"path": "../../escape.txt", "content": "x"})
        self.assertEqual(r.status_code, 400)

    def test_local_task_uses_local_runtime_and_records_metrics(self):
        r = self.client.post("/api/tasks/run", json={
            "task": "classification", "prompt": "classify this", "mode": "local"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["runtime"], "mock")
        self.assertEqual(body["profile_id"], "tiny-q4")
        self.assertIn("classify this", body["text"])
        self.assertEqual(self.factory.used, ["local"])
        jobs = self.client.get("/api/status").json()["recent_jobs"]
        self.assertEqual(len(jobs), 1)
        self.assertIn("latency_ms", jobs[0])

    def test_hosted_mode_requires_consent_for_source(self):
        self.client.post("/api/workspaces", json={"name": "demo"})
        self.client.put("/api/workspaces/demo/file", json={
            "path": "secret.py", "content": "PRIVATE SOURCE"})
        body = {"task": "debugging", "prompt": "fix", "mode": "hosted",
                "workspace": "demo", "file": "secret.py"}
        r = self.client.post("/api/tasks/run", json=body)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.factory.used, [])
        body["allow_escalation"] = True
        r = self.client.post("/api/tasks/run", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.factory.used, ["hosted"])
        self.assertIn("PRIVATE SOURCE", r.json()["text"])

    def test_unload_releases_resources(self):
        self.client.post("/api/tasks/run", json={"task": "completion",
                                                  "prompt": "hi", "mode": "local"})
        self.assertEqual(len(self.client.get("/api/health").json()["resources"]["loaded"]), 1)
        out = self.client.post("/api/models/unload", json={}).json()
        self.assertEqual(out["unloaded"], 1)
        self.assertEqual(out["resources"]["used_mb_est"], 0)

    def test_auth_token_required_when_set(self):
        self.settings.api_token = "secret-token"
        client = TestClient(create_app(self.settings, self.factory))
        self.assertEqual(client.get("/api/health").status_code, 401)
        self.assertEqual(client.get("/api/health",
                         headers={"Authorization": "Bearer secret-token"}).status_code, 200)

    def test_local_mode_rejects_hosted_profile(self):
        r = self.client.post("/api/tasks/run", json={
            "task": "completion", "prompt": "x", "mode": "local", "model_id": "hosted:auto"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("local-only", r.json()["detail"])
        self.assertEqual(self.factory.used, [])

    def test_invalid_max_tokens_is_clamped(self):
        class Capture(MockRuntime):
            def generate(self, prompt, max_tokens, cancel=None):
                self.seen = max_tokens
                return super().generate(prompt, max_tokens, cancel)

        runtime = Capture()

        class CaptureFactory(Factory):
            def local(self):
                self.used.append("local")
                return runtime

        client = TestClient(create_app(self.settings, CaptureFactory()))
        r = client.post("/api/tasks/run", json={"task": "completion", "prompt": "x",
                                                "mode": "local", "max_tokens": -5})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(runtime.seen, 1)


if __name__ == "__main__":
    unittest.main()
