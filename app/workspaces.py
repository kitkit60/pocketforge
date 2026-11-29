"""Filesystem workspaces with strict path containment and atomic writes."""
import os
import tempfile
from pathlib import Path

from .models import WorkspaceInfo
from .security import safe_join, safe_name


class WorkspaceManager:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir) / "workspaces"
        self.root.mkdir(parents=True, exist_ok=True)

    def _ws(self, name: str) -> Path:
        path = safe_join(self.root, safe_name(name))
        if not path.is_dir():
            raise KeyError(f"workspace not found: {name}")
        return path

    def create(self, name: str) -> WorkspaceInfo:
        path = safe_join(self.root, safe_name(name))
        path.mkdir(parents=True, exist_ok=False)
        (path / "README.md").write_text(f"# {safe_name(name)}\n\nPocketForge workspace.\n")
        return self.info(name)

    def list(self) -> list:
        return [self.info(p.name) for p in sorted(self.root.iterdir()) if p.is_dir()]

    def info(self, name: str) -> WorkspaceInfo:
        path = self._ws(name)
        return WorkspaceInfo(path.name, [str(p.relative_to(path))
                                         for p in sorted(path.rglob("*")) if p.is_file()])

    def read(self, name: str, relpath: str) -> str:
        return safe_join(self._ws(name), relpath).read_text()

    def write(self, name: str, relpath: str, content: str) -> dict:
        path = safe_join(self._ws(name), relpath)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a unique temporary file in the same directory and rename it
        # into place. An interrupted write cannot truncate an existing file.
        fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".pf-tmp",
                                        dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
            os.replace(tmp_name, path)
        finally:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass
        return {"workspace": name, "file": relpath, "bytes": len(content.encode())}

    def remove_file(self, name: str, relpath: str) -> bool:
        path = safe_join(self._ws(name), relpath)
        if not path.is_file():
            return False
        path.unlink()
        return True
