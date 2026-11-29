"""Tiny atomic JSON store for app state (no secrets, no model blobs)."""
import json
import threading
from pathlib import Path


class JsonStore:
    def __init__(self, path: Path, default=None):
        self.path = Path(path)
        self.default = default if default is not None else {}
        self._lock = threading.RLock()

    def load(self):
        with self._lock:
            if not self.path.exists():
                return dict(self.default)
            try:
                return json.loads(self.path.read_text())
            except (ValueError, OSError):
                return dict(self.default)

    def save(self, data):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            try:
                tmp.write_text(json.dumps(data, indent=2))
                tmp.replace(self.path)
            finally:
                if tmp.exists():
                    tmp.unlink()
