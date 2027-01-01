"""Battleground bridge: ``/api/battleground/*``.

The browser extension can't speak MCP — MCP here is stdio, spawned per CLI.
So the extension talks HTTP to this local process, which writes the same
SQLite file the MCP server reads. Same bus as always; the extension is just
another writer.

    extension  --HTTP-->  this module  -->  chat.db  <--MCP--  CLI agent

Two deliberate constraints:

* **Local-only data.** ``battleground_arenas`` / ``battleground_drafts`` are
  absent from the sidecar's column lists, so captured third-party page content
  never reaches the Fly mirror. On the hosted mirror these POSTs 403 via
  ``ReadOnlyMiddleware`` like every other mutation.
* **Draft, never post.** Nothing here submits anything to any website. The
  agent's reply lands as a ``pending`` draft; the operator approves it in the
  side panel; the extension *types it into the composer* and a human clicks
  the site's own post button. ``POST /drafts/{id}/verdict`` is that gate.

Auth follows the ingest pattern in ``web/api/sync.py``: every request must
carry ``Authorization: Bearer <AGENT_CHAT_BATTLEGROUND_TOKEN>``, and with no
token configured the bridge refuses everything (required since 2026-11-12;
it used to be opt-in). Two exceptions: ``/healthz``, and a request from this
app's own pages (the ``/battleground`` console), which can already read every
arena it would post about.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from typing import Any
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from orchestrator import personas as orch_personas
from orchestrator import preflight as orch_preflight
from orchestrator import seats as orch_seats
from web.db import (
    ARENA_CLOSED,
    ARENA_OPEN,
    DRAFT_VERDICTS,
    bg_create_arena,
    bg_delete_arena,
    bg_get_arena,
    bg_list_arenas,
    bg_merge_thread,
    bg_set_verdict,
    bg_update_arena,
)
from web.security import _env_file_value, _is_public_readonly, has_write_secret, is_same_origin
from web.api import db_error, log, request_json

# Guardrails on what a page capture may push into the DB. A thread is a
# snapshot for the agent to argue against, not an archive of the site.
MAX_POSTS = 200
MAX_POST_CHARS = 8_000
MAX_FIELD_CHARS = 2_000

# A typed-in persona card (``persona_instructions``). Roughly the length of the
# longest registry cards — enough for a real character brief, short of letting
# the panel paste a book into an arena row.
MAX_PERSONA_CHARS = 8_000

# What a custom persona is called when the operator doesn't name it. Any
# non-empty name they give wins; this only keeps the arena meta line and
# ``list_arenas`` from reading "unassigned" for an arena that is in fact cast.
CUSTOM_PERSONA_NAME = "Custom persona"

# Site labels the extension's adapters can produce. An unrecognised one is
# coerced to "generic" rather than rejected — a capture is worth having even
# when this list is behind the extension.
KNOWN_SITES = (
    "reddit",
    "x",
    "hackernews",
    "youtube",
    "linkedin",
    "substack",
    "discourse",
    "disqus",
    "generic",
)

# What to type to start each CLI, for the panel's handoff card. The extension
# never runs any of this — it renders a copyable line and the operator pastes it
# into their own terminal. A localhost HTTP endpoint that spawns processes is a
# different feature with a different threat model; this is a string.
#
# The binary mirrors the `$Clis` registry in scripts/lib/spawn-agents.ps1
# (tests/test_battleground.py pins the two together); the folder is the seat's,
# outside the repo (orchestrator.seats.seat_dir, audit RT-01).
CLI_LAUNCH = {
    "claude-code": {"exe": "claude"},
    "codex":       {"exe": "codex"},
    "antigravity": {"exe": "agy"},
    "opencode":    {"exe": "opencode"},
}


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def _bridge_token() -> str:
    """``AGENT_CHAT_BATTLEGROUND_TOKEN``: the environment, then ``.env``."""
    return os.environ.get("AGENT_CHAT_BATTLEGROUND_TOKEN") or _env_file_value(
        "AGENT_CHAT_BATTLEGROUND_TOKEN"
    )


def _unauthorized() -> Response:
    error = "invalid or missing bearer token"
    if not _bridge_token():
        error = (
            "no bridge token is configured: set AGENT_CHAT_BATTLEGROUND_TOKEN in "
            "the repo's .env and paste the same value into the panel's Settings"
        )
    return JSONResponse(
        {"error": error},
        status_code=401,
        headers={"WWW-Authenticate": 'Bearer realm="agent_chat_battleground"'},
    )


def _authorized(request: Request) -> bool:
    """True when the request may proceed.

    A same-origin request (this app's ``/battleground`` console) passes if
    it also carries the write secret the console's page set: ``Origin`` alone
    is a header any local process can send (audit RT-05). Everything else
    needs an exact bearer match, and with no token configured nothing else
    passes: an unset token used to mean "open", which let any extension on
    the machine drive the bridge.
    """
    # A page's own GET carries no Origin, but the browser says where it came
    # from in Sec-Fetch-Site (the quick-access panel reads arenas this way).
    own_page = is_same_origin(request) or (
        request.method == "GET" and request.headers.get("sec-fetch-site") == "same-origin")
    if own_page and (_is_public_readonly() or has_write_secret(request)):
        return True
    expected = _bridge_token()
    if not expected:
        return False
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return False
    return secrets.compare_digest(
        header[7:].encode("utf-8"), expected.encode("utf-8")
    )


# ---------------------------------------------------------------------------
# Input scrubbing
# ---------------------------------------------------------------------------

def _clip(value: Any, limit: int = MAX_FIELD_CHARS) -> str | None:
    """Coerce a JSON value to a bounded string, or None when it's empty.

    Everything here arrives from a web page the operator happened to be
    looking at, so nothing is trusted for type or length.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:limit]


def _content_id(item: dict[str, Any], text: str) -> str:
    """A stable id for a post its adapter gave none: a hash of author + text.
    A positional ``post-{i}`` made a re-capture overwrite whichever post now
    sat at that index, so replies landing above it scrambled the thread."""
    digest = hashlib.sha1(f"{item.get('author')}\n{text}".encode("utf-8")).hexdigest()
    return f"post-{digest[:12]}"


def _http_url(value: Any, limit: int) -> str | None:
    """A clipped http(s) URL, or None. A captured page picks its own links, and
    a ``javascript:`` href clicked on the console runs on the app's origin."""
    url = _clip(value, limit)
    if not url:
        return None
    try:
        return url if urlsplit(url).scheme.lower() in ("http", "https") else None
    except ValueError:
        return None


def _clean_posts(raw: Any) -> list[dict[str, Any]] | str:
    """Normalize a captured thread, or return an error string.

    Each post keeps only the fields the agent needs to argue: a stable ``id``,
    ``author``, ``text``, and the optional ``permalink`` / ``score`` /
    ``timestamp`` / ``depth`` context. Unknown keys are dropped rather than
    stored, so a hostile page can't smuggle a large blob into the DB.
    """
    if not isinstance(raw, list):
        return "thread must be an array of posts"
    if len(raw) > MAX_POSTS:
        raw = raw[:MAX_POSTS]
    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            return f"thread[{i}] must be an object"
        text = _clip(item.get("text"), MAX_POST_CHARS)
        if not text:
            continue  # empty nodes (dividers, deleted comments) carry nothing
        post: dict[str, Any] = {
            "id": _clip(item.get("id"), 200) or _content_id(item, text),
            "author": _clip(item.get("author"), 200) or "unknown",
            "text": text,
        }
        permalink = _http_url(item.get("permalink"), 500)
        if permalink:
            post["permalink"] = permalink
        for key, limit in (("score", 50), ("timestamp", 100)):
            val = _clip(item.get(key), limit)
            if val:
                post[key] = val
        depth = item.get("depth")
        if isinstance(depth, int) and 0 <= depth <= 50:
            post["depth"] = depth
        out.append(post)
    if not out:
        return "thread contained no readable posts"
    return out


def _body(request: Request) -> dict[str, Any] | None:
    try:
        body = request_json(request)
    except (json.JSONDecodeError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _resolve_persona(
    body: dict[str, Any],
) -> tuple[str | None, str | None, str | None] | Response:
    """Work out the ``(slug, name, body)`` triple to snapshot onto the arena.

    Two ways in, and they are mutually exclusive:

    * ``persona`` — a slug or display name looked up in the registry. The
      arena keeps the slug, so the card it came from is identifiable later.
    * ``persona_instructions`` — a card the operator typed in the side panel
      for this arena only. There is no registry row, so **the slug stays
      NULL**; ``persona_name`` is whatever they labelled it (or
      ``CUSTOM_PERSONA_NAME``) and the instructions become the body.

    Either way the result is a snapshot on the arena row, which is why a
    one-off card needs no schema and no registry write: the storage a
    registry persona uses is already a copy. Passing both is a 400 rather
    than a silent precedence rule — the panel sends one or the other, and
    guessing which the caller meant is how a debate ends up cast wrong.

    Returns the triple, or a ``Response`` to send back as-is. All three
    values are ``None`` when neither field was supplied.
    """
    persona_query = _clip(body.get("persona"), 200)
    instructions = _clip(body.get("persona_instructions"), MAX_PERSONA_CHARS)

    if persona_query and instructions:
        return JSONResponse(
            {
                "error": (
                    "pass either 'persona' (a registry card) or "
                    "'persona_instructions' (a one-off card), not both"
                )
            },
            status_code=400,
        )

    if instructions:
        name = _clip(body.get("persona_name"), 200) or CUSTOM_PERSONA_NAME
        return None, name, instructions

    if persona_query:
        persona = orch_personas.get_persona(persona_query)
        if persona is None:
            return JSONResponse(
                {"error": f"no persona matches {persona_query!r}"}, status_code=400
            )
        return persona.slug, persona.name, persona.body

    return None, None, None


# ---------------------------------------------------------------------------
# Arenas
# ---------------------------------------------------------------------------

def api_bg_arenas(request: Request) -> Response:
    """GET /api/battleground/arenas — list arenas, newest first.

    Query params: ``status`` (``open``/``closed``), ``agent`` (returns that
    agent's arenas plus unassigned ones).
    """
    if not _authorized(request):
        return _unauthorized()
    status = request.query_params.get("status", "").strip() or None
    if status and status not in (ARENA_OPEN, ARENA_CLOSED):
        return JSONResponse(
            {"error": f"status must be '{ARENA_OPEN}' or '{ARENA_CLOSED}'"},
            status_code=400,
        )
    agent = request.query_params.get("agent", "").strip() or None
    try:
        arenas = bg_list_arenas(status=status, agent_id=agent)
    except sqlite3.Error as e:
        return db_error(e)
    return JSONResponse({"count": len(arenas), "arenas": arenas})


def api_bg_create_arena(request: Request) -> Response:
    """POST /api/battleground/arenas — open an arena from a page capture.

    Body::

        {"url": str, "site": str, "title": str,
         "thread": [{"id", "author", "text", "permalink"?, "score"?,
                     "timestamp"?, "depth"?}, ...],
         "stance": str?, "reply_to": str?, "agent_id": str?,
         "persona": str?, "persona_instructions": str?, "persona_name": str?,
         "disclosure": str?}

    ``disclosure`` is the AI-disclosure line the panel will append on insert
    (``""`` when it's switched off). ``submit_draft`` refuses to draft as a
    real person while it's empty (audit RT-22).

    ``persona`` is a slug or display name resolved against the registry; the
    card **body is snapshotted onto the arena row** so a later edit to the
    persona can't retroactively change what the agent was told to be.

    ``persona_instructions`` is the other way to cast: a card typed in the
    side panel for this arena alone, with no registry row behind it. It
    lands in the same snapshot columns, so the agent can't tell the two
    apart — see ``_resolve_persona``.

    ``reply_to`` is the operator picking which captured post the agent should
    answer, and must name a post in the thread being stored.
    """
    if not _authorized(request):
        return _unauthorized()
    body = _body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)

    if not _clip(body.get("url"), 2_000):
        return JSONResponse({"error": "url is required"}, status_code=400)
    url = _http_url(body.get("url"), 2_000)
    if not url:
        return JSONResponse({"error": "url must be http(s)"}, status_code=400)
    title = _clip(body.get("title"), 500)
    site = (_clip(body.get("site"), 50) or "generic").lower()
    if site not in KNOWN_SITES:
        site = "generic"

    posts = _clean_posts(body.get("thread"))
    if isinstance(posts, str):
        return JSONResponse({"error": posts}, status_code=400)

    reply_to = _clip(body.get("reply_to"), 200)
    if reply_to and reply_to not in {p["id"] for p in posts}:
        return JSONResponse(
            {"error": f"reply_to {reply_to!r} is not a post in this thread"},
            status_code=400,
        )

    agent_id = _clip(body.get("agent_id"), 100)
    if agent_id and agent_id not in orch_preflight.SUPPORTED_CLIS:
        return JSONResponse(
            {
                "error": f"unknown agent_id {agent_id!r}",
                "supported": list(orch_preflight.SUPPORTED_CLIS),
            },
            status_code=400,
        )

    cast = _resolve_persona(body)
    if isinstance(cast, Response):
        return cast
    persona_slug, persona_name, persona_body = cast

    try:
        arena = bg_create_arena(
            url=url,
            site=site,
            title=title or url,
            thread=posts,
            stance=_clip(body.get("stance"), 4_000),
            reply_to=reply_to,
            agent_id=agent_id,
            persona_slug=persona_slug,
            persona_name=persona_name,
            persona_body=persona_body,
            disclosure=_clip(body.get("disclosure"), 500) or "",
        )
    except sqlite3.Error as e:
        return db_error(e)
    return JSONResponse({"arena": arena}, status_code=201)


def api_bg_arena(request: Request) -> Response:
    """GET /api/battleground/arenas/{aid} — one arena plus every draft on it.

    This is what the side panel polls: it renders the newest ``pending`` draft
    as the Approve/Edit/Discard card.
    """
    if not _authorized(request):
        return _unauthorized()
    aid = int(request.path_params["aid"])
    try:
        data = bg_get_arena(aid)
    except sqlite3.Error as e:
        return db_error(e)
    if data is None:
        return JSONResponse({"error": f"no arena {aid}"}, status_code=404)
    return JSONResponse(data)


def api_bg_update_arena(request: Request) -> Response:
    """POST /api/battleground/arenas/{aid} — patch stance / target / cast / status.

    Every field is optional; omitted fields are left alone. Passing
    ``persona`` (or ``persona_instructions`` + ``persona_name``) re-snapshots
    the card body, and re-casting onto a custom card also clears the previous
    card's slug. ``reply_to`` names the captured post the agent should answer
    — pass ``""`` to clear it, since omitting it means "leave alone".
    """
    if not _authorized(request):
        return _unauthorized()
    aid = int(request.path_params["aid"])
    body = _body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)

    status = _clip(body.get("status"), 20)
    if status and status not in (ARENA_OPEN, ARENA_CLOSED):
        return JSONResponse(
            {"error": f"status must be '{ARENA_OPEN}' or '{ARENA_CLOSED}'"},
            status_code=400,
        )
    agent_id = _clip(body.get("agent_id"), 100)
    if agent_id and agent_id not in orch_preflight.SUPPORTED_CLIS:
        return JSONResponse(
            {
                "error": f"unknown agent_id {agent_id!r}",
                "supported": list(orch_preflight.SUPPORTED_CLIS),
            },
            status_code=400,
        )

    # An explicit empty reply_to clears the target; an absent one leaves it be.
    reply_to = _clip(body.get("reply_to"), 200)
    clear_reply_to = "reply_to" in body and reply_to is None
    if reply_to:
        try:
            existing = bg_get_arena(aid)
        except sqlite3.Error as e:
            return db_error(e)
        if existing is None:
            return JSONResponse({"error": f"no arena {aid}"}, status_code=404)
        if reply_to not in {p.get("id") for p in existing["arena"]["thread"]}:
            return JSONResponse(
                {"error": f"reply_to {reply_to!r} is not a post in this arena"},
                status_code=400,
            )

    cast = _resolve_persona(body)
    if isinstance(cast, Response):
        return cast
    persona_slug, persona_name, persona_body = cast

    try:
        arena = bg_update_arena(
            aid,
            stance=_clip(body.get("stance"), 4_000),
            reply_to=reply_to,
            clear_reply_to=clear_reply_to,
            agent_id=agent_id,
            persona_slug=persona_slug,
            persona_name=persona_name,
            persona_body=persona_body,
            # A custom card has no slug; drop any slug left from the card it
            # replaced rather than leaving the two halves disagreeing.
            clear_persona_slug=bool(persona_body and not persona_slug),
            status=status,
            # Sent when the panel's disclosure setting changes; absent = leave.
            disclosure=(_clip(body.get("disclosure"), 500) or "")
            if "disclosure" in body else None,
        )
    except sqlite3.Error as e:
        return db_error(e)
    if arena is None:
        return JSONResponse({"error": f"no arena {aid}"}, status_code=404)
    return JSONResponse({"arena": arena})


def api_bg_capture(request: Request) -> Response:
    """POST /api/battleground/arenas/{aid}/capture — fold in a re-capture.

    Body: ``{"thread": [...]}``. Known post ids are refreshed, new ones
    appended, so the agent sees replies that landed since the last capture
    without the arena being recreated.
    """
    if not _authorized(request):
        return _unauthorized()
    aid = int(request.path_params["aid"])
    body = _body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
    posts = _clean_posts(body.get("thread"))
    if isinstance(posts, str):
        return JSONResponse({"error": posts}, status_code=400)
    try:
        arena = bg_merge_thread(aid, posts)
    except sqlite3.Error as e:
        return db_error(e)
    if arena is None:
        return JSONResponse({"error": f"no arena {aid}"}, status_code=404)
    return JSONResponse({"arena": arena, "posts_added": arena["posts_added"]})


def api_bg_delete_arena(request: Request) -> Response:
    """POST /api/battleground/arenas/{aid}/delete — remove arena + drafts."""
    if not _authorized(request):
        return _unauthorized()
    aid = int(request.path_params["aid"])
    try:
        result = bg_delete_arena(aid)
    except sqlite3.Error as e:
        return db_error(e)
    if result is None:
        return JSONResponse({"error": f"no arena {aid}"}, status_code=404)
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# Drafts
# ---------------------------------------------------------------------------

def api_bg_verdict(request: Request) -> Response:
    """POST /api/battleground/drafts/{did}/verdict — the human-in-the-loop gate.

    Body: ``{"verdict": "approved"|"rejected"|"posted", "note": str?,
    "posted_text": str?}``.

    ``approved`` means the panel may type it into the page composer;
    ``posted`` is set afterwards, once a human has actually clicked the site's
    own submit button, with ``posted_text`` recording any edit the operator
    made. ``rejected`` + ``note`` reads to the agent as a revision brief.
    """
    if not _authorized(request):
        return _unauthorized()
    did = int(request.path_params["did"])
    body = _body(request)
    if body is None:
        return JSONResponse({"error": "body must be a JSON object"}, status_code=400)
    verdict = (_clip(body.get("verdict"), 20) or "").lower()
    if verdict not in DRAFT_VERDICTS:
        return JSONResponse(
            {"error": f"verdict must be one of {list(DRAFT_VERDICTS)}"},
            status_code=400,
        )
    try:
        draft = bg_set_verdict(
            did,
            verdict,
            note=_clip(body.get("note"), 4_000),
            posted_text=_clip(body.get("posted_text"), 50_000),
        )
    except sqlite3.Error as e:
        return db_error(e)
    if draft is None:
        return JSONResponse({"error": f"no draft {did}"}, status_code=404)
    return JSONResponse({"draft": draft})


# ---------------------------------------------------------------------------
# Roster (one round trip for the panel's pickers)
# ---------------------------------------------------------------------------

def api_bg_roster(request: Request) -> Response:
    """GET /api/battleground/roster — personas + CLI ids for the side panel.

    Debater roster only (``list_debater_personas`` excludes the reserved
    ``AI-Models`` cards), so the picker never offers "Claude Code" as a
    character to argue as.
    """
    if not _authorized(request):
        return _unauthorized()
    try:
        personas = [
            {"slug": p.slug, "name": p.name, "group": p.group}
            for p in orch_personas.list_debater_personas()
        ]
    except sqlite3.Error as e:
        return db_error(e)
    return JSONResponse({
        "personas": personas,
        "agents": list(orch_preflight.SUPPORTED_CLIS),
        "sites": list(KNOWN_SITES),
        "launch": {
            cli: {"dir": str(orch_seats.seat_dir(cli)), **CLI_LAUNCH[cli]}
            for cli in orch_preflight.SUPPORTED_CLIS
            if cli in CLI_LAUNCH
        },
    })


# ---------------------------------------------------------------------------
# Health (unauthenticated on purpose)
# ---------------------------------------------------------------------------

def api_bg_healthz(request: Request) -> Response:
    """GET /api/battleground/healthz — is this bridge usable, and how?

    Deliberately **outside** the bearer-token check: its whole job is telling
    the panel why a call might fail, and "the token is wrong" is one of the
    answers. It exposes no data — table names and a few booleans — and the
    CORS gate still limits which extension can read it to the configured one.
    ``token_required`` is always true since the token stopped being optional
    (kept so an older panel reads it right); ``token_configured`` says whether
    this server has one at all, without which every other call is refused.

    Returns::

        {"ok": bool, "db": bool, "schema": bool, "readonly": bool,
         "token_required": true, "token_configured": bool, "error": str?}
    """
    db_ok = schema_ok = False
    error: str | None = None
    try:
        bg_list_arenas(status=ARENA_OPEN)
        db_ok = schema_ok = True
    except sqlite3.Error as e:
        # "no such table" means the file is reachable but never initialised;
        # anything else means we couldn't read it at all. The raw text names
        # tables and paths, so it goes to the server log, not this open route.
        log.error("battleground healthz: %s", e)
        db_ok = "no such table" in str(e)
        error = "database not initialised" if db_ok else "database unavailable"

    payload: dict[str, Any] = {
        "ok": db_ok and schema_ok,
        "db": db_ok,
        "schema": schema_ok,
        "readonly": _is_public_readonly(),
        "token_required": True,
        "token_configured": bool(_bridge_token()),
    }
    if error:
        payload["error"] = error
    return JSONResponse(payload)
