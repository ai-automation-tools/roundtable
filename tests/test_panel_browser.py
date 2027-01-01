r"""The sidebar page, ``/panel``, in a real Chromium at 360px.

What the browser extension shows as its Quick access view: it signs in and
works (chats, a launch, personas, arenas and settings), all against the real
server. Only the CLI checks and the window spawn are stubbed; both config files
are temporary. The page inside the extension itself is tested in the
extension's own repo.

**Playwright is optional**, as in ``test_orchestrate_browser.py``: this suite
skips cleanly without it, and CI installs it on Windows.

    .\.venv\Scripts\python.exe tests\test_panel_browser.py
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
from urllib.parse import urlencode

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


def test_every_tab_works_in_a_sidebar() -> None:
    from playwright.sync_api import expect, sync_playwright

    shots = os.environ.get("PANEL_SHOTS")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, _server(tmp) as base, \
            _no_clis() as spawned, sync_playwright() as p:
        from web import db

        cid, aid = _seed()
        browser = p.chromium.launch()
        try:
            expect.set_options(timeout=10_000)
            app = browser.new_page(viewport={"width": 360, "height": 760})
            app.set_default_timeout(10_000)
            errors: list[str] = []
            app.on("pageerror", lambda e: errors.append(str(e)))

            # Sign-in lands on the sidebar page, without the app's chrome.
            app.goto(f"{base}/panel?embed=1")
            app.fill("input[name=username]", "admin")
            app.fill("input[name=password]", PASSWORD)
            app.click("button[type=submit]")
            app.wait_for_url("**/panel**")
            assert app.locator(".siderail, .topbar").count() == 0

            def tab(name: str) -> None:
                app.click(f".tabs a[data-tab={name}]")
                app.wait_for_selector(f".tabs a[data-tab={name}][aria-current]")

            def saves(click: Any, path: str) -> None:
                with app.expect_response(
                        lambda r: r.request.method == "POST" and r.url.endswith(path)) as got:
                    click()
                assert got.value.ok, got.value.text()

            def check(name: str) -> None:
                over = app.evaluate("document.documentElement.scrollWidth - innerWidth")
                assert over <= 0, f"{name} overflows by {over}px"
                if shots:
                    app.screenshot(path=f"{shots}/{name}.png")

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

            # The extension's "Start a conversation about this page" opens this
            # address: it fills the form and launches nothing.
            title = "A page & its title — https://example.com/?a=1&b=2"
            app.goto(f"{base}/panel?{urlencode({'embed': 1, 'topic': title})}")
            expect(app.get_by_label("Topic")).to_have_value(title)
            assert len(db.list_conversations()) == 1 and not spawned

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
            assert run["topic"] == title and run["conv_type"] == "podcast"
            assert run["participants"] == ["codex", "codex-2"], run["participants"]
            assert "You are very helpful." in run["participant_personas"]
            assert len(spawned) == 1 and spawned[0]["skip_permissions"] is False

            # A debate with defaults, and a refusal shown in the form.
            tab("new")
            app.get_by_label("Topic").fill("Second run")
            app.click("button:text('Start conversation')")
            expect(app.locator("[role=alert]")).to_contain_text("codex")  # busy in the podcast
            assert len(spawned) == 1

            assert not errors, errors
        finally:
            browser.close()


def _main() -> int:
    if _SKIP:
        print(f"SKIP {Path(__file__).name}: {_SKIP}")
        return 0
    test_every_tab_works_in_a_sidebar()
    print("OK   test_every_tab_works_in_a_sidebar")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
