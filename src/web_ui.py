"""
roundtable web UI — local read-only viewer for chat.db.

A small Starlette app that reads the same SQLite database the MCP server
writes to. Run as a separate process; does NOT replace or wrap the MCP
server. Bind defaults to 127.0.0.1.

DB path resolution (same precedence as the MCP server):
    --db-path <path>  >  $AGENT_CHAT_DB  >  <repo>/db/chat.db

Usage:
    python src/web_ui.py                                   # default DB
    python src/web_ui.py --host 0.0.0.0 --port 8765        # custom bind
    python src/web_ui.py --db-path /custom/chat.db         # explicit override

Then open http://127.0.0.1:8765/ in a browser.

This module is the app-assembly entrypoint: page routes, the route table,
middleware wiring, and main(). The implementation lives in the ``web``
package (``web.db`` / ``web.security`` / ``web.assets`` / ``web.render`` /
``web.api``) — see each module's docstring — and the stylesheets and scripts
in ``web/static/``.
"""

from __future__ import annotations

import argparse
import os
import time
from urllib.parse import quote

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route

# Orchestrator package (sibling to this file). When run as ``python src/web_ui.py``
# the script's directory is on sys.path so ``orchestrator`` imports natively.
from orchestrator import availability as orch_availability  # noqa: E402
from orchestrator import preflight as orch_preflight  # noqa: E402
from orchestrator import personas as orch_personas  # noqa: E402
from orchestrator import seats as orch_seats  # noqa: E402
from orchestrator.model_personas import ensure_model_personas  # noqa: E402

from web.api.conversations import (  # noqa: E402
    api_conversation,
    api_conversation_export,
    api_conversation_export_zip,
    api_conversation_prompt,
    api_conversations,
    api_delete,
    api_close_windows,
    api_stop,
    api_stream,
)
from web.api.battleground import (  # noqa: E402
    api_bg_arena,
    api_bg_arenas,
    api_bg_capture,
    api_bg_create_arena,
    api_bg_delete_arena,
    api_bg_healthz,
    api_bg_roster,
    api_bg_update_arena,
    api_bg_verdict,
)
from web.api.orchestrate import api_orchestrate  # noqa: E402
from web.api.personas import (  # noqa: E402
    api_persona_bulk_delete,
    api_persona_create,
    api_persona_delete,
    api_persona_get,
    api_persona_import,
    api_persona_list,
    api_persona_update,
    persona_bundle_download,
    persona_card_download,
)
from web.api.delivery_settings import (  # noqa: E402
    api_delivery_settings,
    api_delivery_settings_save,
)
from web.api.notifications import (  # noqa: E402
    api_notifications,
    api_notifications_save,
    api_notifications_test,
)
from web.api.setup import (  # noqa: E402
    _add_seat_module,
    api_setup,
    api_setup_save,
    api_setup_seats,
)
from web.api import request_form  # noqa: E402
from web.api.sync import api_ingest, api_since  # noqa: E402
from web.assets import FAVICON_SVG, STATIC_DIR, CachedStaticFiles  # noqa: E402
from web.avatars import avatar_response  # noqa: E402
# Read helpers the page routes below call directly. Separate from the
# re-export block further down, which exists for the tests, not for us.
from web.db import (  # noqa: E402
    ARENA_CLOSED,
    ARENA_OPEN,
    bg_get_arena,
    bg_list_arenas,
)
from web.render.battleground import (  # noqa: E402
    _render_battleground_arena,
    _render_battleground_index,
    _render_battleground_not_found,
    _render_battleground_readonly,
)
from web.render.common import _render_generic_404, render_markdown  # noqa: E402,F401
from web.render.conversations import (  # noqa: E402
    _render_conversation,
    _render_conversation_not_found,
    _render_index,
)
from web.render.extension import _render_extension_page  # noqa: E402
from web.render.home import _render_homepage  # noqa: E402
from web.render.login import render_login  # noqa: E402
from web.render.panel import render_panel  # noqa: E402
from web.render.orchestrate import (  # noqa: E402
    _render_orchestrate,
    _render_orchestrate_readonly,
)
from web.render.personas import _render_personas_page  # noqa: E402
from web.render.persona_explorer import (  # noqa: E402
    find_persona,
    render_explorer,
    render_persona_detail,
)
from web.render import settings as _settings  # noqa: E402
from web.render.notifications import (  # noqa: E402
    NOTIFICATIONS_TAB_CSS,
    notifications_body as _notifications_body,
)
from web.render.setup import (  # noqa: E402
    SETUP_TAB_CSS,
    setup_body as _setup_body,
)

# Re-exported for tests (tests/test_web_readonly.py) and back-compat: these
# names historically lived in this module.
from web.db import (  # noqa: E402,F401
    db_init,
    get_conversation,
    list_conversations,
    list_stats,
    set_db_path,
)
from schema import resolve_db_path  # noqa: E402
from web.security import (  # noqa: E402,F401
    BasicAuthMiddleware,
    CrossSiteWriteGuard,
    ExtensionCorsMiddleware,
    ReadOnlyMiddleware,
    RegistryHostMiddleware,
    SecurityHeadersMiddleware,
    WriteSecretMiddleware,
    _build_middleware,
    _env_truthy,
    _is_public_readonly,
    basic_auth_password,
    exposure_error,
)
from web import security as _security  # noqa: E402


# ---------------------------------------------------------------------------
# Page routes
# ---------------------------------------------------------------------------

def homepage(request: Request) -> Response:
    """Public landing page. Shows the marketing/intro shell plus live
    counters and the 5 most recent conversations on this deploy.
    """
    convs = list_conversations()
    return HTMLResponse(_render_homepage(list_stats(), convs[:5]))


def index(request: Request) -> Response:
    return HTMLResponse(_render_index(list_conversations()))


def conversation_view(request: Request) -> Response:
    cid = int(request.path_params["cid"])
    data = get_conversation(cid)
    if not data:
        return HTMLResponse(
            _render_conversation_not_found(cid, list_conversations()),
            status_code=404,
        )
    fullscreen = request.query_params.get("fullscreen", "").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    return HTMLResponse(
        _render_conversation(data, list_conversations(), fullscreen=fullscreen)
    )


def _persona_roster() -> list[dict]:
    """Every persona by group, for the two launch forms' pickers."""
    return [
        {
            "group": g,
            "personas": [
                {"slug": p.slug, "name": p.name}
                for p in orch_personas.list_personas(g)
            ],
        }
        for g in orch_personas.discover_groups()
    ]


def panel_page(request: Request) -> Response:
    """GET /panel — the quick-access sidebar the browser extension shows.
    ``?topic=`` opens its launch form with the topic filled in.

    Everything on it acts on this machine, so the hosted mirror sends a visitor
    to the page that explains the extension."""
    if _is_public_readonly():
        return RedirectResponse("/extension", status_code=302)
    return HTMLResponse(render_panel(orch_availability.available_clis(), _persona_roster()))


def orchestrate(request: Request) -> Response:
    """GET /orchestrate — local: seed-conversation form with page-load preflight;
    hosted (read-only): a local-only explainer (the mirror can't spawn CLIs).

    ``?type=<conv_type>`` pre-selects a conversation format — that's how the
    homepage's separate "Launch a debate" / "Launch a podcast" buttons land on
    the right form. Unknown values fall back to the default type.
    ``?persona=<slug>`` (the explorer's "Use in a debate") seats that persona in
    the first chair, client-side; an unknown slug is ignored."""
    if _is_public_readonly():
        return HTMLResponse(_render_orchestrate_readonly())
    # Only seats on CLIs this operator actually has (see orchestrator/
    # availability.py) — offering all four to someone who owns one is how the
    # form used to greet a fresh clone. Extra seats created with
    # scripts/setup/add_agent_seat.py still show up on the next page load.
    seat_ids = orch_availability.available_seats()
    initial_preflight = orch_preflight.run_preflight(seat_ids)
    return HTMLResponse(_render_orchestrate(
        initial_preflight,
        _persona_roster(),
        availability={
            "declared": orch_availability.is_declared(),
            "clis": orch_availability.available_clis(),
            "seats": seat_ids,
        },
        conv_type=request.query_params.get("type"),
    ))


def personas_page(request: Request) -> Response:
    """GET /personas — the read-only persona explorer (the cast grid)."""
    return HTMLResponse(render_explorer(dict(request.query_params)))


def persona_detail_page(request: Request) -> Response:
    """GET /personas/{slug} — one persona: cover, card, downloads."""
    p = find_persona(request.path_params["slug"], request.query_params.get("group", ""))
    if p is None:
        return HTMLResponse(_render_generic_404(request.url.path), status_code=404)
    return HTMLResponse(render_persona_detail(p))


def personas_manage_page(request: Request) -> Response:
    """GET /personas/manage — the persona-management console (CRUD/import)."""
    return HTMLResponse(_render_personas_page())


def settings_page(request: Request) -> Response:
    """GET /settings — the three per-machine config files, one tab each.

    Local only in substance: every tab edits something under `config/`, which
    does not exist on the hosted mirror, so it gets the explainer there (the
    POSTs 403 regardless).
    """
    tab = _settings.resolve_tab(request.query_params.get("tab"))
    if _is_public_readonly():
        return HTMLResponse(_settings._render_settings_readonly(tab))

    if tab == "notifications":
        from web.api.notifications import _read_config, _state  # noqa: PLC0415
        return HTMLResponse(_settings.render_settings(
            tab, _notifications_body(_state(_read_config())),
            NOTIFICATIONS_TAB_CSS))
    if tab == "delivery":
        from web.api.delivery_settings import _state as _dl_state  # noqa: PLC0415
        from orchestrator import delivery as _delivery  # noqa: PLC0415
        return HTMLResponse(_settings.render_delivery_tab(
            _dl_state(_delivery.load_config())))
    return HTMLResponse(_settings.render_settings(
        tab,
        _setup_body(orch_availability.detect_all(), orch_availability.is_declared()),
        SETUP_TAB_CSS))


def legacy_settings_redirect(request: Request) -> Response:
    """`/setup` and `/notifications` → the tab that replaced them.

    They were their own pages for months and are linked from the README, the
    CHANGELOG, the docs tree and anyone's bookmarks. A redirect costs one route
    and keeps every one of those working.
    """
    tab = _settings.LEGACY_PATHS.get(request.url.path, _settings.DEFAULT_TAB)
    return RedirectResponse(f"/settings?tab={tab}", status_code=302)


def extension_page(request: Request) -> Response:
    """GET /extension — what the browser extension is and how to install it.

    Renders on both deploys: it's an explainer, not a control surface. The only
    part that differs is the bridge-health block, which is a question only a
    local instance can answer about itself.
    """
    return HTMLResponse(_render_extension_page())


def battleground_page(request: Request) -> Response:
    """GET /battleground — the arena console: every captured arena, its thread,
    and every draft with its verdict.

    Local in substance. The two arena tables are excluded from the sidecar sync
    on purpose, so the hosted mirror has no arenas and never will — an empty
    list there would read as "nothing captured yet" rather than "this never
    leaves your machine", so it gets the explainer instead.

    ``?status=open|closed`` narrows the list; anything else is ignored rather
    than 400'd, since this is a link an operator types.
    """
    if _is_public_readonly():
        return HTMLResponse(_render_battleground_readonly())
    status = request.query_params.get("status", "").strip() or None
    if status not in (ARENA_OPEN, ARENA_CLOSED):
        status = None
    return HTMLResponse(
        _render_battleground_index(bg_list_arenas(status=status), status)
    )


def battleground_arena_page(request: Request) -> Response:
    """GET /battleground/{aid} — one arena, its captured thread, and its drafts.

    The verdict buttons POST to the same bridge endpoints the extension's side
    panel uses; nothing here inserts into a page, which needs the tab.
    """
    if _is_public_readonly():
        return HTMLResponse(_render_battleground_readonly())
    aid = int(request.path_params["aid"])
    data = bg_get_arena(aid)
    if data is None:
        return HTMLResponse(_render_battleground_not_found(aid), status_code=404)
    return HTMLResponse(_render_battleground_arena(data))


def login_page(request: Request) -> Response:
    """GET /login — the sign-in form. With no password set there is nothing
    to sign in to, so it goes home."""
    if not basic_auth_password():
        return RedirectResponse("/", status_code=303)
    nxt = _security.safe_next(request.query_params.get("next", ""))
    return HTMLResponse(render_login(nxt))


def login_submit(request: Request) -> Response:
    """POST /login — check the form against the .env credentials, set the
    session cookie, go where the visitor was headed."""
    password = basic_auth_password()
    if not password:
        return RedirectResponse("/", status_code=303)
    form = request_form(request)
    nxt = _security.safe_next(str(form.get("next", "")))
    user = _security.basic_auth_user()
    if not _security.credentials_match(str(form.get("username", "")),
                                       str(form.get("password", "")), user, password):
        # ponytail: a fixed delay per wrong guess, not a lockout — the gate sits
        # behind tailnet membership. Add per-client attempt counting if it ever doesn't.
        time.sleep(_security.LOGIN_FAIL_DELAY)
        return HTMLResponse(render_login(nxt, error=True), status_code=401)
    response = RedirectResponse(nxt, status_code=303)
    _security.set_session_cookie(response, request, user, password)
    return response


def logout(request: Request) -> Response:
    """GET /logout — drop the session cookie, back to the form. ``?next=`` is
    where signing in again lands (the quick-access panel returns to itself)."""
    nxt = _security.safe_next(request.query_params.get("next", ""))
    response = RedirectResponse(
        "/login" if nxt == "/" else f"/login?next={quote(nxt)}", status_code=303)
    response.delete_cookie(_security.SESSION_COOKIE, path="/")
    return response


def favicon(request: Request) -> Response:
    return Response(
        FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


def avatars(request: Request) -> Response:
    """GET /avatars/{slug} — persona avatar PNG, or a default silhouette when
    the persona has no image (AI-Models cards, personas without art)."""
    return avatar_response(request.path_params.get("slug", ""))


def not_found(request: Request, exc: Exception) -> Response:
    """Branded 404 for unmatched routes (typos, ``/conversations/abc``, etc.).

    Handlers that return their own 404 Response (missing conversation/persona)
    bypass this — those aren't raised exceptions. Unknown ``/api/*`` paths get
    JSON; everything else gets the HTML page.
    """
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": "not found"}, status_code=404)
    return HTMLResponse(_render_generic_404(request.url.path), status_code=404)


routes = [
    Route("/", homepage),
    Route("/conversations", index),
    Route("/conversations/{cid:int}", conversation_view),
    Route("/api/conversations", api_conversations),
    Route("/api/conversations/{cid:int}", api_conversation),
    Route("/api/conversations/{cid:int}/export.md", api_conversation_export),
    Route("/api/conversations/{cid:int}/export.zip", api_conversation_export_zip),
    Route("/api/conversations/{cid:int}/prompts/{kind}.md", api_conversation_prompt),
    Route("/api/conversations/{cid:int}/stop", api_stop, methods=["POST"]),
    Route("/api/conversations/{cid:int}/close-windows", api_close_windows, methods=["POST"]),
    Route("/api/conversations/{cid:int}/delete", api_delete, methods=["POST"]),
    Route("/api/conversations/{cid:int}/stream", api_stream),
    Route("/api/ingest", api_ingest, methods=["POST"]),
    Route("/api/since", api_since, methods=["GET", "POST"]),
    Route("/orchestrate", orchestrate),
    Route("/api/orchestrate", api_orchestrate, methods=["POST"]),
    # Which CLI tools this machine has. GET re-probes; the two POSTs are
    # per-machine setup. On the hosted mirror the GET is 404 and the POSTs 403
    # (security._LOCAL_ONLY_PREFIXES).
    Route("/api/setup", api_setup, methods=["GET"]),
    Route("/api/setup", api_setup_save, methods=["POST"]),
    Route("/api/setup/seats", api_setup_seats, methods=["POST"]),
    Route("/settings", settings_page),
    Route("/setup", legacy_settings_redirect),
    Route("/notifications", legacy_settings_redirect),
    Route("/api/notifications", api_notifications, methods=["GET"]),
    Route("/api/notifications", api_notifications_save, methods=["POST"]),
    Route("/api/notifications/test", api_notifications_test, methods=["POST"]),
    Route("/api/settings/delivery", api_delivery_settings, methods=["GET"]),
    Route("/api/settings/delivery", api_delivery_settings_save, methods=["POST"]),
    Route("/extension", extension_page),
    Route("/panel", panel_page),
    # The arena console. Reads only; its actions POST to the bridge routes
    # below, so there is no new write surface to gate.
    Route("/battleground", battleground_page),
    Route("/battleground/{aid:int}", battleground_arena_page),
    Route("/personas", personas_page),
    # /manage before /{slug}: a persona slugged "manage" is reachable only by
    # its downloads. ponytail: accepted shadow, rename the console route if one appears.
    Route("/personas/manage", personas_manage_page),
    Route("/personas/{slug}", persona_detail_page),
    Route("/personas/{slug}/card.md", persona_card_download),
    Route("/personas/{slug}/bundle.zip", persona_bundle_download),
    # Same path, split by method: GET is the palette's persona index (read-only,
    # so ReadOnlyMiddleware lets it through on the hosted mirror); POST creates.
    Route("/api/personas", api_persona_list, methods=["GET"]),
    Route("/api/personas", api_persona_create, methods=["POST"]),
    Route("/api/personas/import", api_persona_import, methods=["POST"]),
    Route("/api/personas/bulk-delete", api_persona_bulk_delete, methods=["POST"]),
    Route("/api/personas/{slug}", api_persona_get, methods=["GET"]),
    Route("/api/personas/{slug}", api_persona_update, methods=["POST"]),
    Route("/api/personas/{slug}/delete", api_persona_delete, methods=["POST"]),
    # Battleground — the browser extension's bridge. Local-only data;
    # the hosted mirror 403s these POSTs like any other mutation.
    Route("/api/battleground/healthz", api_bg_healthz),
    Route("/api/battleground/roster", api_bg_roster),
    Route("/api/battleground/arenas", api_bg_arenas, methods=["GET"]),
    Route("/api/battleground/arenas", api_bg_create_arena, methods=["POST"]),
    Route("/api/battleground/arenas/{aid:int}", api_bg_arena, methods=["GET"]),
    Route("/api/battleground/arenas/{aid:int}", api_bg_update_arena, methods=["POST"]),
    Route("/api/battleground/arenas/{aid:int}/capture", api_bg_capture, methods=["POST"]),
    Route("/api/battleground/arenas/{aid:int}/delete", api_bg_delete_arena, methods=["POST"]),
    Route("/api/battleground/drafts/{did:int}/verdict", api_bg_verdict, methods=["POST"]),
    Route("/login", login_page, methods=["GET"]),
    Route("/login", login_submit, methods=["POST"]),
    Route("/logout", logout),
    Route("/favicon.svg", favicon),
    Route("/avatars/{slug}", avatars),
    # Every page's CSS and JS (audit RT-34). Linked with ?v=<content hash>,
    # served immutable for a year; see web.assets.
    Mount("/static", app=CachedStaticFiles(directory=STATIC_DIR), name="static"),
]

app = Starlette(
    routes=routes,
    middleware=_build_middleware(),
    exception_handlers={404: not_found},
)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _default_db_path() -> str:
    """Resolve DB path with precedence: $AGENT_CHAT_DB > <repo>/db/chat.db.

    The computed default sits one level above this script (src/), so a fresh
    clone Just Works without any flag or env var: `<repo>/db/chat.db`.
    """
    try:
        return resolve_db_path()
    except ValueError as e:
        raise SystemExit(str(e)) from None


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Web UI for roundtable conversations.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Path to the shared SQLite database. Defaults to $AGENT_CHAT_DB, "
             "or <repo>/db/chat.db resolved relative to this script.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "127.0.0.1"),
        help="Bind address. Defaults to $HOST or 127.0.0.1.",
    )
    parser.add_argument(
        "--port",
        default=int(os.environ.get("PORT", "8765")),
        type=int,
        help="Port. Defaults to $PORT or 8765.",
    )
    args = parser.parse_args()
    refusal = exposure_error()
    if refusal:
        raise SystemExit(f"roundtable web UI refused to start: {refusal}")

    try:
        resolved = resolve_db_path(args.db_path)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    set_db_path(resolved)
    db_init()
    # Built-in AI-Models cards back the Cast panel for conversations seeded
    # without personas. Create-if-missing, so operator edits survive a restart
    # and a fresh volume (Fly) or clone self-heals on boot.
    models = ensure_model_personas()
    # A fresh clone's registry is empty, so a random cast had nothing to draw
    # from. Seed it from the card tree once; a registry with any castable card
    # is never touched (the tree is a seed, the DB is the source of truth).
    seeded = (orch_personas.import_personas_from_files()
              if not orch_personas.list_debater_personas() else None)
    # Seat 1 of each tool, from its tracked template into the seat root (outside
    # the repo, audit RT-01), so a fresh clone's /orchestrate preflight checks
    # real folders. Local only: the hosted mirror spawns nothing. Folder trust
    # (a write to each CLI's own user config) is left to the launch itself.
    seats_note = "skipped (read-only)"
    if not _is_public_readonly():
        try:
            seats_note = f"{len(_add_seat_module().materialize(trust=False))} at {orch_seats.seat_root()}"
        except Exception as e:  # noqa: BLE001 — a broken seat root must not stop the UI
            seats_note = f"FAILED: {e}"
    ingest_on = bool(os.environ.get("AGENT_CHAT_INGEST_TOKEN"))
    print(f"roundtable web UI — DB: {resolved}")
    print(f"  bind: http://{args.host}:{args.port}/")
    print(f"  basic auth: {'on' if basic_auth_password() else 'off'}")
    print(f"  public read-only: {'on' if _is_public_readonly() else 'off'}")
    print(f"  /api/ingest: {'on' if ingest_on else 'off'}")
    print(f"  seat folders: {seats_note}")
    print(f"  AI-Models cards: {models['created']} created, {models['skipped']} present")
    if seeded:
        print(f"  persona cards seeded from agents/Debate-Agents: {seeded['imported']}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
