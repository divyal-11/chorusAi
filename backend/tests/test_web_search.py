import pytest
from pydantic import ValidationError

from app.schemas import WebSearchArgs
from app.web_search import MAX_SNIPPET_CHARS, run_web_search


def test_web_search_formats_and_truncates_results():
    long_body = "Match preview " * 40

    def fake_search(query: str, max_results: int):
        assert query == "cricket schedule today"
        assert max_results == 2
        return [
            {
                "title": "Today's Matches",
                "body": long_body,
                "href": "https://example.com/cricket",
            },
            {
                "title": "",
                "body": "",
                "href": "https://example.com/empty",
            },
        ]

    res = run_web_search("cricket schedule today", max_results=2, search_fn=fake_search)
    assert res.error is None
    assert len(res.items) == 1
    assert res.items[0].title == "Today's Matches"
    assert res.items[0].url == "https://example.com/cricket"
    assert len(res.items[0].snippet) <= MAX_SNIPPET_CHARS
    assert res.items[0].snippet.endswith("...")


def test_web_search_handles_provider_failure_cleanly():
    def broken_search(query: str, max_results: int):
        raise RuntimeError("rate limited")

    res = run_web_search("latest news", search_fn=broken_search)
    assert res.items == []
    assert res.provider == "duckduckgo"
    assert res.error == "rate limited"


def test_web_search_prefers_tavily_when_configured():
    def fake_tavily(query: str, max_results: int, api_key: str):
        assert query == "cricket today"
        assert max_results == 3
        assert api_key == "tvly-live-test"
        return [
            {
                "title": "Live Match",
                "content": "India vs Australia starts at 2:00 PM IST.",
                "url": "https://example.com/match",
            }
        ]

    def should_not_call_ddg(query: str, max_results: int):
        raise AssertionError("DuckDuckGo fallback should not run when Tavily succeeds")

    res = run_web_search(
        "cricket today",
        max_results=3,
        tavily_api_key="tvly-live-test",
        search_fn=should_not_call_ddg,
        tavily_search_fn=fake_tavily,
    )
    assert res.error is None
    assert res.provider == "tavily"
    assert len(res.items) == 1
    assert res.items[0].title == "Live Match"
    assert "India vs Australia" in res.items[0].snippet


def test_web_search_falls_back_to_ddg_when_tavily_fails():
    def broken_tavily(query: str, max_results: int, api_key: str):
        raise RuntimeError("quota exceeded")

    def fake_ddg(query: str, max_results: int):
        return [{"title": "Fallback Result", "body": "Found via DDG", "href": "https://ddg.example"}]

    res = run_web_search(
        "cricket today",
        tavily_api_key="tvly-live-test",
        search_fn=fake_ddg,
        tavily_search_fn=broken_tavily,
    )
    assert res.error is None
    assert res.provider == "duckduckgo"
    assert res.items[0].title == "Fallback Result"


def test_web_search_skips_placeholder_tavily_key():
    def should_not_call_tavily(query: str, max_results: int, api_key: str):
        raise AssertionError("Placeholder Tavily key should be ignored")

    def fake_ddg(query: str, max_results: int):
        return [{"title": "DDG Result", "body": "Works without key", "href": "https://ddg.example"}]

    res = run_web_search(
        "cricket today",
        tavily_api_key="your_tavily_api_key_here",
        search_fn=fake_ddg,
        tavily_search_fn=should_not_call_tavily,
    )
    assert res.error is None
    assert res.provider == "duckduckgo"


def test_web_search_validates_args():
    with pytest.raises(ValidationError):
        WebSearchArgs(query="a")
    with pytest.raises(ValidationError):
        WebSearchArgs(query="cricket", max_results=12)
    with pytest.raises(ValidationError):
        WebSearchArgs(query="news", topic="invalid")


def test_web_search_returns_tavily_synthesized_answer():
    def fake_tavily(query: str, max_results: int, api_key: str):
        return {
            "answer": "Today's featured domestic match is Bengal vs Odisha.",
            "results": [
                {
                    "title": "Schedule",
                    "content": "Bengal vs Odisha at Ranchi.",
                    "url": "https://example.com",
                }
            ],
        }

    res = run_web_search(
        "cricket schedule today",
        tavily_api_key="tvly-live-test",
        topic="news",
        tavily_search_fn=fake_tavily,
    )
    assert res.error is None
    assert res.provider == "tavily"
    assert res.answer == "Today's featured domestic match is Bengal vs Odisha."
    assert len(res.items) == 1
