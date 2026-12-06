"""Focused regression tests for quota rollback and document ownership.

These tests use fake sessions. They verify route-level transaction behavior and
ownership predicates, but do not replace PostgreSQL concurrency or full RAG
retrieval integration tests.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend import ask, assistant, rag_pipeline


class Result:
    def __init__(self, *, row=None, rows=None, mapping=None):
        self.row = row
        self.rows = rows or []
        self.mapping = mapping

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows

    def mappings(self):
        return self

    def first(self):
        return self.mapping


class TransactionalFakeDB:
    def __init__(self, document=None):
        self.document = document
        self.quota_entries = 0
        self.committed = False
        self.rolled_back = False
        self.closed = False
        self.statements = []
        self.conversation_id = uuid4()

    @contextmanager
    def begin(self):
        quota_before = self.quota_entries
        try:
            yield self
        except Exception:
            self.quota_entries = quota_before
            self.rolled_back = True
            raise
        else:
            self.committed = True

    def execute(self, query, params=None):
        sql = " ".join(str(query).split())
        self.statements.append((sql, params or {}))

        if "INSERT INTO conversations" in sql:
            return Result(row=SimpleNamespace(id=self.conversation_id))

        if "SELECT role, content" in sql:
            return Result(rows=[])

        if "FROM documents" in sql and "WHERE id =" in sql:
            return Result(mapping=self.document)

        if "FROM document_chunks" in sql:
            return Result(rows=[])

        return Result()

    def close(self):
        self.closed = True


def test_document_question_failure_rolls_back_question_quota(monkeypatch):
    db = TransactionalFakeDB()
    monkeypatch.setattr(ask, "SessionLocal", lambda: db)

    def charge(session, user_id, metric, quantity=1):
        assert metric == "monthly_questions"
        session.quota_entries += quantity

    monkeypatch.setattr(ask, "record_usage", charge)

    def fail_rag(**kwargs):
        raise RuntimeError("simulated generation failure")

    monkeypatch.setattr(ask, "generate_answer", fail_rag)

    request = ask.QuestionRequest(question="Summarize my document")

    with pytest.raises(HTTPException) as exc:
        ask.ask_question(request, current_user={"id": str(uuid4())})

    assert exc.value.status_code == 500
    assert db.rolled_back is True
    assert db.committed is False
    assert db.quota_entries == 0
    assert db.closed is True


def test_document_question_success_commits_question_quota(monkeypatch):
    db = TransactionalFakeDB()
    monkeypatch.setattr(ask, "SessionLocal", lambda: db)

    def charge(session, user_id, metric, quantity=1):
        session.quota_entries += quantity

    monkeypatch.setattr(ask, "record_usage", charge)
    monkeypatch.setattr(
        ask,
        "generate_answer",
        lambda **kwargs: {"answer": "Grounded answer", "sources": []},
    )

    request = ask.QuestionRequest(question="What does my document say?")
    response = ask.ask_question(request, current_user={"id": str(uuid4())})

    assert response["answer"] == "Grounded answer"
    assert db.committed is True
    assert db.rolled_back is False
    assert db.quota_entries == 1
    assert db.closed is True


class FailingGemini:
    interactions = None

    def __init__(self):
        self.interactions = self

    def create(self, **kwargs):
        raise RuntimeError("simulated Gemini outage")


def test_general_assistant_failure_rolls_back_question_quota(monkeypatch):
    db = TransactionalFakeDB()
    monkeypatch.setattr(assistant, "SessionLocal", lambda: db)
    monkeypatch.setattr(assistant, "client", FailingGemini())
    monkeypatch.setattr(assistant, "get_user_memory_context", lambda *_: [])

    def charge(session, user_id, metric, quantity=1):
        assert metric == "monthly_questions"
        session.quota_entries += quantity

    monkeypatch.setattr(assistant, "record_usage", charge)

    request = assistant.ChatRequest(message="Explain a basic concept")

    with pytest.raises(HTTPException) as exc:
        assistant.chat(request, current_user={"id": str(uuid4())})

    assert exc.value.status_code == 502
    assert db.rolled_back is True
    assert db.committed is False
    assert db.quota_entries == 0
    assert db.closed is True


def test_document_details_rejects_document_not_owned_by_user(monkeypatch):
    db = TransactionalFakeDB(document=None)
    monkeypatch.setattr(ask, "SessionLocal", lambda: db)

    document_id = str(uuid4())
    owner_id = str(uuid4())

    with pytest.raises(HTTPException) as exc:
        ask.get_document_details(
            document_id=document_id,
            current_user={"id": owner_id, "role": "user"},
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Document not found."

    document_query = next(
        sql for sql, _ in db.statements if "FROM documents" in sql
    )
    document_params = next(
        params for sql, params in db.statements if "FROM documents" in sql
    )
    assert "AND user_id = CAST(:user_id AS UUID)" in document_query
    assert document_params["user_id"] == owner_id
    assert db.closed is True


def test_rag_pipeline_scopes_retrieval_to_authenticated_user(monkeypatch):
    calls = []

    def fake_search_documents(**kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(rag_pipeline, "search_documents", fake_search_documents)

    result = rag_pipeline.generate_answer(
        question="Find the project deadline",
        top_k=3,
        document_id="document-123",
        user_id="user-456",
    )

    assert result["sources"] == []
    assert calls == [{
        "question": "Find the project deadline",
        "top_k": 3,
        "document_id": "document-123",
        "user_id": "user-456",
    }]
