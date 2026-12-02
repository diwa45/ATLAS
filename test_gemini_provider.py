"""Offline regression tests for Gemini configuration and client reuse."""

from unittest.mock import Mock

import pytest

import gemini_provider as provider


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch):
    # Never read the user's .env or call the real cloud SDK in these tests.
    monkeypatch.setattr(provider, "load_dotenv", lambda *a, **kw: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    constructor = Mock()
    monkeypatch.setattr(provider.genai, "Client", constructor)
    provider._create_client.cache_clear()
    yield constructor
    provider._create_client.cache_clear()


def test_missing_model(isolated_configuration):
    with pytest.raises(provider.GeminiConfigurationError, match="GEMINI_MODEL"):
        provider.get_gemini()
    isolated_configuration.assert_not_called()


def test_missing_key(monkeypatch, isolated_configuration):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    with pytest.raises(provider.GeminiConfigurationError, match="GEMINI_API_KEY"):
        provider.get_gemini()
    isolated_configuration.assert_not_called()


def test_model_lookup_does_not_create_client(monkeypatch, isolated_configuration):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    assert provider.get_model() == "test-model"
    isolated_configuration.assert_not_called()


def test_client_is_reused(monkeypatch, isolated_configuration):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    first, model = provider.get_gemini()
    second, _ = provider.get_gemini()
    assert first is second
    assert model == "test-model"
    isolated_configuration.assert_called_once()
    assert isolated_configuration.call_args.kwargs["api_key"] == "fake-test-key"
    options = isolated_configuration.call_args.kwargs["http_options"]
    assert options.timeout == 60000
    assert options.retry_options.attempts == 2


def test_key_change_reinitializes_client(monkeypatch, isolated_configuration):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-one")
    provider.get_gemini()
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-two")
    provider.get_gemini()
    assert isolated_configuration.call_count == 2
