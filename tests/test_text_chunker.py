import pytest

from backend.text_chunker import split_text_into_chunks


def test_split_text_into_chunks():
    text = "This is a sample document. " * 100

    chunks = split_text_into_chunks(text)

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)


def test_chunks_respect_chunk_size():
    text = "This is a sample document. " * 100

    chunks = split_text_into_chunks(
        text,
        chunk_size=100,
        chunk_overlap=10
    )

    assert all(len(chunk) <= 100 for chunk in chunks)


def test_empty_text_raises_error():
    with pytest.raises(ValueError):
        split_text_into_chunks("")


def test_whitespace_text_raises_error():
    with pytest.raises(ValueError):
        split_text_into_chunks("   \n   ")