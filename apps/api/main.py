"""LabForge HTTP API and static frontend: the app object and how its parts fit together.

    config.py    settings, .env, process protections (imported first)
    services.py  the shared objects: runner, accounts, limiter, activity log, jobs, Telegram bot
    deps.py      who is asking: client id and IP, rate limits, sign-in, the owner's key
    security.py  response headers and the Content-Security-Policy
    routes/      auth, ads, payments, telegram, reports, admin, site (one module per area)

Students sign in with a code sent to their college email (core/accounts.py) and get a few
free reports per day; LABFORGE_REQUIRE_LOGIN=0 turns sign-in off. Their name, UID and finished
reports stay in the browser. Spend is protected by limits per browser and per IP, on AI calls
(cache hits are free), runs, renders and uploads. No key is ever sent to the browser.
"""
from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from apps.api import config  # noqa: F401 - must run first: loads .env, makes the process non-dumpable

from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from apps.api import security, services  # noqa: E402
from apps.api.config import CLIENT_IP_HEADER, DIST, JOB_TTL_HOURS, ROOT, TRUST_PROXY  # noqa: E402,F401
from apps.api.deps import client_ip, guard, is_owner, remaining  # noqa: E402,F401
from apps.api.routes import ROUTERS  # noqa: E402
from apps.api.routes.site import SPAStatic, _prerendered, _seo, render_index  # noqa: E402,F401
from apps.api.services import accounts, activity, bot, jobs, limiter, runner  # noqa: E402,F401
from core import botlogs, mailer, notify, payments, telegram_bot  # noqa: E402,F401
from core.limits import limits  # noqa: E402,F401
from core.pipeline.orchestrator import job_path, purge_old_jobs  # noqa: E402,F401

os.chdir(ROOT)  # artifacts/ and templates/ are relative to the project root


@asynccontextmanager
async def lifespan(_app):
    botlogs.install()  # keep the server's own log lines (keys blanked) for the Telegram bot
    config.check_admin_token()
    removed = purge_old_jobs(JOB_TTL_HOURS)
    if removed:
        print(f"[jobs] removed {removed} expired job folders")
    stop_polling = threading.Event()
    if telegram_bot.enabled():  # the "/" menu in your chat, kept up to date with every start
        threading.Thread(target=lambda: telegram_bot.publish_commands(), daemon=True, name="telegram-menu").start()
    if telegram_bot.enabled() and os.environ.get("TELEGRAM_POLL", "0") == "1":
        threading.Thread(target=telegram_bot.poll_forever, args=(bot, stop_polling), daemon=True,
                         name="telegram-poll").start()
        print("[bot] polling Telegram for messages")
    yield
    stop_polling.set()
    from core.db import close_all

    services.activity.flush(timeout=3)
    close_all()


app = FastAPI(title="LabForge", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://localhost", "capacitor://localhost", "http://localhost"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Client-Id", "X-LabForge-App"],
    allow_credentials=False,
    max_age=600,
)
security.install(app)
for router in ROUTERS:
    app.include_router(router)

if DIST.exists():
    app.mount("/", SPAStatic(directory=DIST, html=True), name="web")
else:
    @app.get("/")
    def _no_build():
        return JSONResponse({"detail": "Frontend not built. Run: cd apps/frontend && npm install && npm run build"})
