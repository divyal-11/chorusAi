import hashlib
import math
from pathlib import Path
from typing import Any

import chromadb
import pytest
from pydantic import ValidationError

from app.rag import KnowledgeStore
from app.schemas import RagQueryArgs


class DeterministicTestEmbedder(chromadb.EmbeddingFunction[list[str]]):
    """Fast local bag-of-words hash embedder so unit tests need no model downloads."""

    def __init__(self) -> None:
        pass

    @staticmethod
    def name() -> str:
        return "deterministic_test_embedder"

    def get_config(self) -> dict[str, Any]:
        return {}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "DeterministicTestEmbedder":
        return DeterministicTestEmbedder()

    def _embed_text(self, text: str) -> list[float]:
        vec = [0.0] * 32
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = digest[0] % 32
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self._embed_text(t) for t in input]


def test_rag_query_args_validation():
    args = RagQueryArgs(query="How does WebSocket audio work?", top_k=2)
    assert args.top_k == 2
    with pytest.raises(ValidationError):
        RagQueryArgs(query="a")
    with pytest.raises(ValidationError):
        RagQueryArgs(query="valid query", top_k=10)


def test_knowledge_store_loads_and_retrieves_relevant_chunks():
    store = KnowledgeStore(
        collection_name="test_kb_unit",
        embedding_function=DeterministicTestEmbedder(),
    )
    loaded = store.load_from_json()
    assert loaded >= 8

    result = store.search("WebSockets REST audio chunks", top_k=2)
    assert len(result.chunks) == 2
    assert result.elapsed_ms >= 0.0
    titles = {c.title for c in result.chunks}
    assert any("WebSocket" in t or "Voice" in t for t in titles)


def test_knowledge_store_handles_missing_file(tmp_path: Path):
    store = KnowledgeStore(
        collection_name="test_kb_empty",
        embedding_function=DeterministicTestEmbedder(),
    )
    loaded = store.load_from_json(tmp_path / "missing.json")
    assert loaded == 0
    assert store.count == 0
