"""The only file that talks to Gemini."""
import base64
import io
import logging
import threading
import time
import wave
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app import config
from app.models import Usage

log = logging.getLogger("margaret")
T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """A failure we can explain to the student. `message` is safe to show."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


_client_instance: genai.Client | None = None
_client_lock = threading.Lock()


def _client() -> genai.Client:
    """One shared client. The lock stops simultaneous first requests from each making one."""
    global _client_instance
    if not config.GEMINI_API_KEY:
        raise LLMError(503, "The server has no Gemini API key yet. Add it to the .env file and restart.")
    with _client_lock:
        if _client_instance is None:
            _client_instance = genai.Client(
                api_key=config.GEMINI_API_KEY,
                http_options=types.HttpOptions(
                    timeout=config.LLM_TIMEOUT_MS,
                    # No SDK retries: it waits as long as the server's Retry-After header says,
                    # which can be minutes. ask_json does its own short retry instead.
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return _client_instance


def _friendly(error: Exception) -> LLMError:
    # Interactions errors are not google.genai.errors.APIError, so we read the fields they
    # carry instead of importing the SDK's private classes.
    code = getattr(error, "status_code", None) or getattr(error, "code", None)
    log.warning("gemini_error type=%s code=%s", type(error).__name__, code)
    if "Timeout" in type(error).__name__:
        return LLMError(504, "That took too long. Nothing was lost, so please send it again.")
    if code == 429:
        return LLMError(429, "We have reached the usage limit for now. Please wait a minute and send it again.")
    if code in (400, 401, 403, 404):
        return LLMError(502, "The AI service rejected the request. Please check the API key and model name in .env.")
    return LLMError(502, "The AI service is not responding. Nothing was lost, so please try again.")


def ask_json(system: str, prompt: str, schema: type[T], usage: Usage, label: str) -> T:
    """One structured call. Try once more if the JSON is invalid or the server has a fault."""
    for attempt in (1, 2):
        started = time.monotonic()
        try:
            result = _client().interactions.create(
                model=config.CHAT_MODEL,
                system_instruction=system,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema.model_json_schema(),
                },
                generation_config={"thinking_level": "minimal"},
                store=False,  # the default is to keep conversations on Google's servers
            )
        except LLMError:
            raise
        except Exception as error:
            if attempt == 1 and getattr(error, "status_code", None) in (500, 502, 503, 504):
                log.warning("llm label=%s attempt=1 code=%s retrying", label, error.status_code)
                time.sleep(1)
                continue
            raise _friendly(error) from error

        seconds = time.monotonic() - started
        used = result.usage
        tokens_in = (used and used.total_input_tokens) or 0
        tokens_out = ((used and used.total_output_tokens) or 0) + ((used and used.total_thought_tokens) or 0)
        usage.llm_calls += 1
        usage.input_tokens += tokens_in
        usage.output_tokens += tokens_out
        usage.llm_seconds += seconds
        log.info("llm label=%s attempt=%d in=%d out=%d seconds=%.2f", label, attempt, tokens_in, tokens_out, seconds)
        try:
            return schema.model_validate_json(result.output_text or "")
        except ValidationError:
            # Do not log the error itself: it can contain transcript text.
            log.warning("llm label=%s attempt=%d invalid_json", label, attempt)
    raise LLMError(502, "Margaret lost her train of thought. Nothing was lost, so please send it again.")


VOICE_STYLE = "an 82-year-old British woman, warm and dry-humoured, soft and unhurried"


def speak(text: str, usage: Usage) -> bytes:
    """Return Margaret's line as WAV audio."""
    started = time.monotonic()
    try:
        result = _client().interactions.create(
            model=config.TTS_MODEL,
            input=[{"type": "user_input", "content": [{
                "type": "text",
                "text": text,
                "annotations": [{"type": "speech_metadata", "style": VOICE_STYLE}],
            }]}],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": config.TTS_VOICE}]},
            store=False,
            api_version="v1beta",  # the docs say TTS is not on v1
        )
        audio = base64.b64decode(result.output_audio.data)
        with wave.open(io.BytesIO(audio)) as wav:
            audio_seconds = wav.getnframes() / wav.getframerate()
    except LLMError:
        raise
    except Exception as error:
        raise _friendly(error) from error

    used = result.usage
    usage.tts_calls += 1
    usage.tts_input_tokens += (used and used.total_input_tokens) or 0
    usage.tts_output_tokens += (used and used.total_output_tokens) or 0
    usage.tts_seconds += audio_seconds
    log.info("tts audio_seconds=%.1f seconds=%.2f", audio_seconds, time.monotonic() - started)
    return audio
