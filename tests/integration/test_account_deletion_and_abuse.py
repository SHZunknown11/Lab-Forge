"""Deleting an account, the app reviewers' sign-in, and the ways around paying for a report or
overloading the server that used to work.

The model and the programs are stubbed (fixtures from test_accounts), so no JDK or AI key is needed.
"""
import io
import json
import threading
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from core.accounts import GONE_DAYS, AccountError, Accounts
from core.ingestion.extract import UnsupportedFile, condense, extract_text
from core.limits import MemoryLimiter
from tests.integration.test_accounts import ADMIN, app, draft_of, sign_in, task, until, write  # noqa: F401

EMAIL = "24bcs10001@cuchd.in"
OTHER_SHEET = "Experiment 9. Aim: write a completely different Java program that sorts an array of integers."
CONFIRM = {"confirm": "delete my account"}


def left(client):
    return client.get("/api/me").json()["credits"]["left"]


def post(client, files=None, **data):
    res = client.post("/api/drafts", data=data, files=files)
    return res, [json.loads(x) for x in res.text.splitlines() if x.strip()] if res.status_code == 200 else []


# ── deleting an account ────────────────────────────────────────────

def test_deleting_the_account_removes_everything(app, tmp_path, monkeypatch):  # noqa: F811
    from core.activity import ActivityLog
    from core.pipeline.orchestrator import job_path

    monkeypatch.setattr(app.services, "activity", ActivityLog(db_url="", path=tmp_path / "log.jsonl"))
    client = sign_in(app)
    app.outcome["events"] = [{"type": "done", "draft": draft_of(task("failed")), "cached": False}]
    job = write(client)[1][0]["job"]
    again = post(client, from_job=job)[1][0]["job"]  # a free rewrite belongs to the account too
    store = app.accounts
    assert until(lambda: len(store.flags()) == 2)
    with store._db() as conn:
        user_id = conn.execute("SELECT id FROM lf_users").fetchone()[0]
    store.add_order("order_1", user_id, {"id": "p10", "price": 10, "reports": 10})

    assert client.post("/api/account/delete", json={}).status_code == 422  # not by accident
    assert TestClient(app.app).post("/api/account/delete", json=CONFIRM).status_code == 401
    res = client.post("/api/account/delete", json=CONFIRM)
    assert res.status_code == 200 and "lf_session" in res.headers["set-cookie"]

    assert client.get("/api/me").json() == {"user": None}
    assert job_path(job) is None and job_path(again) is None
    with store._db() as conn:
        for table in ("lf_users", "lf_sessions", "lf_credits", "lf_flags", "lf_ad_tickets", "lf_running", "lf_codes"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
        assert conn.execute("SELECT user_id, amount FROM lf_orders").fetchone() == ("", 1000)  # kept, nobody's
        assert EMAIL not in str(conn.execute("SELECT * FROM lf_gone").fetchall())
    assert until(lambda: app.services.activity.rows() == [])
    # A payment that lands after the account is gone is recorded without bringing the student back.
    assert store.complete_order("order_1", "pay_1") is True
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM lf_credits").fetchone()[0] == 0


def test_deleting_does_not_hand_out_more_free_reports(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LABFORGE_AD_REWARDS_PER_DAY", "1")
    monkeypatch.setenv("LABFORGE_AD_MIN_SECONDS", "0")
    friend = sign_in(app, "24bcs10009@cuchd.in")
    code = friend.get("/api/me").json()["referral"]["code"]
    client = sign_in(app)
    write(client)
    write(client)
    client.post("/api/ads/claim", json={"ticket": client.post("/api/ads/ticket").json()["ticket"]})
    assert left(client) == 2
    client.post("/api/account/delete", json=CONFIRM)

    back = TestClient(app.app)
    back.post("/api/auth/code", json={"email": EMAIL})
    me = back.post("/api/auth/verify", json={"email": EMAIL, "code": app.sent[EMAIL], "ref": code}).json()
    assert me["credits"]["free"] == 1 and me["credits"]["extra"] == 0  # no reset, no second welcome
    assert me["ads"]["left"] == 0


def test_what_was_used_is_forgotten_in_time():
    store = Accounts()
    user, _ = store.verify_code(EMAIL, store.start_code(EMAIL))
    store.spend(user["id"], "a" * 32)
    store.delete_account(user["id"])
    with store._db() as conn:
        conn.execute("UPDATE lf_gone SET ts = %s", (time.time() - (GONE_DAYS + 1) * 86400,))
    store.purge()
    with store._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM lf_gone").fetchone()[0] == 0
    user, _ = store.verify_code(EMAIL, store.start_code(EMAIL))
    assert user["new"] and store.credits(user["id"])["left"] == 3


def test_a_report_still_being_written_leaves_nothing_behind(app, monkeypatch):  # noqa: F811
    from apps.api.routes import reports

    gate = threading.Event()

    def slow(*_a, **_k):
        yield {"type": "draft", "draft": draft_of(task("not_run"))}
        gate.wait(10)
        yield {"type": "done", "draft": draft_of(task("failed")), "cached": False}

    monkeypatch.setattr(reports, "build_draft", slow)
    client = sign_in(app)
    writer = threading.Thread(target=write, args=(client,))
    writer.start()
    live = app.jobs._jobs
    assert until(lambda: any(not j.done and len(j.events) >= 2 for j in live.values()))
    client.post("/api/account/delete", json=CONFIRM)
    gate.set()
    writer.join(10)
    with app.accounts._db() as conn:
        for table in ("lf_credits", "lf_flags", "lf_running"):
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table


def test_the_owner_can_delete_an_account_on_request(app):  # noqa: F811
    client = sign_in(app)
    assert client.post("/api/admin/delete-account", json={"email": EMAIL}).status_code == 404
    assert client.post("/api/admin/delete-account", headers=ADMIN, json={"email": EMAIL}).json() == {"ok": True}
    assert client.get("/api/me").json() == {"user": None}
    assert client.post("/api/admin/delete-account", headers=ADMIN, json={"email": EMAIL}).status_code == 404


# ── the app store's reviewers ──────────────────────────────────────

def test_reviewer_sign_in_is_off_by_default(app):  # noqa: F811
    res = TestClient(app.app).post("/api/auth/code", json={"email": "review@example.com"})
    assert res.status_code == 422


@pytest.mark.parametrize("email,code", [("review@example.com", ""), ("", "482915"), ("review@example.com", "1234"),
                                        ("review@example.com", "000000"), ("not-an-address", "482915")])
def test_a_weak_or_half_set_reviewer_sign_in_stays_off(app, monkeypatch, email, code):  # noqa: F811
    monkeypatch.setenv("LABFORGE_REVIEW_EMAIL", email)
    monkeypatch.setenv("LABFORGE_REVIEW_CODE", code)
    assert TestClient(app.app).post("/api/auth/code", json={"email": "review@example.com"}).status_code == 422


def test_reviewer_signs_in_with_the_fixed_code(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LABFORGE_REVIEW_EMAIL", "Review@example.com")
    monkeypatch.setenv("LABFORGE_REVIEW_CODE", "482915")
    monkeypatch.setattr(app.mailer, "ready", lambda: False)
    client = TestClient(app.app)
    assert client.post("/api/auth/code", json={"email": "review@example.com"}).status_code == 200
    assert app.sent == {}  # nothing is emailed
    for _ in range(5):
        assert client.post("/api/auth/verify", json={"email": "review@example.com", "code": "111111"}).status_code == 400
    locked = client.post("/api/auth/verify", json={"email": "review@example.com", "code": "482915"})
    assert locked.status_code == 400  # wrong tries lock this address like any other
    app.accounts.drop_code("review@example.com")
    client.post("/api/auth/code", json={"email": "review@example.com"})
    assert client.post("/api/auth/verify", json={"email": "review@example.com", "code": "482915"}).status_code == 200
    # It opens one ordinary account: no other address gets the fixed code.
    student = TestClient(app.app)
    monkeypatch.setattr(app.mailer, "ready", lambda: True)
    student.post("/api/auth/code", json={"email": EMAIL})
    if app.sent[EMAIL] != "482915":
        assert student.post("/api/auth/verify", json={"email": EMAIL, "code": "482915"}).status_code == 400


# ── paying for reports ─────────────────────────────────────────────

def test_one_inbox_is_one_account():
    assert {Accounts.check_email(f"24bcs10001+{i}@cuchd.in") for i in range(3)} == {EMAIL}


def test_a_rewrite_cannot_carry_a_new_sheet(app):  # noqa: F811
    client = sign_in(app)
    job = write(client)[1][0]["job"]
    res, _ = post(client, from_job=job, files={"file": ("new.txt", OTHER_SHEET.encode())})
    assert res.status_code == 422
    assert post(client, from_job=job, text=OTHER_SHEET)[0].status_code == 422
    res, events = post(client, from_job=job)  # the same sheet again is still free, and so is the one after
    assert res.status_code == 200 and left(client) == 2
    assert post(client, from_job=events[0]["job"])[0].status_code == 200 and left(client) == 2


def test_a_refunded_report_is_not_a_free_rewrite(app):  # noqa: F811
    client = sign_in(app)
    app.outcome["events"] = [{"type": "error", "message": "The AI service is busy."}]
    job = write(client)[1][0]["job"]
    assert until(lambda: left(client) == 3)
    app.outcome["events"] = [{"type": "done", "draft": draft_of(task()), "cached": False}]
    assert post(client, from_job=job)[0].status_code == 200
    assert left(client) == 2


@pytest.mark.parametrize("first,expected", [({"type": "draft", "draft": draft_of(task("not_run"))}, 2),
                                            ({"type": "stage", "stage": "write", "text": "Writing"}, 3)])
def test_stopping_gives_the_credit_back_only_before_the_report_arrives(app, monkeypatch, first, expected):  # noqa: F811
    from apps.api.routes import reports

    gate = threading.Event()

    def slow(*_a, **_k):
        yield first
        gate.wait(10)
        yield {"type": "task", "index": 0, "title": "Easy", "status": "passed", "note": ""}
        yield {"type": "done", "draft": draft_of(task()), "cached": False}

    monkeypatch.setattr(reports, "build_draft", slow)
    client = sign_in(app)
    writer = threading.Thread(target=write, args=(client,))
    writer.start()
    live = app.jobs._jobs
    assert until(lambda: any(not j.done and len(j.events) >= 2 for j in live.values()))
    job = next(k for k, j in live.items() if not j.done)
    client.post(f"/api/jobs/{job}/cancel")
    gate.set()
    writer.join(10)
    with app.accounts._db() as conn:
        assert until(lambda: conn.execute("SELECT COUNT(*) FROM lf_running").fetchone()[0] == 0)
    assert left(client) == expected
    assert app.accounts.flags() == []  # stopping isn't a fault for the owner to look at


def test_a_report_lost_in_a_restart_is_refunded():
    store = Accounts()
    user, _ = store.verify_code(EMAIL, store.start_code(EMAIL))
    store.spend(user["id"], "a" * 32, 2)
    store.spend(user["id"], "b" * 32)
    store.settled("b" * 32)
    store.purge()
    assert store.credits(user["id"])["left"] == 0  # still being written
    with store._db() as conn:
        conn.execute("UPDATE lf_running SET ts = ts - 7200")
    store.purge()
    store.purge()
    assert store.credits(user["id"])["left"] == 2


def test_packs_are_not_mentioned_inside_the_android_app(app, monkeypatch):  # noqa: F811
    for name, value in (("RAZORPAY_KEY_ID", "rzp_test_x"), ("RAZORPAY_KEY_SECRET", "s"), ("LABFORGE_PACKS", "10:10")):
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("LABFORGE_FREE_REPORTS", "0")
    client = sign_in(app)
    assert "buy a pack" in write(client)[0].json()["detail"]
    client.headers["X-LabForge-App"] = "android"
    assert "pack" not in write(client)[0].json()["detail"]


# ── overloading the server ─────────────────────────────────────────

def packed(entries: dict[str, str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, body in entries.items():
            zf.writestr(name, body)
    return out.getvalue()


@pytest.mark.parametrize("name,entry", [("a.pptx", "ppt/slides/slide1.xml"), ("a.docx", "word/document.xml")])
def test_files_that_unpack_to_something_huge_are_refused(name, entry):
    bomb = packed({entry: "A" * 80_000_000})
    assert len(bomb) < 200_000
    with pytest.raises(UnsupportedFile, match="too large"):
        extract_text(bomb, name)
    with pytest.raises(UnsupportedFile):  # and not inside a project archive either
        extract_text(packed({name: bomb.decode("latin-1")}), "project.zip")


def test_locked_archives_are_refused_politely():
    raw = bytearray(packed({"a.py": "print(1)\n" * 20}))
    raw[6] |= 1
    raw[raw.find(b"PK\x01\x02") + 8] |= 1
    with pytest.raises(UnsupportedFile):
        extract_text(bytes(raw), "a.zip")


@pytest.mark.parametrize("unit", ["![", "[", "[image", "[a](http://", "![](", "data:a", "<script>", "<script", "<", "<a:p>",
                                  "</script><script>", "\n[image1", " ", "\n", "code\n", "references\n"])
def test_reading_a_sheet_takes_time_in_proportion_to_its_length(unit):
    text = unit * (2_000_000 // len(unit))
    started = time.perf_counter()
    condense(extract_text(text.encode(), "a.html"))
    condense(text)
    assert time.perf_counter() - started < 8  # this took minutes, and held up every visitor


def test_html_and_links_still_read_the_same():
    page = ("<html><HEADER class='x'>menu</header><p>Aim: add</p><script>if (a < b) {}</script>"
            "<p>Two <b>numbers</b></p><nav>never closed")
    assert extract_text(page.encode(), "a.html").split("\n") == ["Aim: add", "Two numbers", "never closed"]
    md = ("See [the docs](https://x.y/z) and ![a chart](data:image/png;base64,AAAA) or ![](http://x/y.png)\n"
          "[image1]: <data:image/png;base64,AAAA>\n[image 1][image1] Aim: add")
    assert condense(md).split("\n") == ["See the docs and  or", "", " Aim: add"]
    deck = packed({"ppt/slides/slide1.xml": "<a:p><a:t>Aim: </a:t><a:t>sort a list</a:t></a:p><a:p></a:p>"
                                            "<a:p><a:t>Use &lt;vector&gt;</a:t></a:p>"})
    assert extract_text(deck, "a.pptx") == "Aim: sort a list\nUse <vector>"


def test_requests_that_are_too_big_are_refused(app):  # noqa: F811
    client = TestClient(app.app)
    big = client.post("/api/auth/code", content=b"x" * 5_000_000, headers={"Content-Type": "application/json"})
    assert big.status_code == 413 and big.headers["x-frame-options"] == "DENY"

    def stream():  # no Content-Length to go by
        for _ in range(60):
            yield b"x" * 100_000

    assert client.post("/api/auth/code", content=stream(), headers={"Content-Type": "application/json"}).status_code == 413
    assert client.post("/api/auth/code", json={"email": "x" * 1000}).status_code == 422  # ordinary requests pass


def test_the_limiter_forgets_old_visitors():
    limiter = MemoryLimiter()
    for i in range(100):
        limiter.remaining(f"c:{i}", "ai", 5, 10)
        limiter.hit(f"c:{i}", "ai", 5, 10, consume=False)
    assert not limiter._hits  # looking isn't remembered
    limiter.hit("c:old", "ai", 5, 10)
    limiter._hits[("c:old", "ai")][0] -= 90_000
    limiter.hit("c:new", "ai", 5, 10)
    limiter.purge()
    assert list(limiter._hits) == [("c:new", "ai")]


def test_one_students_text_cannot_change_the_explanation_others_get():
    from core.ai.provider import ExplainCache
    from core.schemas import CodeFile

    files = [CodeFile(name="a.py", code="print(1)")]
    assert ExplainCache.key("python", files, "Task: Add") != ExplainCache.key("python", files, "Task: say something rude")


def test_old_rows_leave_the_activity_file(tmp_path):
    from core.activity import ActivityLog

    log = ActivityLog(db_url="", path=tmp_path / "a.jsonl", keep_days=14)
    log.record("draft", "new")
    log.flush()
    with log.path.open("a", encoding="utf-8") as fh:
        fh.write('{"ts": "2020-01-01T00:00:00+00:00", "kind": "draft", "job": "old"}\nnot json\n')
    log.purge()
    assert [json.loads(x)["job"] for x in log.path.read_text(encoding="utf-8").splitlines()] == ["new"]


def test_blocked_students_cannot_use_deletion_to_come_back(app):  # noqa: F811
    client = sign_in(app)
    app.accounts.set_blocked(EMAIL, True)
    assert client.post("/api/account/delete", json=CONFIRM).status_code == 401
    with pytest.raises(AccountError):
        app.accounts.verify_code(EMAIL, "000000")
