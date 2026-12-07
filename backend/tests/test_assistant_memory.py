
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend import assistant


class FakeResult:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeDB:
    def __init__(self):
        self.conversation_id = uuid4()
        self.executed = []

    def begin(self):
        return nullcontext()

    def execute(self, query, params=None):
        sql = str(query)
        self.executed.append((sql, params))

        if "INSERT INTO conversations" in sql:
            return FakeResult(
                row=SimpleNamespace(id=self.conversation_id)
            )

        if "SELECT role, content" in sql:
            return FakeResult(rows=[])

        return FakeResult()

    def close(self):
        pass


class FakeGemini:
    def __init__(self):
        self.prompt = None
        self.interactions = self

    def create(self, **kwargs):
        self.prompt = kwargs["input"]
        return SimpleNamespace(
            output_text="This is a mocked KiranAI response."
        )


@pytest.fixture
def fake_chat_environment(monkeypatch):
    db = FakeDB()
    gemini = FakeGemini()

    monkeypatch.setattr(
        assistant,
        "SessionLocal",
        lambda: db
    )

    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setattr(
        assistant,
        "client",
        gemini
    )

    def fake_generate_text(prompt, **kwargs):
        gemini.prompt = prompt
        return "This is a mocked KiranAI response."

    monkeypatch.setattr(
        assistant,
        "generate_text",
        fake_generate_text
    )

    # Quota enforcement is tested separately.
    monkeypatch.setattr(
        assistant,
        "record_usage",
        lambda db, user_id, metric, quantity=1: None
    )

    return db, gemini


def test_general_chat_includes_approved_memories(
    monkeypatch,
    fake_chat_environment
):
    db, gemini = fake_chat_environment

    saved_memories = [
        {
            "memory_key": "preferred_language",
            "memory_value": "Kannada",
            "category": "preference"
        }
    ]

    memory_calls = []

    def fake_memory_context(session, user_id):
        memory_calls.append(user_id)
        return saved_memories

    monkeypatch.setattr(
        assistant,
        "get_user_memory_context",
        fake_memory_context
    )

    user_id = str(uuid4())

    request = assistant.ChatRequest(
        message="Which language do I prefer?"
    )

    response = assistant.chat(
        request=request,
        current_user={"id": user_id}
    )

    assert response["success"] is True
    assert response["mode"] == "general"
    assert response["answer"] == (
        "This is a mocked KiranAI response."
    )

    assert user_id in memory_calls
    assert "preferred_language" in gemini.prompt
    assert "Kannada" in gemini.prompt

    assert db.executed


def test_document_chat_does_not_load_personal_memories(
    monkeypatch,
    fake_chat_environment
):
    db, _ = fake_chat_environment

    def unexpected_memory_call(session, user_id):
        pytest.fail(
            "Document chat must not load personal memories."
        )

    monkeypatch.setattr(
        assistant,
        "get_user_memory_context",
        unexpected_memory_call
    )

    import backend.rag_pipeline as rag_pipeline

    def fake_generate_answer(**kwargs):
        return {
            "answer": "Answer based on uploaded document.",
            "sources": [
                {"source_id": "S1", "filename": "sample.pdf"}
            ]
        }

    monkeypatch.setattr(
        rag_pipeline,
        "generate_answer",
        fake_generate_answer
    )

    request = assistant.ChatRequest(
        message="Summarize my document.",
        mode="document"
    )

    response = assistant.chat(
        request=request,
        current_user={"id": str(uuid4())}
    )

    assert response["success"] is True
    assert response["mode"] == "document"
    assert response["answer"] == (
        "Answer based on uploaded document."
    )
    assert len(response["sources"]) == 1
    assert db.executed
