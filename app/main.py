"""PocketForge API: workspaces, task routing, on-demand inference, status."""
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel, Field

from .config import Settings
from .models import GenerationResult
from .registry import list_profiles
from .resources import ResourceError, ResourceManager
from .router import choose, supported_tasks
from .runtimes import RuntimeFactory
from .security import token_ok
from .store import JsonStore
from .workspaces import WorkspaceManager

STATIC = Path(__file__).resolve().parent.parent / "static"

MAX_FILE_CHARS = 1_000_000
MAX_PROMPT_CHARS = 100_000
MAX_PATH_CHARS = 1_000
MAX_REQUEST_BYTES = 2 * 1024 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; "
       "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
       "base-uri 'none'; object-src 'none'; form-action 'self'")


class WorkspaceIn(BaseModel):
    name: str = Field(max_length=64)


class FileIn(BaseModel):
    path: str = Field(min_length=1, max_length=MAX_PATH_CHARS)
    content: str = Field(max_length=MAX_FILE_CHARS)


class RunIn(BaseModel):
    task: str = "completion"
    prompt: str = Field(max_length=MAX_PROMPT_CHARS)
    mode: str = "hybrid"          # local | hosted | hybrid
    model_id: Optional[str] = Field(default=None, max_length=64)
    workspace: Optional[str] = Field(default=None, max_length=64)
    file: Optional[str] = Field(default=None, max_length=MAX_PATH_CHARS)
    max_tokens: int = 0
    allow_escalation: bool = False


class UnloadIn(BaseModel):
    model_id: Optional[str] = Field(default=None, max_length=64)


def create_app(settings: Optional[Settings] = None, runtime_factory=None) -> FastAPI:
    settings = settings or Settings()
    factory = runtime_factory or RuntimeFactory(settings)
    resources = ResourceManager(settings.memory_budget_mb)
    workspaces = WorkspaceManager(settings.data_dir)
    state = JsonStore(settings.data_dir / "state.json", {"jobs": []})
    jobs_lock = threading.Lock()

    def require_token(request: Request):
        header = request.headers.get("authorization", "")
        token = header[7:] if header.lower().startswith("bearer ") else header
        if not token_ok(token, settings.api_token):
            raise HTTPException(401, "invalid API token")

    api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])

    def _jobs_append(job: dict):
        with jobs_lock:
            data = state.load()
            jobs = data.setdefault("jobs", [])
            jobs.append(job)
            data["jobs"] = jobs[-50:]
            state.save(data)

    @api.get("/health")
    def health():
        return {"status": "ok", "settings": settings.public_dict(),
                "tasks": supported_tasks(), "resources": resources.status()}

    @api.get("/profiles")
    def profiles():
        return {"profiles": list_profiles()}

    @api.get("/workspaces")
    def list_workspaces():
        return {"workspaces": [{"name": w.name, "files": w.files} for w in workspaces.list()]}

    @api.post("/workspaces", status_code=201)
    def create_workspace(body: WorkspaceIn):
        try:
            return workspaces.create(body.name).__dict__
        except FileExistsError:
            raise HTTPException(409, "workspace already exists")
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.get("/workspaces/{name}/files")
    def workspace_files(name: str):
        try:
            return workspaces.info(name).__dict__
        except (KeyError, ValueError) as e:
            raise HTTPException(404, str(e))

    @api.get("/workspaces/{name}/file")
    def read_file(name: str, path: str):
        try:
            return {"path": path, "content": workspaces.read(name, path)}
        except (KeyError, ValueError, OSError) as e:
            raise HTTPException(400, str(e))

    @api.put("/workspaces/{name}/file")
    def write_file(name: str, body: FileIn):
        try:
            return workspaces.write(name, body.path, body.content)
        except (KeyError, ValueError, OSError) as e:
            raise HTTPException(400, str(e))

    @api.delete("/workspaces/{name}/file")
    def delete_file(name: str, path: str):
        try:
            return {"removed": workspaces.remove_file(name, path)}
        except (KeyError, ValueError, OSError) as e:
            raise HTTPException(400, str(e))

    @api.post("/tasks/run")
    def run_task(body: RunIn):
        if body.mode not in ("local", "hosted", "hybrid"):
            raise HTTPException(400, "mode must be local, hosted or hybrid")
        if body.task not in supported_tasks():
            raise HTTPException(400, f"unsupported task: {body.task}")
        profile = choose(body.task, body.mode, body.model_id)
        if profile is None:
            raise HTTPException(400, "no suitable model profile")
        if body.mode == "local" and profile.id == "hosted:auto":
            raise HTTPException(400, "hosted profile cannot be used in local-only mode")
        hosted = body.mode == "hosted" or profile.id == "hosted:auto"
        started = time.monotonic()
        load_ms = 0
        context_text = ""
        if body.workspace and body.file:
            try:
                context_text = workspaces.read(body.workspace, body.file)
            except (KeyError, ValueError, OSError) as e:
                raise HTTPException(400, str(e))
        full_prompt = body.prompt
        if context_text:
            if hosted and not body.allow_escalation:
                raise HTTPException(403,
                    "hosted inference with source context requires allow_escalation=true")
            full_prompt = f"{body.prompt}\n\nSOURCE:\n{context_text}"
        max_tokens = max(1, min(body.max_tokens or settings.max_tokens, settings.max_tokens))
        prompt_tokens_est = len(full_prompt.split())
        if prompt_tokens_est + max_tokens > profile.context:
            raise HTTPException(400,
                f"estimated context ({prompt_tokens_est} prompt + {max_tokens} generated) "
                f"exceeds {profile.id} limit of {profile.context} tokens; "
                "shorten the prompt or choose a larger profile")
        try:
            if hosted:
                if body.mode == "local":
                    raise RuntimeError("hosted escalation is disabled in local-only mode")
                runtime = factory.hosted().load(profile)
                try:
                    result_text = runtime.generate(full_prompt, max_tokens)
                finally:
                    # Hosted runtimes are per-request; release their HTTP client.
                    runtime.close()
            else:
                resources.ensure_loaded(profile, lambda p: factory.local().load(p))
                runtime = resources.handle(profile.id)
                entry = next((x for x in resources.status()["loaded"]
                              if x["id"] == profile.id), None)
                load_ms = entry["load_ms"] if entry else 0
                result_text = runtime.generate(full_prompt, max_tokens)
        except (RuntimeError, ResourceError, OSError, httpx.HTTPError,
                ValueError, TypeError, AttributeError, KeyError) as e:
            job = {"ts": time.time(), "task": body.task, "mode": body.mode,
                   "profile": profile.id, "error": str(e)[:200]}
            _jobs_append(job)
            raise HTTPException(502, f"inference failed: {e}")
        result = GenerationResult(
            text=result_text, profile_id=profile.id, mode=body.mode,
            runtime=runtime.name, latency_ms=int((time.monotonic() - started) * 1000),
            load_ms=load_ms, est_memory_mb=profile.est_memory_mb,
            prompt_tokens_est=prompt_tokens_est)
        _jobs_append({"ts": time.time(), "task": body.task, "mode": body.mode,
                      "profile": profile.id, "latency_ms": result.latency_ms,
                      "load_ms": load_ms, "prompt_tokens_est": result.prompt_tokens_est})
        return result.as_dict()

    @api.post("/models/unload")
    def unload(body: UnloadIn):
        n = resources.unload(body.model_id) if body.model_id else resources.unload_all()
        return {"unloaded": n, "resources": resources.status()}

    @api.post("/models/cancel")
    def cancel(body: UnloadIn):
        if not body.model_id:
            raise HTTPException(400, "model_id required")
        return {"cancelled": resources.cancel(body.model_id), "resources": resources.status()}

    @api.get("/status")
    def status():
        with jobs_lock:
            jobs = state.load().get("jobs", [])
        return {"resources": resources.status(), "recent_jobs": jobs}

    app = FastAPI(title="PocketForge", version="0.1.0")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_REQUEST_BYTES:
            return JSONResponse({"detail": "request body too large"}, status_code=413)
        response = await call_next(request)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Content-Security-Policy"] = CSP
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    app.include_router(api)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html")

    return app


app = create_app()
