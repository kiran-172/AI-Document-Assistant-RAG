"""Embedding provider selection with isolated Gemini and Cohere vectors.

Set EMBEDDING_PROVIDER=gemini (default) or cohere. Cohere vectors are written
to a separate table by upload.py; never mix them with document_chunks.
"""
import math
import os
import time
from functools import lru_cache


EMBEDDING_DIMENSIONS = 768
BATCH_SIZE = 20


def get_embedding_provider() -> str:
    provider = os.getenv("EMBEDDING_PROVIDER", "gemini").strip().lower()
    if provider not in {"gemini", "cohere"}:
        raise ValueError("EMBEDDING_PROVIDER must be 'gemini' or 'cohere'.")
    return provider


@lru_cache(maxsize=1)
def _gemini_client():
    from dotenv import load_dotenv
    from google import genai

    load_dotenv()
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is required for Gemini embeddings.")
    return genai.Client(api_key=key)


@lru_cache(maxsize=1)
def _cohere_client():
    import cohere

    key = os.getenv("COHERE_API_KEY")
    if not key:
        raise RuntimeError("COHERE_API_KEY is required for Cohere embeddings.")
    return cohere.ClientV2(api_key=key)


def _normalize(values):
    if len(values) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected {EMBEDDING_DIMENSIONS} embedding values; received {len(values)}."
        )
    magnitude = math.sqrt(sum(float(value) ** 2 for value in values))
    if magnitude == 0:
        raise ValueError("Generated embedding has zero magnitude.")
    return [float(value) / magnitude for value in values]


def create_embeddings_batch(texts: list[str], task_type: str) -> list[list[float]]:
    if not texts:
        return []
    if any(not isinstance(item, str) or not item.strip() for item in texts):
        raise ValueError("Embedding texts cannot be empty.")

    provider = get_embedding_provider()
    output = []

    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]

        if provider == "cohere":
            input_type = (
                "search_query"
                if task_type == "RETRIEVAL_QUERY"
                else "search_document"
            )
            response = _cohere_client().embed(
                model=os.getenv("COHERE_EMBED_MODEL", "embed-v5.0-fast"),
                texts=batch,
                input_type=input_type,
                embedding_types=["float"],
                output_dimension=EMBEDDING_DIMENSIONS,
            )
            vectors = response.embeddings.float
        else:
            from google.genai import types

            response = _gemini_client().models.embed_content(
                model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )
            if not response.embeddings:
                raise RuntimeError("Gemini returned no embeddings.")
            vectors = [item.values for item in response.embeddings]

        if len(vectors) != len(batch):
            raise ValueError("Embedding response count does not match input count.")

        output.extend(_normalize(vector) for vector in vectors)

        if provider == "gemini" and start + BATCH_SIZE < len(texts):
            time.sleep(1)

    return output


def create_embedding(text: str, task_type: str) -> list[float]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")
    return create_embeddings_batch([text], task_type)[0]


def generate_embeddings_batch(texts: list[str]) -> list[list[float]]:
    return create_embeddings_batch(texts, "RETRIEVAL_DOCUMENT")


def generate_query_embedding(text: str) -> list[float]:
    return create_embedding(text, "RETRIEVAL_QUERY")
