
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend import memory
from backend.auth import get_current_user


@pytest.fixture(scope="session")
def test_engine():
    # Derive connection settings from the local configuration,
    # but connect only to the dedicated test database.
    from backend.database import engine

    test_url = engine.url.set(database="ai_document_assistant_test")

    if test_url.database != "ai_document_assistant_test":
        raise RuntimeError("Refusing to run outside the test database.")

    db_engine = create_engine(test_url)

    with db_engine.begin() as connection:
        actual_db = connection.execute(
            text("SELECT current_database()")
        ).scalar()

        if actual_db != "ai_document_assistant_test":
            raise RuntimeError(f"Unexpected database: {actual_db}")

        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id UUID PRIMARY KEY
            )
        """))

        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS user_memories (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                memory_key VARCHAR(80) NOT NULL,
                memory_value VARCHAR(1000) NOT NULL,
                category VARCHAR(40) NOT NULL DEFAULT 'general',
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_user_memories_user_key
                    UNIQUE (user_id, memory_key),
                CONSTRAINT ck_user_memories_key_nonempty
                    CHECK (length(trim(memory_key)) >= 2),
                CONSTRAINT ck_user_memories_value_nonempty
                    CHECK (length(trim(memory_value)) >= 1)
            )
        """))

    yield db_engine
    db_engine.dispose()


@pytest.fixture
def api(test_engine, monkeypatch):
    test_session = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False
    )

    monkeypatch.setattr(memory, "SessionLocal", test_session)

    user_id = uuid.uuid4()

    with test_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO users (id) VALUES (:id)"),
            {"id": str(user_id)}
        )

    app = FastAPI()
    app.include_router(memory.router)

    app.dependency_overrides[get_current_user] = (
        lambda: {"id": str(user_id)}
    )

    client = TestClient(app)

    yield client, app, user_id

    client.close()

    with test_engine.begin() as connection:
        connection.execute(
            text("DELETE FROM users WHERE id = :id"),
            {"id": str(user_id)}
        )


def test_list_memories(api):
    client, _, _ = api

    response = client.get("/api/v1/memory")

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["memories"] == []


def test_create_memory(api):
    client, _, _ = api

    response = client.post(
        "/api/v1/memory",
        json={
            "memory_key": "preferred_language",
            "memory_value": "English",
            "category": "preferences"
        }
    )

    assert response.status_code == 201
    assert response.json()["success"] is True
    assert response.json()["memory"]["memory_value"] == "English"


def test_update_memory(api):
    client, _, _ = api

    created = client.post(
        "/api/v1/memory",
        json={
            "memory_key": "preferred_language",
            "memory_value": "English",
            "category": "preferences"
        }
    )

    memory_id = created.json()["memory"]["id"]

    response = client.patch(
        f"/api/v1/memory/{memory_id}",
        json={"memory_value": "Kannada"}
    )

    assert response.status_code == 200
    assert response.json()["memory"]["memory_value"] == "Kannada"


def test_duplicate_memory_key_is_rejected(api):
    client, _, _ = api

    payload = {
        "memory_key": "preferred_language",
        "memory_value": "English",
        "category": "preferences"
    }

    first = client.post("/api/v1/memory", json=payload)
    second = client.post("/api/v1/memory", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_delete_memory(api):
    client, _, _ = api

    created = client.post(
        "/api/v1/memory",
        json={
            "memory_key": "temporary_test",
            "memory_value": "Test value"
        }
    )

    memory_id = created.json()["memory"]["id"]

    response = client.delete(f"/api/v1/memory/{memory_id}")

    assert response.status_code == 200
    assert response.json()["deleted"] is True

    missing = client.get("/api/v1/memory")

    assert all(
        item["id"] != memory_id
        for item in missing.json()["memories"]
    )


def test_user_cannot_access_another_users_memory(api):
    client, app, _ = api

    created = client.post(
        "/api/v1/memory",
        json={
            "memory_key": "private_note",
            "memory_value": "User one test memory"
        }
    )

    memory_id = created.json()["memory"]["id"]
    second_user_id = uuid.uuid4()

    from backend.database import engine

    test_url = engine.url.set(database="ai_document_assistant_test")
    isolation_engine = create_engine(test_url)

    try:
        with isolation_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO users (id) VALUES (:id)"),
                {"id": str(second_user_id)}
            )

        app.dependency_overrides[get_current_user] = (
            lambda: {"id": str(second_user_id)}
        )

        response = client.delete(f"/api/v1/memory/{memory_id}")

        assert response.status_code == 404

    finally:
        with isolation_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM users WHERE id = :id"),
                {"id": str(second_user_id)}
            )
        isolation_engine.dispose()
