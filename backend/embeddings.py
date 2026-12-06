
import os
import math
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing from .env")

client = genai.Client(api_key=API_KEY)

MODEL_NAME = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768

# Conservative batch size; adjust after verifying API limits.
BATCH_SIZE = 20


def _normalize_embedding(embedding: list[float]) -> list[float]:
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError("Unexpected embedding dimensions.")

    magnitude = math.sqrt(sum(value * value for value in embedding))

    if magnitude == 0:
        raise ValueError("Generated embedding has zero magnitude.")

    return [value / magnitude for value in embedding]


def create_embeddings_batch(
    texts: list[str],
    task_type: str
) -> list[list[float]]:

    if not texts:
        return []

    if any(not text or not text.strip() for text in texts):
        raise ValueError("Embedding texts cannot be empty.")

    all_embeddings = []

    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]

        result = client.models.embed_content(
            model=MODEL_NAME,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIMENSIONS
            )
        )

        if not result.embeddings or len(result.embeddings) != len(batch):
            raise ValueError("Embedding response count does not match input count.")

        for item in result.embeddings:
            all_embeddings.append(
                _normalize_embedding(item.values)
            )

        # Small delay between batches to reduce request bursts.
        if start + BATCH_SIZE < len(texts):
            time.sleep(1)

    return all_embeddings


def create_embedding(text: str, task_type: str) -> list[float]:
    if not text or not text.strip():
        raise ValueError("Text cannot be empty.")

    return create_embeddings_batch([text], task_type)[0]


def generate_embeddings_batch(texts: list[str]) -> list[list[float]]:
    return create_embeddings_batch(texts, "RETRIEVAL_DOCUMENT")


def generate_embedding(text: str) -> list[float]:
    return create_embedding(text, "RETRIEVAL_DOCUMENT")


def generate_query_embedding(text: str) -> list[float]:
    return create_embedding(text, "RETRIEVAL_QUERY")
