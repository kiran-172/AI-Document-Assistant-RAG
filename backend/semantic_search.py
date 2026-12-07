import time
from uuid import UUID

from sqlalchemy import text

from backend.database import SessionLocal
from backend.embeddings import generate_query_embedding, get_embedding_provider


def search_documents(
    question: str,
    top_k: int = 3,
    document_id: str | None = None,
    user_id: str | None = None,
):
    if not question or not question.strip():
        raise ValueError("Search question cannot be empty.")
    if top_k < 1:
        raise ValueError("top_k must be at least 1.")
    if not user_id:
        raise ValueError("Authenticated user ID is required.")

    try:
        UUID(user_id)
        if document_id:
            UUID(document_id)
    except ValueError as exc:
        raise ValueError("Invalid user ID or document ID.") from exc

    provider = get_embedding_provider()
    started = time.perf_counter()
    query_embedding = generate_query_embedding(question)
    print(
        f"[TIMING] {provider} query embedding: {time.perf_counter() - started:.2f}s",
        flush=True,
    )

    embedding_string = "[" + ",".join(str(value) for value in query_embedding) + "]"
    table = "document_chunks_cohere" if provider == "cohere" else "document_chunks"

    db = SessionLocal()
    try:
        query = text(f"""
            SELECT
                d.filename,
                c.document_id,
                c.chunk_index,
                c.content,
                1 - (c.embedding <=> CAST(:query_embedding AS vector)) AS similarity
            FROM {table} c
            INNER JOIN documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL
              AND d.user_id = CAST(:user_id AS UUID)
              AND (
                CAST(:document_id AS UUID) IS NULL
                OR c.document_id = CAST(:document_id AS UUID)
              )
            ORDER BY c.embedding <=> CAST(:query_embedding AS vector)
            LIMIT :top_k
        """)
        result = db.execute(
            query,
            {
                "query_embedding": embedding_string,
                "user_id": user_id,
                "document_id": document_id,
                "top_k": top_k,
            },
        )
        rows = [dict(row) for row in result.mappings()]
        print(f"[TIMING] {provider} retrieved chunks: {len(rows)}", flush=True)
        return rows
    finally:
        db.close()
