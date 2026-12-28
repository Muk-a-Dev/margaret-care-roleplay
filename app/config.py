"""Settings from .env, plus model prices. The API key never leaves the server."""
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
TTS_MODEL = os.getenv("TTS_MODEL", "gemini-3.8-flash-tts")
TTS_MODE = os.getenv("TTS_MODE", "browser")
TTS_VOICE = os.getenv("TTS_VOICE", "Gacrux")
SPEECH_LANG = os.getenv("SPEECH_LANG", "en-GB")

LLM_TIMEOUT_MS = 20_000

# USD per 1 million tokens, paid tier. Read on 28 Dec 2026.
# CHECK against the official page before relying on them:
# https://ai.google.dev/gemini-api/docs/pricing
CHAT_PRICE = {"input": 0.30, "output": 2.50}  # output includes thinking tokens
TTS_PRICE_2026 = {"input": 0.50, "output": 9.00}
TTS_PRICE_2027 = {"input": 1.00, "output": 18.00}  # applies from 1 Jan 2027


def tts_price(on: date | None = None) -> dict:
    return TTS_PRICE_2027 if (on or date.today()) >= date(2027, 1, 1) else TTS_PRICE_2026


def cost_usd(price: dict, input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
