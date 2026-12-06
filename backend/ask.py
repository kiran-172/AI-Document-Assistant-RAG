
from uuid import UUID

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.database import SessionLocal
from backend.rag_pipeline import generate_answer
from backend.auth import get_current_user
from backend.subscriptions import record_usage


router = APIRouter(
    prefix="/documents",
    tags=["Document Questions"]
)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=3, ge=1, le=10)
    document_id: str | None = None


# --------------------------------------------------
# Admin Role Check
# --------------------------------------------------

def is_admin_user(current_user: dict) -> bool:
    return (
        (current_user.get("role") or "").strip().lower() == "admin"
    )


# --------------------------------------------------
# 1. Ask Questions About Logged-in User's Documents
# --------------------------------------------------

@router.post("/ask")
def ask_question(
    request: QuestionRequest,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()
    try:
        if request.document_id:
            try:
                UUID(request.document_id)
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid document ID."
                )

        # If RAG fails, the transaction rolls back and no question is charged.
        with db.begin():
            record_usage(db, str(current_user["id"]), "monthly_questions", 1)
            result = generate_answer(
                question=request.question,
                top_k=request.top_k,
                document_id=request.document_id,
                user_id=str(current_user["id"])
            )
        return result

    except HTTPException:
        raise

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception:
        print("RAG API error: Unable to generate answer.")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate an answer. Please try again."
        )
    finally:
        db.close()



# --------------------------------------------------
# 2. Get Logged-in User's Documents
# --------------------------------------------------

@router.get("/list")
def list_documents(
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        is_admin = is_admin_user(current_user)

        result = db.execute(
            text("""
                SELECT
                    d.id,
                    d.filename,
                    d.status,
                    d.created_at,
                    COUNT(c.id) AS total_chunks
                FROM documents d
                LEFT JOIN document_chunks c
                    ON d.id = c.document_id
                WHERE d.user_id = CAST(:user_id AS UUID)
                GROUP BY
                    d.id,
                    d.filename,
                    d.status,
                    d.created_at
                ORDER BY d.created_at DESC
            """),
            {
                "user_id": str(current_user["id"])
            }
        )

        documents = []

        for row in result.mappings():

            document = {
                "document_id": str(row["id"]),
                "filename": row["filename"],
                "status": row["status"],
                "created_at": row["created_at"].isoformat()
            }

            # Chunk count is available only to admins
            if is_admin:
                document["total_chunks"] = row["total_chunks"]

            documents.append(document)

        return {
            "total_documents": len(documents),
            "documents": documents
        }

    except Exception:
        print("Document list error: Unable to retrieve documents.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve uploaded documents."
        )

    finally:
        db.close()


# --------------------------------------------------
# 3. Get Document Details
# --------------------------------------------------

@router.get("/details/{document_id}")
def get_document_details(
    document_id: str,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()

    try:

        # Validate document ID
        try:
            UUID(document_id)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid document ID."
            )

        is_admin = is_admin_user(current_user)

        user_id = str(current_user["id"])

        # Verify document ownership
        document = db.execute(
            text("""
                SELECT
                    id,
                    filename,
                    content_type,
                    file_size,
                    status,
                    created_at
                FROM documents
                WHERE id = CAST(:document_id AS UUID)
                  AND user_id = CAST(:user_id AS UUID)
            """),
            {
                "document_id": document_id,
                "user_id": user_id
            }
        ).mappings().first()

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        chunks = []

        # Retrieve chunk previews only for admins
        if is_admin:

            chunks = db.execute(
                text("""
                    SELECT
                        c.chunk_index,
                        c.content
                    FROM document_chunks c
                    INNER JOIN documents d
                        ON d.id = c.document_id
                    WHERE c.document_id = CAST(:document_id AS UUID)
                      AND d.user_id = CAST(:user_id AS UUID)
                    ORDER BY c.chunk_index
                """),
                {
                    "document_id": document_id,
                    "user_id": user_id
                }
            ).mappings().all()

        return {
            "document_id": str(document["id"]),
            "filename": document["filename"],
            "content_type": document["content_type"],
            "file_size": document["file_size"],
            "status": document["status"],
            "created_at": document["created_at"].isoformat(),

            # Chunk information is admin-only
            "total_chunks": len(chunks) if is_admin else None,

            "chunks": [
                {
                    "chunk_index": chunk["chunk_index"],
                    "content_preview": chunk["content"][:300]
                }
                for chunk in chunks
            ]
        }

    except HTTPException:
        raise

    except Exception:
        print("Document details error: Unable to retrieve details.")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve document details."
        )

    finally:
        db.close()
