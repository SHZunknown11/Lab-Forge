"""Report packs paid with Razorpay. Prices come from the server's pack list, never from the
page, and reports are added only when Razorpay's signature checks out (page or webhook,
whichever comes first; the other is a no-op)."""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from apps.api.deps import guard, me, signed_in
from apps.api.services import accounts, pay_info
from core import payments

router = APIRouter(prefix="/api/pay", tags=["payments"])


class OrderRequest(BaseModel):
    pack: str = Field(max_length=20)


class PaymentProof(BaseModel):
    order_id: str = Field(max_length=60)
    payment_id: str = Field(max_length=60)
    signature: str = Field(max_length=200)


@router.post("/order")
def pay_order(body: OrderRequest, request: Request):
    """Start buying a pack. The price comes from the pack here, never from the page."""
    user = signed_in(request)
    guard(request, "pay")
    pack = next((p for p in pay_info()["packs"] if p["id"] == body.pack), None)
    if pack is None:
        raise HTTPException(404, "That pack isn't on sale.")
    try:
        order_id = payments.create_order(pack["price"] * 100, f"lf-{user['id'][:12]}-{int(time.time())}",
                                         {"reports": str(pack["reports"])})
    except payments.PaymentError as exc:
        print(f"[pay] {exc}")
        raise HTTPException(502, "The payment service didn't answer. Try again in a minute.") from exc
    accounts.add_order(order_id, user["id"], pack)
    return {"order_id": order_id, "amount": pack["price"] * 100, "currency": "INR", "key_id": payments.key_id(),
            "reports": pack["reports"], "email": user["email"]}


@router.post("/verify")
def pay_verify(body: PaymentProof, request: Request):
    """The page says the payment went through: add the reports only if Razorpay's signature agrees."""
    user = signed_in(request)
    guard(request, "pay")
    if (accounts.order_owner(body.order_id) != user["id"]
            or not payments.verify_payment(body.order_id, body.payment_id, body.signature)):
        raise HTTPException(400, "We couldn't confirm that payment. If money left your account, your reports "
                                 "will be added within a few minutes; if they aren't, contact us with the payment id.")
    accounts.complete_order(body.order_id, body.payment_id)
    return JSONResponse(me(user), headers={"Cache-Control": "no-store"})


@router.post("/webhook")
async def pay_webhook(request: Request):
    """Razorpay's own notice that a payment was captured, for when the page closed before /verify."""
    raw = await request.body()
    if len(raw) > 200_000 or not payments.verify_webhook(raw, request.headers.get("x-razorpay-signature", "")):
        raise HTTPException(400, "Bad signature.")
    try:
        event = json.loads(raw)
        if event.get("event") in ("payment.captured", "order.paid"):
            payment = event["payload"]["payment"]["entity"]
            accounts.complete_order(str(payment.get("order_id", "")), str(payment.get("id", "")))
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(400, "Unreadable event.") from exc
    return {"ok": True}
