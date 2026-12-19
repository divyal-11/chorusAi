import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.config import get_settings
from app.personas import list_persona_summaries
from app.pipeline import run_voice_session
from app.rag import get_knowledge_store
from app.schemas import PersonaSummary, RagResult

app = FastAPI(title="ChorusAI Voice Agent API", version="0.4.0")

_startup_settings = get_settings()
_allow_wildcard = "*" in _startup_settings.allowed_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_startup_settings.allowed_origins,
    allow_credentials=not _allow_wildcard,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    settings = get_settings()
    missing = settings.missing_keys()
    return {
        "status": "ok" if not missing else "missing_api_keys",
        "missing_keys": missing,
    }


@app.get("/personas", response_model=list[PersonaSummary])
async def get_personas():
    return list_persona_summaries()


@app.get("/knowledge/search", response_model=RagResult)
async def search_knowledge(
    q: str = Query(..., min_length=2, max_length=400),
    top_k: int = Query(default=3, ge=1, le=5),
):
    return get_knowledge_store().search(q, top_k=top_k)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    settings = get_settings()
    missing = settings.missing_keys()
    if missing:
        logger.warning(f"Rejecting WebSocket session; missing keys: {missing}")
        await websocket.close(
            code=1008,
            reason=f"Missing required API keys in backend/.env: {', '.join(missing)}",
        )
        return

    logger.info("Accepted WebSocket voice session")
    requested_persona = websocket.query_params.get("persona")
    await run_voice_session(websocket, settings, initial_persona_id=requested_persona)


def _resolve_static_dir() -> Path | None:
    env_dir = os.getenv("STATIC_DIR", "").strip()
    candidates = [
        Path(env_dir) if env_dir else None,
        Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
        Path("/app/static"),
    ]
    for candidate in candidates:
        if candidate and (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


_STATIC_DIR = _resolve_static_dir()
if _STATIC_DIR is not None:
    _assets_dir = _STATIC_DIR / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path:
            target = (_STATIC_DIR / full_path).resolve()
            if not target.is_relative_to(_STATIC_DIR):
                raise HTTPException(status_code=404, detail="Not found")
            if target.is_file():
                return FileResponse(target)
        return FileResponse(_STATIC_DIR / "index.html")


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
