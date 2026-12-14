from fastapi import FastAPI, Query, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.config import get_settings
from app.personas import list_persona_summaries
from app.pipeline import run_voice_session
from app.rag import get_knowledge_store
from app.schemas import PersonaSummary, RagResult

app = FastAPI(title="ChorusAI Voice Agent API", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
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
    await run_voice_session(websocket, settings)


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
