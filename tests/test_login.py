r"""The /login form that replaces the browser's Basic-auth dialog.

Runs under pytest *or* standalone with the project venv:

    .\.venv\Scripts\python.exe tests\test_login.py

Uses an isolated temp ``chat.db`` — never touches the real ``db/chat.db``.
"""

from __future__ import annotations

import base64
import os
import sys
import tempfile
from pathlib import Path

os.environ["AGENT_CHAT_SEATS_DIR"] = tempfile.mkdtemp(prefix="agentchat-seats-")

from starlette.applications import Starlette
from starlette.testclient import TestClient

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import web_ui  # noqa: E402
from web import security  # noqa: E402

LOCAL = "http://127.0.0.1:8765"
USER, PASSWORD = "mike", "correct horse"
_KEYS = ("AGENT_CHAT_BASIC_AUTH_PASSWORD", "AGENT_CHAT_BASIC_AUTH_USER",
         "AGENT_CHAT_PUBLIC_READONLY")


class _Env:
    """Set the auth env vars for one test, restore them after."""

    def __init__(self, **env: str) -> None:
        self.env, self.saved = env, {}

    def __enter__(self) -> None:
        self.saved = {k: os.environ.pop(k, None) for k in _KEYS}
        os.environ.update(self.env)
        # The operator's own .env may hold a password; this test sets its own.
        self.env_file, security._ENV_FILE = security._ENV_FILE, Path(tempfile.mkdtemp()) / ".env"

    def __exit__(self, *exc) -> None:
        security._ENV_FILE = self.env_file
        for k in _KEYS:
            os.environ.pop(k, None)
            if self.saved[k] is not None:
                os.environ[k] = self.saved[k]


def _client() -> TestClient:
    """The real routes behind the middleware stack the current env builds."""
    tmp = tempfile.mkdtemp(prefix="rt-login-")
    web_ui.set_db_path(str(Path(tmp) / "chat.db"))
    web_ui.db_init()
    app = Starlette(routes=web_ui.routes, middleware=security._build_middleware())
    return TestClient(app, base_url=LOCAL, follow_redirects=False)


def _login(c: TestClient, user: str = USER, pwd: str = PASSWORD, nxt: str = "/"):
    c.get("/login")  # hands out the write cookie, as a browser visit would
    return c.post("/login", data={"username": user, "password": pwd, "next": nxt},
                  headers={"Origin": LOCAL})


def test_a_page_redirects_to_the_form_and_the_form_signs_in():
    security.LOGIN_FAIL_DELAY = 0
    with _Env(AGENT_CHAT_BASIC_AUTH_PASSWORD=PASSWORD, AGENT_CHAT_BASIC_AUTH_USER=USER):
        c = _client()
        r = c.get("/conversations?x=1")
        assert r.status_code == 303
        assert r.headers["location"] == "/login?next=%2Fconversations%3Fx%3D1"
        page = c.get("/login?next=/conversations").text
        assert 'action="/login"' in page and 'autocomplete="current-password"' in page
        assert 'name="next" value="/conversations"' in page
        # The form's own assets load before anyone signs in.
        assert c.get("/favicon.svg").status_code == 200

        bad = _login(c, pwd="wrong")
        assert bad.status_code == 401 and "Wrong username or password" in bad.text
        assert security.SESSION_COOKIE not in c.cookies

        ok = _login(c, nxt="/conversations")
        assert ok.status_code == 303 and ok.headers["location"] == "/conversations"
        assert "httponly" in ok.headers["set-cookie"].lower()
        assert "samesite=lax" in ok.headers["set-cookie"].lower()
        assert c.get("/conversations").status_code == 200
        assert 'href="/logout"' in c.get("/conversations").text

        out = c.get("/logout")
        assert out.status_code == 303 and out.headers["location"] == "/login"
        assert c.get("/conversations").status_code == 303


def test_api_calls_get_401_and_only_scripts_get_a_challenge():
    with _Env(AGENT_CHAT_BASIC_AUTH_PASSWORD=PASSWORD, AGENT_CHAT_BASIC_AUTH_USER=USER):
        c = _client()
        script = c.get("/api/conversations")
        assert script.status_code == 401 and "www-authenticate" in script.headers
        # A page's own fetch must not pop the browser's dialog.
        page_fetch = c.get("/api/conversations", headers={"Sec-Fetch-Mode": "cors"})
        assert page_fetch.status_code == 401 and "www-authenticate" not in page_fetch.headers
        basic = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        assert c.get("/api/conversations",
                     headers={"Authorization": f"Basic {basic}"}).status_code == 200


def test_sessions_expire_and_die_with_a_password_change():
    token = security.make_session(USER, PASSWORD, now=1_000)
    assert security.session_valid(token, USER, PASSWORD, now=1_001)
    assert not security.session_valid(token, USER, PASSWORD,
                                      now=1_001 + security.SESSION_TTL)
    assert not security.session_valid(token, USER, "new password", now=1_001)
    assert not security.session_valid(token, "someone", PASSWORD, now=1_001)
    expires, _, mac = token.partition(".")
    forged = f"{int(expires) + 10**6}.{mac}"
    assert not security.session_valid(forged, USER, PASSWORD, now=1_001)
    for junk in (None, "", "abc", "1.2.3", f"{expires}."):
        assert not security.session_valid(junk, USER, PASSWORD, now=1_001)


def test_next_never_leaves_the_site():
    for target, want in (("/conversations?a=1", "/conversations?a=1"),
                         ("//evil.example", "/"), ("/\\evil.example", "/"),
                         ("https://evil.example", "/"), ("", "/"),
                         ("/login", "/"), ("/logout?x", "/")):
        assert security.safe_next(target) == want, target


def test_a_cross_site_login_post_is_refused():
    with _Env(AGENT_CHAT_BASIC_AUTH_PASSWORD=PASSWORD, AGENT_CHAT_BASIC_AUTH_USER=USER):
        c = _client()
        r = c.post("/login", data={"username": USER, "password": PASSWORD},
                   headers={"Origin": "https://evil.example"})
        assert r.status_code == 403
        assert security.SESSION_COOKIE not in c.cookies


def test_without_a_password_login_goes_home():
    with _Env():
        c = _client()
        assert c.get("/login").headers["location"] == "/"
        assert 'href="/logout"' not in c.get("/conversations").text


def test_startup_output_names_no_credential():
    """main()'s banner says whether basic auth is on, and nothing about what
    it is: no password, no fragment of one, no user name."""
    import contextlib
    import io

    out, started = io.StringIO(), {}
    real_run, argv, db_env = web_ui.uvicorn.run, sys.argv, os.environ.get("AGENT_CHAT_DB")
    web_ui.uvicorn.run = lambda app, **kw: started.update(kw)
    try:
        with _Env(AGENT_CHAT_BASIC_AUTH_PASSWORD="hunter2-sesame",
                  AGENT_CHAT_BASIC_AUTH_USER="opname"):
            sys.argv = ["web_ui.py", "--db-path",
                        str(Path(tempfile.mkdtemp(prefix="rt-banner-")) / "chat.db")]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                web_ui.main()
    finally:
        web_ui.uvicorn.run, sys.argv = real_run, argv
        if db_env is None:
            os.environ.pop("AGENT_CHAT_DB", None)
        else:
            os.environ["AGENT_CHAT_DB"] = db_env
    text = out.getvalue()
    assert started and "basic auth: on" in text, text
    for secret in ("hunter2", "sesame", "opname"):
        assert secret not in text, secret


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"ok  {fn.__name__}")
    print(f"\n{len(fns)} passed")
