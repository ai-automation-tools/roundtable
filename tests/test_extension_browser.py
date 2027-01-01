r"""The browser extension, loaded unpacked into a real Chromium.

Covers what a Python test can't: the panel boots, and its App view shows the
running web UI, signed in, able to write. That last part rests on how the
browser treats the app's ``SameSite`` cookies inside an extension page, so it
has to be a browser that says so.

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
        "AGENT_CHAT_FRAME_ANCESTORS", "AGENT_CHAT_ALLOWED_HOSTS", "AGENT_CHAT_PUBLIC_READONLY")
PASSWORD = "browser-test-only"


@contextmanager
def _server(tmp: str) -> Iterator[str]:
    """The real app on a free port, password on, its own DB, the repo's .env unread."""
    import importlib

    import uvicorn

    saved = {k: os.environ.pop(k, None) for k in _ENV}
    os.environ["AGENT_CHAT_BASIC_AUTH_PASSWORD"] = PASSWORD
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
    """The App view's frame, once it is on *path*."""
    deadline = time.time() + 10
    while time.time() < deadline:
        for frame in panel.frames:
            if frame != panel.main_frame and path in frame.url:
                frame.wait_for_load_state()
                return frame
        panel.wait_for_timeout(50)
    raise AssertionError(f"no frame on {path}: {[f.url for f in panel.frames]}")


def test_panel_runs_the_app() -> None:
    from playwright.sync_api import sync_playwright

    ext = str(_ROOT / "extension")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, _server(tmp) as base, \
            sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(Path(tmp) / "profile"), channel="chromium", headless=True,
            viewport={"width": 360, "height": 760},
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"])
        try:
            ctx.set_default_timeout(10_000)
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
            panel.wait_for_selector("#bridge-status:not(:text('…'))")

            # An id the server doesn't know: words, not a blank frame.
            panel.click("#view-app")
            panel.wait_for_selector("#app-problem:not(.hidden)")
            assert ext_id in panel.inner_text("#app-msg")

            # Named in AGENT_CHAT_EXTENSION_IDS, no restart: the app's own
            # sign-in, then its pages, inside the panel.
            os.environ["AGENT_CHAT_EXTENSION_IDS"] = ext_id
            panel.click("#app-retry")
            login = _app_frame(panel, "/login")
            login.fill("input[name=username]", "admin")
            login.fill("input[name=password]", PASSWORD)
            login.click("button[type=submit]")
            app = _app_frame(panel, "/conversations")
            assert app.locator("nav.siderail a[href='/settings']").count() == 1
            # The write-secret cookie is SameSite=Strict; 404 means the write
            # got past it and looked for the conversation.
            assert app.evaluate(
                "() => fetch('/api/conversations/999/stop', {method: 'POST'}).then(r => r.status)") == 404

            # Every page in the app's nav opens in the panel without spilling sideways.
            from web.render.common import _NAV_ITEMS
            for _key, _label, href, *_ in _NAV_ITEMS:
                # By clicking, as a user does: a DevTools navigation isn't the
                # app's own, so the browser withholds the session cookie.
                app.click(f"nav.siderail a[href='{href}']")
                app.wait_for_url(f"{base}{href}")
                assert app.locator("nav.siderail").count() == 1, f"{href} is not an app page"
                over = app.evaluate("document.documentElement.scrollWidth - innerWidth")
                assert over <= 0, f"{href} overflows the panel by {over}px"
                shots = os.environ.get("EXT_SHOTS")
                if shots:
                    panel.screenshot(path=f"{shots}/{_key}.png")

            # The app asks before it deletes; the browser must let the frame ask.
            asked: list[str] = []
            panel.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
            assert app.evaluate("confirm('sure?')") is False and asked == ["sure?"], asked

            # "Start a conversation about this page" fills the launch form only.
            site = ctx.new_page()
            site.goto(f"{base}/login?q=a%26b")
            title = site.title()
            panel.wait_for_function("!document.getElementById('discuss').disabled")
            panel.evaluate("document.getElementById('discuss').click()")
            form = _app_frame(panel, "/orchestrate")
            topic = form.locator("textarea[name=topic]")
            deadline = time.time() + 10
            while not topic.input_value() and time.time() < deadline:
                panel.wait_for_timeout(50)
            assert topic.input_value() == f"{title} — {site.url}"
            assert form.evaluate(
                "() => fetch('/api/conversations').then(r => r.json()).then(j => j.length)") == 0

            # The panel reopens on the view it was left on.
            panel.reload()
            panel.wait_for_selector("#app-view:not(.hidden)")
            _app_frame(panel, "/conversations")
            panel.click("#view-page")
            assert panel.is_visible("#capture") and not panel.is_visible("#app-frame")
            if os.environ.get("EXT_SHOTS"):
                panel.screenshot(path=f"{os.environ['EXT_SHOTS']}/page.png")
            assert not errors, errors
        finally:
            ctx.close()


def _main() -> int:
    if _SKIP:
        print(f"SKIP {Path(__file__).name}: {_SKIP}")
        return 0
    test_panel_runs_the_app()
    print("OK   test_panel_runs_the_app")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
