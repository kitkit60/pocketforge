"""Runtime adapters: local llama.cpp HTTP, hosted OpenAI-compatible, and test mock."""
import os
import time
from typing import Callable, Optional

import httpx

from .models import ModelProfile


class Runtime:
    name = "base"

    def load(self, profile: ModelProfile):
        raise NotImplementedError

    def generate(self, prompt: str, max_tokens: int,
                 cancel: Optional[Callable[[], bool]] = None) -> str:
        raise NotImplementedError

    def close(self):
        pass


class LlamaHttpRuntime(Runtime):
    """Talks to a user-started llama.cpp `llama-server` (OpenAI-compatible)."""

    name = "llama.cpp"

    def __init__(self, base_url: str, timeout: float = 120.0, model: str = ""):
        self.base_url = base_url.rstrip("/")
        # Accept both a provider root and an already-/v1-suffixed URL.
        self.prefix = "" if self.base_url.endswith("/v1") else "/v1"
        self.model = model
        self._client = httpx.Client(timeout=timeout)

    def load(self, profile: ModelProfile):
        # On-demand: the runtime owns the GGUF; we only verify readiness.
        r = self._client.get(self.base_url + self.prefix + "/models")
        r.raise_for_status()
        if not r.json().get("data"):
            raise RuntimeError("runtime reports no loaded model")
        self.model = self.model or profile.gguf_hint[:-5] or profile.id
        return self

    def generate(self, prompt, max_tokens, cancel=None):
        if cancel and cancel():
            raise RuntimeError("cancelled before generation")
        if not self.model:
            raise RuntimeError("local model name is not configured")
        r = self._client.post(self.base_url + self.prefix + "/completions", json={
            "model": self.model, "prompt": prompt,
            "max_tokens": max_tokens, "temperature": 0.2})
        r.raise_for_status()
        data = r.json()
        choices = data.get("choices") or [{}]
        return (choices[0].get("text") or choices[0].get("message", {}).get("content") or "").strip()

    def close(self):
        self._client.close()


class HostedRuntime(Runtime):
    """OpenAI-compatible hosted provider; key stays server-side in env."""

    name = "hosted"

    def __init__(self, base_url: str, key_env: str, timeout: float = 60.0, model: str = ""):
        self.base_url = base_url.rstrip("/")
        self.prefix = "" if self.base_url.endswith("/v1") else "/v1"
        self.key_env = key_env
        # Default keeps direct-adapter use working; load()/env can override it.
        self.model = model or "hosted:auto"
        self._client = httpx.Client(timeout=timeout)

    def _key(self) -> str:
        key = os.environ.get(self.key_env, "") if self.key_env else ""
        if not key:
            raise RuntimeError("hosted credentials are not configured on the server")
        return key

    def load(self, profile: ModelProfile):
        self._key()  # fail fast without making a paid/unauthorised request
        self.model = self.model or profile.id
        return self

    def generate(self, prompt, max_tokens, cancel=None):
        if cancel and cancel():
            raise RuntimeError("cancelled before generation")
        if not self.model:
            raise RuntimeError("hosted model name is not configured")
        r = self._client.post(self.base_url + self.prefix + "/chat/completions",
                              headers={"Authorization": "Bearer " + self._key()},
                              json={"model": self.model,
                                    "messages": [{"role": "user", "content": prompt}],
                                    "max_tokens": max_tokens, "temperature": 0.2})
        r.raise_for_status()
        data = r.json()
        choices = data.get("choices") or [{}]
        return (choices[0].get("message", {}).get("content") or "").strip()

    def close(self):
        self._client.close()


class MockRuntime(Runtime):
    """Deterministic offline runtime for tests and UI development only."""

    name = "mock"

    def load(self, profile: ModelProfile):
        time.sleep(0)  # no artificial delay
        return self

    def generate(self, prompt, max_tokens, cancel=None):
        if cancel and cancel():
            raise RuntimeError("cancelled before generation")
        return f"[mock:{max_tokens}] {prompt[:240]}"


class RuntimeFactory:
    def __init__(self, settings):
        self.settings = settings

    def local(self):
        if not self.settings.local_configured:
            raise RuntimeError("local runtime not configured (set POCKETFORGE_LLAMA_URL)")
        return LlamaHttpRuntime(self.settings.llama_base_url, model=self.settings.llama_model)

    def hosted(self):
        if not self.settings.hosted_base_url or not self.settings.hosted_key_env:
            raise RuntimeError("hosted runtime not configured")
        return HostedRuntime(self.settings.hosted_base_url, self.settings.hosted_key_env,
                             model=self.settings.hosted_model)
