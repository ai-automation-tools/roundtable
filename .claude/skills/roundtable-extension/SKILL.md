---
name: roundtable-extension
description: Use when editing the Roundtable browser extension — anything under extension/, its manifests, icons, side panel, capture adapters or composer insertion — and when adding or changing a web UI page, since every app page also runs inside the extension's panel. Covers what belongs in the panel vs. the web UI, the framing rule, the version bump that publishes a release, and how to test it in a browser. Triggered by "the extension", "side panel", "the App view", "manifest.json", "capture.js", "a new page", "AGENT_CHAT_EXTENSION_IDS".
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
| **App** (`lib/app.js`) | The local web UI in a frame, with the app's own nav rail | Everything that doesn't need the browser tab |
| **This page** (the other modules) | Native panel UI | Only what needs the tab: capture, typing into a composer, using its title and URL |

**Build a feature in the web UI and the extension has it.** Never rebuild an app
page in the panel: that is a second copy to keep in step.

## When you change the web UI

- The page has to work at **360px wide inside a frame**. `test_extension_browser.py`
  opens every `_NAV_ITEMS` page that way and fails on sideways overflow, so a
  page in the nav is covered without editing the test.
- Don't rely on `window.top`, `alert()`/`confirm()` text, or a popup.
- A link off the app needs `target="_blank"`, or the other site loads in the
  panel's frame and is refused.
- If the change would be handier with the current tab's URL or title, add a
  prefill parameter to the page (`/orchestrate?topic=`) and a button under
  **This page** that opens it. A prefill never submits.

## When you change the extension

- **Bump `version` in both manifests together** for anything a user can notice.
  A new version on `main` publishes a GitHub release (`extension-release.yml`).
- Framing is allowed per id: `security.extension_frame_ancestors()` adds only
  ids in `AGENT_CHAT_EXTENSION_IDS`, on HTML pages only. Never widen it, and
  never send the bridge token into the frame: its requests are same-origin.
- New permissions need the owner's OK. The App view needed none.
- Icons are drawn from the app's mark: `extension/icons/make_icons.py`.

## Verify

```powershell
.\.venv\Scripts\python.exe tests\test_extension_browser.py   # skips without requirements-dev.txt
.\.venv\Scripts\python.exe tests\test_battleground.py
.\.venv\Scripts\python.exe tests\test_static_csp.py
```

The browser test covers the panel booting, the App view (sign-in, a write, every
nav page) and the topic prefill, in Chromium. **It does not cover** capture on a
live site, composer insertion, or anything in Firefox; say so when reporting.

## Docs, same PR

`homepage/docs/battleground.html` (the user guide), `extension/README.md`, the
`/extension` page (`src/web/render/extension.py`) and `docs/CHANGELOG.md`.
