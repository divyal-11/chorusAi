import json
import time
from pathlib import Path
from typing import Any

import chromadb
from loguru import logger

from app.schemas import KnowledgeChunk, RagQueryArgs, RagResult

DEFAULT_KB_PATH = Path(__file__).resolve().parent.parent / "data" / "knowledge_base.json"


class KnowledgeStore:
    """In-process ChromaDB vector store for low-latency RAG retrieval."""

    def __init__(
        self,
        collection_name: str = "chorusai_knowledge",
        embedding_function: Any | None = None,
    ):
        self._client = chromadb.EphemeralClient()
        kwargs: dict[str, Any] = {"name": collection_name}
        if embedding_function is not None:
            kwargs["embedding_function"] = embedding_function
        self._collection = self._client.get_or_create_collection(**kwargs)
        self._loaded = False

    @property
    def count(self) -> int:
        return self._collection.count()

    def load_from_json(self, path: Path = DEFAULT_KB_PATH) -> int:
        if not path.exists():
            logger.warning(f"Knowledge base file not found: {path}")
            return 0

        raw_docs = json.loads(path.read_text(encoding="utf-8"))
        if not raw_docs:
            return 0

        ids = [str(doc["id"]) for doc in raw_docs]
        documents = [f"{doc['title']}: {doc['content']}" for doc in raw_docs]
        metadatas = [
            {
                "title": str(doc["title"]),
                "topic": str(doc.get("topic", "general")),
                "raw_content": str(doc["content"]),
            }
            for doc in raw_docs
        ]

        self._collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        self._loaded = True
        logger.info(f"Indexed {len(ids)} knowledge chunks into ChromaDB")
        return len(ids)

    def ensure_loaded(self) -> None:
        if not self._loaded or self._collection.count() == 0:
            self.load_from_json()

    def search(self, query: str, top_k: int = 3) -> RagResult:
        args = RagQueryArgs(query=query, top_k=top_k)
        self.ensure_loaded()

        total_docs = self._collection.count()
        if total_docs == 0:
            return RagResult(query=args.query, chunks=[], elapsed_ms=0.0)

        limit = min(args.top_k, total_docs)
        start = time.perf_counter()
        raw = self._collection.query(query_texts=[args.query], n_results=limit)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        ids = (raw.get("ids") or [[]])[0]
        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        chunks: list[KnowledgeChunk] = []
        for idx, doc_id in enumerate(ids):
            meta = metas[idx] if idx < len(metas) and metas[idx] else {}
            dist = float(distances[idx]) if idx < len(distances) else 0.0
            content = str(meta.get("raw_content") or (docs[idx] if idx < len(docs) else ""))
            chunks.append(
                KnowledgeChunk(
                    doc_id=str(doc_id),
                    title=str(meta.get("title", doc_id)),
                    topic=str(meta.get("topic", "general")),
                    content=content,
                    distance=max(0.0, round(dist, 4)),
                )
            )

        return RagResult(query=args.query, chunks=chunks, elapsed_ms=elapsed_ms)


_default_store: KnowledgeStore | None = None


def get_knowledge_store() -> KnowledgeStore:
    global _default_store
    if _default_store is None:
        _default_store = KnowledgeStore()
        _default_store.ensure_loaded()
    return _default_store
