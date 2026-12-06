import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.auth import get_current_user
from backend.database import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/memory", tags=["Personal Memory"])


class MemoryCreate(BaseModel):
    memory_key: str = Field(min_length=2, max_length=80)
    memory_value: str = Field(min_length=1, max_length=1000)
    category: str = Field(default="general", min_length=2, max_length=40)


class MemoryUpdate(BaseModel):
    memory_key: str | None = Field(default=None, min_length=2, max_length=80)
    memory_value: str | None = Field(default=None, min_length=1, max_length=1000)
    category: str | None = Field(default=None, min_length=2, max_length=40)


def _clean(value: str) -> str:
    return value.strip()


def get_user_memory_context(db, user_id: str, limit: int = 20) -> list[dict]:
    """Return only explicitly saved memories belonging to this user."""
    rows = db.execute(
        text("""
            SELECT memory_key, memory_value, category
            FROM user_memories
            WHERE user_id = :user_id
            ORDER BY updated_at DESC
            LIMIT :limit
        """),
        {"user_id": user_id, "limit": limit}
    ).fetchall()

    return [
        {
            "memory_key": row.memory_key,
            "memory_value": row.memory_value,
            "category": row.category
        }
        for row in rows
    ]


@router.get("")
def list_memories(current_user: dict = Depends(get_current_user)):
    db = SessionLocal()
    try:
        rows = db.execute(
            text("""
                SELECT id, memory_key, memory_value, category,
                       created_at, updated_at
                FROM user_memories
                WHERE user_id = :user_id
                ORDER BY updated_at DESC
            """),
            {"user_id": str(current_user["id"])}
        ).fetchall()

        return {
            "success": True,
            "memories": [
                {
                    "id": str(row.id),
                    "memory_key": row.memory_key,
                    "memory_value": row.memory_value,
                    "category": row.category,
                    "created_at": row.created_at.isoformat(),
                    "updated_at": row.updated_at.isoformat()
                }
                for row in rows
            ]
        }
    finally:
        db.close()


@router.post("", status_code=201)
def create_memory(
    request: MemoryCreate,
    current_user: dict = Depends(get_current_user)
):
    # Calling this endpoint is the user's explicit approval to save the memory.
    memory_key = _clean(request.memory_key)
    memory_value = _clean(request.memory_value)
    category = _clean(request.category).lower()

    if not memory_key or not memory_value:
        raise HTTPException(status_code=422, detail="Memory key and value cannot be empty.")

    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                INSERT INTO user_memories
                    (user_id, memory_key, memory_value, category)
                VALUES
                    (:user_id, :memory_key, :memory_value, :category)
                RETURNING id, memory_key, memory_value, category,
                          created_at, updated_at
            """),
            {
                "user_id": str(current_user["id"]),
                "memory_key": memory_key,
                "memory_value": memory_value,
                "category": category
            }
        ).fetchone()
        db.commit()

        return {
            "success": True,
            "memory": {
                "id": str(row.id),
                "memory_key": row.memory_key,
                "memory_value": row.memory_value,
                "category": row.category,
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat()
            }
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A memory with this key already exists. Update the existing memory instead."
        )
    except Exception:
        db.rollback()
        logger.exception("Could not save personal memory.")
        raise HTTPException(status_code=500, detail="Could not save this memory.")
    finally:
        db.close()


@router.patch("/{memory_id}")
def update_memory(
    memory_id: UUID,
    request: MemoryUpdate,
    current_user: dict = Depends(get_current_user)
):
    updates = request.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")

    allowed = {"memory_key", "memory_value", "category"}
    cleaned = {}
    for key, value in updates.items():
        if key not in allowed:
            continue
        if value is None:
            raise HTTPException(status_code=422, detail=f"{key} cannot be null.")
        value = value.strip()
        if not value:
            raise HTTPException(status_code=422, detail=f"{key} cannot be empty.")
        cleaned[key] = value.lower() if key == "category" else value

    if not cleaned:
        raise HTTPException(status_code=422, detail="No valid fields were provided.")

    assignments = ", ".join(f"{key} = :{key}" for key in cleaned)
    params = {
        **cleaned,
        "memory_id": str(memory_id),
        "user_id": str(current_user["id"])
    }

    db = SessionLocal()
    try:
        row = db.execute(
            text(f"""
                UPDATE user_memories
                SET {assignments}, updated_at = CURRENT_TIMESTAMP
                WHERE id = :memory_id AND user_id = :user_id
                RETURNING id, memory_key, memory_value, category,
                          created_at, updated_at
            """),
            params
        ).fetchone()
        if not row:
            db.rollback()
            raise HTTPException(status_code=404, detail="Memory not found.")
        db.commit()

        return {
            "success": True,
            "memory": {
                "id": str(row.id),
                "memory_key": row.memory_key,
                "memory_value": row.memory_value,
                "category": row.category,
                "created_at": row.created_at.isoformat(),
                "updated_at": row.updated_at.isoformat()
            }
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A memory with this key already exists.")
    finally:
        db.close()


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                DELETE FROM user_memories
                WHERE id = :memory_id AND user_id = :user_id
                RETURNING id
            """),
            {
                "memory_id": str(memory_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not row:
            db.rollback()
            raise HTTPException(status_code=404, detail="Memory not found.")

        db.commit()
        return {"success": True, "deleted": True}
    finally:
        db.close()
