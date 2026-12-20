"""Settings read once at start-up, and the process-level protections that must run before
anything else is imported. apps/api/main.py imports this module first."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "apps" / "frontend" / "dist"

MAX_UPLOAD = int(os.environ.get("LABFORGE_MAX_UPLOAD_MB", "8")) * 1024 * 1024
MAX_IMAGE = 6 * 1024 * 1024
# The most any request may send: file uploads (plus the form around them), and everything else.
MAX_UPLOAD_BODY = max(MAX_UPLOAD, MAX_IMAGE) + 1024 * 1024
MAX_BODY = 4 * 1024 * 1024
JOB_TTL_HOURS = float(os.environ.get("LABFORGE_JOB_TTL_HOURS", "24"))
# Number of reverse proxies in front of the app that append to X-Forwarded-For (0 = none).
TRUST_PROXY = int(os.environ.get("LABFORGE_TRUST_PROXY", "0") or 0)
# Or a header the edge sets and visitors can't forge, e.g. true-client-ip on Render (Cloudflare).
CLIENT_IP_HEADER = os.environ.get("LABFORGE_CLIENT_IP_HEADER", "").strip().lower()
STREAM_PING_SECONDS = 10
SESSION_COOKIE = "lf_session"
NOTE_MAX = 300
ADMIN_TOKEN_MIN = 24  # shorter admin keys get a warning at start-up


def protect_secrets() -> None:
    """Student programs may run as the same user. Marking this process non-dumpable makes
    /proc/<pid>/environ and /proc/<pid>/mem root-only, so they can't read the API keys."""
    if sys.platform.startswith("linux"):
        try:
            import ctypes

            ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE, 0
        except (OSError, AttributeError):
            pass


def init_sentry() -> None:
    """Error reports without personal data, and with every key blanked before they leave."""
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return
    try:
        import sentry_sdk
    except ImportError:
        print("[sentry] SENTRY_DSN is set but sentry-sdk isn't installed")
        return
    from core.redact import redact_obj

    sentry_sdk.init(dsn=dsn, send_default_pii=False, traces_sample_rate=0.0,
                    environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
                    before_send=lambda event, _hint: redact_obj(event),
                    before_breadcrumb=lambda crumb, _hint: redact_obj(crumb))


def check_admin_token() -> None:
    token = os.environ.get("LABFORGE_ADMIN_TOKEN", "")
    if token and len(token) < ADMIN_TOKEN_MIN:
        print(f"[security] LABFORGE_ADMIN_TOKEN is shorter than {ADMIN_TOKEN_MIN} characters; "
              "use a long random one: python -c \"import secrets; print(secrets.token_urlsafe(32))\"")


protect_secrets()
init_sentry()
