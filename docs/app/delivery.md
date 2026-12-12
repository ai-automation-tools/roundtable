<h1 align="center">📦 Delivery</h1>

<p align="center">
  <em>How a finished conversation gets pushed out of the database on its own — the code half.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Sinks-3-10b981?style=for-the-badge&labelColor=09090b" alt="3 sinks">
  <img src="https://img.shields.io/badge/Default-Off-6B7280?style=for-the-badge&labelColor=09090b" alt="Off by default">
  <img src="https://img.shields.io/badge/New_deps-0-0284c7?style=for-the-badge&labelColor=09090b" alt="stdlib only">
  <a href="README.md"><img src="https://img.shields.io/badge/↩-App_Reference-6B7280?style=for-the-badge&labelColor=09090b" alt="Back to App Reference"></a>
</p>

---

> [!NOTE]
> **Turning it on?** The user guide is [Delivery](https://roundtable.ai-automation-tools.dev/docs/delivery.html) on the
> docs site: the config file, every sink and its keys, `scope` and the `/orchestrate` checkbox, the events, stall
> alerts and how to arm them, and the `inspect_conversations deliver` / `watch` commands. For a phone ping, see
> [Notifications](https://roundtable.ai-automation-tools.dev/docs/notifications.html). This file is the developer
> half: where delivery fires from, what it stores, and the guarantees the tests pin. The maintainer rules are in
> [`docs/maintainers/delivery.md`](../maintainers/delivery.md).

`orchestrator/delivery.py` (sinks, config, opt-in) and `orchestrator/watchdog.py` (the `stalled` event) are
stdlib only. With no `config/delivery.json`, `deliver()` returns immediately having touched nothing.

---

## 🔌 Where it fires from

Three places end a conversation, and all three fan out. Miss one and stopping a run from the Web UI would deliver
while stopping it from the CLI wouldn't; [`test_completion_paths_all_call_deliver`](../../tests/test_delivery.py)
pins that they all do.

| Call site | Ends a conversation by |
|:---|:---|
| `agent_chat_mcp.send_message()` | Every natural ending — cap reached, `done`, `blocked` — plus the `result` event. |
| `web.db.stop_conversation()` | The Web UI's stop button. |
| `inspect_conversations.cmd_stop()` | `inspect_conversations stop <id>`. |

Seeding fires `started`. The MCP server is the important one: it's the only process guaranteed to be running,
since the web UI and the sidecar are both optional and neither sits in the message path.

- **`get_my_turn()` does not fire delivery**, even though it also calls `maybe_complete()`. It re-runs that on
  every poll, so hooking it would re-deliver on a loop. Every natural ending is evaluated in `send_message()`
  first, right after the insert that caused it.
- **Delivery runs outside the write transaction**, and only when `complete_conversation()` returned True. A sink
  can be an HTTP POST or a subprocess; neither belongs inside a `BEGIN` on a database other processes are waiting on.
- **And off the event loop.** `send_message()`, the web UI's Stop and seeding (which `/api/orchestrate` calls) hand
  the fan-out to `delivery.deliver_later()`, a background thread that runs the events in order (`result` before
  `complete`). A webhook can take its whole timeout and a command sink up to two minutes; inline, either froze the
  MCP server's event loop (since 2026-11-22, audit RT-14). The thread is not a daemon, so a short-lived process such
  as `start_conversation.py` finishes the delivery before it exits. `inspect_conversations stop` / `deliver` stay
  inline, because they print what each sink did. Tests call `delivery.wait_idle()` before asserting.

---

## ☑️ Opt-in is a file, not a column

Ticking *Deliver a copy* on `/orchestrate` makes `POST /api/orchestrate` call `delivery.mark_opt_in(cid)`, which
appends the id to **`config/delivery-optin.json`** (`{ "conversations": [54, 57, 61] }`).

That is deliberately **not** a `conversations` column. Which conversations get copied to a folder is a fact about
*this machine's filesystem*, not about the conversation — and a column would have to be added to the schema and its
migrations, carried by `scripts/db_sync.py` and `/api/ingest`, and would then travel to the hosted mirror, where
`deliveries/` does not exist. Same reasoning that keeps the battleground tables out of the sync. A test pins that the
column never appears.

`mark_opt_in()` runs **after** the seed and cannot raise: a conversation that exists but isn't marked loses a copy,
while a mark with no conversation is a lie, and a read-only `config/` must cost the copy rather than the launch.
`optin_offered()` drives the checkbox's three states (absent / forced / live) and skips the notifications sink by id.
`inspect_conversations deliver <id>` passes `ignore_scope`, because asking for it *is* the opt-in.

---

## 🔭 The watchdog's bookkeeping

The user-facing rules (the `max(10 min, 3 × median gap)` bar, notify once, re-arm on a new message, never touch an
agent) are on the [docs page](https://roundtable.ai-automation-tools.dev/docs/delivery.html#stall-alerts). How they're kept:

- **State is the last message id**, in `config/delivery-stall-state.json`. A new message changes it, which is what
  re-arms the alarm.
- **A stall that reached nowhere is not recorded.** With no sink armed, the run is reported on every tick and the state
  file is untouched, so arming a webhook later still catches a conversation already stuck. A stall counts as notified
  only when at least one line `deliver()` returned is not an `ERROR` (`delivery.reached()`), so a dead endpoint is
  retried next tick (since 2026-11-22, audit RT-14).
- **It never touches an agent.** No restart, stop or message — a stalled run usually needs a human to click something
  in a CLI window. A test greps the module to keep it that way.
- **It rides the health-check task** ([`running-the-local-app.md`](running-the-local-app.md)) rather than adding a sixth
  scheduled job for one read-only query, and is reported there but not counted as an app fault.

---

## 📁 The folder sink is the zip, byte for byte

Both come from `export.bundle_files()`, the single source of truth for what a conversation looks like as Markdown.
[`tests/test_delivery.py`](../../tests/test_delivery.py) pins the equality against the real `render_export_zip()`
output rather than a hand-written expectation, so it survives any change to the [export contract](export-format.md).

- **Files are written as bytes, not text.** Text mode on Windows rewrites every `\n` to `\r\n`, and the unpacked copy
  would stop matching the zip. There's a dedicated regression test.
- **The folder name carries the conversation id**; the zip's does not. The topic slug truncates at 25 characters, so
  two conversations on one subject would otherwise overwrite each other in `deliveries/`.

---

## 🛡️ Failure is an artifact, not a turn

`deliver()` never raises. Every failure — no config, malformed JSON, missing conversation, dead webhook, command
exiting 1, unknown sink type — is caught, logged to `logs/delivery.log`, and reported in the return value that callers
in the message path ignore. One bad sink must not stop the sinks after it. Both are tested.

The command sink keeps agent-supplied text off the command line: the topic reaches it only as `ROUNDTABLE_TOPIC` in
the environment, an argv still containing `{topic}` is refused, and a shell evaluating a string is refused unless the
sink carries `"allow_shell": true`, which the Settings form never sets.

The hosted mirror runs none of this: it gets conversations through the sidecar sync (`scripts/db_sync.py`), a
different mechanism with a different cadence, and has no `config/`.

---

## 🔗 Related

| Doc | Why |
|:---|:---|
| [`export-format.md`](export-format.md) | The bundle **contract** — what the folder sink writes, and who parses it. |
| [`notifications.md`](notifications.md) | The notifications sink's code: merge-on-save, masking, body modes. |
| [`kickoff-prompts.md`](kickoff-prompts.md) | Where `signal='result'` comes from. |
| [`running-the-local-app.md`](running-the-local-app.md) | The other background machinery, and why none of it is in the message path. |
| [`web-ui.md`](web-ui.md) | The pull half — the routes and export buttons delivery mirrors. |

---

<p align="center">
  <sub>← <a href="README.md">App Reference</a> · <a href="../README.md">Documentation</a> · <a href="../../README.md">Roundtable</a></sub>
</p>
