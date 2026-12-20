"""The owner's dashboard (/admin and the Telegram panel). Every route here answers 404 to
anyone without the admin key, so the dashboard doesn't appear to exist."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from apps.api.deps import client_ip, require_admin
from apps.api import services
from apps.api.services import accounts, forget_jobs, limiter, login_required, runner
from core import botlogs, mailer, notify, payments, telegram_bot
from core.accounts import AccountError, ad_rewards_per_day, allowed_domains, gap_alert_at, packs, review_login
from core.ai.provider import get_provider, usage_summary
from core.documents.pdf_converter import PdfConverter
from core.execution.runner import sandbox_report

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _days(days: int, most: int = 90) -> int:
    return max(1, min(days, most))


@router.get("/status")
def admin_status(request: Request):
    from core.db import database_url

    return {
        "providers": get_provider().describe(),
        "runtimes": runner.available(),
        "exec_backend": runner.backend,
        "sandbox": sandbox_report(),
        "pdf": PdfConverter().available(),
        "database": bool(database_url()),
        "limiter": type(limiter).__name__,
        "login_required": login_required(),
        "mail": mailer.backend() or "not set up",
        "owner_alerts": notify.backend() or "not set up",
        "telegram_bot": ("on, passcode" if telegram_bot.passcode() else "on, no passcode") if telegram_bot.enabled()
        else "not set up",
        "telegram_panel": telegram_bot.panel_url() or "needs LABFORGE_PUBLIC_URL (https)",
        "ad_rewards_per_day": ad_rewards_per_day(),
        "payments": "razorpay" if payments.configured() else "not set up",
        "packs": packs(),
        "email_domains": allowed_domains(),
        "review_login": review_login() is not None,
        "client_ip": client_ip(request),
        "ip_headers": {h: request.headers.get(h, "") for h in (
            "x-forwarded-for", "x-real-ip", "true-client-ip", "cf-connecting-ip")},
    }


@router.get("/serverlog")
def admin_serverlog(count: int = 60, word: str = ""):
    return {"lines": botlogs.tail(count, word[:60])}


@router.get("/usage")
def admin_usage(days: int = 1):
    days = _days(days)
    return {"days": days, "by_model": usage_summary(days)}


@router.get("/activity")
def admin_activity(days: int = 7):
    days = _days(days)
    try:
        reports = services.activity.reports(days)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"The activity log couldn't be read: {type(exc).__name__}") from exc
    return {"days": days, "storage": services.activity.storage, "reports": reports}


@router.get("/summary")
def admin_summary(days: int = 7):
    return accounts.summary(_days(days))


# ── sessions that went wrong, and what LabForge couldn't do ────────

@router.get("/flags")
def admin_flags(days: int = 30):
    """Sessions that went wrong: failed or unsupported programs, and errors while writing."""
    return {"days": days, "keep_days": accounts.flag_days(), "flags": accounts.flags(_days(days, 365))}


@router.get("/flags/{flag_id}")
def admin_flag(flag_id: str):
    found = accounts.flag_detail(flag_id)
    if found is None:
        raise HTTPException(404, "That session is no longer kept.")
    return found


@router.delete("/flags/{flag_id}")
def admin_flag_delete(flag_id: str):
    accounts.delete_flag(flag_id)
    return {"ok": True}


@router.get("/gaps")
def admin_gaps(days: int = 90):
    """What LabForge couldn't do, grouped: languages, libraries, programs that need a window."""
    return {"days": days, "alert_at": gap_alert_at(), "notify": notify.backend() or "not set up",
            "gaps": accounts.gaps(_days(days, 365))}


class GapKey(BaseModel):
    key: str = Field(max_length=160)


@router.post("/gaps/resolve")
def admin_gap_resolve(body: GapKey):
    accounts.resolve_gap(body.key)
    return {"ok": True}


# ── subjects and accounts ──────────────────────────────────────────

@router.get("/subjects")
def admin_subjects():
    return {"subjects": accounts.subjects()}


class SubjectEdit(BaseModel):
    key: str = Field(max_length=120)
    status: Literal["", "approved", "pending", "hidden"] = ""
    name: str = Field(default="", max_length=120)
    code: str | None = Field(default=None, max_length=30)


@router.post("/subjects")
def admin_subject_edit(body: SubjectEdit):
    accounts.set_subject(body.key, body.status, body.name, body.code)
    return {"ok": True}


@router.get("/users")
def admin_users():
    return {"storage": accounts.storage(), "users": accounts.users()}


class GrantRequest(BaseModel):
    email: str = Field(max_length=254)
    amount: int = Field(ge=-1000, le=1000)


@router.post("/credits")
def admin_credits(body: GrantRequest):
    try:
        return accounts.grant(body.email, body.amount, "owner")
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


class BlockRequest(BaseModel):
    email: str = Field(max_length=254)
    blocked: bool


@router.post("/block")
def admin_block(body: BlockRequest):
    try:
        accounts.set_blocked(body.email, body.blocked)
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return {"ok": True}


class DeleteRequest(BaseModel):
    email: str = Field(max_length=254)


@router.post("/delete-account")
def admin_delete_account(body: DeleteRequest):
    """For a student who asked by email instead of deleting the account themselves."""
    try:
        forget_jobs(accounts.delete_by_email(body.email))
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return {"ok": True}
