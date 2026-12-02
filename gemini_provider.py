"""Gemini configuration and lazy client initialization for ATLAS."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

_ENV_FILE = Path(__file__).resolve().parent / ".env"


class GeminiConfigurationError(RuntimeError):
    """Required Gemini configuration is missing."""


def get_model() -> str:
    """Return the configured model without creating a client."""
    load_dotenv(_ENV_FILE, override=False)
    model = os.getenv("GEMINI_MODEL", "").strip()
    if not model:
        raise GeminiConfigurationError("Missing GEMINI_MODEL configuration.")
    return model


@lru_cache(maxsize=1)
def _create_client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=60000,
            retry_options=types.HttpRetryOptions(attempts=2),
        ),
    )


def get_gemini() -> tuple[genai.Client, str]:
    """Validate configuration and reuse the client for actual requests."""
    model = get_model()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiConfigurationError("Missing GEMINI_API_KEY configuration.")
    return _create_client(api_key), model
