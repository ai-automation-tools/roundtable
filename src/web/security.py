"""Auth middleware + env-flag middleware-stack assembly.

Two independent gates, both off by default:
``AGENT_CHAT_BASIC_AUTH_PASSWORD`` (the ``/login`` form's session cookie, or
HTTP basic for scripts; required once
``AGENT_CHAT_ALLOWED_HOSTS`` names a non-loopback host, see
``exposure_error``) and ``AGENT_CHAT_PUBLIC_READONLY`` (reject browser
mutations — the hosted Fly-mirror posture).

Always on: a ``Host`` allowlist (``127.0.0.1``, ``localhost`` and
``AGENT_CHAT_ALLOWED_HOSTS``), the cross-site write guard, the baseline
security headers including a per-request nonce Content-Security-Policy on every
HTML page, and — wherever writes are possible — the per-install write secret
(``WriteSecretMiddleware``).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote

from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response


# ---------------------------------------------------------------------------
# Host allowlist — always on
# ---------------------------------------------------------------------------

# The repo-root .env (gitignored; names in .env.example). Same file
# scripts/db_sync.py reads. The real environment wins over it.
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

_LOOPBACK_HOSTS = ("127.0.0.1", "localhost")


def _env_file_value(name: str, path: Path | None = None) -> str:
    """``name``'s value in a KEY=VALUE .env file; empty when absent.
    ``path`` defaults to ``_ENV_FILE``, looked up per call so tests can point it away."""
    try:
        lines = (path or _ENV_FILE).read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ""
    for line in lines:
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        if sep and key.strip() == name:
            return value.strip().strip("\"'")
    return ""


def allowed_hosts() -> list[str]:
    """Host names this server answers to.

    Loopback always, plus the comma-separated ``AGENT_CHAT_ALLOWED_HOSTS``
    (environment first, then ``.env``): a ``tailscale serve`` MagicDNS name,
    the hosted mirror's domains. Without this list the cross-site write guard
    compares ``Origin`` against a ``Host`` the client chose, which is exactly
    what a DNS-rebinding page controls. A bare ``*`` is dropped rather than
    honoured — it would switch the check off.
    """
    raw = os.environ.get("AGENT_CHAT_ALLOWED_HOSTS") or _env_file_value(
        "AGENT_CHAT_ALLOWED_HOSTS"
    )
    extra = [h.strip().lower() for h in raw.split(",")]
    return [*_LOOPBACK_HOSTS, *(h for h in extra if h and h != "*")]


_ORIGIN_RE = re.compile(r"https?://[a-z0-9.-]+(:\d{1,5})?")


def frame_ancestors() -> list[str]:
    """Origins allowed to show the app in a frame: the comma-separated
    ``AGENT_CHAT_FRAME_ANCESTORS`` (environment first, then ``.env``), such as
    a local Suite shell. An entry that isn't a bare http(s) origin is dropped,
    so nothing else reaches the header. Empty, nothing may frame the app."""
    raw = os.environ.get("AGENT_CHAT_FRAME_ANCESTORS") or _env_file_value(
        "AGENT_CHAT_FRAME_ANCESTORS"
    )
    entries = (e.strip().lower().rstrip("/") for e in raw.split(","))
    return [e for e in entries if _ORIGIN_RE.fullmatch(e)]


_CHROME_ID_RE = re.compile(r"[a-p]{32}")
_UUID_RE = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def extension_frame_ancestors() -> list[str]:
    """The configured extension(s) as origins that may frame the app's pages:
    the panel's Quick access view is a page of this app in a frame. Read per page, like the
    bridge's own check, so an ``.env`` edit needs no restart. An id that isn't
    Chrome's or Firefox's shape is dropped, so nothing else reaches the header."""
    out = []
    for i in sorted(extension_ids()):
        if _CHROME_ID_RE.fullmatch(i):
            out.append(f"chrome-extension://{i}")
        elif _UUID_RE.fullmatch(i):
            out.append(f"moz-extension://{i}")
    return out


def basic_auth_password() -> str:
    """``AGENT_CHAT_BASIC_AUTH_PASSWORD``: the environment, then ``.env``.

    Read from ``.env`` too so the password needn't sit in the user
    environment, where every process the app spawns (agent seats included)
    would inherit it."""
    return os.environ.get("AGENT_CHAT_BASIC_AUTH_PASSWORD") or _env_file_value(
        "AGENT_CHAT_BASIC_AUTH_PASSWORD"
    )


def basic_auth_user() -> str:
    """``AGENT_CHAT_BASIC_AUTH_USER`` (environment, then ``.env``); ``admin``."""
    return (os.environ.get("AGENT_CHAT_BASIC_AUTH_USER")
            or _env_file_value("AGENT_CHAT_BASIC_AUTH_USER") or "admin")


def exposure_error() -> str | None:
    """Why this server must not start, or None.

    A non-loopback name in ``AGENT_CHAT_ALLOWED_HOSTS`` (a ``tailscale serve``
    MagicDNS name) means other machines can reach the control surface, which
    can launch agents and configure command sinks. That needs a password. The
    read-only mirror is exempt: it has no writes to protect and is public by
    design (audit RT-05).
    """
    remote = [h for h in allowed_hosts() if h not in _LOOPBACK_HOSTS]
    if not remote or basic_auth_password() or _is_public_readonly():
        return None
    return (
        f"AGENT_CHAT_ALLOWED_HOSTS names {', '.join(remote)}, which other machines "
        "can reach, but no AGENT_CHAT_BASIC_AUTH_PASSWORD is set. Add one to the "
        "repo's .env (https://roundtable.ai-automation-tools.dev/docs/remote-access.html) or remove the host."
    )


# ---------------------------------------------------------------------------
# Write secret — required on every local mutation (audit RT-05)
# ---------------------------------------------------------------------------

# Per install, generated on first use. config/ is gitignored.
WRITE_SECRET_FILE = Path(__file__).resolve().parents[2] / "config" / "web-write-secret"
WRITE_COOKIE = "rt_write"
WRITE_HEADER = "x-roundtable-write"
_write_secret_cache: dict[Path, str] = {}


def write_secret(path: Path = WRITE_SECRET_FILE) -> str:
    """This install's write secret, creating it on first call.

    Two processes may race to create it: ``open(..., "x")`` lets exactly one
    write, and the loser reads what the winner wrote."""
    if path in _write_secret_cache:
        return _write_secret_cache[path]
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as f:
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    value = ""
    for _ in range(50):  # the winner may not have flushed yet
        value = path.read_text(encoding="utf-8").strip()
        if value:
            break
        time.sleep(0.01)
    if not value:
        raise RuntimeError(f"{path} is empty; delete it and restart the web UI")
    _write_secret_cache[path] = value
    return value


def has_write_secret(request: Request) -> bool:
    """True when the request carries this install's write secret, as the
    cookie this server sets on every page or as the ``X-Roundtable-Write``
    header (scripts)."""
    expected = write_secret().encode("utf-8")
    for given in (request.cookies.get(WRITE_COOKIE), request.headers.get(WRITE_HEADER)):
        if given and secrets.compare_digest(given.encode("utf-8"), expected):
            return True
    return False


class WriteSecretMiddleware(BaseHTTPMiddleware):
    """Refuse a mutation that doesn't carry the per-install write secret.

    The Host and Origin checks stop a page on another site, but a request
    with no ``Origin`` passes them: a blind POST from another local service,
    a webhook pointed at ``127.0.0.1``, a stray ``curl``. This makes every
    write prove it could first read one of this app's own responses.

    The secret reaches the browser as an ``HttpOnly``, ``SameSite=Strict``
    cookie set on any GET that lacks it, so the app's own pages need no
    change. A process that can GET a page, or read ``config/``, can still
    write; containing local agents is the seat sandbox's job, not this one.

    Exempt: ``/api/ingest`` (its own bearer realm), ``/login`` (it checks the
    password itself; a first visit may not hold the cookie yet) and the Battleground
    bridge, whose handler requires the bridge token or a same-origin request
    carrying this secret (``battleground._authorized``). Not installed on the
    read-only mirror, which refuses every browser write anyway.
    """

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if request.method in _SAFE_METHODS:
            response = await call_next(request)
            if request.cookies.get(WRITE_COOKIE) != write_secret():
                https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
                response.set_cookie(
                    WRITE_COOKIE, write_secret(), max_age=400 * 86400, path="/",
                    httponly=True, samesite="strict", secure=https,
                )
            return response
        if (path in _BEARER_REALM_PATHS or path in AUTH_PATHS
                or path.startswith(_BATTLEGROUND_PREFIX) or has_write_secret(request)):
            return await call_next(request)
        return JSONResponse(
            {
                "error": "missing write secret",
                "detail": (
                    "Reload the page and try again. Scripts send the value of "
                    "config/web-write-secret as the X-Roundtable-Write header."
                ),
            },
            status_code=401,
        )


# ---------------------------------------------------------------------------
# Auth — only active when AGENT_CHAT_BASIC_AUTH_PASSWORD is set: the /login
# form's session cookie for browsers, HTTP Basic for scripts
# ---------------------------------------------------------------------------

SESSION_COOKIE = "rt_session"
SESSION_TTL = 30 * 86400
# Seconds a wrong password waits before the form comes back. Tests set it to 0.
LOGIN_FAIL_DELAY = 1.0
# Reachable without a session, and exempt from the write secret and the
# JSON-body rule: the form posts form-encoded, before any cookie exists.
AUTH_PATHS = frozenset({"/login", "/logout"})


def credentials_match(user: str, password: str, want_user: str, want_password: str) -> bool:
    """Constant-time check of both halves (both always compared)."""
    ok_user = secrets.compare_digest(user.encode("utf-8"), want_user.encode("utf-8"))
    ok_pwd = secrets.compare_digest(password.encode("utf-8"), want_password.encode("utf-8"))
    return ok_user and ok_pwd


def _session_mac(user: str, password: str, expires: int) -> str:
    # Keyed on the password AND the per-install write secret: changing the
    # password signs everyone out, and a stolen cookie can't be brute-forced
    # offline for the password.
    key = f"{write_secret()}\0{password}".encode("utf-8")
    return hmac.new(key, f"{user}\0{expires}".encode("utf-8"), hashlib.sha256).hexdigest()


def make_session(user: str, password: str, now: float | None = None) -> str:
    """A session cookie value: ``<expiry epoch>.<hmac>``. Stateless — nothing
    to store, and a restart keeps everyone signed in."""
    expires = int(time.time() if now is None else now) + SESSION_TTL
    return f"{expires}.{_session_mac(user, password, expires)}"


def session_valid(token: str | None, user: str, password: str,
                  now: float | None = None) -> bool:
    expires, _, mac = (token or "").partition(".")
    if not expires.isdigit() or int(expires) < (time.time() if now is None else now):
        return False
    return hmac.compare_digest(mac, _session_mac(user, password, int(expires)))


def safe_next(target: str) -> str:
    """Where to land after signing in: a path on this site, never another
    origin (``//evil``, ``/\\evil``) and never the login page itself."""
    if (not target.startswith("/") or target.startswith(("//", "/\\"))
            or target.split("?", 1)[0] in AUTH_PATHS):
        return "/"
    return target


def set_session_cookie(response: Response, request: Request, user: str, password: str) -> None:
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    # Lax, not Strict: a link into the app from a notification or chat must
    # arrive signed in. Writes stay protected by the write secret (Strict).
    response.set_cookie(
        SESSION_COOKIE, make_session(user, password), max_age=SESSION_TTL, path="/",
        httponly=True, samesite="lax", secure=https,
    )


class BasicAuthMiddleware(BaseHTTPMiddleware):
    """Single shared-credential gate (name kept for the tests and re-exports).

    Off by default. Enable by setting AGENT_CHAT_BASIC_AUTH_PASSWORD
    (and optionally AGENT_CHAT_BASIC_AUTH_USER, which defaults to
    "admin"). A browser signs in once at ``/login`` and carries the
    ``rt_session`` cookie; a script sends HTTP Basic instead. A page request
    without either is redirected to ``/login``; anything else gets 401,
    with a Basic challenge only for non-browser clients — a challenge on a
    page's own ``fetch`` would pop the browser's password dialog.

    For real multi-user auth, replace this with whatever your platform
    fronts you with (Cloudflare Access, a Tailscale identity policy, etc.).
    For phone access to a *local* instance, ``tailscale serve`` over the
    loopback bind is the answer and this gate is the second factor —
    https://roundtable.ai-automation-tools.dev/docs/remote-access.html
    """

    def __init__(self, app, username: str, password: str) -> None:
        super().__init__(app)
        self._user = username
        self._pwd = password

    def _authorized(self, request: Request) -> bool:
        if session_valid(request.cookies.get(SESSION_COOKIE), self._user, self._pwd):
            return True
        header = request.headers.get("authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            decoded = base64.b64decode(header[6:]).decode("utf-8", "replace")
        except Exception:
            return False
        user, _, pwd = decoded.partition(":")
        return credentials_match(user, pwd, self._user, self._pwd)

    async def dispatch(self, request: Request, call_next):
        # /api/ingest and /api/since are a separate auth realm (bearer token,
        # validated in the route handler). The login form, its stylesheets and
        # scripts, the favicon and avatars must load before anyone signs in;
        # /static is the public repo's own files. The extension's bridge calls
        # carry their own token and can't sign in, so a valid one passes here.
        path = request.url.path
        if (path in _BEARER_REALM_PATHS or path in AUTH_PATHS or path == "/favicon.svg"
                or path.startswith(("/avatars/", "/static/"))
                or (path.startswith(_BATTLEGROUND_PREFIX) and has_bridge_token(request))
                or self._authorized(request)):
            return await call_next(request)
        if request.method in ("GET", "HEAD") and not path.startswith("/api/"):
            target = path + (f"?{request.url.query}" if request.url.query else "")
            return RedirectResponse(f"/login?next={quote(target, safe='')}", status_code=303)
        browser = "sec-fetch-mode" in request.headers
        return Response(
            "Authentication required.\n",
            status_code=401,
            headers={} if browser else {"WWW-Authenticate": 'Basic realm="roundtable"'},
            media_type="text/plain",
        )


# ---------------------------------------------------------------------------
# Read-only public mode — reject browser mutations when
# AGENT_CHAT_PUBLIC_READONLY is set (the posture for the hosted Fly mirror)
# ---------------------------------------------------------------------------

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# POST routes that carry their own bearer-token auth (the sidecar sync realm)
# and must keep working even when the public site is read-only. /api/since is
# a read, POSTed so its known-id list can't outgrow a request head (RT-15).
_BEARER_REALM_PATHS = frozenset({"/api/ingest", "/api/since"})

# Reads about *this machine* — CLI probes and config/ files. On the mirror
# they described the container (``/root/.claude.json``), so a read gets 404
# there; a write still gets the read-only 403 (RT-31). Not /api/battleground:
# its healthz is the Fly and CI health check, and its arenas never sync.
_LOCAL_ONLY_PREFIXES = ("/api/setup", "/api/settings", "/api/notifications")


def _is_local_only(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in _LOCAL_ONLY_PREFIXES)


def _env_truthy(name: str) -> bool:
    """True when env var *name* is set to a truthy string (1/true/yes/on)."""
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _is_public_readonly() -> bool:
    """True on the hosted public mirror (AGENT_CHAT_PUBLIC_READONLY set).

    Route handlers use this to render hosted-appropriate UI — e.g. /orchestrate
    becomes a local-only explainer instead of a form that can't spawn local
    CLIs. The actual mutation block is enforced by ReadOnlyMiddleware; this is
    just for presentation."""
    return _env_truthy("AGENT_CHAT_PUBLIC_READONLY")


class ReadOnlyMiddleware(BaseHTTPMiddleware):
    """Reject browser mutations when the deploy is in public read-only mode.

    Enabled by setting AGENT_CHAT_PUBLIC_READONLY (1/true/yes/on) — the
    intended posture for the hosted Fly mirror, which is a viewer, not a
    control surface. Any non-safe HTTP method (everything but GET/HEAD/
    OPTIONS) is answered with 403, *except* the bearer-token sync realm
    (/api/ingest), which authenticates itself in the route handler so the
    local->Fly sidecar keeps pushing. New mutation routes are covered
    automatically — the gate keys off the HTTP method, not a path list.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method in _SAFE_METHODS and _is_local_only(request.url.path):
            return JSONResponse({"error": "not found"}, status_code=404)
        if (
            request.method not in _SAFE_METHODS
            and request.url.path not in _BEARER_REALM_PATHS
            and request.url.path not in AUTH_PATHS
        ):
            return JSONResponse(
                {
                    "error": "read-only deployment",
                    "detail": (
                        "This hosted mirror is read-only. Run conversations and "
                        "manage personas on your local instance."
                    ),
                },
                status_code=403,
            )
        return await call_next(request)


# ---------------------------------------------------------------------------
# Browser-extension CORS — narrowly scoped to the Battleground bridge
# ---------------------------------------------------------------------------

_BATTLEGROUND_PREFIX = "/api/battleground/"
_EXTENSION_SCHEMES = ("chrome-extension://", "moz-extension://")


def bridge_token() -> str:
    """``AGENT_CHAT_BATTLEGROUND_TOKEN``: the environment, then ``.env``."""
    return os.environ.get("AGENT_CHAT_BATTLEGROUND_TOKEN") or _env_file_value(
        "AGENT_CHAT_BATTLEGROUND_TOKEN"
    )


def has_bridge_token(request: Request) -> bool:
    """True when the request carries the configured bridge token. With none
    configured, nothing passes."""
    expected = bridge_token()
    header = request.headers.get("authorization", "")
    if not expected or not header.startswith("Bearer "):
        return False
    return secrets.compare_digest(header[7:].encode("utf-8"), expected.encode("utf-8"))


def extension_ids() -> frozenset[str]:
    """The Roundtable extension install(s) allowed to call the bridge.

    ``AGENT_CHAT_EXTENSION_IDS``, comma-separated (environment first, then
    ``.env``): the Chrome id from ``chrome://extensions``, or the Firefox
    *Internal UUID* from ``about:debugging`` — the host part of the origin the
    browser sends. Read per call (only for extension-scheme origins), so an
    edit to ``.env`` needs no restart. Unset means no extension is trusted.
    """
    raw = os.environ.get("AGENT_CHAT_EXTENSION_IDS") or _env_file_value(
        "AGENT_CHAT_EXTENSION_IDS"
    )
    return frozenset(i.strip().lower() for i in raw.split(",") if i.strip())


def is_configured_extension(origin: str) -> bool:
    """True when *origin* is ``chrome-extension://`` / ``moz-extension://``
    plus an id listed in ``AGENT_CHAT_EXTENSION_IDS``."""
    if not origin.startswith(_EXTENSION_SCHEMES):
        return False
    return origin.partition("://")[2].lower() in extension_ids()


def is_same_origin(request: Request) -> bool:
    """True when the browser says this request came from one of our own pages.

    ``Origin`` matches ``Host`` (or ``X-Forwarded-Host``, for ``tailscale
    serve``). A page can't forge ``Origin``; a non-browser client can, which
    is fine — it can open ``db/chat.db`` directly anyway.
    """
    origin = request.headers.get("origin")
    hosts = {request.headers.get("host"), request.headers.get("x-forwarded-host")}
    return origin is not None and origin.partition("://")[2] in hosts


class ExtensionCorsMiddleware(BaseHTTPMiddleware):
    """Let the Roundtable extension call ``/api/battleground/*``.

    The extension's service worker fetches this server cross-origin, so it
    needs CORS headers. Deliberately narrow on both axes rather than a
    blanket ``Access-Control-Allow-Origin: *``:

    * **Path** — only the battleground bridge. Every other route keeps
      today's posture, where a random page you're browsing can fire a
      no-CORS POST at localhost but can never read the response.
    * **Origin** — only ``chrome-extension://<id>`` for an id listed in
      ``AGENT_CHAT_EXTENSION_IDS``. A normal web page's origin, or any other
      extension's, is never echoed, so neither can read your local DB even if
      it guesses the port.

    Always on (no env flag): with no matching origin it adds nothing.
    """

    async def dispatch(self, request: Request, call_next):
        origin = request.headers.get("origin", "")
        scoped = (
            request.url.path.startswith(_BATTLEGROUND_PREFIX)
            and origin.startswith("chrome-extension://")
            and is_configured_extension(origin)
        )
        if scoped and request.method == "OPTIONS":
            # Preflight: answer here so it never reaches the auth/read-only
            # gates below (a preflight carries no Authorization header).
            return Response(status_code=204, headers=_cors_headers(origin))
        response = await call_next(request)
        if scoped:
            response.headers.update(_cors_headers(origin))
        return response


def _cors_headers(origin: str) -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
    }


# ---------------------------------------------------------------------------
# Cross-site write guard + security headers — always on
# ---------------------------------------------------------------------------

class CrossSiteWriteGuard(BaseHTTPMiddleware):
    """Refuse a browser mutation sent from another site (CSRF).

    ``request.json()`` doesn't check Content-Type, so any page you browse
    could fire a ``no-cors`` POST at the local instance and, through
    /api/settings/delivery or /api/orchestrate, end up running commands.
    Browsers always send ``Origin`` on a cross-origin POST, so a non-safe
    request whose Origin isn't this host is answered 403. The one exemption
    is the configured Roundtable extension (``AGENT_CHAT_EXTENSION_IDS``)
    and only under ``/api/battleground/`` — any other extension, or the right
    one on any other route, is just another site. No Origin at all (curl, the MCP server, the sidecar)
    passes: that is not a browser being tricked. ``X-Forwarded-Host`` counts
    as this host too (a reverse proxy such as ``tailscale serve``); a
    ``no-cors`` page can't set that header. ``Host`` itself is pinned by the
    allowlist layer outside this one.

    A mutation that carries a body must also say ``application/json``: every
    route that reads one parses JSON, and the three content types a ``no-cors``
    form or fetch may send (``text/plain``, form-encoded, multipart) are not
    it. A body-less POST (stop, delete) has nothing to declare and passes.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method in _SAFE_METHODS:
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin is not None and not is_same_origin(request):
            bridge = request.url.path.startswith(_BATTLEGROUND_PREFIX)
            if not (bridge and is_configured_extension(origin)):
                error = "cross-site request refused"
                if bridge and origin.startswith(_EXTENSION_SCHEMES):
                    # The extension surfaces this text; tell the operator the fix.
                    error = (
                        f"extension {origin.partition('://')[2]} is not allowed: add "
                        "that id to AGENT_CHAT_EXTENSION_IDS in the repo's .env"
                    )
                return JSONResponse({"error": error}, status_code=403)
        has_body = (
            request.headers.get("content-length", "0") not in ("", "0")
            or "transfer-encoding" in request.headers
        )
        media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if has_body and media_type != "application/json" and request.url.path not in AUTH_PATHS:
            return JSONResponse(
                {"error": "request body must be application/json"}, status_code=415
            )
        return await call_next(request)


# ---------------------------------------------------------------------------
# Content-Security-Policy — a fresh script nonce per request (audit RT-34)
# ---------------------------------------------------------------------------

# The nonce for the request being served. SecurityHeadersMiddleware sets it
# before the route runs (the threadpooled handler inherits the context), every
# <script> the renderers emit carries it (web.assets.script / json_script), and
# the same value goes into the response's policy. Empty outside a request.
_CSP_NONCE: ContextVar[str] = ContextVar("csp_nonce", default="")


def csp_nonce() -> str:
    """This request's CSP nonce, for a ``<script nonce=…>`` attribute."""
    return _CSP_NONCE.get()


def content_security_policy(nonce: str, ancestors: str = "'none'") -> str:
    """The policy every HTML page is served with, local and hosted alike.

    Scripts: same-origin files under /static plus anything carrying this
    request's nonce (the hosted consent script; the highlight.js loader copies
    the nonce onto the CDN script it injects). No ``'unsafe-inline'``, so an
    inline handler or an injected ``<script>`` without the nonce never runs.

    Styles keep ``'unsafe-inline'``: markup still carries computed ``style=``
    attributes (avatar colours, progress widths) and the hosted consent banner
    injects a ``<style>`` into its shadow root. Every stylesheet the app owns
    is a file under /static.

    Images allow any https origin and ``data:``/``blob:``: persona covers come
    from ``PERSONA_MEDIA_URL``, Markdown in a transcript may link images, and
    the avatar upload previews a local file."""
    return "; ".join((
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com "
        "https://cdnjs.cloudflare.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob: https:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        f"frame-ancestors {ancestors}",
    ))


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Baseline response headers. ``setdefault`` so a route's own CSP wins
    (avatars set one). HTML gets the full nonce policy; anything else keeps
    just the ``frame-ancestors`` line. HSTS only when the request arrived over HTTPS.

    Framing: ``'none'`` plus ``X-Frame-Options: DENY`` unless
    ``AGENT_CHAT_FRAME_ANCESTORS`` lists origins, read once at startup; then
    ``'self'`` and those origins, and no ``X-Frame-Options`` (it can't name them).
    HTML pages also allow the extension(s) in ``AGENT_CHAT_EXTENSION_IDS``."""

    def __init__(self, app):
        super().__init__(app)
        allowed = frame_ancestors()
        self.ancestors = " ".join(["'self'", *allowed]) if allowed else "'none'"
        self.deny = not allowed

    async def dispatch(self, request: Request, call_next):
        token = _CSP_NONCE.set(secrets.token_urlsafe(18))
        try:
            response = await call_next(request)
            nonce = _CSP_NONCE.get()
        finally:
            _CSP_NONCE.reset(token)
        h = response.headers
        html = h.get("content-type", "").startswith("text/html")
        panels = extension_frame_ancestors() if html else []
        h.setdefault("X-Content-Type-Options", "nosniff")
        if self.deny and not panels:
            h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if html:
            ancestors = " ".join([*([] if self.deny and panels else [self.ancestors]), *panels])
            h.setdefault("Content-Security-Policy", content_security_policy(nonce, ancestors))
        else:
            h.setdefault("Content-Security-Policy", f"frame-ancestors {self.ancestors}")
        if request.headers.get("x-forwarded-proto", request.url.scheme) == "https":
            h.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response


class RegistryHostMiddleware(BaseHTTPMiddleware):
    """On the persona registry's own hostname, serve ONLY the registry.

    The registry is a separate site that happens to share this deployment
    (and so its database). ``/`` opens it; the explorer, its downloads, the
    avatars it shows and its stylesheets and scripts (``/static``) are served;
    every other path — the console, the app, the API — redirects to the same path on the demo, so the registry host
    never turns into a second copy of the app.
    """

    async def dispatch(self, request: Request, call_next):
        from web.render.common import DEMO_URL, PUBLIC_REGISTRY_HOST

        if request.url.hostname != PUBLIC_REGISTRY_HOST:
            return await call_next(request)
        path = request.url.path
        if path == "/":
            return RedirectResponse("/personas", status_code=302)
        own = (path == "/personas" or path.startswith(("/personas/", "/avatars/", "/static/"))
               or path == "/favicon.svg") and not path.startswith("/personas/manage")
        if own:
            return await call_next(request)
        q = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(f"{DEMO_URL}{path}{q}", status_code=302)


def _build_middleware() -> list[Middleware]:
    """Assemble the middleware stack from env-var feature flags.

    Both gates are off by default; local writes still need the write secret
    (``WriteSecretMiddleware``, innermost, absent on the read-only mirror):

    * AGENT_CHAT_BASIC_AUTH_PASSWORD → require a /login session (or HTTP basic)
      on every route except the bearer/sync/static/login exceptions baked into
      BasicAuthMiddleware.
    * AGENT_CHAT_PUBLIC_READONLY → block browser mutations (403) while leaving
      GETs and the bearer-gated /api/ingest sync realm open.

    The hosted Fly deploy is expected to set at least the read-only flag.
    Basic auth is listed first so it forms the outermost layer (an
    unauthenticated request is challenged before the read-only check runs) —
    except for the always-on extension CORS layer, which sits outside even
    that so a browser preflight (no Authorization header, by spec) isn't
    challenged into failing. The Host allowlist is outermost of all, on every
    method: a request for a host this server doesn't serve gets 400 before
    anything else looks at it.
    """
    stack: list[Middleware] = [
        Middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts(), www_redirect=False),
        # A transcript page is ~270 KB of HTML. Fly's edge compresses the
        # mirror, but a local or tailnet instance sent it raw: 4.7 s on a slow
        # phone link (audit RT-41). Starlette's own gzip skips text/event-stream.
        Middleware(GZipMiddleware, minimum_size=1024),
        Middleware(SecurityHeadersMiddleware),
        Middleware(RegistryHostMiddleware),
        Middleware(ExtensionCorsMiddleware),
        Middleware(CrossSiteWriteGuard),
    ]
    password = basic_auth_password()
    if password:
        stack.append(Middleware(BasicAuthMiddleware, username=basic_auth_user(),
                                password=password))
    if _env_truthy("AGENT_CHAT_PUBLIC_READONLY"):
        stack.append(Middleware(ReadOnlyMiddleware))
    else:
        stack.append(Middleware(WriteSecretMiddleware))
    return stack
