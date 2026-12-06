"""Response headers on every reply, and the Content-Security-Policy for pages."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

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


def install(app: FastAPI) -> None:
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
