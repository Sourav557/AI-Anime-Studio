"""Provider routing tests for the agent's planner model."""
from types import SimpleNamespace

from core.agent.planner import PLANNER_SYSTEM, parse_plan
from core.ai.openai_provider import _retry_after
from core.ai.script import MockLLMProvider, get_provider


def test_mock_provider_returns_an_agent_plan():
    raw = MockLLMProvider().generate_text("tighten the cut", PLANNER_SYSTEM)
    plan = parse_plan(raw)
    assert plan["steps"]
    assert plan["steps"][0]["tool"] == "add_title"


def test_retry_after_uses_header():
    exc = Exception("rate limited")
    exc.response = SimpleNamespace(headers={"retry-after": "12"})
    assert _retry_after(exc, 0) == 12.0


def test_retry_after_parses_google_message():
    exc = Exception('Please retry in 38.5s')
    assert _retry_after(exc, 0) == 38.5


def test_gemini_provider_uses_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    provider = get_provider("gemini", model="gemini-3.8-flash")
    assert provider.model == "gemini-3.8-flash"
    assert "generativelanguage.googleapis.com" in str(provider.client.base_url)


def test_deepseek_provider_uses_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    provider = get_provider("deepseek", model="deepseek-chat")
    assert provider.model == "deepseek-chat"
    assert str(provider.client.base_url).startswith(
        "https://api.deepseek.com")
