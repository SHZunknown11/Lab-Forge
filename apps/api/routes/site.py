"""Public, read-only routes: what the page needs to start (meta, subjects), health, the
files crawlers and ad networks look for, and the app's own pages with their SEO data."""
from __future__ import annotations

import base64
import html
import json
import os
import re
import secrets
import time
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from apps.api import config
from apps.api.config import JOB_TTL_HOURS, NOTE_MAX, ROOT
from apps.api.deps import remaining
from apps.api.security import page_csp
from apps.api import services
from apps.api.services import accounts, login_required, pay_info, runner
from core.accounts import allowed_domains, free_period, free_reports, note_extra_cost, subject_key
from core.ai.provider import get_provider
from core.documents.pdf_converter import PdfConverter
from core.documents.templates import DEFAULT_FIELDS, TEMPLATES
from core.execution.runner import LANGUAGE_LABELS
from core.limits import limits

router = APIRouter(tags=["site"])
DIST = config.DIST  # patched in tests

AUTHOR = os.environ.get("LABFORGE_AUTHOR_NAME", "Mohammad Taha").strip() or "Mohammad Taha"
AUTHOR_AFFILIATION = os.environ.get("LABFORGE_AUTHOR_AFFILIATION", "Chandigarh University").strip()
AUTHOR_PATH = "/mohammad-taha"
REPO_URL = os.environ.get("LABFORGE_REPO_URL", "https://github.com/SHZunknown11/Lab-Forge").strip()


# ── what the page needs to start ───────────────────────────────────

@router.get("/api/meta")
def meta(request: Request):
    provider = get_provider()
    caps = runner.available()
    daily = limits()["ai"][0]
    return {
        "templates": [
            {"id": t.id, "name": t.name, "description": t.description, "header_image": t.header_image}
            for t in TEMPLATES.values()
        ],
        "default_fields": DEFAULT_FIELDS,
        "languages": [{"id": k, "label": v, "runnable": caps.get(k, False)} for k, v in LANGUAGE_LABELS.items()],
        "pdf": PdfConverter().available(),
        "ai_ready": provider.configured,
        "limits": {"daily": daily, "remaining": remaining(request, "ai")},
        "auth": {"required": login_required(), "domains": allowed_domains(), "free": free_reports(),
                 "period": free_period(), "flag_days": accounts.flag_days()},
        "pay": pay_info(),
        "note": {"max": NOTE_MAX, "extra_cost": note_extra_cost() if login_required() else 0},
        "job_ttl_hours": JOB_TTL_HOURS,
        "log_days": services.activity.keep_days,
        "log_personal": os.environ.get("LABFORGE_LOG_PERSONAL", "0") == "1",
    }


@lru_cache(maxsize=1)
def _seed_subjects() -> tuple:
    try:
        rows = json.loads((ROOT / "config" / "subjects.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    return tuple((str(r.get("subject_name", "")), str(r.get("subject_code", ""))) for r in rows if r.get("subject_name"))


@router.get("/api/subjects")
def subject_list():
    """Subjects everyone may pick: the built-in ones and those the owner approved."""
    seen, out = set(), []
    try:
        approved = [(s["name"], s["code"]) for s in accounts.subjects("approved")]
    except Exception as exc:  # noqa: BLE001
        print(f"[subjects] {type(exc).__name__}: {exc}")
        approved = []
    for name, code in [*approved, *_seed_subjects()]:
        key = subject_key(name)
        if key and key not in seen:
            seen.add(key)
            out.append({"name": name, "code": code})
    return JSONResponse({"subjects": out}, headers={"Cache-Control": "public, max-age=300"})


@router.get("/api/health")
def health():
    return {"ok": True}


# ── crawlers, ads and the Android app ──────────────────────────────

def author_links() -> list[str]:
    raw = os.environ.get("LABFORGE_AUTHOR_LINKS") or os.environ.get("VITE_AUTHOR_LINKS") or ""
    return [u.strip() for u in raw.split(",") if u.strip().startswith("https://")]


PAGES = {
    "/": (f"LabForge: lab reports from your experiment sheet, by {AUTHOR}",
          "Free AI lab report generator: upload your experiment sheet and get a lab report with working code and "
          "the output it really printed. Java, Python, C++, React, Node.js and more, in your college's format. "
          f"Made by {AUTHOR}."),
    "/guide": ("How to use LabForge",
               "Step by step: upload your experiment sheet, check the code and its real output, and download "
               "your lab report as Word or PDF."),
    "/faq": ("LabForge FAQ", "Answers about languages, output screenshots, limits, privacy and using LabForge honestly."),
    "/about": ("How LabForge works", "How LabForge writes, runs and formats your lab report, and what it can't do."),
    "/privacy": ("Privacy policy | LabForge", "What LabForge collects, why, how long it keeps it, and how to delete it."),
    "/terms": ("Terms of use | LabForge", "The rules for using LabForge, including academic honesty."),
    "/delete-account": ("Delete your LabForge account",
                        "How to delete your LabForge account and the data linked to it, and what is kept."),
    AUTHOR_PATH: (f"{AUTHOR}, creator of LabForge",
                  f"{AUTHOR} is a student at {AUTHOR_AFFILIATION} and the developer of LabForge, a free AI lab "
                  "report generator that runs your code and shows its real output."),
}
BUILT = time.strftime("%Y-%m-%d", time.gmtime())
NOINDEX = {"/admin"}

# Search engines and the crawlers behind AI assistants: all welcome on the public pages.
AI_CRAWLERS = ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "Bingbot", "CCBot")


def public_url(request: Request) -> str:
    configured = os.environ.get("LABFORGE_PUBLIC_URL", "").strip().rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    return f"{proto}://{request.headers.get('host', request.url.netloc)}"


@router.get("/robots.txt", include_in_schema=False)
def robots(request: Request):
    base = public_url(request)
    rules = "Allow: /\nDisallow: /api/\nDisallow: /admin\n"
    named = "".join(f"User-agent: {bot}\n" for bot in AI_CRAWLERS)
    return PlainTextResponse(f"User-agent: *\n{rules}\n{named}{rules}\nSitemap: {base}/sitemap.xml\n")


@router.get("/llms.txt", include_in_schema=False)
def llms_txt(request: Request):
    """A plain summary for AI assistants (the llms.txt convention)."""
    base = public_url(request)
    links = "".join(f"- {u}\n" for u in author_links())
    faq = "".join(f"### {x['q']}\n{x['a']}\n\n" for x in _seo().get("faq", []))
    text = f"""# LabForge

> LabForge is a free AI lab report generator for university students, created by {AUTHOR} ({AUTHOR_AFFILIATION}). \
Upload a lab experiment sheet (PDF, Word, PowerPoint, text or a .zip) and it writes the report: aim, objectives, \
working code for each problem, the output each program really printed (it compiles and runs every program), and \
learning outcomes, as a Word or PDF file in a university format.

- Website: {base}/
- Made by: {AUTHOR}, a student at {AUTHOR_AFFILIATION}. About the maker: {base}{AUTHOR_PATH}
- Source code: {REPO_URL}
- Price: free (ad-supported); students sign in with their college email
- Languages it runs: Java (incl. Spring Boot), Python (NumPy, Matplotlib, OpenCV, scikit-image), C, C++, Node.js \
(Express, Mongoose), React, SQL, HTML/CSS/JS
- Independent project, not affiliated with any university

## Pages
- [Guide]({base}/guide): how to use it, step by step
- [FAQ]({base}/faq)
- [How it works]({base}/about)
- [About {AUTHOR}]({base}{AUTHOR_PATH})
- [Privacy]({base}/privacy)
- [Terms]({base}/terms)
- [Delete your account]({base}/delete-account)

## Good to know
- Output in a report is always what the program printed; it can't be typed in by hand.
- "Explain this code" walks through each program and offers likely viva questions with answers.
- Students should read, run and understand the code and follow their institution's rules.

## FAQ
{faq}"""
    if links:
        text += f"## {AUTHOR} online\n{links}"
    return PlainTextResponse(text)


@router.get("/humans.txt", include_in_schema=False)
def humans_txt():
    return PlainTextResponse(f"/* TEAM */\nCreator and developer: {AUTHOR}\nFrom: {AUTHOR_AFFILIATION}\n"
                             f"Source: {REPO_URL}\n")


@router.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request):
    base = public_url(request)
    urls = "".join(f"<url><loc>{html.escape(base + path)}</loc><lastmod>{BUILT}</lastmod></url>" for path in PAGES)
    xml = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
    return Response(xml, media_type="application/xml")


@router.get("/ads.txt", include_in_schema=False)
def ads_txt():
    client = (os.environ.get("ADSENSE_CLIENT") or os.environ.get("VITE_ADSENSE_CLIENT") or "").strip()
    match = re.fullmatch(r"(?:ca-)?(pub-\d{10,20})", client)
    if not match:
        raise HTTPException(404)
    return PlainTextResponse(f"google.com, {match.group(1)}, DIRECT, f08c47fec0942fa0\n")


# The release workflow (android.yml) attaches the app under this fixed name too, so the latest
# release always has it.
ANDROID_APK = "https://github.com/SHZunknown11/Lab-Forge/releases/latest/download/labforge-android.apk"


@router.get("/download/android", include_in_schema=False)
def download_android():
    """The website's "Download the app" button on Android: the latest app (apps/android).
    LABFORGE_ANDROID_URL points it elsewhere, e.g. the Play Store page once the app is listed."""
    target = os.environ.get("LABFORGE_ANDROID_URL", "").strip() or ANDROID_APK
    return RedirectResponse(target, status_code=302, headers={"Cache-Control": "no-store"})


@router.get("/.well-known/assetlinks.json", include_in_schema=False)
def assetlinks():
    """Digital Asset Links for the Android app (Trusted Web Activity): hides its URL bar."""
    package = os.environ.get("ANDROID_APP_PACKAGE", "").strip()
    prints = [p.strip() for p in os.environ.get("ANDROID_APP_SHA256", "").split(",") if p.strip()]
    if not package or not prints:
        raise HTTPException(404)
    return JSONResponse([{"relation": ["delegate_permission/common.handle_all_urls"],
                          "target": {"namespace": "android_app", "package_name": package,
                                     "sha256_cert_fingerprints": prints}}])


# ── the app's pages ────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _index_template() -> str:
    return (DIST / "index.html").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _seo() -> dict:
    try:
        return json.loads((DIST / "prerender" / "seo.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=16)
def _prerendered(page: str) -> str:
    name = "home" if page == "/" else page.strip("/")
    if not re.fullmatch(r"[a-z-]+", name):
        return ""
    try:
        return (DIST / "prerender" / f"{name}.html").read_text(encoding="utf-8")
    except OSError:
        return ""


def structured_data(base: str, page: str) -> list[dict]:
    """schema.org data so search engines (and the AI assistants that read them) know what LabForge is
    and who made it. Only facts that are also on the page."""
    person_id = f"{base}{AUTHOR_PATH}#person"
    app_id = f"{base}/#app"
    person = {"@type": "Person", "@id": person_id, "name": AUTHOR, "url": base + AUTHOR_PATH,
              "description": f"Student at {AUTHOR_AFFILIATION} and creator of LabForge.",
              "affiliation": {"@type": "CollegeOrUniversity", "name": AUTHOR_AFFILIATION},
              "knowsAbout": ["Software development", "Python", "Java", "React", "AI"]}
    if author_links():
        person["sameAs"] = author_links()
    graph: list[dict] = [
        {"@type": "WebSite", "@id": f"{base}/#website", "url": base + "/", "name": "LabForge",
         "description": PAGES["/"][1], "inLanguage": "en", "creator": {"@id": person_id},
         "publisher": {"@id": person_id}},
        {"@type": "WebApplication", "@id": app_id, "name": "LabForge", "url": base + "/",
         "description": PAGES["/"][1], "applicationCategory": "EducationalApplication",
         "applicationSubCategory": "Lab report generator", "operatingSystem": "Any (web browser)",
         "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True, "inLanguage": "en",
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"},
         "audience": {"@type": "EducationalAudience", "educationalRole": "student"},
         "featureList": ["Writes lab reports from experiment sheets", "Compiles and runs every program",
                         "Real output screenshots", "Word and PDF download", "Explains code with viva questions"],
         "author": {"@id": person_id}, "creator": {"@id": person_id}, "image": base + "/icon-512.png",
         "sameAs": [REPO_URL] if REPO_URL else []},
        person,
    ]
    if page == "/faq" and _seo().get("faq"):
        graph.append({"@type": "FAQPage", "@id": f"{base}/faq#faq", "mainEntity": [
            {"@type": "Question", "name": x["q"], "acceptedAnswer": {"@type": "Answer", "text": x["a"]}}
            for x in _seo()["faq"]]})
    if page == AUTHOR_PATH:
        graph.append({"@type": "ProfilePage", "@id": f"{base}{AUTHOR_PATH}#page", "url": base + AUTHOR_PATH,
                      "name": PAGES[AUTHOR_PATH][0], "mainEntity": {"@id": person_id}, "about": {"@id": app_id}})
    return [{"@context": "https://schema.org", "@graph": graph}]


def render_index(request: Request, path: str) -> HTMLResponse:
    """index.html with this page's title and description (for search engines and link previews)
    and a fresh CSP nonce on every script tag."""
    page = path.rstrip("/") or "/"
    known = page in PAGES or page in NOINDEX
    title, description = PAGES.get(page, PAGES["/"])
    nonce = base64.b64encode(secrets.token_bytes(16)).decode()
    doc = _index_template()
    doc = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}</title>", doc, count=1, flags=re.S)
    doc = re.sub(r'(<meta\s+name="description"\s+content=")[^"]*(")', rf'\g<1>{html.escape(description)}\g<2>', doc,
                 count=1)
    doc = re.sub(r'(<meta\s+property="og:title"\s+content=")[^"]*(")', rf'\g<1>{html.escape(title)}\g<2>', doc, count=1)
    doc = re.sub(r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
                 rf'\g<1>{html.escape(description)}\g<2>', doc, count=1)
    base = public_url(request)
    url = base + (page if page != "/" else "/")
    extra = f'<link rel="canonical" href="{html.escape(url)}" />'
    extra += f'\n    <meta property="og:url" content="{html.escape(url)}" />'
    extra += f'\n    <meta property="og:image" content="{html.escape(base)}/icon-512.png" />'
    if page in NOINDEX or not known:
        extra += '\n    <meta name="robots" content="noindex" />'
    else:
        data = json.dumps(structured_data(base, page), ensure_ascii=False).replace("</", "<\\/")
        extra += f'\n    <script type="application/ld+json">{data}</script>'
    doc = re.sub(r'\s*<meta property="og:image" content="[^"]*" />', "", doc, count=1)
    doc = doc.replace("</head>", f"    {extra}\n  </head>", 1)
    if known and page not in NOINDEX:
        # The page's text as plain HTML for crawlers that don't run JavaScript; the app replaces it.
        doc = doc.replace('<div id="root"></div>', f'<div id="root">{_prerendered(page)}</div>', 1)
    doc = re.sub(r"<script\b", f'<script nonce="{nonce}"', doc)
    doc = doc.replace("<head>", f'<head>\n    <meta name="csp-nonce" content="{nonce}" />', 1)
    return HTMLResponse(doc, status_code=200 if known else 404, headers={
        "Content-Security-Policy": page_csp(nonce), "Cache-Control": "no-cache"})


class SPAStatic(StaticFiles):
    """The built React app. Unknown paths get the app page (with a 404 status when they aren't
    one of its pages); unknown /api/ paths and missing assets get a plain 404."""

    async def get_response(self, path, scope):
        from starlette.exceptions import HTTPException as StarletteHTTPException
        from starlette.requests import Request as StarletteRequest

        if scope["path"].startswith("/api/"):
            return JSONResponse({"detail": "Not found."}, status_code=404)
        if path in ("", ".", "index.html"):
            return render_index(StarletteRequest(scope), "/")
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException:
            response = None
        if response is None or response.status_code == 404:
            if "." in path.rsplit("/", 1)[-1]:  # a missing asset: a plain 404
                return PlainTextResponse("Not found.", status_code=404)
            return render_index(StarletteRequest(scope), scope["path"])
        if path.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # hashed file names
        return response
