"""Blank out keys and tokens before text leaves the process: console lines, the Telegram
/serverlog tail, the activity log's error column and Sentry events.

Two layers:
1. The exact values of this server's own secrets (every environment variable whose name says
   KEY, TOKEN, SECRET, PASSWORD, PASSCODE, DSN or a database URL). This is the reliable layer:
   whatever format a provider uses, its key can't be printed.
2. Known key shapes, for secrets that never were in our environment (a key pasted into a sheet,
   one in an upstream error message).
"""
from __future__ import annotations

import os
import re
import threading

MASK = "***"
_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSCODE|PASS|SALT|DSN|DATABASE_URL|DB_URL)$", re.I)
_PATTERNS = re.compile(
    r"\b\d{8,10}:[A-Za-z0-9_-]{30,}"            # Telegram bot token
    r"|xkeysib-[A-Za-z0-9-]{6,}"                # Brevo
    r"|\bre_[A-Za-z0-9_]{20,}"                   # Resend
    r"|\bAIza[0-9A-Za-z_-]{30,}"                 # Google / Gemini
    r"|\bsk-(?:or-|ant-|proj-)?[A-Za-z0-9_-]{20,}"  # OpenAI-style, OpenRouter, Anthropic
    r"|\b(?:sk|rzp|gsk|pk|rnd)_[A-Za-z0-9_-]{16,}"  # Groq, Razorpay, Stripe-style, Render
    r"|\bcsk-[A-Za-z0-9]{20,}"                   # Cerebras
    r"|\bnvapi-[A-Za-z0-9_-]{20,}"               # NVIDIA
    r"|\bhf_[A-Za-z0-9]{20,}"                    # Hugging Face
    r"|\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"  # GitHub
    r"|\b(?:postgres(?:ql)?|mysql|redis)://[^\s'\"]+"   # connection strings carry passwords
    r"|(?i:bearer)\s+[A-Za-z0-9._~+/=-]{16,}"
    r"|(?i:token|secret|password|passcode|api[_-]?key)=[^\s&'\"]+"
)

_lock = threading.Lock()
_cache: tuple[tuple, list[str]] = ((), [])


def _own_secrets() -> list[str]:
    """Values of this server's secret environment variables, longest first (so a key that
    contains another is blanked whole). Recomputed only when the environment changes."""
    global _cache
    items = tuple(sorted((k, v) for k, v in os.environ.items() if _SECRET_NAME.search(k) and len(v.strip()) >= 8))
    with _lock:
        if items != _cache[0]:
            _cache = (items, sorted({v.strip() for _, v in items}, key=len, reverse=True))
        return _cache[1]


def redact(text: str) -> str:
    """The text with every known secret replaced by ***."""
    if not text:
        return text
    for value in _own_secrets():
        if value in text:
            text = text.replace(value, MASK)
    return _PATTERNS.sub(MASK, text)


def redact_obj(value):
    """redact() applied to every string inside dicts, lists and tuples (for Sentry events)."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: redact_obj(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(redact_obj(v) for v in value)
    return value
