r"""scripts/healthcheck-app.ps1 checks a transcript, signed in or not.

With a password set, an unauthenticated request lands on the sign-in form with
a 200, so the check used to log "no conversations yet" and report OK. Runs the
real script, report-only, against a stub server; Windows with ``pwsh`` only.

    .\.venv\Scripts\python.exe tests\test_healthcheck_app.py
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "healthcheck-app.ps1"
_PWSH = shutil.which("pwsh") if sys.platform == "win32" else None


def _check(sent: str, wanted: str, transcript: int = 200) -> str:
    """The script's output against a server that wants ``admin:<wanted>``."""
    want = "Basic " + base64.b64encode(f"admin:{wanted}".encode()).decode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != "/login" and self.headers.get("Authorization") != want:
                self.send_response(303)
                self.send_header("Location", "/login")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = b'<a href="/conversations/7">x</a>' if self.path == "/conversations" else b"ok"
            self.send_response(transcript if self.path == "/conversations/7" else 200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as td:
            # -Command, not -File, so `-Repair:$false` is parsed as a boolean.
            out = subprocess.run(
                [_PWSH, "-NoProfile", "-NonInteractive", "-Command",
                 f"& '{_SCRIPT}' -Repair:$false -SkipConversations "
                 f"-WebUrl 'http://127.0.0.1:{server.server_port}/' -LogDir '{td}'; exit $LASTEXITCODE"],
                capture_output=True, text=True, timeout=120,
                env=dict(os.environ, AGENT_CHAT_BASIC_AUTH_PASSWORD=sent,
                         AGENT_CHAT_BASIC_AUTH_USER="admin"))
        return f"exit {out.returncode}\n{out.stdout}{out.stderr}"
    finally:
        server.shutdown()
        server.server_close()


def test_it_signs_in_and_checks_a_transcript() -> None:
    if not _PWSH:
        return
    out = _check("s3cret=x", "s3cret=x")
    assert "transcript #7 renders" in out, out


def test_a_refused_sign_in_is_an_error_not_an_empty_list() -> None:
    if not _PWSH:
        return
    out = _check("old", "new")
    assert "exit 0" not in out and "sign-in refused" in out, out
    assert "no conversations yet" not in out, out


def test_a_broken_transcript_is_reported_down() -> None:
    if not _PWSH:
        return
    out = _check("p", "p", transcript=500)
    assert "exit 0" not in out and "transcript page failed" in out, out


def _main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for fn in tests:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"FAIL  {fn.__name__}: {exc!r}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_main())
