"""The owner's Telegram bot: updates from Telegram, and sign-in for the admin panel opened
inside Telegram."""
from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from apps.api.deps import guard
from apps.api.services import bot
from core import telegram_bot

router = APIRouter(prefix="/api/telegram", tags=["telegram"])


@router.post("/webhook")
async def telegram_webhook(request: Request):
    """Telegram delivers messages to the admin bot here. Anything without Telegram's secret gets a 404."""
    if not telegram_bot.valid_webhook_secret(request.headers.get("x-telegram-bot-api-secret-token", "")):
        raise HTTPException(404)
    try:
        update = await request.json()
    except ValueError:
        return {"ok": True}
    threading.Thread(target=bot.handle_update, args=(update,), daemon=True, name="telegram-update").start()
    return {"ok": True}


class PanelLogin(BaseModel):
    init_data: str = Field(max_length=4000)


@router.post("/auth")
def telegram_auth(body: PanelLogin, request: Request):
    """The admin page opened inside Telegram: trade Telegram's signed launch data for an admin key."""
    guard(request, "verify")
    user_id = telegram_bot.verify_init_data(body.init_data)
    if user_id is None or user_id not in telegram_bot.allowed_chats():
        raise HTTPException(401, "Telegram didn't vouch for you. Open the panel from the bot's /panel button.")
    if not bot.panel_signed_in(user_id):
        raise HTTPException(401, "Send /login <passcode> to the bot first, then open the panel again.")
    return {"token": telegram_bot.panel_token(), "hours": telegram_bot.PANEL_HOURS}
