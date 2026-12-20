"""Response headers on every reply, and the Content-Security-Policy for pages."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from apps.api.config import MAX_BODY, MAX_UPLOAD_BODY

API_CSP = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'"


def page_csp(nonce: str) -> str:
    # Strict CSP the way Google recommends for pages with AdSense: only scripts carrying this
    # page's nonce run, and they may load others ('strict-dynamic'). Older browsers fall back
    # to https: + 'unsafe-inline', which newer ones ignore when a nonce is present.
    return "; ".join([
        "default-src 'self'",
        f"script-src 'nonce-{nonce}' 'strict-dynamic' https: 'unsafe-inline'",
        "style-src 'self' 'unsafe-inline' https:",
        "img-src 'self' data: blob: https:",
        "font-src 'self' data: https:",
        "connect-src 'self' https:",
        "frame-src https:",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


class BodyLimit:
    """Refuses a request body that is too big before it fills the server's memory: by its declared
    length, and by counting what really arrives when there is none (or it is wrong)."""

    MESSAGE = "That's too much data in one request."

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        form = headers.get(b"content-type", b"").lower().startswith(b"multipart/form-data")
        limit = MAX_UPLOAD_BODY if form else MAX_BODY
        declared = headers.get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            return await JSONResponse({"detail": self.MESSAGE}, status_code=413)(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body") or b"")
            if seen > limit:
                raise StarletteHTTPException(413, self.MESSAGE)
            return message

        return await self.app(scope, counted, send)


def install(app: FastAPI) -> None:
    app.add_middleware(BodyLimit)  # added first, so the headers below go on its answers too

    @app.middleware("http")
    async def _headers(request: Request, call_next):
        response = await call_next(request)
        h = response.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
        if "content-security-policy" not in h and not h.get("content-type", "").startswith("text/html"):
            h["Content-Security-Policy"] = API_CSP
        proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
        if proto == "https":
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    @app.exception_handler(HTTPException)
    async def _http_error(_request: Request, exc: HTTPException):
        return JSONResponse({"detail": exc.detail or "Not found."}, status_code=exc.status_code)
