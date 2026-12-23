from types import SimpleNamespace
from app import main as app_main
from app.providers import MockContentProvider, OpenAICompatibleContentProvider


def test_get_provider_ollama(monkeypatch):
    monkeypatch.setattr(app_main.settings, "ai_provider", "ollama")
    p = app_main.get_provider()
    assert isinstance(p, OpenAICompatibleContentProvider)


def test_get_provider_gemini(monkeypatch):
    monkeypatch.setattr(app_main.settings, "ai_provider", "gemini")
    monkeypatch.setattr(app_main.settings, "gemini_api_key", "test-key")
    p = app_main.get_provider()
    assert type(p).__name__ == "GeminiContentProvider"


def test_get_provider_falls_back_to_mock(monkeypatch):
    monkeypatch.setattr(app_main.settings, "ai_provider", "gemini")
    monkeypatch.setattr(app_main.settings, "gemini_api_key", "")
    assert isinstance(app_main.get_provider(), MockContentProvider)


def test_ai_status_reflects_provider(monkeypatch):
    monkeypatch.setattr(app_main.settings, "ai_provider", "ollama")
    monkeypatch.setattr(app_main.settings, "ollama_model", "llama3.2")
    assert app_main.ai_status()["provider"] == "ollama:llama3.2"
