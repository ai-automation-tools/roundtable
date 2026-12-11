<h1 align="center">🔔 Notifications</h1>

<p align="center">
  <strong>The code behind Settings → Notifications</strong>
</p>

---

> [!NOTE]
> **Setting it up?** The user guide is [Notifications](https://roundtable.ai-automation-tools.dev/docs/notifications.html)
> on the docs site: the tab's controls, the four events, the body modes, template fields, recipes and what to check
> when nothing arrives. This file is the developer half.

Notifications are **not a subsystem**. They are one webhook sink of [delivery](delivery.md), tagged
`"id": "notifications"`, and the tab (`web/render/notifications.py`, posting to `web/api/notifications.py`) is
that sink rendered as a form. Everything below is a decision the guide states as behaviour.

---

## Save merges, never rewrites

`POST /api/notifications` replaces the one sink whose `id` is `"notifications"` and leaves every other sink in
`config/delivery.json` alone. The config is gitignored with no history, so clobbering a hand-written folder or
command sink would lose work with no way back.

## The target is a credential

An ntfy topic or a webhook URL *is* the secret. Neither the rendered page nor `GET /api/notifications` carries
it: the page shows a mask (`https://hooks.slack.com/…/****abcd`, `****chat`) and the API adds `has_target`.
A POST that sends the mask back unchanged keeps the stored value; *Send test* does the same.

## `scope` is always `"all"`, and the opt-in checkbox ignores this sink

Notifications are about every run. `optin_offered()` excludes this sink by id, so the `/orchestrate`
*Deliver a copy* checkbox doesn't render forced-and-ticked just because someone asked to be pinged.

## Two body modes, no per-service adapters

`json` (the payload, with `text_key` adding a summary under the key the receiver reads) and `text` (`template`
rendered as the body; title, priority and tags in templated headers) cover ntfy, Gotify, Discord, Slack and any
raw webhook. A per-service adapter would be four modules differing by one string each; naming the key or template
in config is the same call `delivery.py` made when it added `text_key` rather than a Slack module.

Template rendering:

- `{participants_text}` exists because `{participants}` is the JSON array and renders as a Python list.
  Reshaping `participants` itself would break whatever automation already parses that key.
- **An unknown `{placeholder}` renders empty rather than raising.** A template naming `quiet_seconds` must not
  blow up on the three events that lack it; a config that works until the stall it was meant to catch is worse
  than none.

## URL checks (audit RT-19, 2026-11-22)

Every URL the form takes is parsed and must be `http://` or `https://` with a host; Discord and Slack must be
`https://`. `post_webhook()` itself refuses any other scheme, so a hand-edited `config/delivery.json` can't point a
webhook at `file://`. A stored sink with no `service` is classified by the URL's **host** (`hooks.slack.com`,
`discord.com`), not a substring of the whole URL. A refused test reports the HTTP status only, never the body the
service sent back.

## Hosted

`_render_notifications_readonly()` renders an explainer; the POSTs are 403'd by `ReadOnlyMiddleware` and named in
`tests/test_web_readonly.py`. Tests: `tests/test_notifications.py`.

---

## 🔗 Related

| Doc | Why |
|:---|:---|
| [`delivery.md`](delivery.md) | The system this is one sink of: call sites, opt-in storage, the watchdog. |
| [`settings.md`](settings.md) | The tab shell this lives in. |
| [`web-ui.md`](web-ui.md) | Route map and the local-only / hosted-explainer pattern. |

---

<p align="center">
  <sub>← <a href="README.md">App reference</a> · <a href="../../README.md">Roundtable</a> · Next: <a href="delivery.md">Delivery →</a></sub>
</p>
