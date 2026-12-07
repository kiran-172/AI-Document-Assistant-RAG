from types import SimpleNamespace

import pytest

from backend import embeddings


class FakeCohere:
    def __init__(self):
        self.calls = []

    def embed(self, **kwargs):
        self.calls.append(kwargs)
        count = len(kwargs["texts"])
        vectors = [[0.25] * 768 for _ in range(count)]
        return SimpleNamespace(
            embeddings=SimpleNamespace(float=vectors)
        )


def test_cohere_document_embedding_uses_search_document(monkeypatch):
    fake = FakeCohere()
    monkeypatch.setenv("EMBEDDING_PROVIDER", "cohere")
    monkeypatch.setattr(embeddings, "_cohere_client", lambda: fake)

    vectors = embeddings.generate_embeddings_batch(["first chunk", "second chunk"])

    assert len(vectors) == 2
    assert all(len(vector) == 768 for vector in vectors)
    assert fake.calls[0]["input_type"] == "search_document"
    assert fake.calls[0]["output_dimension"] == 768
    assert fake.calls[0]["embedding_types"] == ["float"]


def test_cohere_query_embedding_uses_search_query(monkeypatch):
    fake = FakeCohere()
    monkeypatch.setenv("EMBEDDING_PROVIDER", "cohere")
    monkeypatch.setattr(embeddings, "_cohere_client", lambda: fake)

    vector = embeddings.generate_query_embedding("What is the invoice total?")

    assert len(vector) == 768
    assert fake.calls[0]["input_type"] == "search_query"


def test_invalid_embedding_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "unknown")

    with pytest.raises(ValueError, match="EMBEDDING_PROVIDER"):
        embeddings.get_embedding_provider()


def test_empty_embedding_text_is_rejected(monkeypatch):
    monkeypatch.setenv("EMBEDDING_PROVIDER", "cohere")

    with pytest.raises(ValueError, match="cannot be empty"):
        embeddings.generate_query_embedding("   ")
