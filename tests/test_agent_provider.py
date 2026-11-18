"""Provider routing tests for the agent's planner model."""
from core.ai.script import get_provider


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
