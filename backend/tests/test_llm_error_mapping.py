import pytest

from app import service
from app.agent.llm import LLMError, RateLimitError


def _run(monkeypatch, exc):
    monkeypatch.setattr(service.store, "create_query", lambda *a, **k: "q1")
    monkeypatch.setattr(service.store, "finish_query", lambda *a, **k: None)
    monkeypatch.setattr(service.store, "save_trace", lambda *a, **k: None)
    monkeypatch.setattr(service, "get_embedder", lambda: object())

    def boom(_s):
        raise exc

    monkeypatch.setattr(service, "build_llm", boom)
    return list(service.stream_answer({"id": "11111111-1111-1111-1111-111111111111"}, "q", mode="fast"))


@pytest.mark.parametrize("exc,code", [
    (RateLimitError("HTTP 429 from m (retry-after 30s)", 429), "rate_limited"),
    (LLMError("HTTP 413 from m: too large", 413), "rate_limited"),
    (LLMError("HTTP 503 from m", 503), "llm_unavailable"),
])
def test_llm_errors_get_friendly_codes(monkeypatch, exc, code):
    events = _run(monkeypatch, exc)
    err = next(e for e in events if e["type"] == "error")
    assert err["code"] == code and "detail" in err
    assert events[-1]["type"] == "done" and events[-1]["status"] == "error"


def test_unknown_exception_still_internal(monkeypatch):
    err = next(e for e in _run(monkeypatch, ValueError("x")) if e["type"] == "error")
    assert err["code"] == "internal"


@pytest.mark.parametrize("exc,expect,retry", [
    (RateLimitError("HTTP 429 from m (retry-after 30s)", 429), "30 seconds", 30),
    (RateLimitError("HTTP 429 from m (retry-after 900s)", 429), "free usage quota is used up", 900),
    (LLMError("HTTP 413 from m: too large", 413), "narrower question", None),
    (RateLimitError("HTTP 429 from m", 429), "provider limit, not yours", 60),
])
def test_rate_limit_messages_say_which_limit(monkeypatch, exc, expect, retry):
    err = next(e for e in _run(monkeypatch, exc) if e["type"] == "error")
    assert err["code"] == "rate_limited" and expect in err["message"]
    assert err.get("retry_after") == retry


def test_provider_outage_is_not_blamed_on_the_user(monkeypatch):
    err = next(e for e in _run(monkeypatch, LLMError("HTTP 503 from m", 503)) if e["type"] == "error")
    assert err["code"] == "llm_unavailable" and "not a limit on your side" in err["message"]
    assert "retry_after" not in err
