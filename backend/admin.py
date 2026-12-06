from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database import SessionLocal
from backend.auth import require_admin


router = APIRouter(
    prefix="/api/v1/admin",
    tags=["Admin Dashboard"]
)


@router.get("/summary")
def get_admin_summary(
    current_admin: dict = Depends(require_admin)
):
    db = SessionLocal()

    try:
        # 1. User statistics
        user_stats = db.execute(
            text("""
                SELECT
                    COUNT(*) AS total_users,
                    COUNT(*) FILTER (
                        WHERE is_active IS TRUE
                    ) AS active_users,
                    COUNT(*) FILTER (
                        WHERE is_active IS FALSE
                    ) AS inactive_users,
                    COUNT(*) FILTER (
                        WHERE LOWER(role) = 'admin'
                    ) AS total_admins,
                    COUNT(*) FILTER (
                        WHERE created_at >= NOW() - INTERVAL '7 days'
                    ) AS registrations_last_7_days
                FROM users
            """)
        ).mappings().one()

        # 2. Document statistics
        document_stats = db.execute(
            text("""
                SELECT
                    COUNT(*) AS total_documents,
                    COUNT(*) FILTER (
                        WHERE LOWER(status) = 'processed'
                    ) AS processed_documents,
                    COUNT(*) FILTER (
                        WHERE LOWER(status) = 'processing'
                    ) AS processing_documents,
                    COUNT(*) FILTER (
                        WHERE LOWER(status) = 'failed'
                    ) AS failed_documents,
                    COALESCE(SUM(file_size), 0) AS total_storage_bytes
                FROM documents
            """)
        ).mappings().one()

        # 3. Assistant statistics
        assistant_stats = db.execute(
            text("""
                SELECT
                    (SELECT COUNT(*) FROM conversations)
                        AS total_conversations,
                    (SELECT COUNT(*) FROM messages)
                        AS total_messages
            """)
        ).mappings().one()

        return {
            "success": True,
            "users": {
                "total": user_stats["total_users"],
                "active": user_stats["active_users"],
                "inactive": user_stats["inactive_users"],
                "admins": user_stats["total_admins"],
                "registrations_last_7_days":
                    user_stats["registrations_last_7_days"]
            },
            "documents": {
                "total": document_stats["total_documents"],
                "processed": document_stats["processed_documents"],
                "processing": document_stats["processing_documents"],
                "failed": document_stats["failed_documents"],
                "storage_bytes": document_stats["total_storage_bytes"]
            },
            "assistant": {
                "total_conversations":
                    assistant_stats["total_conversations"],
                "total_messages": assistant_stats["total_messages"]
            }
        }

    except SQLAlchemyError:
        print("Admin dashboard error: Database query failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to load admin dashboard information."
        )

    finally:
        db.close()



# KIRANAI ADMIN USER MANAGEMENT API

from uuid import UUID
from pydantic import BaseModel


class AdminUserStatusUpdate(BaseModel):
    is_active: bool


@router.get("/users")
def list_admin_users(
    search: str = "",
    status: str = "all",
    limit: int = 50,
    offset: int = 0,
    current_admin: dict = Depends(require_admin)
):
    db = SessionLocal()

    try:
        if status not in ("all", "active", "inactive"):
            raise HTTPException(
                status_code=400,
                detail="Status must be all, active, or inactive."
            )

        if limit < 1 or limit > 100 or offset < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid pagination values."
            )

        conditions = []
        params = {
            "search": f"%{search.strip()}%",
            "limit": limit,
            "offset": offset
        }

        if search.strip():
            conditions.append("email ILIKE :search")

        if status == "active":
            conditions.append("is_active IS TRUE")
        elif status == "inactive":
            conditions.append("is_active IS FALSE")

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions else ""
        )

        total = db.execute(
            text(f"""
                SELECT COUNT(*)
                FROM users
                {where_clause}
            """),
            params
        ).scalar_one()

        rows = db.execute(
            text(f"""
                SELECT
                    id,
                    email,
                    role,
                    is_verified,
                    is_active,
                    created_at
                FROM users
                {where_clause}
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            params
        ).mappings().all()

        return {
            "success": True,
            "total": total,
            "limit": limit,
            "offset": offset,
            "users": [
                {
                    "id": str(row["id"]),
                    "email": row["email"],
                    "role": row["role"],
                    "is_verified": row["is_verified"],
                    "is_active": row["is_active"],
                    "created_at": row["created_at"]
                }
                for row in rows
            ]
        }

    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        print("Admin user listing error: Database query failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to load users."
        )
    finally:
        db.close()


@router.patch("/users/{user_id}/status")
def update_admin_user_status(
    user_id: UUID,
    payload: AdminUserStatusUpdate,
    current_admin: dict = Depends(require_admin)
):
    db = SessionLocal()

    try:
        target = db.execute(
            text("""
                SELECT id, role, is_active
                FROM users
                WHERE id = :user_id
                FOR UPDATE
            """),
            {"user_id": user_id}
        ).mappings().first()

        if not target:
            raise HTTPException(
                status_code=404,
                detail="User not found."
            )

        if str(target["id"]) == str(current_admin["id"]) and not payload.is_active:
            raise HTTPException(
                status_code=400,
                detail="You cannot deactivate your own account."
            )

        if (
            not payload.is_active
            and target["is_active"]
            and (target["role"] or "").strip().lower() == "admin"
        ):
            active_admins = db.execute(
                text("""
                    SELECT COUNT(*)
                    FROM users
                    WHERE LOWER(role) = 'admin'
                      AND is_active IS TRUE
                """)
            ).scalar_one()

            if active_admins <= 1:
                raise HTTPException(
                    status_code=400,
                    detail="The last active administrator cannot be deactivated."
                )

        db.execute(
            text("""
                UPDATE users
                SET is_active = :is_active
                WHERE id = :user_id
            """),
            {
                "is_active": payload.is_active,
                "user_id": user_id
            }
        )

        revoked_sessions = 0

        if not payload.is_active:
            result = db.execute(
                text("""
                    UPDATE user_sessions
                    SET revoked_at = CURRENT_TIMESTAMP
                    WHERE user_id = :user_id
                      AND revoked_at IS NULL
                """),
                {"user_id": user_id}
            )
            revoked_sessions = result.rowcount

        db.commit()

        return {
            "success": True,
            "user_id": str(user_id),
            "is_active": payload.is_active,
            "revoked_sessions": revoked_sessions,
            "message": (
                "Account activated successfully."
                if payload.is_active
                else "Account deactivated and active sessions revoked."
            )
        }

    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        print("Admin user status error: Database operation failed.")
        raise HTTPException(
            status_code=500,
            detail="Unable to update account status."
        )
    finally:
        db.close()
