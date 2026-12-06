"""Authenticated speech endpoint for KiranAI.

Kannada uses Sarvam Bulbul when SARVAM_API_KEY is configured.
English and Hindi retain the existing Google Cloud TTS implementation.
"""

import re
import base64
import json
import logging
import os
import urllib.error
import urllib.request
from functools import lru_cache

from google.cloud import texttospeech
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from google.api_core.exceptions import GoogleAPICallError, PermissionDenied, Unauthenticated
from google.auth.exceptions import DefaultCredentialsError
from google.cloud import texttospeech
from pydantic import BaseModel, Field

from backend.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/assistant", tags=["AI Assistant Speech"])

ALLOWED_LANGUAGES = {"kn-IN", "en-IN", "hi-IN"}
VOICE_PREFERENCES = ("Chirp3-HD", "Neural2", "Wavenet", "Standard")
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
SARVAM_MODEL = "bulbul:v3"
SARVAM_KANNADA_SPEAKER = "shubh"
SARVAM_MAX_CHARS = 2500


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: str = Field(default="en-IN", pattern=r"^(kn-IN|en-IN|hi-IN)$")


@lru_cache(maxsize=1)
def get_tts_client():
    return texttospeech.TextToSpeechClient()


@lru_cache(maxsize=3)
def choose_voice_name(language: str) -> str:
    client = get_tts_client()
    voices = client.list_voices(request={"language_code": language}).voices
    matching = [voice for voice in voices if language in voice.language_codes]
    if not matching:
        raise HTTPException(status_code=503, detail=f"Google Cloud TTS currently has no available voice for {language}.")
    for preferred in VOICE_PREFERENCES:
        candidates = [voice for voice in matching if preferred.lower() in voice.name.lower()]
        if candidates:
            return candidates[0].name
    return matching[0].name


def split_text_for_tts(value: str, max_chars: int) -> list[str]:
    """Split text at whitespace boundaries without breaking Unicode characters."""
    words = value.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        # A single token longer than the limit is split by Unicode code point.
        while len(word) > max_chars:
            chunks.append(word[:max_chars])
            word = word[max_chars:]
        current = word
    if current:
        chunks.append(current)
    return chunks


def synthesize_with_sarvam(text: str) -> bytes:
    text = clean_text_for_tts(text)

    api_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Kannada TTS is not configured. An administrator must configure SARVAM_API_KEY on the backend.",
        )

    audio_parts: list[bytes] = []
    for chunk in split_text_for_tts(text, SARVAM_MAX_CHARS):
        payload = {
            "text": chunk,
            "model": SARVAM_MODEL,
            "language_code": "kn-IN",
            "speaker": SARVAM_KANNADA_SPEAKER,
            "output_audio_codec": "mp3",
            "pace": 1.0,
        }
        request = urllib.request.Request(
            SARVAM_TTS_URL,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "api-subscription-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # Do not log request headers or credentials.
            provider_message = exc.read(2048).decode("utf-8", errors="replace")
            logger.warning("Sarvam TTS returned HTTP %s: %s", exc.code, provider_message[:500])
            if exc.code in (401, 403):
                raise HTTPException(status_code=503, detail="Kannada TTS provider rejected its backend credentials. Ask the administrator to check the server configuration.") from exc
            if exc.code == 429:
                raise HTTPException(status_code=503, detail="Kannada TTS is temporarily rate-limited. Please try again later.") from exc
            raise HTTPException(status_code=502, detail="Kannada speech generation failed at the TTS provider.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            logger.warning("Sarvam TTS network request failed: %s", type(exc).__name__)
            raise HTTPException(status_code=502, detail="Kannada speech provider is temporarily unreachable.") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.exception("Sarvam TTS returned an invalid response.")
            raise HTTPException(status_code=502, detail="Kannada speech provider returned an invalid response.") from exc

        audios = result.get("audios") if isinstance(result, dict) else None
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            logger.error("Sarvam TTS response did not contain an audio payload.")
            raise HTTPException(status_code=502, detail="Kannada speech provider returned no audio.")
        try:
            audio_parts.append(base64.b64decode(audios[0], validate=True))
        except (ValueError, TypeError) as exc:
            logger.exception("Sarvam TTS returned invalid base64 audio.")
            raise HTTPException(status_code=502, detail="Kannada speech provider returned invalid audio data.") from exc

    audio = b"".join(audio_parts)
    if not audio:
        raise HTTPException(status_code=502, detail="Kannada speech provider returned empty audio.")
    return audio


def synthesize_with_google(text: str, language: str) -> tuple[bytes, str]:
    try:
        client = get_tts_client()
        voice_name = choose_voice_name(language)
        voice_params = texttospeech.VoiceSelectionParams(language_code=language, name=voice_name)
        audio_config = texttospeech.AudioConfig(
            audio_encoding=texttospeech.AudioEncoding.MP3,
            speaking_rate=0.96,
        )
        audio_parts = []
        for text_chunk in split_text_for_tts(text, 4500):
            result = client.synthesize_speech(
                input=texttospeech.SynthesisInput(text=text_chunk),
                voice=voice_params,
                audio_config=audio_config,
            )
            audio_parts.append(result.audio_content)
        return b"".join(audio_parts), voice_name
    except HTTPException:
        raise
    except (DefaultCredentialsError, Unauthenticated) as exc:
        logger.warning("Google Cloud TTS credentials are not configured or invalid.")
        raise HTTPException(status_code=503, detail="Google Cloud speech credentials are unavailable.") from exc
    except PermissionDenied as exc:
        logger.warning("Google Cloud TTS permission denied for the configured service account.")
        raise HTTPException(status_code=503, detail="Google Cloud speech credentials do not have Text-to-Speech permission.") from exc
    except GoogleAPICallError as exc:
        logger.exception("Google Cloud TTS API request failed.")
        raise HTTPException(status_code=502, detail="Google Cloud speech generation is temporarily unavailable.") from exc


@router.post("/speech")
def generate_speech(
    request: SpeechRequest,
    current_user: dict = Depends(get_current_user),
):
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Speech text cannot be empty.")
    if request.language not in ALLOWED_LANGUAGES:
        raise HTTPException(status_code=422, detail="Unsupported speech language.")

    # Route Kannada through Sarvam. English and Hindi retain Google Cloud TTS.
    if request.language == "kn-IN":
        audio = synthesize_with_sarvam(text)
        return Response(
            content=audio,
            media_type="audio/mpeg",
            headers={
                "Cache-Control": "no-store",
                "X-KiranAI-TTS-Language": "kn-IN",
                "X-KiranAI-TTS-Provider": "sarvam-bulbul-v3",
            },
        )

    audio, voice_name = synthesize_with_google(text, request.language)
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={
            "Cache-Control": "no-store",
            "X-KiranAI-TTS-Language": request.language,
            "X-KiranAI-TTS-Voice": voice_name,
            "X-KiranAI-TTS-Provider": "google-cloud",
        },
    )

def clean_text_for_tts(text: str) -> str:
    text = re.sub(r'#{1,6}\s*', '', text)
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    text = re.sub(r'\*(.*?)\*', r'\1', text)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*\d+[.)]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()