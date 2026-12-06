from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from backend.database import SessionLocal
from backend.auth import get_current_user


router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard"]
)


@router.get("/summary")
def get_dashboard_summary(
    current_user: dict = Depends(get_current_user)
):
    user_id = str(current_user["id"])
    db = SessionLocal()

    try:
        # Document statistics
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
                    COALESCE(SUM(file_size), 0) AS storage_bytes
                FROM documents
                WHERE user_id = CAST(:user_id AS UUID)
            """),
            {"user_id": user_id}
        ).mappings().one()

        # Total chunks belonging to this user's documents
        total_chunks = db.execute(
            text("""
                SELECT COUNT(c.id)
                FROM document_chunks c
                INNER JOIN documents d
                    ON d.id = c.document_id
                WHERE d.user_id = CAST(:user_id AS UUID)
            """),
            {"user_id": user_id}
        ).scalar_one()

        # Conversation statistics
        conversation_stats = db.execute(
            text("""
                SELECT COUNT(*)
                FROM conversations
                WHERE user_id = CAST(:user_id AS UUID)
            """),
            {"user_id": user_id}
        ).scalar_one()

        # Message statistics
        total_messages = db.execute(
            text("""
                SELECT COUNT(*)
                FROM messages
                WHERE user_id = CAST(:user_id AS UUID)
            """),
            {"user_id": user_id}
        ).scalar_one()

        # Recent documents
        recent_documents = db.execute(
            text("""
                SELECT
                    id,
                    filename,
                    status,
                    created_at
                FROM documents
                WHERE user_id = CAST(:user_id AS UUID)
                ORDER BY created_at DESC
                LIMIT 5
            """),
            {"user_id": user_id}
        ).mappings().all()

        # Recent conversations
        recent_conversations = db.execute(
            text("""
                SELECT
                    id,
                    title,
                    created_at,
                    updated_at
                FROM conversations
                WHERE user_id = CAST(:user_id AS UUID)
                ORDER BY updated_at DESC
                LIMIT 5
            """),
            {"user_id": user_id}
        ).mappings().all()

        return {
            "success": True,
            "user": {
                "email": current_user.get("email"),
                "role": current_user.get("role")
            },
            "documents": {
                "total": document_stats["total_documents"],
                "processed": document_stats["processed_documents"],
                "processing": document_stats["processing_documents"],
                "failed": document_stats["failed_documents"],
                "storage_bytes": document_stats["storage_bytes"],
                "total_chunks": total_chunks
            },
            "assistant": {
                "total_conversations": conversation_stats,
                "total_messages": total_messages
            },
            "recent_documents": [
                {
                    "document_id": str(row["id"]),
                    "filename": row["filename"],
                    "status": row["status"],
                    "created_at": (
                        row["created_at"].isoformat()
                        if row["created_at"] else None
                    )
                }
                for row in recent_documents
            ],
            "recent_conversations": [
                {
                    "conversation_id": str(row["id"]),
                    "title": row["title"],
                    "created_at": (
                        row["created_at"].isoformat()
                        if row["created_at"] else None
                    ),
                    "updated_at": (
                        row["updated_at"].isoformat()
                        if row["updated_at"] else None
                    )
                }
                for row in recent_conversations
            ]
        }

    except Exception:
        print("Dashboard error: Unable to retrieve dashboard summary.")

        raise HTTPException(
            status_code=500,
            detail="Unable to load dashboard information."
        )

    finally:
        db.close()
