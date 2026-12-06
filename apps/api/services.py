"""The long-lived objects every route shares (one of each per process), and the small
background chores that hang off them."""
from __future__ import annotations

import os
import threading
import time

from apps.api.config import JOB_TTL_HOURS
from core import mailer, notify, payments, telegram_bot
from core.accounts import Accounts, packs
from core.activity import ActivityLog
from core.ai.provider import get_provider
from core.execution.runner import CodeRunner
from core.limits import make_limiter
from core.pipeline.jobs import DraftJobs
from core.pipeline.orchestrator import purge_old_jobs
from core import botlogs

runner = CodeRunner()
activity = ActivityLog()
limiter = make_limiter()
jobs = DraftJobs()
accounts = Accounts()


def login_required() -> bool:
    return os.environ.get("LABFORGE_REQUIRE_LOGIN", "1").strip() != "0"


def pay_info() -> dict:
    listed = packs() if payments.configured() else []
    return {"enabled": bool(listed), "key_id": payments.key_id() if listed else "", "packs": listed}


def summary_text(s: dict) -> str:
    lines = [
        f"Last {s['days']} days:",
        f"- {s['reports']} reports by {s['active_accounts']} students ({s['new_accounts']} new accounts, "
        f"{s['accounts']} in all)",
        f"- {s['ad_reports']} reports from ads, {s['orders']} packs sold (Rs {s['revenue']:.0f}), "
        f"{s['referrals']} referrals",
        f"- {s['failed_sessions']} sessions with a problem, {s['subjects_waiting']} subjects waiting for approval",
    ]
    if s["gaps"]:
        lines.append("Most common gaps: " + "; ".join(f"{g['label']} ({g['reports']})" for g in s["gaps"]))
    return "\n".join(lines)


def _bot_status() -> dict:
    from core.db import database_url

    return {"providers": get_provider().describe(), "runtimes": runner.available(), "exec_backend": runner.backend,
            "database": bool(database_url()), "login_required": login_required(),
            "mail": mailer.backend() or "not set up", "owner_alerts": notify.backend() or "not set up",
            "payments": "razorpay" if payments.configured() else "not set up"}


bot = telegram_bot.Bot(telegram_bot.Context(
    accounts=accounts, activity=activity, status=_bot_status,
    summary_text=lambda days: summary_text(accounts.summary(days)), serverlog=botlogs.tail))


def weekly_digest() -> None:
    try:
        if notify.backend() and accounts.digest_due():
            notify.send("LabForge: this week", summary_text(accounts.summary(7)))
    except Exception as exc:  # noqa: BLE001
        print(f"[digest] {type(exc).__name__}: {exc}")


_last_purge = [time.time()]


def maybe_purge() -> None:
    """At most once an hour: drop expired job folders and send the weekly digest if it's due."""
    if time.time() - _last_purge[0] > 3600:
        _last_purge[0] = time.time()
        threading.Thread(target=purge_old_jobs, args=(JOB_TTL_HOURS,), daemon=True).start()
        threading.Thread(target=weekly_digest, daemon=True).start()
