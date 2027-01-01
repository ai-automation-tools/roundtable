r"""The browser extension, loaded unpacked into a real Chromium.

Covers what a Python test can't: the panel boots, and its Quick access view
(the app's ``/panel`` page) signs in and works: chats, a launch, personas,
arenas and settings, all against the real server. Writes there rest on how the
browser treats the app's ``SameSite`` cookies inside an extension page, so it
has to be a browser that says so. Only the CLI checks and the window spawn are
stubbed; both config files are temporary.

The panel is opened as a tab rather than as a side panel (Playwright can't open
one); it is the same document at the same origin. Chromium only: Firefox's
build is not covered here.

**Playwright is optional**, as in ``test_orchestrate_browser.py``: this suite
skips cleanly without it, and CI installs it on Windows.

    .\.venv\Scripts\python.exe tests\test_extension_browser.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))


def _skip_reason() -> str | None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "playwright not installed (pip install -r requirements-dev.txt)"
    with sync_playwright() as p:
        if not Path(p.chromium.executable_path).exists():
            return "playwright's Chromium not installed (python -m playwright install chromium)"
    return None


_SKIP = _skip_reason()

if __name__ != "__main__" and _SKIP:
    import pytest

    pytest.skip(_SKIP, allow_module_level=True)

_ENV = ("AGENT_CHAT_BASIC_AUTH_PASSWORD", "AGENT_CHAT_BASIC_AUTH_USER", "AGENT_CHAT_EXTENSION_IDS",
        "AGENT_CHAT_FRAME_ANCESTORS", "AGENT_CHAT_ALLOWED_HOSTS", "AGENT_CHAT_PUBLIC_READONLY",
        "AGENT_CHAT_DELIVERY_CONFIG", "AGENT_CHAT_CLI_CONFIG")
PASSWORD = "browser-test-only"


@contextmanager
def _server(tmp: str) -> Iterator[str]:
    """The real app on a free port, password on, its own DB, the repo's .env unread."""
    import importlib

    import uvicorn

    saved = {k: os.environ.pop(k, None) for k in _ENV}
    os.environ["AGENT_CHAT_BASIC_AUTH_PASSWORD"] = PASSWORD
    os.environ["AGENT_CHAT_DELIVERY_CONFIG"] = str(Path(tmp) / "delivery.json")
    os.environ["AGENT_CHAT_CLI_CONFIG"] = str(Path(tmp) / "clis.json")
    (Path(tmp) / "clis.json").write_text('{"available": ["claude-code", "codex"]}', encoding="utf-8")
    import web.security as security

    env_file, security._ENV_FILE = security._ENV_FILE, Path(tmp) / "no.env"
    import web_ui

    importlib.reload(web_ui)
    web_ui.set_db_path(str(Path(tmp) / "chat.db"))
    web_ui.db_init()
    server = uvicorn.Server(uvicorn.Config(web_ui.app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.time() + 20
        while not server.started:
            assert time.time() < deadline, "the web UI did not start"
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)
        security._ENV_FILE = env_file
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        importlib.reload(web_ui)


def _app_frame(panel: Any, path: str) -> Any:
    """The Quick access view's frame, once it is on *path*."""
    deadline = time.time() + 10
    while time.time() < deadline:
        for frame in panel.frames:
            if frame != panel.main_frame and path in frame.url.split("?")[0]:
                frame.wait_for_load_state()
                return frame
        panel.wait_for_timeout(50)
    raise AssertionError(f"no frame on {path}: {[f.url for f in panel.frames]}")


def _seed() -> tuple[int, int]:
    """One finished conversation with a message, one arena with a pending draft."""
    from orchestrator import personas, seeding
    from web import db

    personas.create_persona(name="Test Critic", body="You doubt everything.", group="Tests")
    cid = seeding.seed_conversation(
        db_path=db.DB_PATH, topic="Is the seeded topic real?", participants=["codex", "claude-code"],
        mode="turns", max_turns=2, first="codex").conversation_id
    aid = db.bg_create_arena(
        url="https://example.com/t/1", site="reddit", title="A captured thread",
        thread=[{"id": "t1", "author": "op", "text": "Prove me wrong."}])["id"]
    now = "2027-01-01T00:00:00+00:00"
    with db._connect() as conn:
        conn.execute("INSERT INTO messages (conversation_id, sender, content, signal, created_at) "
                     "VALUES (?, 'codex', 'It is **bold** <img src=x>', NULL, ?)", (cid, now))
        conn.execute("INSERT INTO battleground_drafts (arena_id, agent_id, content, status, "
                     "created_at, updated_at) VALUES (?, 'codex', 'A drafted reply', 'pending', ?, ?)",
                     (aid, now, now))
        conn.commit()
    return cid, aid


@contextmanager
def _no_clis() -> Iterator[list[dict]]:
    """Launches pass their CLI checks and open no window; yields what would spawn."""
    from types import SimpleNamespace

    from web.api import orchestrate

    spawned: list[dict] = []
    stubs = {
        "_add_seat_module": lambda: SimpleNamespace(
            add_seat=lambda *a: None, materialize=lambda *a, **k: None),
        "orch_preflight": SimpleNamespace(
            run_preflight=lambda seats: [SimpleNamespace(ok=True, cli=s) for s in seats],
            SUPPORTED_CLIS=orchestrate.orch_preflight.SUPPORTED_CLIS),
        "_maybe_spawn": lambda **kw: spawned.append(kw) or {"status": "launched"},
    }
    saved = {k: getattr(orchestrate, k) for k in stubs}
    try:
        for k, v in stubs.items():
            setattr(orchestrate, k, v)
        yield spawned
    finally:
        for k, v in saved.items():
            setattr(orchestrate, k, v)


def test_quick_access_panel() -> None:
    from playwright.sync_api import expect, sync_playwright

    ext = str(_ROOT / "extension")
    shots = os.environ.get("EXT_SHOTS")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, _server(tmp) as base, \
            _no_clis() as spawned, sync_playwright() as p:
        from web import db

        cid, aid = _seed()
        ctx = p.chromium.launch_persistent_context(
            str(Path(tmp) / "profile"), channel="chromium", headless=True,
            viewport={"width": 360, "height": 760},
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"])
        try:
            ctx.set_default_timeout(10_000)
            expect.set_options(timeout=10_000)
            worker = ctx.service_workers[0] if ctx.service_workers else \
                ctx.wait_for_event("serviceworker")
            ext_id = worker.url.split("/")[2]
            assert worker.evaluate("chrome.runtime.getManifest().name") == "Roundtable"

            panel = ctx.new_page()
            errors: list[str] = []
            panel.on("pageerror", lambda e: errors.append(str(e)))
            panel.goto(f"chrome-extension://{ext_id}/src/panel/panel.html")
            panel.evaluate("u => chrome.storage.local.set({settings: {bridgeUrl: u}})", base)
            panel.reload()

            # It opens on Quick access. An id the server doesn't know gets
            # words, not a blank frame.
            panel.wait_for_selector("#app-problem:not(.hidden)")
            assert ext_id in panel.inner_text("#app-msg")

            # Named in AGENT_CHAT_EXTENSION_IDS, no restart: sign in, and the
            # sidebar page (not the full app) is what it lands on.
            os.environ["AGENT_CHAT_EXTENSION_IDS"] = ext_id
            panel.click("#app-retry")
            login = _app_frame(panel, "/login")
            login.fill("input[name=username]", "admin")
            login.fill("input[name=password]", PASSWORD)
            login.click("button[type=submit]")
            app = _app_frame(panel, "/panel")
            assert app.locator(".siderail, .topbar").count() == 0

            def tab(name: str) -> None:
                app.click(f".tabs a[data-tab={name}]")
                app.wait_for_selector(f".tabs a[data-tab={name}][aria-current]")

            def saves(click: Any, path: str) -> None:
                with panel.expect_response(
                        lambda r: r.request.method == "POST" and r.url.endswith(path)) as got:
                    click()
                assert got.value.ok, got.value.text()

            def check(name: str) -> None:
                over = app.evaluate("document.documentElement.scrollWidth - innerWidth")
                assert over <= 0, f"{name} overflows the panel by {over}px"
                if shots:
                    panel.screenshot(path=f"{shots}/{name}.png")

            # Chats: the list, search, then a transcript over the live stream.
            row = app.locator(".list a", has_text="Is the seeded topic real?")
            expect(row).to_be_visible()
            app.fill("input[type=search]", "no such thing")
            expect(row).to_have_count(0)
            app.fill("input[type=search]", "seeded")
            check("chats")
            row.click()
            expect(app.locator(".msg .body strong")).to_have_text("bold")
            assert app.locator(".body img").count() == 0, "raw HTML in a message was rendered"
            expect(app.locator("p[role=status]").first).to_contain_text("Live")
            check("chat")
            # Stop asks once more before it acts, and the stream reports the end.
            app.click("button:text-is('Stop')")
            assert db.conversation_status(cid) == "active"
            app.click("button:text('Really stop?')")
            expect(app.locator("main p[role=status]")).to_contain_text("finished")
            assert db.conversation_status(cid) == "complete"

            # Personas: create, edit, and the launch form has it at once.
            tab("personas")
            check("personas")
            app.click("a:text('+ New')")
            app.get_by_label("Name").fill("Panel Pal")
            app.get_by_label("Group").fill("Tests")
            app.get_by_label("Character card").fill("You are helpful.")
            app.click("button:text-is('Create')")
            expect(app.locator("h2")).to_have_text("Panel Pal")
            app.get_by_label("Character card").fill("You are very helpful.")
            saves(lambda: app.click("button:text-is('Save')"), "/api/personas/panel-pal")
            assert app.evaluate("() => fetch('/api/personas/panel-pal').then(r => r.json()).then(j => j.body)"
                                ).strip() == "You are very helpful."
            check("persona")

            # Arenas: read and judge a draft. The bridge has no token here, so
            # this is the page's own sign-in at work.
            tab("arenas")
            app.locator(".list a", has_text="A captured thread").click()
            expect(app.locator(".card")).to_contain_text("A drafted reply")
            check("arena")
            app.fill("input[aria-label='What to change']", "Shorter")
            app.click("button:text-is('Send back')")
            expect(app.locator(".card")).to_contain_text("Your note: Shorter")
            assert db.bg_get_arena(aid)["drafts"][0]["status"] == "rejected"

            # Settings: real saves, to temporary files.
            tab("settings")
            app.wait_for_selector(".card >> nth=2")
            check("settings")
            notify, deliver = app.locator(".card").nth(1), app.locator(".card").nth(2)
            notify.get_by_label("Topic").fill("panel-test")
            notify.get_by_label("Send notifications").check()
            saves(notify.get_by_text("Save", exact=True).click, "/api/notifications")
            deliver.get_by_label("Folder", exact=True).fill(str(Path(tmp) / "out"))
            saves(deliver.get_by_text("Save", exact=True).click, "/api/settings/delivery")
            sinks = app.evaluate("() => fetch('/api/settings/delivery').then(r => r.json())")
            assert sinks["folder"]["path"] == str(Path(tmp) / "out")
            assert not sinks["command"]["configured"], "an untouched command sink was written"

            # "Start a conversation about this page" fills the form, launches nothing.
            site = ctx.new_page()
            site.goto(f"{base}/login?q=a%26b")
            title = site.title()
            panel.wait_for_function("!document.getElementById('discuss').disabled")
            panel.evaluate("document.getElementById('discuss').click()")
            deadline = time.time() + 10
            while "topic=" not in (app := _app_frame(panel, "/panel")).url and time.time() < deadline:
                panel.wait_for_timeout(50)
            topic = app.get_by_label("Topic")
            expect(topic).to_have_value(f"{title} — {site.url}")
            assert len(db.list_conversations()) == 1 and not spawned

            panel.bring_to_front()

            # A podcast with everyone on one tool: the host takes the first
            # seat, the guest the second. A look at another tab keeps the form.
            app.get_by_label("Format").select_option("podcast")
            app.get_by_label("Host tool").select_option("codex")
            app.get_by_label("Remove this seat").last.click()
            app.get_by_label("Tool", exact=True).select_option("codex")
            app.get_by_label("Persona", exact=True).select_option("panel-pal")
            tab("chats")
            tab("new")
            expect(app.get_by_label("Persona", exact=True)).to_have_value("panel-pal")
            check("new")
            app.click("button:text('Start conversation')")
            app.wait_for_url("**/panel**#chats/*")
            run = db.list_conversations()[0]
            assert run["topic"] == f"{title} — {site.url}" and run["conv_type"] == "podcast"
            assert run["participants"] == ["codex", "codex-2"], run["participants"]
            assert "You are very helpful." in run["participant_personas"]
            assert len(spawned) == 1 and spawned[0]["skip_permissions"] is False

            # A debate with defaults, and a refusal shown in the form.
            tab("new")
            app.get_by_label("Topic").fill("Second run")
            app.click("button:text('Start conversation')")
            expect(app.locator("[role=alert]")).to_contain_text("codex")  # busy in the podcast
            assert len(spawned) == 1

            # The panel reopens on the view it was left on.
            panel.click("#view-page")
            panel.reload()
            panel.wait_for_selector("#capture")
            assert not panel.is_visible("#app-frame")
            if shots:
                panel.screenshot(path=f"{shots}/page.png")
            assert not errors, errors
        finally:
            ctx.close()


def _main() -> int:
    if _SKIP:
        print(f"SKIP {Path(__file__).name}: {_SKIP}")
        return 0
    test_quick_access_panel()
    print("OK   test_quick_access_panel")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
