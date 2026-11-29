"""On-demand model lifecycle with a hard memory budget and LRU eviction."""
import threading
import time
from collections import OrderedDict

from .models import ModelProfile


class ResourceError(RuntimeError):
    pass


class ResourceManager:
    """Tracks loaded runtimes. Nothing is loaded at application startup."""

    def __init__(self, budget_mb: int, max_loaded: int = 2):
        self.budget_mb = budget_mb
        self.max_loaded = max_loaded
        self._loaded = OrderedDict()   # id -> (handle, profile, load_ms)
        self._cancelled = set()
        self._loading = set()
        self._loading_profiles = {}   # id -> profile, reserved for in-flight loads
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)

    def status(self) -> dict:
        with self._lock:
            items = [{"id": pid, "est_memory_mb": p.est_memory_mb, "load_ms": ms}
                     for pid, (_, p, ms) in self._loaded.items()]
            return {"budget_mb": self.budget_mb, "used_mb_est": sum(i["est_memory_mb"] for i in items),
                    "loaded": items, "max_loaded": self.max_loaded}

    def is_loaded(self, profile_id: str) -> bool:
        with self._lock:
            return profile_id in self._loaded

    def ensure_loaded(self, profile: ModelProfile, loader) -> int:
        """Load via `loader(profile)` on demand; return load time in ms.

        The lock is released during the loader's network I/O so that status and
        cancellation requests are not blocked by a slow provider. Concurrent
        loads of the same profile are coalesced with a condition variable.
        """
        with self._cond:
            if profile.id in self._loading:
                self._cond.wait(timeout=30)
                if profile.id in self._loading:
                    raise ResourceError(f"load for {profile.id} is still in progress")
            if profile.id in self._loaded:
                self._loaded.move_to_end(profile.id)
                return self._loaded[profile.id][2]
            if profile.id in self._cancelled:
                self._cancelled.discard(profile.id)
                raise ResourceError(f"load cancelled for {profile.id}")
            if profile.est_memory_mb > self.budget_mb:
                raise ResourceError(
                    f"{profile.id} needs ~{profile.est_memory_mb} MB, budget is {self.budget_mb} MB")
            def over_budget():
                return (len(self._loaded) + len(self._loading_profiles) >= self.max_loaded
                        or self._used() + self._reserved() + profile.est_memory_mb
                        > self.budget_mb)

            while self._loaded and over_budget():
                self._evict_oldest()
            if over_budget():
                raise ResourceError(
                    f"budget exhausted while {profile.id} is loading; "
                    f"in-flight loads reserve {self._reserved()} MB")
            self._loading.add(profile.id)
            self._loading_profiles[profile.id] = profile
        started = time.monotonic()
        try:
            try:
                handle = loader(profile)
            except (MemoryError, OSError) as e:
                raise ResourceError(f"load failed ({type(e).__name__}): {e}") from e
            load_ms = int((time.monotonic() - started) * 1000)
        except BaseException:
            with self._cond:
                self._loading.discard(profile.id)
                self._loading_profiles.pop(profile.id, None)
                self._cond.notify_all()
            raise
        with self._cond:
            self._loading.discard(profile.id)
            self._loading_profiles.pop(profile.id, None)
            cancelled = profile.id in self._cancelled
            if cancelled:
                self._cancelled.discard(profile.id)
            else:
                self._loaded[profile.id] = (handle, profile, load_ms)
            self._cond.notify_all()
        if cancelled:
            release = getattr(handle, "close", None)
            if callable(release):
                try:
                    release()
                except Exception:
                    # Best-effort cleanup: a failed close must not fail cancellation.
                    pass  # nosec B110
            raise ResourceError(f"load cancelled for {profile.id}")
        return load_ms

    def handle(self, profile_id: str):
        with self._lock:
            if profile_id not in self._loaded:
                raise ResourceError(f"{profile_id} is not loaded")
            self._loaded.move_to_end(profile_id)
            return self._loaded[profile_id][0]

    def cancel(self, profile_id: str) -> bool:
        with self._cond:
            if profile_id in self._loaded:
                self.unload(profile_id)
                return True
            self._cancelled.add(profile_id)
            self._cond.notify_all()
            return False

    def unload(self, profile_id: str) -> bool:
        with self._lock:
            entry = self._loaded.pop(profile_id, None)
            if not entry:
                return False
            release = getattr(entry[0], "close", None)
            if callable(release):
                try:
                    release()
                except Exception:
                    # Best-effort cleanup: a failed close must not fail unload.
                    pass  # nosec B110
            return True

    def unload_all(self) -> int:
        with self._lock:
            ids = list(self._loaded)
            for pid in ids:
                self.unload(pid)
            return len(ids)

    def _used(self) -> int:
        return sum(p.est_memory_mb for _, p, _ in self._loaded.values())

    def _reserved(self) -> int:
        """Memory reserved by loads that have not completed yet."""
        return sum(p.est_memory_mb for pid, p in self._loading_profiles.items()
                   if pid not in self._loaded)

    def _evict_oldest(self):
        pid = next(iter(self._loaded))
        self.unload(pid)
