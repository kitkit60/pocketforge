"""Settings resolved from environment; no secrets are stored in files."""
import os
from dataclasses import dataclass, field
from pathlib import Path


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(
        os.environ.get("POCKETFORGE_DATA_DIR", str(Path.home() / ".pocketforge"))))
    memory_budget_mb: int = field(default_factory=lambda: _int_env("POCKETFORGE_MEMORY_BUDGET_MB", 2048))
    llama_base_url: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_LLAMA_URL", ""))
    llama_model: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_LLAMA_MODEL", ""))
    hosted_base_url: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_HOSTED_BASE_URL", ""))
    hosted_key_env: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_HOSTED_KEY_ENV", ""))
    hosted_model: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_HOSTED_MODEL", ""))
    api_token: str = field(default_factory=lambda: os.environ.get("POCKETFORGE_API_TOKEN", ""))
    max_tokens: int = field(default_factory=lambda: _int_env("POCKETFORGE_MAX_TOKENS", 512))

    @property
    def hosted_configured(self) -> bool:
        return bool(self.hosted_base_url and self.hosted_key_env
                    and os.environ.get(self.hosted_key_env))

    @property
    def local_configured(self) -> bool:
        return bool(self.llama_base_url)

    def public_dict(self) -> dict:
        """Never include keys, tokens or key names in status output."""
        return {"data_dir": str(self.data_dir), "memory_budget_mb": self.memory_budget_mb,
                "local_available": self.local_configured,
                "local_model": self.llama_model,
                "hosted_available": self.hosted_configured,
                "hosted_model": self.hosted_model,
                "auth_enabled": bool(self.api_token), "max_tokens": self.max_tokens}
