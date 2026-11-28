"""Small-model profiles (0.5B–3B, Q4/Q5). Catalog only — no downloads."""
from .models import ModelProfile

CAPABILITIES = {
    "completion", "explanation", "classification", "debugging", "reasoning",
}


def _memory(params_b: float, quantization: str) -> int:
    bits = 4.5 if quantization == "Q5" else 4.0
    # weights + runtime/KV-cache headroom
    return int(params_b * 1_000_000_000 * bits / 8 / 1024 / 1024 * 1.35)


def _profile(model_id, label, params_b, quant, context, caps):
    return ModelProfile(model_id, label, params_b, quant, context, frozenset(caps),
                        _memory(params_b, quant), f"{label}-{quant}.gguf")


PROFILES = {
    p.id: p for p in [
        _profile("tiny-q4", "0.5B", 0.5, "Q4", 4096,
                 ["completion", "classification", "explanation"]),
        _profile("tiny-q5", "0.5B", 0.5, "Q5", 4096,
                 ["completion", "classification", "explanation"]),
        _profile("small-q4", "1B", 1.0, "Q4", 8192,
                 ["completion", "classification", "explanation", "debugging"]),
        _profile("small-q5", "1B", 1.0, "Q5", 8192,
                 ["completion", "classification", "explanation", "debugging"]),
        _profile("mid-q4", "3B", 3.0, "Q4", 16384,
                 ["completion", "explanation", "debugging", "reasoning"]),
        _profile("mid-q5", "3B", 3.0, "Q5", 16384,
                 ["completion", "explanation", "debugging", "reasoning"]),
    ]}


def list_profiles() -> list:
    return [{"id": p.id, "label": p.label, "quantization": p.quantization,
             "context": p.context, "capabilities": sorted(p.capabilities),
             "est_memory_mb": p.est_memory_mb, "gguf_hint": p.gguf_hint}
            for p in sorted(PROFILES.values(), key=lambda x: (x.params_b, x.quantization))]


def get_profile(model_id: str):
    return PROFILES.get(model_id)
