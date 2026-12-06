"""Rewarded ads: a ticket is handed out before the ad and claimed after it, once, and only
after the ad's minimum length has passed (core/accounts.py checks both)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from apps.api.deps import guard, me, signed_in
from apps.api.services import accounts
from core.accounts import AccountError

router = APIRouter(prefix="/api/ads", tags=["ads"])


class AdClaim(BaseModel):
    ticket: str = Field(max_length=100)


@router.post("/ticket")
def ad_ticket(request: Request):
    """Before a rewarded ad starts. The ticket is claimed when the ad has been watched."""
    user = signed_in(request)
    guard(request, "ads")
    try:
        return {"ticket": accounts.ad_ticket(user["id"]), **accounts.ads(user["id"])}
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.post("/claim")
def ad_claim(body: AdClaim, request: Request):
    user = signed_in(request)
    guard(request, "ads")
    try:
        accounts.ad_claim(user["id"], body.ticket)
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    return JSONResponse(me(user), headers={"Cache-Control": "no-store"})
