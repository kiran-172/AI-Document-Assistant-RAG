-- Cohere embeddings are stored separately from Gemini vectors.
-- Apply only to a dedicated test database before using EMBEDDING_PROVIDER=cohere.
CREATE TABLE IF NOT EXISTS document_chunks_cohere (
    id BIGSERIAL PRIMARY KEY,
    document_id UUID NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding VECTOR(768) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_document_chunks_cohere_document_chunk
        UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_document_chunks_cohere_document_id
    ON document_chunks_cohere(document_id);

CREATE INDEX IF NOT EXISTS idx_document_chunks_cohere_embedding
    ON document_chunks_cohere
    USING hnsw (embedding vector_cosine_ops);
