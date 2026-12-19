"""/api/* route handlers for the web UI.

Handlers are plain ``def`` (audit RT-28): Starlette runs them in its threadpool,
so synchronous SQLite (a 10 s busy timeout), file and HTTP work can't stall the
event loop and every other request with it. ``request_json`` reads the body from
inside such a handler. Only the SSE stream and the streamed ingest stay async.
"""

import logging
from typing import Any

import anyio.from_thread
from starlette.requests import Request
from starlette.responses import JSONResponse

log = logging.getLogger("roundtable.web")


def db_error(e: Exception) -> JSONResponse:
    """A database failure as a fixed ``{error, code}`` 500. The exception text
    (SQL, table names, file paths) goes to the server log, never the client."""
    log.error("database error: %s", e)
    return JSONResponse({"error": "database error", "code": "db_error"}, status_code=500)


def request_json(request: Request) -> Any:
    """``await request.json()`` for a sync handler running in the threadpool.
    Raises what ``request.json()`` raises (``ValueError`` on a bad body)."""
    return anyio.from_thread.run(request.json)


def request_form(request: Request) -> Any:
    """``await request.form()`` for a sync handler (the ``/login`` form)."""
    return anyio.from_thread.run(request.form)
