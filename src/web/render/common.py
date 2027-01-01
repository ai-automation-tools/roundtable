"""Shared rendering helpers: Markdown, the page shell, icons, cast labels."""

from __future__ import annotations

import html
import json
from typing import Any

from markdown_it import MarkdownIt

from web.assets import MARK_SVG, stylesheets
from web.assets import script as js_script
from web.security import _is_public_readonly, basic_auth_password, csp_nonce


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------
# `gfm-like` preset gives us tables, strikethrough, and linkify (auto-linking
# bare URLs) out of the box — all features agents reach for without thinking.
# `html: False` overrides the preset default to reject raw HTML in source,
# which is the strict allowlist the Roadmap called for. `breaks: True`
# converts single newlines to <br> so the rendered output keeps the chat-like
# feel of the pre-Markdown plain-text era.

_md = MarkdownIt("gfm-like", {"html": False, "breaks": True})

# `gfm-like` turns linkify ON, and markdown-it-py raises *at render time* — not
# at import — when `linkify-it-py` is missing. That failure mode is the worst
# kind: the homepage renders (no URLs in it), so the app and its health check
# both look fine, while every transcript carrying a link answers 500. It
# happened here for real, on a server started with the system interpreter
# instead of the venv.
#
# So prove the renderer works on the one input that exercises the optional
# dependency, at import, and refuse to serve a half-working app. This costs one
# render per boot and turns a silent 500-per-transcript into a message naming
# the fix.
try:
    _md.render("https://example.com")
except Exception as e:  # noqa: BLE001 — re-raised below with the actionable text
    raise RuntimeError(
        f"Markdown rendering is broken at startup ({type(e).__name__}: {e}). "
        "This usually means the server was started with the wrong Python: "
        "`gfm-like` needs `linkify-it-py`, which is pinned in requirements.txt "
        "but is not in a bare system interpreter. Start it with the venv — "
        r".\.venv\Scripts\python.exe src\web_ui.py"
    ) from e


def _link_open_renderer(self, tokens, idx, options, env):
    """Add target='_blank' rel='noopener noreferrer' to all rendered links.
    Keeps clicks on agent-emitted URLs from yanking the operator out of the
    conversation, and the rel attrs neutralize tab-napping risks.
    """
    tokens[idx].attrSet("target", "_blank")
    tokens[idx].attrSet("rel", "noopener noreferrer")
    return self.renderToken(tokens, idx, options, env)


_md.add_render_rule("link_open", _link_open_renderer)


def _heading_renderer(self, tokens, idx, options, env):
    """Shift a heading down by ``env["shift"]`` levels (capped at h6) so a
    message's or a card's headings nest under the page's own instead of
    competing with its h1 (audit RT-40). ``md-hN`` keeps the authored level,
    which the CSS sizes by, so the shift doesn't restyle it."""
    shift = (env or {}).get("shift", 0)
    tok = tokens[idx]
    if shift:
        level = int(tok.tag[1])
        if tok.nesting == 1:
            tok.attrJoin("class", f"md-h{level}")
        tok.tag = f"h{min(level + shift, 6)}"
    return self.renderToken(tokens, idx, options, env)


_md.add_render_rule("heading_open", _heading_renderer)
_md.add_render_rule("heading_close", _heading_renderer)

# The heading level markdown is rendered beneath (its top heading becomes the
# next level down).
MESSAGE_HEADING_LEVEL = 3   # page h1 > "Conversation" h2 > speaker h3 > content
CARD_HEADING_LEVEL = 2      # page h1 > "Cast" / "The card" h2 > card content


def render_markdown(text: str, nest_under: int = 0) -> str:
    """Render a single message's content as safe HTML.

    Server-side only. The output is trusted by the browser without further
    escaping (the JS uses `innerHTML` for content_html). Safety relies on
    `html: False` plus markdown-it-py's URL-scheme validator (which rejects
    `javascript:` etc. in link hrefs). With ``nest_under=N`` the content's top
    heading renders as h(N+1) and the rest keep their distance from it, so
    `##`-first content doesn't skip a level (see ``_heading_renderer``).
    """
    env: dict = {"shift": 0}
    tokens = _md.parse(text or "", env)
    if nest_under:
        levels = [int(t.tag[1]) for t in tokens if t.type == "heading_open"]
        if levels:
            env["shift"] = nest_under + 1 - min(levels)
    return _md.renderer.render(tokens, _md.options, env)

# The persona explorer — browse, read and download persona cards. In-app since
# 2026-11-06; it replaced the static Persona Registry on the AI-Automation-Library
# site. Downloaded cards go back in through /personas/manage ("Import").
#
# The registry is a standalone site, not a page of the app: its own hostname
# (another Fly cert on the hosted mirror; RegistryHostMiddleware serves only the
# explorer there and bounces every other path to the demo), its own chrome
# (_registry_layout — no rail, no palette). The app links OUT to it, everywhere.
PUBLIC_REGISTRY_HOST = "personas.ai-automation-tools.dev"
PUBLIC_REGISTRY_URL = f"https://{PUBLIC_REGISTRY_HOST}"
REGISTRY_URL = PUBLIC_REGISTRY_URL
DEMO_URL = "https://roundtable-demo.ai-automation-tools.dev"
PRODUCT_URL = "https://roundtable.ai-automation-tools.dev"

# Repo home — the topbar's far-right GitHub button and a palette entry.
GITHUB_URL = "https://github.com/ai-automation-tools/roundtable"
# The user docs. A link that sends a user to documentation goes here, never to a repo guide.
DOCS_URL = "https://roundtable.ai-automation-tools.dev/docs"

# Shared web fonts + preconnects. Identical on the _layout() shell and the
# homepage; kept here so the two <head>s can't drift apart.
_FONTS_CSS = (
    "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700"
    "&family=JetBrains+Mono:wght@400;500;700;800&display=swap"
)
# The font stylesheet no longer blocks first paint (audit RT-41): it is
# preloaded, js/boot.js inserts the stylesheet (script-inserted, so it doesn't
# block render), and the system fallback in every font-family stack shows until
# it lands. <noscript> keeps it for no-JS visitors.
FONTS_HEAD = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    f'<link rel="preload" as="style" href="{_FONTS_CSS}" data-font-css>'
    f'<noscript><link rel="stylesheet" href="{_FONTS_CSS}"></noscript>'
)


def head_assets(page_head: str = "", base: str = "base", last: str = "") -> str:
    """The <head> tail every document shares, in cascade order: the font
    preload, js/boot.js (theme + `js` class before first paint — it must
    precede every stylesheet), the shell stylesheets, the page's own head
    (``page_head``: its stylesheet links, maybe a script), light.css so its
    `html.light` overrides win, then ``last``.

    ``base`` is ``"base"`` for the ``_layout()`` shell and ``"home"`` for the
    homepage; both compose tokens.css + topbar.css first."""
    return (FONTS_HEAD + js_script("boot")
            + stylesheets("tokens", "topbar", base) + page_head
            + stylesheets("light") + last)

# Feather-style stroke icons for the nav row (MIT). Inline rather than a CDN
# icon font — the local operator's page must render with no network.
_NAV_ICONS = {
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "orch": (
        '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/>'
        '<line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/>'
        '<line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/>'
        '<line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/>'
        '<line x1="17" y1="16" x2="23" y2="16"/>'
    ),
    "pers": (
        '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
        '<path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
    "reg": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>'
    ),
    # Card with a portrait — the persona registry (a separate site), so it
    # doesn't share the people icon with this app's own Personas page.
    "idcard": (
        '<rect x="2.5" y="4.5" width="19" height="15" rx="2"/><circle cx="8.5" cy="11" r="2.3"/>'
        '<path d="M5 16.5c.6-1.7 2-2.6 3.5-2.6s2.9.9 3.5 2.6"/>'
        '<line x1="14.5" y1="10" x2="18.5" y2="10"/><line x1="14.5" y1="13.5" x2="18.5" y2="13.5"/>'
    ),
    "home": (
        '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
        '<polyline points="9 22 9 12 15 12 15 22"/>'
    ),
    "res": '<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>',
    "logout": (
        '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/>'
        '<polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>'
    ),
    # Puzzle piece — the browser extension.
    "extn": (
        '<path d="M10 3.5a2 2 0 1 1 4 0V5h3a1 1 0 0 1 1 1v3h1.5a2 2 0 1 1 0 4H18v3a1 1 0 0 1-1 1h-3v1.5'
        'a2 2 0 1 1-4 0V17H7a1 1 0 0 1-1-1v-3H4.5a2 2 0 1 1 0-4H6V6a1 1 0 0 1 1-1h3z"/>'
    ),
    # Terminal prompt — kept for the standalone CLI-setup renderer.
    "setup": '<polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/>',
    # Gear — /settings, which now holds CLI tools, notifications and delivery.
    "gear": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
        'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09'
        'A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83'
        'l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83'
        'l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83'
        'l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    # Bell — "tell me when a run finishes or gets stuck".
    "bell": (
        '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/>'
        '<path d="M13.73 21a2 2 0 0 1-3.46 0"/>'
    ),
    # Crosshair — the arena console. Deliberately next to the puzzle piece:
    # /extension explains the browser extension, /battleground is its arena console.
    "arena": (
        '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.4"/>'
        '<line x1="12" y1="1.5" x2="12" y2="5"/><line x1="12" y1="19" x2="12" y2="22.5"/>'
        '<line x1="1.5" y1="12" x2="5" y2="12"/><line x1="19" y1="12" x2="22.5" y2="12"/>'
    ),
}


def _nav_svg(name: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{_NAV_ICONS[name]}</svg>"
    )


# The nav rail, top to bottom. (key, label, href, icon, css-class, external?)
# `key` is what callers pass as active= to light the current page. Home leads:
# the rail reads as a hierarchy, not a toolbar, so the root belongs at the top.
#
# The rail is deliberately in TWO tables. `_NAV_ITEMS` is this app — pages this
# server renders and the operator acts on. `_RESOURCE_NAV_ITEMS` is everything
# else: reference material and off-site links. They used to sit in one undifferentiated column,
# which made an external link look like a page of this app. `_sidebar()` renders the
# second group under a labelled separator so the distinction is visible rather
# than implied by the little ↗ marker alone.
_NAV_ITEMS: tuple[tuple[str, str, str, str, str, bool], ...] = (
    ("home", "Home", "/", "home", "btn-home", False),
    ("conversations", "Conversations", "/conversations", "chat", "btn-conv", False),
    ("orchestrate", "Orchestrate", "/orchestrate", "orch", "btn-orch", False),
    ("personas", "Personas", "/personas/manage", "pers", "btn-pers", False),
    ("extension", "Browser extension", "/extension", "extn", "btn-extn", False),
    ("battleground", "Battleground", "/battleground", "arena", "btn-arena", False),
    ("settings", "Settings", "/settings", "gear", "btn-setup", False),
)

# Reference + third-party destinations. "Resources" points at `/#resources`
# rather than a bare `#resources` fragment precisely so it can live here: as an
# in-page anchor it scrolled to nothing from every page but the homepage, which
# is why it used to be passed in through `extra_nav`.
_RESOURCE_NAV_ITEMS: tuple[tuple[str, str, str, str, str, bool], ...] = (
    ("registry", "Persona registry", PUBLIC_REGISTRY_URL, "idcard", "btn-preg", True),
    ("resources", "Resources", "/#resources", "res", "btn-res", False),
)

_GH_MARK = (
    '<svg viewBox="0 0 16 16" width="17" height="17" fill="currentColor" aria-hidden="true">'
    '<path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49'
    "-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 "
    "1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36"
    "-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 "
    "1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 "
    '1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0016 8c0-4.42-3.58-8-8-8z"></path></svg>'
)

# Light / dark switch, the last thing in the topbar's right cluster. Icons are
# lucide's sun and moon, copied verbatim. aria-pressed is rendered for the
# default (dark) and corrected by initTheme() in js/shell.js; which half LOOKS lit
# comes from the <html> class, so a stored `light` never paints wrong first.
_THEME_TOGGLE = (
    '<div class="theme-toggle" role="group" aria-label="Theme">'
    '<button type="button" class="theme-btn" data-theme-set="light" aria-pressed="false" '
    'aria-label="Light theme" title="Light theme">'
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/>'
    '<path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/>'
    '<path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>'
    "</svg></button>"
    '<button type="button" class="theme-btn" data-theme-set="dark" aria-pressed="true" '
    'aria-label="Dark theme" title="Dark theme">'
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 '
    '8.268 8.268c.344-.215.825-.004.803.401"/>'
    "</svg></button></div>"
)

# The palette dialog. _topbar() emits it once per page, directly after the bar,
# followed by js/shell.js (the palette, the live pill, reveals).
_CMDK_HTML = """
<div class="cmdk" id="cmdk" hidden>
  <div class="cmdk-scrim" data-cmdk-close></div>
  <div class="cmdk-panel" role="dialog" aria-modal="true" aria-label="Search Roundtable">
    <div class="cmdk-field">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
      <input id="cmdk-input" type="text" role="combobox" aria-expanded="true" aria-controls="cmdk-list" aria-label="Search Roundtable"
             aria-autocomplete="list" autocomplete="off" spellcheck="false"
             placeholder="Search conversations, personas, pages&hellip;" />
      <kbd>Esc</kbd>
    </div>
    <ul class="cmdk-list" id="cmdk-list" role="listbox" aria-label="Results"></ul>
    <div class="cmdk-foot">
      <span><kbd>&uarr;</kbd><kbd>&darr;</kbd> navigate</span>
      <span><kbd>&crarr;</kbd> open</span>
      <span class="cmdk-count" id="cmdk-count"></span>
    </div>
  </div>
</div>
"""


def _sidebar(
    active: str = "",
    extra_nav: tuple[tuple[str, str, str, str, str, bool], ...] = (),
) -> str:
    """The universal navigation rail — a 64px icon column down the left.

    This is the app's navigation. It's the same on every page, which is the
    point: nav that never moves. It's ``position:fixed`` (see css/topbar.css
    ``.siderail``) rather than a grid column, because /conversations and
    /personas already own their own scrolling rails and full-height panes — a
    fixed rail insets them with one ``margin-left`` instead of rewriting their
    layout, and it sits beside their rails rather than fighting them.

    ``active`` is a key from ``_NAV_ITEMS``: it lights that row and marks it
    ``aria-current``.

    The rail opens with the **brand row** — the mark and wordmark (a link home,
    the artwork the browser tab shows) with the collapse toggle beside it. That
    identity used to sit in the topbar's left corner; it belongs at the top of
    the navigation it labels, and the toggle rides with it because collapsing
    the rail is chrome for the rail, not one more destination.

    **Expanded by default**, showing each destination's title; the toggle
    collapses it to icons and persists that in ``localStorage`` under
    ``ab-rail`` (restored by ``js/boot.js`` before first paint, so it can't flash
    open and snap shut). Collapsed, the title moves to a hover tooltip — but it
    is *always* on ``aria-label`` too, so the rail never depends on hover or on
    CSS to be identifiable.

    The rail has two fixed sections: this app's pages (``_NAV_ITEMS``), then
    reference and third-party destinations (``_RESOURCE_NAV_ITEMS``) under a
    labelled separator. The label is hidden when the rail is collapsed, where
    the separator alone carries the grouping.

    ``extra_nav`` takes rows in ``_NAV_ITEMS`` shape and appends them at the
    very bottom, for links that exist on exactly one page. Nothing uses it
    today — the homepage's ``#resources`` jump graduated into the shared
    resources table once it was repointed at ``/#resources`` — but the hook
    stays for the next page-specific destination.
    """

    def btn(row: tuple[str, str, str, str, str, bool]) -> str:
        key, label, href, icon, cls, external = row
        attrs = ' target="_blank" rel="noopener noreferrer"' if external else ""
        tip = f"{label} &#8599;" if external else label
        aria = ' aria-current="page"' if key == active else ""
        on = " is-active" if key == active else ""
        arrow = ' <span class="rail-ext" aria-hidden="true">&#8599;</span>' if external else ""
        return (
            f'<a class="rail-btn {cls}{on}" href="{href}"{attrs}{aria} '
            f'data-tip="{tip}" aria-label="{label}">{_nav_svg(icon)}'
            f'<span class="rail-lbl">{label}{arrow}</span></a>'
        )

    items = "".join(btn(r) for r in _NAV_ITEMS)
    items += (
        '<span class="rail-sep" aria-hidden="true"></span>'
        '<span class="rail-glabel">Resources</span>'
        + "".join(btn(r) for r in _RESOURCE_NAV_ITEMS)
    )
    if extra_nav:
        items += '<span class="rail-sep" aria-hidden="true"></span>'
        items += "".join(btn(r) for r in extra_nav)
    if basic_auth_password():  # signed in through /login: offer the way out
        items += '<span class="rail-sep" aria-hidden="true"></span>'
        items += btn(("logout", "Sign out", "/logout", "logout", "btn-logout", False))
    brand = (
        '<div class="rail-brand">'
        '<a class="rail-mark" href="/" aria-label="Roundtable &mdash; home">'
        f'<span class="glyph" aria-hidden="true">{MARK_SVG}</span>'
        '<span class="rail-lbl">Roundtable</span></a>'
        '<button type="button" class="rail-toggle" id="rail-toggle" '
        'aria-label="Collapse sidebar" title="Collapse sidebar" aria-expanded="true">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<rect x="3" y="3" width="18" height="18" rx="2.5"/>'
        '<line x1="9.5" y1="3" x2="9.5" y2="21"/></svg>'
        "</button></div>"
    )
    return f'<nav class="siderail" aria-label="Main">{brand}{items}</nav>'


def _topbar(crumbs_html: str = "") -> str:
    """The one topbar, rendered by every page.

    Full-bleed: the breadcrumb sits in the literal left corner and the actions
    in the right one (see css/topbar.css — ``.topbar-inner`` has no max-width, and
    ``.topbar-right`` is pushed out by ``margin-left:auto``).

    Neither navigation nor identity is here: both live in ``_sidebar()`` — the
    mark and wordmark moved to the top of the rail, beside the collapse
    toggle. The bar carries the breadcrumb, status (live pill), and the two
    thing that isn't a destination: search. The repo link moved to the source
    bar above this one, where every site in the org keeps it.

    The live pill renders idle and is corrected within a tick by the polling
    script — server-rendering a count here would only bake in a number that
    goes stale the moment a debate ends.

    The homepage used to hand-maintain its own near-identical <header>; both it
    and ``_layout()`` now call this, so the bar cannot drift between them.
    """
    crumb_block = f'<span class="crumb">{crumbs_html}</span>' if crumbs_html else ""
    return f"""<div class="topbar">
  <div class="topbar-inner">
    {crumb_block}
    <div class="topbar-right">
      <a class="live-pill idle" id="ab-live" href="/conversations">
        <span class="dot" aria-hidden="true"></span><span class="live-txt">system online</span>
      </a>
      <button type="button" class="cmdk-trigger" data-cmdk-open aria-label="Search Ctrl K" aria-keyshortcuts="Control+K">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        <span class="cmdk-trigger-txt">Search</span>
        <kbd>Ctrl K</kbd>
      </button>
      {_THEME_TOGGLE}
    </div>
  </div>
</div>
{_CMDK_HTML}{js_script("shell", github=GITHUB_URL)}"""


def consent_script() -> str:
    """The shared consent gate's <script> tag, or ``""`` locally.

    Gated on the **same** flag as :func:`source_bar`, so it ships only on the
    hosted mirror. A local instance is one operator reading their own SQLite
    file: there is no third party to consent to, and the page is expected to
    render with no network at all, which a CDN script tag would quietly break.

    The banner itself lives once, at ai-automation-tools.dev/consent.js, and is
    shared by every site on the domain — accepting on any of them covers this one.
    """
    if not _is_public_readonly():
        return ""
    return (f'<script src="https://ai-automation-tools.dev/consent.js" defer '
            f'nonce="{csp_nonce()}"></script>')


def source_bar() -> str:
    """The shared source bar: the strip across the very top of every page.

    Every site in the ai-automation-tools org carries this in the same place —
    full width at the top, a note on the left, the repo link in the right
    corner — so a visitor who finds one of them knows where the source is on
    all of them. Rendered by ``_layout()`` (so every inner page carries it) and
    by the homepage template, as the **first** element in <body>: the rail and
    the topbar are both offset below it.

    The repo link is unconditional. The note beside it is not: it keys off the
    **same** env flag ``ReadOnlyMiddleware`` enforces on, so what the page
    promises and what the server does cannot drift — if the note is showing,
    mutations 403, and if mutations 403, the note is showing.

    Deliberately not dismissible. Someone arriving on a shared
    ``/conversations/<id>`` link has no other cue that Stop, Delete and the
    persona editor in front of them are going to fail, and a notice they can
    hide is a notice that isn't there for the next person on the same link.
    """
    note = ""
    if _is_public_readonly():
        note = (
            '<p class="src-note"><strong>Read-only demo</strong> &middot; this hosted '
            "mirror shows real conversations but can't run them.</p>"
        )
    return (
        '<div class="src-bar">'
        f"{note}"
        f'<a class="src-link" href="{GITHUB_URL}" target="_blank" rel="noopener noreferrer">'
        f"{_GH_MARK}<span>View source</span></a>"
        "</div>"
    )


DEFAULT_DESCRIPTION = ("Roundtable: CLI coding agents from different vendors hold "
                       "structured, turn-based conversations over one MCP server.")


def _layout(
    title: str,
    crumbs_html: str,
    body_html: str,
    head_extras: str = "",
    active: str = "",
    description: str = "",
) -> str:
    """The shell every page but the homepage renders into.

    ``crumbs_html`` **defaults to the page title**. Nine of the eleven call
    sites passed ``""`` and got a topbar with nothing in it but the wordmark,
    so the bar said the same thing on /settings as on /battleground and the
    only "where am I" signal was the lit rail row. Deriving it costs no call
    site an argument, and the two pages that want something richer (/personas,
    an arena) still pass their own and win.
    """
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)} — Roundtable</title>
<meta name="description" content="{html.escape(description or DEFAULT_DESCRIPTION, quote=True)}" />
<meta name="theme-color" content="#060606" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
{head_assets(head_extras)}
</head><body>
<a class="skip-link" href="#main">Skip to content</a>
{source_bar()}
{_topbar(crumbs_html or f'<strong>{html.escape(title)}</strong>')}
{_sidebar(active)}
<main id="main" tabindex="-1">{body_html}</main>
{consent_script()}
</body></html>"""

def _registry_layout(title: str, crumbs_html: str, body_html: str, head_extras: str = "") -> str:
    """The persona registry's own shell: the org source bar and a slim header
    (registry name, a link out to Roundtable, the theme switch) — no rail, no
    palette, no live pill. The registry is a separate site the app links to,
    so nothing on it may read as a page of the app."""
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)} — Agent Personas</title>
<meta name="description" content="Agent Personas: the character cards Roundtable's CLI agents can take on in a debate, podcast or collaboration." />
<meta name="theme-color" content="#060606" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
{head_assets(head_extras, last=stylesheets("registry"))}
</head><body>
<a class="skip-link" href="#main">Skip to content</a>
{source_bar()}
<div class="topbar"><div class="topbar-inner">
  <a class="reg-brand" href="/personas">{MARK_SVG}<span>Agent Personas</span></a>
  <span class="crumb">{crumbs_html}</span>
  <div class="topbar-right">
    <a class="reg-out" href="{DEMO_URL if _is_public_readonly() else '/'}">&larr; Roundtable</a>
    {_THEME_TOGGLE}
  </div>
</div></div>
{js_script("shell")}
<main id="main" tabindex="-1">{body_html}</main>
{consent_script()}
</body></html>"""


def _conv_cast_label(c: dict[str, Any]) -> str:
    """Display label for a conversation's participants on the homepage 'latest'
    list: persona names (' · '-joined) when the conversation recorded a cast in
    ``participant_personas``, else the raw agent ids. Returns a plain (unescaped)
    string for the caller to escape."""
    participants = [str(p) for p in (c.get("participants") or [])]
    raw = c.get("participant_personas")
    personas: Any = raw
    if isinstance(raw, str) and raw:
        try:
            personas = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            personas = None
    if isinstance(personas, dict) and personas:
        order = participants or list(personas.keys())
        names: list[str] = []
        for aid in order:
            entry = personas.get(aid)
            if isinstance(entry, dict) and entry.get("persona_name"):
                names.append(str(entry["persona_name"]))
            else:
                names.append(str(aid))
        if names:
            return " · ".join(names)
    return ", ".join(participants)


def _conv_debaters(c: dict[str, Any]) -> list[str]:
    """The individual debater display names for a conversation: persona names
    when a cast is recorded in ``participant_personas``, else the raw agent ids.
    List form of ``_conv_cast_label`` — the featured panel needs the names split
    out to draw a monogram per debater."""
    participants = [str(p) for p in (c.get("participants") or [])]
    raw = c.get("participant_personas")
    personas: Any = raw
    if isinstance(raw, str) and raw:
        try:
            personas = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            personas = None
    if isinstance(personas, dict) and personas:
        order = participants or list(personas.keys())
        names: list[str] = []
        for aid in order:
            entry = personas.get(aid)
            if isinstance(entry, dict) and entry.get("persona_name"):
                names.append(str(entry["persona_name"]))
            else:
                names.append(str(aid))
        if names:
            return names
    return participants

def _conv_debater_casts(c: dict[str, Any]) -> list[tuple[str, str]]:
    """``(display name, persona slug)`` per debater — slug ``""`` when no persona
    was recorded. The featured panel needs the slug alongside the name to resolve
    an avatar image (``web.avatars.avatar_url``). Slug-carrying twin of
    :func:`_conv_debaters`."""
    participants = [str(p) for p in (c.get("participants") or [])]
    raw = c.get("participant_personas")
    personas: Any = raw
    if isinstance(raw, str) and raw:
        try:
            personas = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            personas = None
    if isinstance(personas, dict) and personas:
        order = participants or list(personas.keys())
        out: list[tuple[str, str]] = []
        for aid in order:
            entry = personas.get(aid)
            if isinstance(entry, dict) and entry.get("persona_name"):
                out.append((str(entry["persona_name"]), str(entry.get("persona_slug") or str(aid))))
            else:
                # No persona → the agent id doubles as its CLI brand-avatar slug.
                out.append((str(aid), str(aid)))
        if out:
            return out
    return [(p, p) for p in participants]


def _initials(name: str) -> str:
    """Monogram for the persona avatar: first letters of the first two words."""
    parts = [p for p in (name or "").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


# Small inline stroke icons (Feather, MIT) reused across the persona console.
# Kept inline rather than pulling an icon-library CDN dep into this single-file
# Starlette app (the page must work offline for the local operator).
_PM_ICONS = {
    "search": '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    "folder": '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    "edit": '<path d="M17 3a2.83 2.83 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/><line x1="15" y1="5" x2="19" y2="9"/>',
    "copy": '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "trash": '<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    "doc": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
}


def _pm_svg(name: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{_PM_ICONS[name]}</svg>'
    )

def _render_generic_404(path: str) -> str:
    body = (
        '<div class="empty" style="padding:64px 24px;text-align:center;display:flex;'
        'flex-direction:column;align-items:center;gap:4px;">'
        '<div style="font-family:\'JetBrains Mono\',ui-monospace,monospace;font-size:40px;'
        'font-weight:800;color:var(--accent);line-height:1;">404</div>'
        '<h1 style="margin:10px 0 2px;font-size:1.5em;">Page not found</h1>'
        f'<p style="color:var(--muted);margin:0;">Nothing lives at <code>{html.escape(path)}</code>.</p>'
        '<div style="margin-top:20px;display:flex;gap:10px;flex-wrap:wrap;justify-content:center;">'
        '<a class="btn btn-primary" href="/conversations">Browse conversations</a>'
        '<a class="btn" href="/">Home</a></div>'
        '</div>'
    )
    return _layout("Not found", "", body)
