"""Domain types shared by registry, router, runtimes and API."""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class ModelProfile:
    id: str
    label: str
    params_b: float
    quantization: str          # Q4 / Q5
    context: int
    capabilities: frozenset
    est_memory_mb: int
    gguf_hint: str = ""        # naming hint only; never downloaded automatically


@dataclass
class GenerationResult:
    text: str
    profile_id: str
    mode: str
    runtime: str
    latency_ms: int
    load_ms: int = 0
    est_memory_mb: int = 0
    prompt_tokens_est: int = 0
    error: Optional[str] = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()
                if k != "error"} | ({"error": self.error} if self.error else {})


@dataclass
class TaskRequest:
    task: str
    prompt: str
    mode: str = "hybrid"           # local | hosted | hybrid
    model_id: Optional[str] = None
    workspace: Optional[str] = None
    max_tokens: int = 0
    allow_escalation: bool = False  # consent to send source/code to a hosted provider
    context: str = ""               # optional source snippet; sent out only with consent


@dataclass
class WorkspaceInfo:
    name: str
    files: List[str] = field(default_factory=list)
