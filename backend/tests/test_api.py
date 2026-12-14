from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint_reports_missing_keys(monkeypatch):
    monkeypatch.setattr(
        "app.config.load_dotenv",
        lambda **kwargs: None,
    )
    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("CARTESIA_API_KEY", raising=False)

    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "missing_api_keys"
    assert set(body["missing_keys"]) == {
        "DEEPGRAM_API_KEY",
        "GROQ_API_KEY",
        "CARTESIA_API_KEY",
    }


def test_health_endpoint_ok_when_configured(monkeypatch):
    monkeypatch.setattr("app.config.load_dotenv", lambda **kwargs: None)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "dg_test")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("CARTESIA_API_KEY", "cart_test")

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "missing_keys": []}


def test_get_personas_returns_four_specialists():
    res = client.get("/personas")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 4
    assert [p["id"] for p in data] == ["nova", "atlas", "sage", "spark"]
    for item in data:
        assert "name" in item
        assert "role" in item
        assert item["accent_color"].startswith("#")


def test_knowledge_search_endpoint_uses_store(monkeypatch):
    from app.schemas import KnowledgeChunk, RagResult

    class FakeStore:
        def search(self, query: str, top_k: int = 3) -> RagResult:
            return RagResult(
                query=query,
                elapsed_ms=1.2,
                chunks=[
                    KnowledgeChunk(
                        doc_id="chromadb-rag",
                        title="Embedded ChromaDB RAG Design",
                        topic="rag",
                        content="In-process vector lookup",
                        distance=0.12,
                    )
                ],
            )

    monkeypatch.setattr("app.main.get_knowledge_store", lambda: FakeStore())
    res = client.get("/knowledge/search", params={"q": "How does RAG work?", "top_k": 1})
    assert res.status_code == 200
    body = res.json()
    assert body["query"] == "How does RAG work?"
    assert len(body["chunks"]) == 1
    assert body["chunks"][0]["doc_id"] == "chromadb-rag"
