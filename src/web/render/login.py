"""The ``/login`` page: the form that replaces the browser's Basic-auth dialog.

Its own minimal shell, no rail and no topbar: every link there would only
bounce back here. Shown only when ``AGENT_CHAT_BASIC_AUTH_PASSWORD`` is set.
"""

from __future__ import annotations

import html

from web.assets import MARK_SVG, stylesheets
from web.render.common import head_assets


def render_login(next_path: str, error: bool = False) -> str:
    err = ('<p class="login-err" role="alert">Wrong username or password.</p>'
           if error else "")
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>Sign in — Roundtable</title>
<meta name="theme-color" content="#060606" />
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
{head_assets(stylesheets("login"))}
</head><body class="login-body">
<main id="main" class="login-wrap">
<div class="login-card">
<span class="login-mark" aria-hidden="true">{MARK_SVG}</span>
<h1>Sign in to Roundtable</h1>
{err}
<form method="post" action="/login" class="login-form">
<input type="hidden" name="next" value="{html.escape(next_path, quote=True)}" />
<label for="login-user">Username</label>
<input id="login-user" name="username" type="text" autocomplete="username"
  autocapitalize="none" spellcheck="false" required autofocus />
<label for="login-pass">Password</label>
<input id="login-pass" name="password" type="password"
  autocomplete="current-password" required />
<button type="submit" class="btn btn-primary">Sign in</button>
</form>
</div>
</main>
</body></html>"""
