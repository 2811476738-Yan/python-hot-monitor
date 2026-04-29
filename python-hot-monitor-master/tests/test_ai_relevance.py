import os

from main import analyze_content, pre_match_keyword


def test_pre_match_keyword_hits():
    text = "Claude Sonnet 4.6 发布了新能力。"
    out = pre_match_keyword(text, ["Claude Sonnet 4.6", "Anthropic"])
    assert out["matched"] is True
    assert "Claude Sonnet 4.6" in out["matchedTerms"]


def test_pre_match_keyword_miss():
    text = "今天北京天气不错。"
    out = pre_match_keyword(text, ["Claude Sonnet 4.6", "Anthropic"])
    assert out["matched"] is False
    assert out["matchedTerms"] == []


def test_analyze_fallback_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    out = analyze_content("这是一条测试内容", "测试关键词", {"matched": True, "matchedTerms": ["测试关键词"]})
    assert out["isReal"] is True
    assert out["relevance"] >= 50
    assert out["keywordMentioned"] is True
    assert out["importance"] in {"low", "medium", "high", "urgent"}
