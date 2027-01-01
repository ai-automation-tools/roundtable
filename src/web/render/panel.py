"""GET /panel — Roundtable as a quick-access sidebar.

What the browser extension's **Quick access** view shows. Not a narrow copy of
the app's pages: one small page with five tabs (Chats, New, Personas, Arenas,
Settings) holding the everyday actions, built by ``static/js/panel.js`` on the
same ``/api/*`` routes the full pages use. Anything long-form links out to the
full page in a browser tab.

It is served by the app rather than built into the extension so its requests
are same-origin: the sign-in and write secret apply as they do on any page, and
the extension never needs rights of its own over these routes.
"""

from __future__ import annotations

from typing import Any

from orchestrator import delivery as orch_delivery
from orchestrator.seeding import TOPIC_MAX_CHARS
from orchestrator.seats import MAX_SEATS_PER_CLI
from web.api.notifications import SERVICES
from web.assets import json_script, stylesheets
from web.assets import script as js_script
from web.render.common import FONTS_HEAD, _nav_svg
from web.render.orchestrate import conv_types_data, presets_data
from web.security import basic_auth_password

# (tab, label, icon). The tab is the URL fragment panel.js routes on.
TABS: tuple[tuple[str, str, str], ...] = (
    ("chats", "Chats", "chat"),
    ("new", "New", "orch"),
    ("personas", "Personas", "pers"),
    ("arenas", "Arenas", "arena"),
    ("settings", "Settings", "gear"),
)


def render_panel(clis: list[str], roster: list[dict[str, Any]]) -> str:
    """``clis`` are the tools this machine may seat; ``roster`` is
    ``[{"group", "personas": [{"slug", "name"}]}]``, as on /orchestrate."""
    tabs = "".join(
        f'<a href="#{key}" data-tab="{key}">{_nav_svg(icon)}<span>{label}</span></a>'
        for key, label, icon in TABS
    )
    data = json_script("panel-data", {
        "convTypes": conv_types_data(),
        "presets": presets_data(),
        "clis": clis,
        "roster": roster,
        "maxSeatsPerCli": MAX_SEATS_PER_CLI,
        "topicMax": TOPIC_MAX_CHARS,
        "delivery": orch_delivery.optin_offered(),
        "events": list(orch_delivery.EVENTS),
        "services": {k: {"label": s["label"], "target": s["target_label"],
                         "placeholder": s["placeholder"], "server": s.get("server", "")}
                     for k, s in SERVICES.items()},
        "signOut": bool(basic_auth_password()),
    })
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>Quick access — Roundtable</title>
<meta name="theme-color" content="#060606" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
{FONTS_HEAD}{js_script("boot")}{stylesheets("tokens", "panel")}
</head><body>
<h1 class="sr">Roundtable quick access</h1>
<nav class="tabs" aria-label="Quick access">{tabs}</nav>
<main id="main" tabindex="-1"></main>
<p id="toast" role="status"></p>
<noscript>This page needs JavaScript. <a href="/conversations">Open the full app</a>.</noscript>
{data}{js_script("panel")}
</body></html>"""
