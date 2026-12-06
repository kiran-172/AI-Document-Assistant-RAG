import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from backend.auth import get_current_user
from backend.database import SessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/calendar",
    tags=["Calendar and Reminders"]
)


def require_timezone(value):
    if value is not None and (
        value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError("A timezone-aware date and time is required.")
    return value


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    location: str | None = Field(default=None, max_length=300)
    starts_at: datetime
    ends_at: datetime | None = None
    is_all_day: bool = False
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def validate_datetime(cls, value):
        return require_timezone(value)


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    location: str | None = Field(default=None, max_length=300)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_all_day: bool | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def validate_datetime(cls, value):
        return require_timezone(value)


class ReminderCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    remind_at: datetime
    event_id: UUID | None = None

    @field_validator("remind_at")
    @classmethod
    def validate_datetime(cls, value):
        return require_timezone(value)


class ReminderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10000)
    remind_at: datetime | None = None
    event_id: UUID | None = None
    is_completed: bool | None = None

    @field_validator("remind_at")
    @classmethod
    def validate_datetime(cls, value):
        return require_timezone(value)


def clean_text(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def event_response(row):
    return {
        "id": str(row.id),
        "title": row.title,
        "description": row.description,
        "location": row.location,
        "starts_at": row.starts_at.isoformat(),
        "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "is_all_day": row.is_all_day,
        "timezone": row.timezone,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat()
    }


def reminder_response(row):
    return {
        "id": str(row.id),
        "event_id": str(row.event_id) if row.event_id else None,
        "title": row.title,
        "description": row.description,
        "remind_at": row.remind_at.isoformat(),
        "is_completed": row.is_completed,
        "completed_at": (
            row.completed_at.isoformat() if row.completed_at else None
        ),
        "notification_sent_at": (
            row.notification_sent_at.isoformat()
            if row.notification_sent_at else None
        ),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat()
    }


def verify_event_owner(db, event_id, user_id):
    exists = db.execute(
        text("""
            SELECT id FROM calendar_events
            WHERE id = :event_id AND user_id = :user_id
        """),
        {"event_id": str(event_id), "user_id": user_id}
    ).fetchone()

    if not exists:
        raise HTTPException(status_code=404, detail="Calendar event not found.")


# --------------------------------------------------
# Calendar Events
# --------------------------------------------------

@router.post("/events", status_code=201)
def create_event(
    request: EventCreate,
    current_user: dict = Depends(get_current_user)
):
    data = request.model_dump()
    data["title"] = clean_text(data["title"])
    data["description"] = clean_text(data["description"])
    data["location"] = clean_text(data["location"])
    data["timezone"] = clean_text(data["timezone"])

    if not data["title"]:
        raise HTTPException(status_code=422, detail="Event title cannot be empty.")

    if data["ends_at"] and data["ends_at"] <= data["starts_at"]:
        raise HTTPException(status_code=422, detail="Event end must be after its start.")

    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                INSERT INTO calendar_events (
                    user_id, title, description, location,
                    starts_at, ends_at, is_all_day, timezone
                )
                VALUES (
                    :user_id, :title, :description, :location,
                    :starts_at, :ends_at, :is_all_day, :timezone
                )
                RETURNING *
            """),
            {"user_id": str(current_user["id"]), **data}
        ).fetchone()

        db.commit()
        return {"success": True, "event": event_response(row)}

    except Exception:
        db.rollback()
        logger.exception("Could not create calendar event.")
        raise HTTPException(status_code=500, detail="Could not create calendar event.")
    finally:
        db.close()


@router.get("/events")
def list_events(current_user: dict = Depends(get_current_user)):
    db = SessionLocal()
    try:
        rows = db.execute(
            text("""
                SELECT * FROM calendar_events
                WHERE user_id = :user_id
                ORDER BY starts_at ASC
            """),
            {"user_id": str(current_user["id"])}
        ).fetchall()

        return {
            "success": True,
            "events": [event_response(row) for row in rows]
        }
    finally:
        db.close()


@router.get("/events/{event_id}")
def get_event(
    event_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                SELECT * FROM calendar_events
                WHERE id = :event_id AND user_id = :user_id
            """),
            {
                "event_id": str(event_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Calendar event not found.")

        return {"success": True, "event": event_response(row)}
    finally:
        db.close()


@router.patch("/events/{event_id}")
def update_event(
    event_id: UUID,
    request: EventUpdate,
    current_user: dict = Depends(get_current_user)
):
    updates = request.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")

    for key in ("title", "description", "location", "timezone"):
        if key in updates:
            updates[key] = clean_text(updates[key])
            if key in ("title", "timezone") and not updates[key]:
                raise HTTPException(status_code=422, detail=f"{key} cannot be empty.")

    if "starts_at" in updates and updates["starts_at"] is None:
        raise HTTPException(status_code=422, detail="Event start time cannot be null.")

    db = SessionLocal()
    try:
        existing = db.execute(
            text("""
                SELECT starts_at, ends_at FROM calendar_events
                WHERE id = :event_id AND user_id = :user_id
            """),
            {
                "event_id": str(event_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not existing:
            raise HTTPException(status_code=404, detail="Calendar event not found.")

        start = updates.get("starts_at", existing.starts_at)
        end = updates.get("ends_at", existing.ends_at)

        if end is not None and end <= start:
            raise HTTPException(status_code=422, detail="Event end must be after its start.")

        assignments = ", ".join(f"{key} = :{key}" for key in updates)

        row = db.execute(
            text(f"""
                UPDATE calendar_events
                SET {assignments}, updated_at = CURRENT_TIMESTAMP
                WHERE id = :event_id AND user_id = :user_id
                RETURNING *
            """),
            {
                **updates,
                "event_id": str(event_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        db.commit()
        return {"success": True, "event": event_response(row)}

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Could not update calendar event.")
        raise HTTPException(status_code=500, detail="Could not update calendar event.")
    finally:
        db.close()


@router.delete("/events/{event_id}")
def delete_event(
    event_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                DELETE FROM calendar_events
                WHERE id = :event_id AND user_id = :user_id
                RETURNING id
            """),
            {
                "event_id": str(event_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Calendar event not found.")

        db.commit()
        return {"success": True, "deleted": True}
    except HTTPException:
        db.rollback()
        raise
    finally:
        db.close()


# --------------------------------------------------
# Reminders
# --------------------------------------------------

@router.post("/reminders", status_code=201)
def create_reminder(
    request: ReminderCreate,
    current_user: dict = Depends(get_current_user)
):
    data = request.model_dump()
    data["title"] = clean_text(data["title"])
    data["description"] = clean_text(data["description"])

    if not data["title"]:
        raise HTTPException(status_code=422, detail="Reminder title cannot be empty.")

    db = SessionLocal()
    try:
        if data["event_id"]:
            verify_event_owner(db, data["event_id"], str(current_user["id"]))

        row = db.execute(
            text("""
                INSERT INTO user_reminders (
                    user_id, event_id, title, description, remind_at
                )
                VALUES (
                    :user_id, :event_id, :title, :description, :remind_at
                )
                RETURNING *
            """),
            {
                "user_id": str(current_user["id"]),
                **data
            }
        ).fetchone()

        db.commit()
        return {"success": True, "reminder": reminder_response(row)}

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Could not create reminder.")
        raise HTTPException(status_code=500, detail="Could not create reminder.")
    finally:
        db.close()


@router.get("/reminders")
def list_reminders(current_user: dict = Depends(get_current_user)):
    db = SessionLocal()
    try:
        rows = db.execute(
            text("""
                SELECT * FROM user_reminders
                WHERE user_id = :user_id
                ORDER BY is_completed ASC, remind_at ASC
            """),
            {"user_id": str(current_user["id"])}
        ).fetchall()

        return {
            "success": True,
            "reminders": [reminder_response(row) for row in rows]
        }
    finally:
        db.close()


@router.patch("/reminders/{reminder_id}")
def update_reminder(
    reminder_id: UUID,
    request: ReminderUpdate,
    current_user: dict = Depends(get_current_user)
):
    updates = request.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")

    if "title" in updates:
        updates["title"] = clean_text(updates["title"])
        if not updates["title"]:
            raise HTTPException(status_code=422, detail="Reminder title cannot be empty.")

    if "description" in updates:
        updates["description"] = clean_text(updates["description"])

    if "remind_at" in updates and updates["remind_at"] is None:
        raise HTTPException(status_code=422, detail="Reminder time cannot be null.")

    db = SessionLocal()
    try:
        existing = db.execute(
            text("""
                SELECT id FROM user_reminders
                WHERE id = :reminder_id AND user_id = :user_id
            """),
            {
                "reminder_id": str(reminder_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not existing:
            raise HTTPException(status_code=404, detail="Reminder not found.")

        if "event_id" in updates and updates["event_id"] is not None:
            verify_event_owner(db, updates["event_id"], str(current_user["id"]))

        if "is_completed" in updates:
            updates["completed_at"] = (
                datetime.now().astimezone() if updates["is_completed"] else None
            )

        assignments = ", ".join(f"{key} = :{key}" for key in updates)

        row = db.execute(
            text(f"""
                UPDATE user_reminders
                SET {assignments}, updated_at = CURRENT_TIMESTAMP
                WHERE id = :reminder_id AND user_id = :user_id
                RETURNING *
            """),
            {
                **updates,
                "reminder_id": str(reminder_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        db.commit()
        return {"success": True, "reminder": reminder_response(row)}

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Could not update reminder.")
        raise HTTPException(status_code=500, detail="Could not update reminder.")
    finally:
        db.close()


@router.delete("/reminders/{reminder_id}")
def delete_reminder(
    reminder_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()
    try:
        row = db.execute(
            text("""
                DELETE FROM user_reminders
                WHERE id = :reminder_id AND user_id = :user_id
                RETURNING id
            """),
            {
                "reminder_id": str(reminder_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not row:
            raise HTTPException(status_code=404, detail="Reminder not found.")

        db.commit()
        return {"success": True, "deleted": True}
    except HTTPException:
        db.rollback()
        raise
    finally:
        db.close()
