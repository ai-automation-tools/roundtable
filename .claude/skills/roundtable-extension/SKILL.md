---
name: roundtable-extension
description: Use when editing the Roundtable browser extension — anything under extension/, its manifests, icons, side panel, capture adapters or composer insertion — and when adding or changing any app feature, since the extension's Quick access sidebar (the /panel page) should have it too. Covers what belongs in /panel vs. the extension, the framing rule, the version bump that publishes a release, and how to test it in a browser. Triggered by "the extension", "side panel", "sidebar", "quick access", "/panel", "panel.js", "manifest.json", "capture.js", "AGENT_CHAT_EXTENSION_IDS".
---

# Working on the Roundtable extension

Named **AgentBattleground** until 2027-01-01. "Battleground" is now only the
web-thread feature (arenas, drafts, the `/battleground` console, its bridge API,
env vars, tables and skill). The extension is **Roundtable**.

Read [`docs/maintainers/battleground.md`](../../../docs/maintainers/battleground.md)
first: the drafts-never-posts invariant and the `ext` alias rule are there.

## Two views, one rule for where a feature goes

| View | What it is | Put here |
|:---|:---|:---|
| **Quick access** (`lib/app.js`) | The app's `/panel` page in a frame: five tabs built for a sidebar | Everything that doesn't need the browser tab |
| **This page** (the other modules) | Native panel UI | Only what needs the tab: capture, typing into a composer, using its title and URL |

**Quick access has the app's features, not the app's UI.** The owner rejected the
full pages in a frame (2027-01-01). Never point the frame at a full page.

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
  `test_extension_browser.py` that uses the feature.
- If the current tab's URL or title would help, add a prefill (`/panel?topic=`) and a
  button under **This page**. A prefill never submits.
- Don't name a property on a DOM element `role`, `title` and so on: those are
  reflected attributes and turn what you store into a string.

## When you change the extension

- **Bump `version` in both manifests together** for anything a user can notice.
  A new version on `main` publishes a GitHub release (`extension-release.yml`).
- Framing is allowed per id: `security.extension_frame_ancestors()` adds only
  ids in `AGENT_CHAT_EXTENSION_IDS`, on HTML pages only. Never widen it, and
  never send the bridge token into the frame: its requests are same-origin.
- New permissions need the owner's OK. Quick access needed none.
- Icons are drawn from the app's mark: `extension/icons/make_icons.py`.

## Verify

```powershell
.\.venv\Scripts\python.exe tests\test_extension_browser.py   # skips without requirements-dev.txt
.\.venv\Scripts\python.exe tests\test_battleground.py
.\.venv\Scripts\python.exe tests\test_static_csp.py
```

The browser test covers the panel booting, sign-in, every Quick access tab
(a launch included, with the CLI checks stubbed) and the topic prefill, in Chromium.
**It does not cover** capture on a
live site, composer insertion, or anything in Firefox; say so when reporting.

## Docs, same PR

`homepage/docs/battleground.html` (the user guide), `extension/README.md`, the
`/extension` page (`src/web/render/extension.py`) and `docs/CHANGELOG.md`.
