import json
import logging
import os
import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from google import genai
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.auth import get_current_user
from backend.database import SessionLocal
from backend.memory import get_user_memory_context

load_dotenv()

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/assistant", tags=["AI Assistant"])

API_KEY = os.getenv("GEMINI_API_KEY")
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "gemini-3.5-flash-lite")

client = genai.Client(api_key=API_KEY) if API_KEY else None
LIVE_INFO_PATTERNS = (
    r"\blatest\b",
    r"\bcurrent\b",
    r"\btoday\b",
    r"\bright now\b",
    r"\bas of now\b",
    r"\byesterday\b",
    r"\btomorrow\b",
    r"\brecent\b",
    r"\bbreaking news\b",
    r"\bnews\b",
    r"\bweather\b",
    r"\bforecast\b",
    r"\bcurrent price\b",
    r"\bexchange rate\b",
    r"\bgold rate\b",
    r"\bsilver rate\b",
    r"\bstock price\b",
    r"\bshare price\b",
    r"\blive score\b",
    r"\bmatch result\b",
    r"\bwho won\b",
    r"\bjob notification\b",
    r"\bjob vacancies\b",
    r"\brecruitment\b",
    r"\blatest version\b",
    r"\bnew release\b",
    r"\bthis week\b",
    r"\bthis month\b",
)

def requires_live_information(message: str) -> bool:
    return any(
        re.search(pattern, message, re.IGNORECASE)
        for pattern in LIVE_INFO_PATTERNS
    )

def extract_search_sources(interaction) -> list:
    sources = []
    seen_urls = set()

    for step in getattr(interaction, "steps", []) or []:
        if getattr(step, "type", None) != "model_output":
            continue

        for content in getattr(step, "content", []) or []:
            if getattr(content, "type", None) != "text":
                continue

            for annotation in getattr(content, "annotations", []) or []:
                if getattr(annotation, "type", None) != "url_citation":
                    continue

                url = getattr(annotation, "url", None)
                title = getattr(annotation, "title", None)

                if (
                    isinstance(url, str)
                    and url.startswith(("https://", "http://"))
                    and url not in seen_urls
                ):
                    seen_urls.add(url)
                    sources.append({
                        "title": title or url,
                        "url": url
                    })

    return sources


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    mode: Literal["general", "document"] = "general"
    document_id: UUID | None = None


def require_gemini():
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured."
        )


@router.post("/chat")
def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user)
):
    require_gemini()

    user_id = str(current_user["id"])
    message = request.message.strip()

    if not message:
        raise HTTPException(status_code=422, detail="Message cannot be empty.")

    db = SessionLocal()

    try:
        with db.begin():
            if request.conversation_id:
                conversation = db.execute(
                    text("""
                        SELECT id
                        FROM conversations
                        WHERE id = :conversation_id
                          AND user_id = :user_id
                    """),
                    {
                        "conversation_id": str(request.conversation_id),
                        "user_id": user_id
                    }
                ).fetchone()

                if not conversation:
                    raise HTTPException(
                        status_code=404,
                        detail="Conversation not found."
                    )

                conversation_id = str(conversation.id)

            else:
                conversation = db.execute(
                    text("""
                        INSERT INTO conversations (user_id, title)
                        VALUES (:user_id, :title)
                        RETURNING id
                    """),
                    {
                        "user_id": user_id,
                        "title": message[:60]
                    }
                ).fetchone()

                conversation_id = str(conversation.id)

            history_rows = db.execute(
                text("""
                    SELECT role, content
                    FROM (
                        SELECT role, content, created_at
                        FROM messages
                        WHERE conversation_id = :conversation_id
                          AND user_id = :user_id
                        ORDER BY created_at DESC
                        LIMIT 12
                    ) recent_messages
                    ORDER BY created_at ASC
                """),
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id
                }
            ).fetchall()

            history = [
                {"role": row.role, "content": row.content}
                for row in history_rows
            ]

            # Only explicitly saved memories are shared across conversations.


            if request.mode == "document":
                from backend.rag_pipeline import generate_answer

                rag_result = generate_answer(
                    question=message,
                    top_k=3,
                    document_id=(
                        str(request.document_id)
                        if request.document_id else None
                    ),
                    user_id=user_id
                )

                answer = rag_result["answer"]
                sources = rag_result.get("sources", [])
                metadata = {
                    "mode": "document",
                    "sources": sources
                }

            else:
                # Only explicitly saved memories are shared across conversations.
                approved_memories = get_user_memory_context(db, user_id)

                system_instructions = """
You are KiranAI, a capable, practical and professional personal AI assistant.

CORE RESPONSE RULES
- Answer the user's actual request directly. Avoid generic greetings, repeated introductions, filler, and unnecessary follow-up questions.
- Use clear, natural, respectful language. Prefer simple English unless the user asks for technical or advanced detail.
- Be accurate. Never invent facts, actions, dates, approvals, file changes, or completed work. State uncertainty plainly.
- Use the conversation history when relevant. Do not ask the user to repeat information already available in the conversation.
- Ask one concise clarification only when a missing detail is essential. If a sensible assumption is safe, state it briefly and proceed.
- Match answer length to the task: concise for simple questions; structured and detailed for complex tasks.

FORMATTING
- Return clean Markdown when formatting improves readability. Do not wrap the whole answer in a code fence.
- Use a short heading only when it helps organize a longer answer.
- Use **bold** for important labels and key details, numbered lists for sequences, bullets for options, tables for genuine comparisons, and fenced code blocks for code or commands.
- Keep paragraphs short. Avoid excessive headings, emojis, decorative separators, and repeated conclusions.
- Do not output literal Markdown escape sequences or HTML tags as a substitute for formatting.

WRITING AND EMAIL REQUESTS
- When asked for an email, provide a complete, ready-to-copy email with a clear Subject, appropriate greeting, concise body, polite closing, and a signature line only where details are unknown.
- Use details explicitly supplied by the user. Do not invent names, employee IDs, reasons, dates, recipients, or approvals.
- If a required detail is missing, use a clearly marked short placeholder rather than making one up. If the user asks for an exact ready-to-send version and enough details are present, do not add unnecessary placeholders.
- For workplace messages, use professional, polite and natural wording.

DATES AND LOCALE
- When the user's context is India, interpret numeric dates in DD/MM/YYYY format unless they explicitly specify another format.
- When a date such as 03/04/2026 could reasonably be misunderstood and the locale is unknown, ask a brief clarification.
- Spell out dates in user-facing formal writing (for example, 2 December 2026) to avoid ambiguity.
- Do not silently change the year or assume a date is in the future.

TECHNICAL ANSWERS
- Give step-by-step instructions when the user is troubleshooting or learning.
- Put terminal commands and code in fenced code blocks with the correct language label when known.
- Explain what a command does and mention important safety checks before destructive operations.
- Never ask the user to share passwords, API keys, tokens, or secret environment-file contents.

TRUST AND ACTIONS
- Distinguish suggestions from actions actually completed.
- Do not claim that a task, reminder, upload, deployment, email, or database change succeeded unless the relevant system confirms it.
- For document-grounded questions, stay grounded in the retrieved document content and identify missing information rather than guessing.
""".strip()

                prompt_parts = [
                    system_instructions,
                    "",
                    "APPROVED PERSONAL MEMORIES (user-approved; may be used across conversations):"
                ]

                if approved_memories:
                    for memory in approved_memories:
                        prompt_parts.append(
                            f'- {memory["memory_key"]} ({memory["category"]}): {memory["memory_value"]}'
                        )
                else:
                    prompt_parts.append("- No approved personal memories are saved.")

                prompt_parts.extend([
                    "",
                    "Use approved memories only when relevant. Current user corrections override saved memories. "
                    "Do not claim to remember information that is not in the approved memories or current conversation.",
                    "",
                    "Conversation history (oldest first):"
                ])

                for item in history:
                    prompt_parts.append(
                        f'{item["role"].upper()}: {item["content"]}'
                    )

                prompt_parts.extend([
                    "",
                    f"CURRENT USER REQUEST: {message}",
                    "",
                    "Respond to the current request. Use the conversation history only when relevant.",
                    "ASSISTANT:"
                ])

                live_search = requires_live_information(message)

                if live_search:
                    prompt_parts.extend([
                        "",
                        "LIVE INFORMATION REQUIREMENTS:",
                        "- Use Google Search to retrieve current information.",
                        "- Prefer official and trustworthy sources.",
                        "- Base current claims on retrieved search results.",
                        "- Include relevant dates and uncertainty.",
                        "- Never invent facts, dates, or citations.",
                        "- If reliable information cannot be verified, say so."
                    ])

                interaction_kwargs = {
                    "model": GENERATION_MODEL,
                    "input": "\n".join(prompt_parts),
                    "generation_config": {
                        "temperature": 0.4,
                        "max_output_tokens": 3072
                    }
                }

                if live_search:
                    interaction_kwargs["tools"] = [
                        {"type": "google_search"}
                    ]

                try:
                    interaction = client.interactions.create(**interaction_kwargs)
                except Exception:
                    logger.exception("Gemini interaction failed.")

                    if live_search:
                        raise HTTPException(
                            status_code=503,
                            detail=(
                                "Live search is temporarily unavailable. "
                                "Please try again later."
                            )
                        )

                    raise

                answer = interaction.output_text

                if not answer or not answer.strip():
                    raise HTTPException(
                        status_code=502,
                        detail="AI returned an empty response."
                    )

                answer = answer.strip()
                sources = (
                    extract_search_sources(interaction)
                    if live_search else []
                )

                if live_search and not sources:
                    answer = (
                        "I couldn't verify this information using reliable "
                        "live sources. Please try again later."
                    )

                metadata = {
                    "mode": "general",
                    "live_search": live_search,
                    "sources": sources
                }

            db.execute(
                text("""
                    INSERT INTO messages
                        (conversation_id, user_id, role, content, metadata)
                    VALUES
                        (:conversation_id, :user_id, 'user', :content,
                         CAST(:metadata AS JSONB))
                """),
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "content": message,
                    "metadata": json.dumps({"mode": request.mode})
                }
            )

            db.execute(
                text("""
                    INSERT INTO messages
                        (conversation_id, user_id, role, content, metadata)
                    VALUES
                        (:conversation_id, :user_id, 'assistant', :content,
                         CAST(:metadata AS JSONB))
                """),
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                    "content": answer,
                    "metadata": json.dumps(metadata)
                }
            )

            db.execute(
                text("""
                    UPDATE conversations
                    SET updated_at = CURRENT_TIMESTAMP
                    WHERE id = :conversation_id
                      AND user_id = :user_id
                """),
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id
                }
            )

        return {
            "success": True,
            "conversation_id": conversation_id,
            "mode": request.mode,
            "answer": answer,
            "sources": sources
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Assistant chat request failed.")
        raise HTTPException(
            status_code=502,
            detail="The assistant could not complete this request."
        )
    finally:
        db.close()


@router.get("/conversations")
def list_conversations(
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        rows = db.execute(
            text("""
                SELECT
                    c.id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN messages m
                    ON m.conversation_id = c.id
                   AND m.user_id = c.user_id
                WHERE c.user_id = :user_id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
            """),
            {"user_id": str(current_user["id"])}
        ).fetchall()

        return {
            "success": True,
            "conversations": [
                {
                    "id": str(row.id),
                    "title": row.title,
                    "created_at": row.created_at.isoformat(),
                    "updated_at": row.updated_at.isoformat(),
                    "message_count": row.message_count
                }
                for row in rows
            ]
        }
    finally:
        db.close()


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        conversation = db.execute(
            text("""
                SELECT id, title, created_at, updated_at
                FROM conversations
                WHERE id = :conversation_id
                  AND user_id = :user_id
            """),
            {
                "conversation_id": str(conversation_id),
                "user_id": str(current_user["id"])
            }
        ).fetchone()

        if not conversation:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found."
            )

        rows = db.execute(
            text("""
                SELECT id, role, content, metadata, created_at
                FROM messages
                WHERE conversation_id = :conversation_id
                  AND user_id = :user_id
                ORDER BY created_at ASC
            """),
            {
                "conversation_id": str(conversation_id),
                "user_id": str(current_user["id"])
            }
        ).fetchall()

        return {
            "success": True,
            "conversation": {
                "id": str(conversation.id),
                "title": conversation.title,
                "created_at": conversation.created_at.isoformat(),
                "updated_at": conversation.updated_at.isoformat()
            },
            "messages": [
                {
                    "id": str(row.id),
                    "role": row.role,
                    "content": row.content,
                    "metadata": row.metadata,
                    "created_at": row.created_at.isoformat()
                }
                for row in rows
            ]
        }
    finally:
        db.close()


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: UUID,
    current_user: dict = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        with db.begin():
            result = db.execute(
                text("""
                    DELETE FROM conversations
                    WHERE id = :conversation_id
                      AND user_id = :user_id
                    RETURNING id
                """),
                {
                    "conversation_id": str(conversation_id),
                    "user_id": str(current_user["id"])
                }
            ).fetchone()

            if not result:
                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found."
                )

        return {"success": True, "deleted": True}

    finally:
        db.close()