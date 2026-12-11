<div align="center">

# ⚙️ Settings

**Why `/settings` is built the way it is**

</div>

---

> [!NOTE]
> **Using the page?** The user guide is [Settings](https://roundtable.ai-automation-tools.dev/docs/settings.html)
> on the docs site: the three tabs, the old links, and what is deliberately not a setting. This file is the
> developer half: the design calls behind it and where they are pinned.

`GET /settings` is one tab strip over the three per-machine config files in `config/`. It replaced a `/setup`
page, a `/notifications` page and hand-editing JSON for the delivery sinks. Each tab body comes from the module
that owns it (`setup.setup_body`, `notifications.notifications_body`, `_delivery_body` in
`web/render/settings.py`), so each form still lives next to the API it posts to.

---

## Why the tabs are server-side

`?tab=clis` is a real URL and each tab is a plain link, which buys three things for no JavaScript:

- **No id collisions.** Only the selected tab's markup and script reach the page. Three forms written months
  apart never have to agree on a naming prefix, and `tests/` — which asserts on rendered HTML strings and
  [cannot see form JS](web-ui.md) — keeps working the way it always did.
- **Bookmarks and the back button work.** A link to the Delivery tab is a link to the Delivery tab.
- **A small page.** All three forms at once is ~600 lines of markup.

An unknown `?tab=` value falls back to the first tab rather than 404ing — a mistyped link is a mistake, not an
error condition.

## The old URLs still work

`/setup` and `/notifications` **302** to their tabs. They were their own pages for months and are linked from the
CHANGELOG and whatever bookmarks people have. A redirect costs one route.

`LEGACY_PATHS` in `web/render/settings.py` is the map, and a test pins every entry in it to a tab that actually
exists.

## What is not a setting

The rule: a setting goes on this page when it is a **per-machine preference with a file behind it**. A secret, a
deployment posture or a launch argument stays in the environment. The table of what that keeps off the page, and
why, is on the docs site: [Settings › What isn't a setting](https://roundtable.ai-automation-tools.dev/docs/settings.html#what-isnt-a-setting).
A new env var that someone might want on this page gets a row there.

## Hosted

Every tab renders an explainer instead of a form (`_render_settings_readonly()`), the same call as
[`/orchestrate`](web-ui.md) and [`/battleground`](battleground.md). The tab strip still renders.

The POSTs (`/api/setup`, `/api/setup/seats`, `/api/notifications`, `/api/notifications/test`,
`/api/settings/delivery`) are non-safe methods, so `ReadOnlyMiddleware` 403s them without needing a path list —
`tests/test_web_readonly.py` names each one anyway, so a refactor can't quietly drop one.

---

## 🔗 Related

| Doc | Why |
|:---|:---|
| [`cli-setup.md`](cli-setup.md) | The CLI tools tab: detect-vs-declare, the declaration file, the seat planner. |
| [`notifications.md`](notifications.md) | The Notifications tab's code: the merge-on-save, the masking, the body modes. |
| [`delivery.md`](delivery.md) | The system both config tabs write into: call sites, opt-in storage, the watchdog. |
| [`web-ui.md`](web-ui.md) | The route map and the local-only / hosted-explainer pattern. |

---

<p align="center">
  <sub>← <a href="README.md">App reference</a> · <a href="../../README.md">Roundtable</a> · Next: <a href="cli-setup.md">CLI setup →</a></sub>
</p>
