"""Runtime adapters: local llama.cpp HTTP, hosted OpenAI-compatible, and test mock."""
import os
import time
from typing import Callable, Optional

import httpx

from .models import ModelProfile


def _raise_provider_error(response: httpx.Response, provider: str) -> None:
    """Translate provider HTTP errors, preserving Retry-After guidance."""
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if response.status_code == 429:
            retry_after = response.headers.get("retry-after", "")
            suffix = f"; retry after {retry_after}" if retry_after else ""
            raise RuntimeError(f"{provider} provider rate limited (429){suffix}") from exc
        raise


def _response_object(response: httpx.Response, provider: str) -> dict:
    """Parse a provider response, turning malformed data into a safe RuntimeError."""
    try:
        data = response.json()
    except (ValueError, TypeError) as exc:
        raise RuntimeError(f"{provider} provider returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"{provider} provider returned an unexpected response object")
    return data


def _first_choice(data: dict, provider: str) -> dict:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise RuntimeError(f"{provider} provider returned no usable choice")
    return choices[0]


def _choice_text(choice: dict, provider: str) -> str:
    text = choice.get("text")
    if not isinstance(text, str):
        message = choice.get("message")
        text = message.get("content") if isinstance(message, dict) else None
    if not isinstance(text, str):
        raise RuntimeError(f"{provider} provider returned a malformed completion")
    return text.strip()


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
        _raise_provider_error(r, "local")
        data = _response_object(r, "local")
        models = data.get("data")
        if not isinstance(models, list) or not models:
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
        _raise_provider_error(r, "local")
        data = _response_object(r, "local")
        return _choice_text(_first_choice(data, "local"), "local")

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
        _raise_provider_error(r, "hosted")
        data = _response_object(r, "hosted")
        return _choice_text(_first_choice(data, "hosted"), "hosted")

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
