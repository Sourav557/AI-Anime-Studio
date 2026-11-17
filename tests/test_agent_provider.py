"""Provider routing tests for the agent's planner model."""
from core.ai.script import get_provider


def test_deepseek_provider_uses_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    provider = get_provider("deepseek", model="deepseek-chat")
    assert provider.model == "deepseek-chat"
    assert str(provider.client.base_url).startswith(
        "https://api.deepseek.com")
