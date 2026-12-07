"""Provider-neutral text generation for KiranAI.

Gemini remains the default. Cohere is opt-in through AI_PROVIDER=cohere.
This module only handles text generation; embeddings remain on the existing
Gemini pipeline until a separately versioned vector store is implemented.
"""
from __future__ import annotations

import os
from functools import lru_cache


def get_provider() -> str:
    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    if provider not in {"gemini", "cohere"}:
        raise ValueError("AI_PROVIDER must be either 'gemini' or 'cohere'.")
    return provider


@lru_cache(maxsize=1)
def _get_gemini_client():
    from google import genai

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required when AI_PROVIDER=gemini.")
    return genai.Client(api_key=api_key)


@lru_cache(maxsize=1)
def _get_cohere_client():
    import cohere

    api_key = os.getenv("COHERE_API_KEY")
    if not api_key:
        raise RuntimeError("COHERE_API_KEY is required when AI_PROVIDER=cohere.")
    return cohere.ClientV2(api_key=api_key)


def generate_text(
    prompt: str,
    *,
    temperature: float = 0.2,
    max_tokens: int = 1024,
    thinking_level: str | None = None,
) -> str:
    """Generate text with the configured provider and return plain text."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt cannot be empty.")
    if max_tokens < 1:
        raise ValueError("max_tokens must be at least 1.")

    provider = get_provider()

    if provider == "cohere":
        model = os.getenv("COHERE_CHAT_MODEL", "command-a-plus-05-2026")
        response = _get_cohere_client().chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        content = response.message.content or []
        text_parts = [
            item.text for item in content
            if getattr(item, "type", None) == "text"
            and isinstance(getattr(item, "text", None), str)
        ]
        answer = "\\n".join(text_parts).strip()
    else:
        model = os.getenv("GENERATION_MODEL", "gemini-3.5-flash-lite")
        generation_config = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if thinking_level:
            generation_config["thinking_level"] = thinking_level

        response = _get_gemini_client().interactions.create(
            model=model,
            input=prompt,
            generation_config=generation_config,
        )
        answer = (getattr(response, "output_text", None) or "").strip()

    if not answer:
        raise RuntimeError(f"{provider.capitalize()} returned an empty response.")
    return answer
