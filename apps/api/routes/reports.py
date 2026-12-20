"""Writing a report: the draft (streamed as NDJSON and resumable), running each program,
screenshots, explanations, rendering to Word/PDF, feedback and deletion.

Job ids are unguessable UUIDs; whoever holds one is the report's owner. Output in a report
always comes from the server's own run results, never from what a browser sends.
"""
from __future__ import annotations

import io
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from apps.api.config import MAX_IMAGE, MAX_UPLOAD, NOTE_MAX, STREAM_PING_SECONDS
from apps.api.deps import (
    client_ip, current_user, guard, is_owner, job_dir, ndjson, need_user, no_credits_message,
)
from apps.api import services
from apps.api.services import accounts, jobs, login_required, maybe_purge, runner
from core import gaps as gap_rules
from core import notify
from core.accounts import NoCredits, flag_reason, note_extra_cost
from core.activity import hash_ip, task_summary
from core.ai.provider import AIError, DraftCache, ExplainCache, get_provider
from core.documents.templates import TEMPLATES
from core.execution.runner import LANGUAGE_LABELS
from core.ingestion.extract import UnsupportedFile, condense, extract_text
from core.ingestion.header import read_header, strip_personal
from core.pipeline.orchestrator import (
    JOB_ID, build_draft, is_generated, job_file, job_path, new_job, render_report, run_task,
)
from core.schemas import RenderRequest, Task

router = APIRouter(prefix="/api", tags=["reports"])
STOPPED = "Stopped by the student."
NOTE_MARK = "\n\nStudent's note: "


# ── problems worth the owner's attention ───────────────────────────

def flag(flag_id: str, job_id: str, kind: str, reason: str, user: dict | None, **data) -> None:
    """Keep a copy of a session that went wrong, for the owner to review. Never breaks the request."""
    try:
        accounts.flag(flag_id, job_id, kind, reason, data, user)
    except Exception as exc:  # noqa: BLE001
        print(f"[flags] {type(exc).__name__}: {exc}")


def record_gaps(job_id: str, tasks: list[dict], user: dict | None, subject: str = "") -> None:
    """Count what LabForge couldn't do in this report, and tell the owner when a gap keeps coming up."""
    try:
        found = gap_rules.detect(tasks, LANGUAGE_LABELS)
        if not found:
            return
        for gap in accounts.record_gaps(found, job_id, user, subject):
            notify.notify_owner(
                f"LabForge gap: {gap['label']}",
                f"{gap['count']} report{'s have' if gap['count'] != 1 else ' has'} hit this: {gap['label']}.\n"
                f"Latest subject: {subject or 'not given'}.\nSee the Gaps tab in /admin for the sheets and code.")
    except Exception as exc:  # noqa: BLE001
        print(f"[gaps] {type(exc).__name__}: {exc}")


# ── the draft ──────────────────────────────────────────────────────

@router.post("/drafts")
def create_draft(  # not async: reading the sheet and the database would hold up every other visitor
    request: Request,
    file: UploadFile | None = File(None),
    text: str = Form(""),
    language: str = Form("auto"),
    subject: str = Form(""),
    fresh: bool = Form(False),
    from_job: str = Form(""),
    subject_code: str = Form(""),
    note: str = Form(""),
):
    maybe_purge()
    ip = client_ip(request)
    owner = is_owner(request)
    user = need_user(request)
    guard(request, "drafts")
    raw = ""
    previous = job_path(from_job) if from_job else None
    if previous is not None and (previous / "sheet.txt").is_file():
        raw = (previous / "sheet.txt").read_text(encoding="utf-8")
    elif from_job:
        raise HTTPException(404, "This report expired on the server. Upload the sheet again to start over.")
    if previous is not None and ((file is not None and file.filename) or text.strip()):
        raise HTTPException(422, "Writing a report again uses the sheet it was made from. Start a new report for a new sheet.")
    if file is not None and file.filename:
        data = file.file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, f"That file is over {MAX_UPLOAD // (1024 * 1024)} MB. Upload only the experiment sheet.")
        try:
            raw = extract_text(data, file.filename)
        except UnsupportedFile as exc:
            raise HTTPException(415, str(exc)) from exc
    if text.strip():
        raw = (raw + "\n\n" + text).strip() if raw else text
    sheet = condense(raw)
    details = read_header(sheet)  # fills the student's form; never sent to the AI or the cache key
    sheet = strip_personal(sheet)
    if len(sheet) < 30:
        raise HTTPException(422, "There isn't enough text in that sheet. Paste the experiment text instead.")
    # A personal note makes the report the student's own. It becomes part of the sheet, so the
    # report is written for it (not taken from the shared cache) and a rewrite keeps it.
    note = " ".join(note.split())[:NOTE_MAX] if previous is None else ""
    if note:
        sheet += f"{NOTE_MARK}{note}"

    language = (language or "auto").lower()
    language = language if language in LANGUAGE_LABELS or language == "auto" else "auto"
    subject = subject.strip()[:120]
    cache = DraftCache()
    hit = not fresh and cache.get(DraftCache.key(sheet, language)) is not None
    # Writing the same sheet again (from_job) is part of the report already paid for. One whose
    # credit went back (stopped, or it failed) was not paid for, so it costs the same as a new one.
    counted = user is not None and login_required() and not owner
    rewrite = counted and previous is not None and accounts.paid_for(user["id"], from_job)
    pays = counted and not rewrite
    has_note = bool(note) or (previous is not None and NOTE_MARK in sheet)
    cost = 1 + (note_extra_cost() if has_note else 0)
    if pays:
        left = accounts.credits(user["id"])["left"]
        if left <= 0:
            raise HTTPException(402, no_credits_message(request))
        if left < cost:
            raise HTTPException(402, f"A report with a personal note uses {cost} reports and you have {left}. "
                                     "Remove the note, or get more reports first.")
    if not hit:
        guard(request, "ai")

    job_id, folder = new_job()
    if pays:
        try:
            accounts.spend(user["id"], job_id, cost)
        except NoCredits as exc:
            shutil.rmtree(folder, ignore_errors=True)
            raise HTTPException(402, no_credits_message(request)) from exc
    elif rewrite:
        accounts.note_rewrite(user["id"], job_id)
    (folder / "sheet.txt").write_text(sheet, encoding="utf-8")
    started = time.monotonic()
    log = {"name": details.get("Student Name", ""), "uid": details.get("UID", ""), "ip": ip, "subject": subject,
           "email": user["email"] if user else "", "language": language, "sheet": sheet, "error": "", "tasks": [],
           "cached": False}
    full: dict = {"tasks": [], "title": ""}  # the whole draft, kept only if something went wrong
    control: dict = {"stop": None}

    def produce(stop: threading.Event):
        # Runs in the background: the report keeps being written if the page goes away.
        control["stop"] = stop
        try:
            for event in build_draft(sheet, folder, language, subject, fresh, cache=cache, runner=runner):
                if event["type"] in ("draft", "done"):
                    log["title"] = event["draft"].get("title", "")
                    log["tasks"] = task_summary(event["draft"]["tasks"])
                    full["tasks"], full["title"] = event["draft"]["tasks"], event["draft"].get("title", "")
                    log["cached"] = event.get("cached", False)
                yield event
                if stop.is_set():
                    log["error"] = STOPPED
                    return
        except AIError as exc:
            log["error"] = str(exc)
            yield {"type": "error", "message": str(exc)}
        except Exception as exc:  # noqa: BLE001
            print(f"[draft] {type(exc).__name__}: {exc}")
            log["error"] = f"{type(exc).__name__}: {exc}"
            yield {"type": "error", "message": "Something went wrong while writing. Try again."}

    def finished(events):
        written = any(e.get("type") == "done" for e in events)
        stopped = not written and control["stop"] is not None and control["stop"].is_set()
        if stopped:
            log["error"] = STOPPED
        if user and not accounts.exists(user["id"]):
            return  # the account was deleted while this was being written: keep nothing
        if pays:
            # Nothing came out: the credit goes back. Stopping after the text and the programs have
            # arrived keeps it, or stopping at the last moment would make every report free.
            if not written and not (stopped and any(e.get("type") == "draft" for e in events)):
                accounts.refund(user["id"], job_id)
            accounts.settled(job_id)
        if owner:
            return
        services.activity.record("draft", job_id, seconds=round(time.monotonic() - started), **log)
        if written:
            try:
                if subject:
                    accounts.note_subject(subject, subject_code)
                if user:
                    accounts.reward_referral(user["id"])  # their first report pays the friend who invited them
            except Exception as exc:  # noqa: BLE001
                print(f"[accounts] {type(exc).__name__}: {exc}")
        reason = "" if log["error"] == STOPPED else flag_reason(log["error"], full["tasks"])
        if reason:
            flag(job_id, job_id, "draft", reason, user, sheet=sheet, language=language, subject=subject,
                 title=full["title"], cached=log["cached"], error=log["error"], ip=hash_ip(ip), tasks=full["tasks"])
            record_gaps(job_id, full["tasks"], user, subject)

    jobs.start(job_id, folder, {"type": "job", "job": job_id, "details": details}, produce, finished)
    return ndjson(jobs.stream(job_id, folder, -1, STREAM_PING_SECONDS))


@router.get("/jobs/{job_id}/events")
def job_events(job_id: str, after: int = -1):
    """Pick a report up again after the connection dropped: every event after `after`."""
    folder = job_dir(job_id)
    return ndjson(jobs.stream(job_id, folder, max(-1, after), STREAM_PING_SECONDS))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job_dir(job_id)
    return {"ok": jobs.cancel(job_id)}


@router.get("/jobs/{job_id}/alive")
def job_alive(job_id: str):
    """Lets the page find out whether a report it remembers is still on the server."""
    job_dir(job_id)
    return {"ok": True, "writing": jobs.running(job_id)}


# ── programs ───────────────────────────────────────────────────────

class RunRequest(BaseModel):
    index: int
    task: Task


@router.post("/jobs/{job_id}/run")
def run_one(job_id: str, body: RunRequest, request: Request):
    folder = job_dir(job_id)
    task = body.task
    index = max(0, min(body.index, 50))
    if len(task.files) > 20:
        raise HTTPException(413, "That's too many files for one task.")
    # Code the server wrote can be run again with any input. Changed code is someone's own
    # program: it gets a smaller allowance, and changed shell scripts aren't run at all.
    edited = not is_generated(folder, index, task)
    owner = is_owner(request)
    if edited and task.language == "shell" and os.environ.get("LABFORGE_ALLOW_EDITED_SHELL") != "1" and not owner:
        raise HTTPException(403, "Changed shell scripts can't be run on this server. "
                                 "Run it on your machine and add a screenshot of the output.")
    guard(request, "runs")
    if edited:
        guard(request, "edited_runs")
    run_task(folder, index, task, runner)
    if not owner:
        services.activity.record("run", job_id, index=index, ip=client_ip(request), title=task.title, status=task.status,
                        edited=edited, note=task.note[:300], output=task.output[-600:])
        if task.status != "passed":  # failed, or something LabForge can't run: both are worth a look
            try:
                sheet = (folder / "sheet.txt").read_text(encoding="utf-8")
            except OSError:
                sheet = ""
            user = current_user(request)
            flag(f"{job_id}:{index}", job_id, "run", flag_reason("", [task.model_dump()]), user,
                 sheet=sheet, ip=hash_ip(client_ip(request)), tasks=[{**task.model_dump(), "edited": edited}])
            record_gaps(job_id, [task.model_dump()], user)
    return task


@router.post("/jobs/{job_id}/images")
def upload_image(job_id: str, request: Request, file: UploadFile = File(...)):
    folder = job_dir(job_id)
    guard(request, "uploads")
    data = file.file.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "Screenshots must be under 6 MB.")
    from PIL import Image, UnidentifiedImageError

    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        with Image.open(io.BytesIO(data)) as img:
            if img.format not in ("PNG", "JPEG", "WEBP"):
                raise HTTPException(415, "Upload a PNG, JPG or WebP screenshot.")
            if img.width * img.height > 40_000_000:
                raise HTTPException(413, "That image is too large.")
            img.load()
            clean = img.convert("RGB")  # re-encode: drops metadata and anything that isn't pixels
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(415, "That file isn't an image. Upload a PNG or JPG screenshot.") from exc
    name = f"up_{uuid.uuid4().hex[:12]}.png"
    clean.save(folder / name, optimize=True)
    return {"name": name, "width": clean.width, "height": clean.height}


class ExplainRequest(BaseModel):
    index: int = Field(ge=0, le=50)
    task: Task


@router.post("/jobs/{job_id}/explain")
def explain(job_id: str, body: ExplainRequest, request: Request):
    """How the program works and likely viva questions, so the student can explain their own report."""
    job_dir(job_id)
    need_user(request)
    task = body.task
    files = [f for f in task.files if f.code.strip()][:10]
    if not files:
        raise HTTPException(422, "There's no code to explain.")
    cache = ExplainCache()
    about = f"Task: {task.title}\n{task.problem[:1500]}"
    key = ExplainCache.key(task.language, files, about)
    found = cache.get(key)
    if found is not None:
        return found
    guard(request, "explain")
    prompt = f"Language: {task.language}\n{about}\n\n" + "\n\n".join(
        f"File {f.name}:\n{f.code}" for f in files)
    try:
        result = get_provider().explain(prompt[:30_000])
    except AIError as exc:
        raise HTTPException(503, str(exc)) from exc
    cache.put(key, result)
    return result


# ── the finished report ────────────────────────────────────────────

@router.post("/jobs/{job_id}/render")
def render(job_id: str, body: RenderRequest, request: Request):
    folder = job_dir(job_id)
    guard(request, "renders")
    if len(body.draft.tasks) > 50 or sum(len(t.images) + len(t.files) for t in body.draft.tasks) > 300:
        raise HTTPException(413, "That report is too long to make into a file.")
    if body.template not in TEMPLATES:
        body.template = "cu-cse"
    result = render_report(folder, body)
    values = {f.label.strip().lower(): f.value.strip() for f in body.fields}
    if not is_owner(request):
        services.activity.record("render", job_id, ip=client_ip(request), name=values.get("student name", ""),
                        uid=values.get("uid", ""), subject=values.get("subject name", ""), title=body.draft.title,
                        template=body.template, pdf=body.pdf, warnings=result["warnings"],
                        tasks=task_summary([t.model_dump() for t in body.draft.tasks]))
    return result


@router.get("/jobs/{job_id}/files/{name}")
def get_file(job_id: str, name: str):
    return _send(job_file(job_id, name))


@router.get("/jobs/{job_id}/files/{render_id}/{name}")
def get_render_file(job_id: str, render_id: str, name: str):
    return _send(job_file(job_id, name, render_id), download=name.endswith((".docx", ".pdf")))


def _send(path: Path | None, download: bool = False):
    if path is None:
        raise HTTPException(404, "File not found. It may have expired.")
    headers = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
               "X-Robots-Tag": "noindex"}
    if download:
        return FileResponse(path, filename=path.name, headers=headers)
    return FileResponse(path, headers=headers)


@router.delete("/jobs/{job_id}")
def delete_job(job_id: str, request: Request):
    """Delete a report from the server: its files, and its rows in the activity log."""
    if not JOB_ID.match(job_id or ""):
        raise HTTPException(404, "Unknown report.")
    guard(request, "deletes")
    jobs.cancel(job_id)
    services.forget_jobs([job_id])
    return {"ok": True}


# ── what students tell us ──────────────────────────────────────────

class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    reasons: list[Annotated[str, Field(max_length=60)]] = Field(default_factory=list, max_length=8)
    comment: str = Field(default="", max_length=1000)


@router.post("/jobs/{job_id}/feedback")
def feedback(job_id: str, body: FeedbackRequest, request: Request):
    # The report's files may have expired by now; the vote still counts.
    if not JOB_ID.match(job_id or ""):
        raise HTTPException(404, "Unknown report.")
    guard(request, "feedback")
    if not is_owner(request):
        services.activity.record("feedback", job_id, ip=client_ip(request), rating=body.rating, reasons=body.reasons,
                        comment=body.comment.strip())
    return {"ok": True}


class ContentReport(BaseModel):
    reason: Literal["offensive", "unsafe", "wrong", "copyright", "other"]
    comment: str = Field(default="", max_length=1000)
    task: int | None = Field(default=None, ge=0, le=50)


@router.post("/jobs/{job_id}/report")
def report_content(job_id: str, body: ContentReport, request: Request):
    """Flag AI-written content (offensive, harmful, wrong). Shown to the site owner in /admin."""
    if not JOB_ID.match(job_id or ""):
        raise HTTPException(404, "Unknown report.")
    guard(request, "feedback")
    services.activity.record("report", job_id, ip=client_ip(request), reason=body.reason, comment=body.comment.strip(),
                    task=body.task)
    return {"ok": True}
