"""Path and token guards for the local API server."""
import hmac
from pathlib import Path


class SecurityError(ValueError):
    pass


def safe_join(root: Path, relative: str) -> Path:
    """Resolve `relative` inside `root`; reject traversal and absolute paths."""
    if not relative or "\x00" in relative:
        raise SecurityError("empty or invalid path")
    candidate = (root / relative).resolve()
    base = root.resolve()
    if candidate != base and base not in candidate.parents:
        raise SecurityError("path escapes the workspace root")
    return candidate


def safe_name(name: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_" else "-" for c in name.strip())
    cleaned = cleaned.strip("-_")
    if not cleaned:
        raise SecurityError("invalid name")
    return cleaned[:64]


def token_ok(provided: str | None, expected: str) -> bool:
    if not expected:
        return True
    if not provided:
        return False
    return hmac.compare_digest(provided, expected)
