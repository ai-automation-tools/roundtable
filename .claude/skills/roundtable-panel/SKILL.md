---
name: roundtable-panel
description: Use when adding or changing any app feature, since the browser sidebar (the /panel page) should have it too, and when editing /panel itself, the /extension page, or how the server trusts the browser extension. Covers what belongs in /panel, the framing rule and how to test it. Triggered by "side panel", "sidebar", "quick access", "/panel", "panel.js", "the extension", "AGENT_CHAT_EXTENSION_IDS".
---

# Working on the sidebar page

The Roundtable browser extension has its own private repo since 2027-01-01. It shows this app's `/panel` page as its
**Quick access** view, and talks to the bridge (`/api/battleground/*`) for captured threads. This repo owns both of
those; the panel's own code, the site adapters and the manifests are in the extension's repo. Never link that repo
from here: the extension is published, its code is not.

Read [`docs/maintainers/battleground.md`](../../../docs/maintainers/battleground.md) first: the drafts-never-posts
invariant and the bridge's trust rules are there.

**Quick access has the app's features, not the app's UI.** The owner rejected the full pages in a frame (2027-01-01).
Never make the extension frame a full page.

## When you add or change an app feature

Add it to `/panel` in the same PR:

- `src/web/static/js/panel.js` holds the tabs (`VIEWS`), each a function over the
  same `/api/*` routes the full page uses. A new tab is also a row in `TABS`
  (`src/web/render/panel.py`). The extension needs no release for either.
- **Keep the everyday action, link out for the rest.** A long form, an import or a
  rarely used setting gets a `full(...)` link, which opens the page in a tab.
- Insert values as text (`h()` does). Only server-rendered message bodies are HTML.
- No `alert`/`confirm`/`prompt`: use `toast()` and `confirmButton()`.
- It has to fit **360px** with no sideways scroll. Add a step to
  `test_panel_browser.py` that uses the feature.
- The extension prefills the launch form with `/panel?topic=`. A prefill never submits.
- Don't name a property on a DOM element `role`, `title` and so on: those are
  reflected attributes and turn what you store into a string.

## When you change what the extension relies on

- Framing is allowed per id: `security.extension_frame_ancestors()` adds only
  ids in `AGENT_CHAT_EXTENSION_IDS`, on HTML pages only. Never widen it.
- An installed extension updates on its own schedule, so a bridge route or a `/panel` parameter it uses can't be
  renamed or removed in one step. `KNOWN_SITES` gains a label before the adapter that sends it ships.

## Verify

```powershell
.\.venv\Scripts\python.exe tests\test_panel_browser.py   # skips without requirements-dev.txt
.\.venv\Scripts\python.exe tests\test_battleground.py
.\.venv\Scripts\python.exe tests\test_static_csp.py
```

The browser test covers `/panel` as a page: sign-in, every tab (a launch included, with the CLI checks stubbed) and
the topic prefill. The page inside the real extension is tested in the extension's repo, against this repo's `main`.

## Docs, same PR

`homepage/docs/battleground.html` (the user guide), the `/extension` page (`src/web/render/extension.py`) and
`docs/CHANGELOG.md`.
