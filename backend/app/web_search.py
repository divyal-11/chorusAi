import time
from typing import Any, Callable

import httpx
from loguru import logger

from app.schemas import WebSearchArgs, WebSearchItem, WebSearchResult

MAX_SNIPPET_CHARS = 420
TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def _default_ddg_search(query: str, max_results: int, topic: str) -> list[dict[str, Any]]:
    from ddgs import DDGS

    with DDGS(timeout=8) as ddgs:
        if topic == "news":
            return list(ddgs.news(query, max_results=max_results))
        return list(ddgs.text(query, max_results=max_results))


def _default_tavily_search(
    query: str,
    max_results: int,
    api_key: str,
    topic: str,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "query": query,
        "max_results": max_results,
        "search_depth": "basic",
        "topic": topic,
        "include_answer": "basic",
    }
    if topic == "news":
        body["time_range"] = "day"

    resp = httpx.post(
        TAVILY_SEARCH_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json=body,
        timeout=8.0,
    )
    resp.raise_for_status()
    return dict(resp.json() or {})


def _normalize_items(raw_items: list[dict[str, Any]] | None) -> list[WebSearchItem]:
    items: list[WebSearchItem] = []
    for entry in raw_items or []:
        title = str(entry.get("title") or "").strip()
        body = str(
            entry.get("content") or entry.get("body") or entry.get("snippet") or ""
        ).strip()
        url = str(entry.get("url") or entry.get("href") or "").strip()
        if not title and not body:
            continue
        if len(body) > MAX_SNIPPET_CHARS:
            body = body[: MAX_SNIPPET_CHARS - 3].rstrip() + "..."
        items.append(WebSearchItem(title=title, snippet=body, url=url))
    return items


def run_web_search(
    query: str,
    max_results: int = 5,
    tavily_api_key: str = "",
    topic: str = "general",
    search_fn: Callable[..., list[dict[str, Any]]] | None = None,
    tavily_search_fn: Callable[..., dict[str, Any] | list[dict[str, Any]]] | None = None,
) -> WebSearchResult:
    """Search the live web/news using Tavily (if configured), falling back to DuckDuckGo (ddgs)."""
    args = WebSearchArgs(query=query, max_results=max_results, topic=topic)
    key = tavily_api_key.strip()
    use_tavily = bool(key) and not key.startswith("your_")
    start = time.perf_counter()

    last_error: str | None = None

    if use_tavily:
        try:
            if tavily_search_fn is not None:
                raw_payload = tavily_search_fn(args.query, args.max_results, key)
            else:
                raw_payload = _default_tavily_search(
                    args.query, args.max_results, key, args.topic
                )

            if isinstance(raw_payload, dict):
                raw_results = list(raw_payload.get("results") or [])
                answer = str(raw_payload.get("answer") or "").strip()
            else:
                raw_results = list(raw_payload or [])
                answer = ""

            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            return WebSearchResult(
                query=args.query,
                items=_normalize_items(raw_results),
                elapsed_ms=elapsed_ms,
                provider="tavily",
                answer=answer,
            )
        except Exception as exc:
            last_error = f"Tavily error: {exc}"
            logger.warning(
                f"Tavily search failed for '{args.query}'; falling back to DuckDuckGo: {exc}"
            )

    try:
        if search_fn is not None:
            raw_items = search_fn(args.query, args.max_results)
        else:
            raw_items = _default_ddg_search(args.query, args.max_results, args.topic)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return WebSearchResult(
            query=args.query,
            items=_normalize_items(raw_items),
            elapsed_ms=elapsed_ms,
            provider="duckduckgo",
        )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        error_msg = f"{last_error}; DuckDuckGo error: {exc}" if last_error else str(exc)
        logger.warning(f"Web search failed for '{args.query}': {error_msg}")
        return WebSearchResult(
            query=args.query,
            items=[],
            elapsed_ms=elapsed_ms,
            provider="duckduckgo",
            error=error_msg,
        )
