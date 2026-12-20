"""Sign-in by a 6-digit code emailed to a college address. No passwords are ever stored."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from apps.api.config import SESSION_COOKIE
from apps.api.deps import client_ip, current_user, guard, is_https, limit_message, me, signed_in
from apps.api.services import accounts, delete_account, limiter
from core import mailer
from core.accounts import CODE_MINUTES, SESSION_DAYS, AccountError, is_review
from core.activity import hash_ip
from core.limits import RateLimited, limits

router = APIRouter(prefix="/api", tags=["auth"])
NO_STORE = {"Cache-Control": "no-store"}


class CodeRequest(BaseModel):
    email: str = Field(max_length=254)


class VerifyRequest(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=12)
    ref: str = Field(default="", max_length=20)  # the friend whose link brought them here


@router.post("/auth/code")
def auth_code(body: CodeRequest, request: Request):
    """Email a 6-digit sign-in code."""
    try:
        email = accounts.check_email(body.email)
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    review = is_review(email)  # the app store's reviewers: a fixed code, so nothing is sent
    if not review and not mailer.ready():
        raise HTTPException(503, "Sign-in emails aren't set up on this server yet.")
    guard(request, "codes")
    try:
        limiter.hit(f"mail:{email}", "codes", limits()["codes"][0], 3600)  # nobody's inbox gets flooded
        code = accounts.start_code(email)
    except RateLimited as exc:
        raise HTTPException(429, limit_message(exc.bucket, exc.wait)) from exc
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    if review:
        return {"ok": True, "minutes": CODE_MINUTES}
    try:
        mailer.send_code(email, code, CODE_MINUTES)
    except mailer.MailError as exc:
        accounts.drop_code(email)
        raise HTTPException(502, "We couldn't send the email. Try again in a minute.") from exc
    return {"ok": True, "minutes": CODE_MINUTES}


@router.post("/auth/verify")
def auth_verify(body: VerifyRequest, request: Request):
    guard(request, "verify")
    try:
        email = accounts.check_email(body.email)
        user, token = accounts.verify_code(email, body.code, hash_ip(client_ip(request)))
    except AccountError as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    if user.get("new") and body.ref:
        try:
            accounts.add_referral(user["id"], body.ref)
        except Exception as exc:  # noqa: BLE001 - a referral must never stop a sign-in
            print(f"[referral] {type(exc).__name__}: {exc}")
    response = JSONResponse(me(user), headers=NO_STORE)
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                        secure=is_https(request), path="/")
    return response


@router.post("/auth/logout")
def auth_logout(request: Request):
    accounts.logout(request.cookies.get(SESSION_COOKIE, ""))
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


class DeleteAccount(BaseModel):
    confirm: Literal["delete my account"]


@router.post("/account/delete")
def account_delete(body: DeleteAccount, request: Request):
    """Delete the signed-in student's account and everything tied to it, at once."""
    user = signed_in(request)
    guard(request, "deletes")
    delete_account(user["id"])
    response = JSONResponse({"ok": True}, headers=NO_STORE)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me")
def whoami(request: Request):
    return JSONResponse(me(current_user(request)), headers=NO_STORE)
