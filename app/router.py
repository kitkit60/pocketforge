"""Task-specific routing to small model profiles; selection stays configurable."""
from typing import Optional

from .models import ModelProfile
from .registry import PROFILES

HOSTED_PROFILE = ModelProfile("hosted:auto", "hosted", 0, "-", 32768,
                              frozenset({"completion", "explanation", "classification",
                                         "debugging", "reasoning"}), 0)

RULES = {
    "completion": {"capability": "completion", "max_params": 1.0},
    "classification": {"capability": "classification", "max_params": 0.5},
    "explanation": {"capability": "explanation", "max_params": 3.0},
    "debugging": {"capability": "debugging", "max_params": 3.0},
    "reasoning": {"capability": "reasoning", "max_params": 3.0},
}


def choose(task: str, mode: str = "hybrid",
           model_id: Optional[str] = None) -> Optional[ModelProfile]:
    if model_id:
        return PROFILES.get(model_id) or (HOSTED_PROFILE if model_id == "hosted:auto" else None)
    if mode == "hosted":
        return HOSTED_PROFILE
    rule = RULES.get(task, RULES["completion"])
    candidates = [p for p in PROFILES.values()
                  if rule["capability"] in p.capabilities and p.params_b <= rule["max_params"]]
    if not candidates:
        return HOSTED_PROFILE if mode == "hybrid" else None
    # Prefer Q4 (smaller memory) then the largest params that fit at that quality.
    return sorted(candidates, key=lambda p: (p.quantization != "Q4", -p.params_b))[0]


def supported_tasks() -> list:
    return sorted(RULES)
