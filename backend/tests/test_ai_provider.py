from types import SimpleNamespace

import pytest

from backend import ai_provider


class FakeCohere:
    def __init__(self):
        self.kwargs = None

    def chat(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(
            message=SimpleNamespace(
                content=[
                    SimpleNamespace(type="text", text="Cohere test answer")
                ]
            )
        )


def test_cohere_text_generation(monkeypatch):
    fake = FakeCohere()
    monkeypatch.setenv("AI_PROVIDER", "cohere")
    monkeypatch.setenv("COHERE_CHAT_MODEL", "command-a-plus-05-2026")
    monkeypatch.setattr(ai_provider, "_get_cohere_client", lambda: fake)

    answer = ai_provider.generate_text("Test prompt", max_tokens=256)

    assert answer == "Cohere test answer"
    assert fake.kwargs["model"] == "command-a-plus-05-2026"
    assert fake.kwargs["messages"] == [
        {"role": "user", "content": "Test prompt"}
    ]
    assert fake.kwargs["max_tokens"] == 256


def test_empty_prompt_is_rejected():
    with pytest.raises(ValueError, match="Prompt cannot be empty"):
        ai_provider.generate_text("  ")


def test_invalid_generation_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "invalid")

    with pytest.raises(ValueError, match="AI_PROVIDER"):
        ai_provider.get_provider()


def test_cohere_missing_key_is_reported(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "cohere")
    monkeypatch.delenv("COHERE_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="COHERE_API_KEY"):
        ai_provider._get_cohere_client.cache_clear()
        ai_provider._get_cohere_client()
