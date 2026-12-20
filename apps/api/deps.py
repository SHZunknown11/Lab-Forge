"""Who is asking, and what they may do: client identity, rate limits, sign-in and the
owner's key. Every route goes through these helpers rather than reading headers itself."""
from __future__ import annotations

import hmac
import json
import os
import re
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from apps.api.config import CLIENT_IP_HEADER, SESSION_COOKIE, TRUST_PROXY  # noqa: F401 - patched in tests
from apps.api.services import accounts, limiter, login_required, pay_info
from core import telegram_bot
from core.accounts import ad_rewards_per_day, free_period, free_reports
from core.limits import RateLimited, limits
from core.pipeline.orchestrator import job_path

CLIENT_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
# Wrong admin keys allowed per IP per hour; after that even the right key is refused for the hour.
ADMIN_FAILS = (10, 3600)


# ── identity ───────────────────────────────────────────────────────

def client_ip(request: Request) -> str:
    if CLIENT_IP_HEADER:
        value = request.headers.get(CLIENT_IP_HEADER, "").split(",")[0].strip()
        if value:
            return value
    if TRUST_PROXY:
        # Visitors can send their own X-Forwarded-For; only the entries our proxies append count.
        hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        if hops:
            return hops[-min(TRUST_PROXY, len(hops))]
    return request.client.host if request.client else "unknown"


def client_id(request: Request) -> str:
    """The anonymous id this browser made for itself (no account, nothing personal)."""
    value = request.headers.get("x-client-id", "").strip()
    return value if CLIENT_ID.match(value) else ""


def is_https(request: Request) -> bool:
    return request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip() == "https"


def in_app(request: Request) -> bool:
    """The page is running inside the Android app, where Google Play doesn't allow other payments:
    nothing there may offer report packs."""
    return request.headers.get("x-labforge-app", "").strip().lower() == "android"


# ── the owner (header token only: tokens in URLs end up in logs) ───

def is_owner(request: Request) -> bool:
    """Requests carrying the admin key (the deploy smoke test, the owner's own checks) aren't
    limited or logged. The key the Telegram panel hands out for a few hours counts too.
    Wrong keys are counted per IP, so the key can't be guessed by trying many."""
    given = request.headers.get("x-admin-token", "")
    if not given:
        return False
    known = getattr(request.state, "lf_owner", None) if hasattr(request, "state") else None
    if known is not None:  # one request asks several times; it is checked, and counted, once
        return known
    owner = _check_owner(request, given)
    if hasattr(request, "state"):
        request.state.lf_owner = owner
    return owner


def _check_owner(request: Request, given: str) -> bool:
    tries, window = ADMIN_FAILS
    subject = f"ip:{client_ip(request)}"
    if limiter.remaining(subject, "admin_fail", tries, window) <= 0:
        return False
    if given.startswith("tgs."):
        # The Telegram panel's key is signed by the server: a stale one has expired, it isn't a guess.
        return telegram_bot.valid_panel_token(given)
    expected = os.environ.get("LABFORGE_ADMIN_TOKEN", "")
    if expected and hmac.compare_digest(given.encode(), expected.encode()):
        return True
    try:
        limiter.hit(subject, "admin_fail", tries, window)
    except RateLimited:
        pass
    print(f"[security] wrong admin key from {subject[3:]}")
    return False


def require_admin(request: Request) -> None:
    """Admin routes look like they don't exist to everyone else."""
    if not is_owner(request):
        raise HTTPException(404)


# ── limits ─────────────────────────────────────────────────────────

def limit_message(bucket: str, wait: int) -> str:
    when = f"{wait // 3600 + 1} hours" if wait > 3600 else f"{wait // 60 + 1} minutes"
    if bucket == "ai":
        daily = limits()["ai"][0]
        return f"You've used today's {daily} new sheets. Sheets someone already uploaded still work. More in {when}."
    if bucket == "edited_runs":
        return f"You've run a lot of changed code this hour. Try again in {when}, or add your own screenshot."
    if bucket == "explain":
        return f"You've used today's explanations. More in {when}."
    return f"Too many requests. Try again in {when}."


def guard(request: Request, bucket: str) -> int:
    """Count one request against the browser's and the IP's allowance. Returns what the browser has left."""
    per_client, per_ip, window = limits()[bucket]
    if is_owner(request):  # the site owner's own checks (deploy smoke test) aren't limited
        return per_client
    ip, cid = client_ip(request), client_id(request)
    try:
        limiter.hit(f"ip:{ip}", bucket, per_ip, window, consume=False)  # check before spending
        left = limiter.hit(f"c:{cid}", bucket, per_client, window) if cid else None
        ip_left = limiter.hit(f"ip:{ip}", bucket, per_ip if cid else per_client, window)
    except RateLimited as exc:
        raise HTTPException(429, limit_message(exc.bucket, exc.wait)) from exc
    return left if left is not None else ip_left


def remaining(request: Request, bucket: str) -> int:
    per_client, per_ip, window = limits()[bucket]
    cid = client_id(request)
    if cid:
        return min(limiter.remaining(f"c:{cid}", bucket, per_client, window),
                   limiter.remaining(f"ip:{client_ip(request)}", bucket, per_ip, window))
    return limiter.remaining(f"ip:{client_ip(request)}", bucket, per_client, window)


# ── accounts ───────────────────────────────────────────────────────

def current_user(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        return None
    try:
        return accounts.user_for(token)
    except Exception as exc:  # noqa: BLE001 - a database blip reads as "signed out", not a crash
        print(f"[accounts] {type(exc).__name__}: {exc}")
        return None


def need_user(request: Request) -> dict | None:
    """The signed-in student. 401 when sign-in is required and there is none; the owner's own
    checks (deploy smoke test) pass without one."""
    user = current_user(request)
    if user and user["blocked"]:
        raise HTTPException(403, "This account has been blocked. Contact us if that's a mistake.")
    if user is None and login_required() and not is_owner(request):
        raise HTTPException(401, "Sign in with your college email to write a report.")
    return user


def signed_in(request: Request) -> dict:
    user = current_user(request)
    if user is None or user["blocked"]:
        raise HTTPException(401, "Sign in first.")
    return user


def me(user: dict | None) -> dict:
    if user is None:
        return {"user": None}
    return {"user": {"email": user["email"]}, "credits": accounts.credits(user["id"]),
            "ads": accounts.ads(user["id"]), "referral": accounts.referral(user["id"]),
            "history_key": accounts.history_key(user["id"])}


def no_credits_message(request: Request) -> str:
    when = "tomorrow" if free_period() == "day" else "next month"
    ways = (["watch an ad for another one"] if ad_rewards_per_day() else []) + (
        ["buy a pack"] if pay_info()["enabled"] and not in_app(request) else [])
    if ways:
        return (f"You've used your {free_reports()} free reports. You can {' or '.join(ways)} "
                f"(at the top of this panel), or come back {when}.")
    return f"You've used your {free_reports()} free reports. More {when}."


# ── jobs ───────────────────────────────────────────────────────────

def job_dir(job_id: str) -> Path:
    path = job_path(job_id)
    if path is None:
        raise HTTPException(404, "This report has expired. Upload the sheet again to start over.")
    return path


def ndjson(events) -> StreamingResponse:
    def body():
        for event in events:
            yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(body(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
