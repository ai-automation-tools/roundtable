<h1 align="center">🧪 Tests</h1>

<p align="center">
  <em>One suite per file; only the browser one needs a test dependency. Every file is pytest-compatible<br>
  <b>and</b> standalone-runnable, against an isolated temp database.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Test_deps-CI--only-71717a?style=for-the-badge&labelColor=09090b" alt="CI-only test deps">
  <img src="https://img.shields.io/badge/CI-GitHub_Actions-2088FF?style=for-the-badge&labelColor=09090b&logo=githubactions&logoColor=white" alt="GitHub Actions">
</p>

---

## ▶️ Running them

```powershell
# Whole suite, if pytest is available
.\.venv\Scripts\python.exe -m pytest tests\

# Or any single file standalone — no pytest required
.\.venv\Scripts\python.exe tests\test_web_readonly.py
```

The dual-mode design is deliberate: it keeps `requirements.txt` free of a test
dependency while still letting CI run the whole tree. The [`/smoke-test`](../.claude/commands/smoke-test.md)
command walks the full manual checklist on top of these.

The one exception is `test_orchestrate_browser.py`, which runs `/orchestrate`'s
script in a real Chromium. Its Playwright pin lives in `requirements-dev.txt`, CI
installs it, and the suite prints `SKIP` without it. To run it locally:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

## 📋 The suites

| Suite | Covers |
|:---|:---|
| [**`test_web_readonly.py`**](test_web_readonly.py) | Basic-auth and read-only middleware, and the orchestrate guard — the paths that keep the hosted mirror from accepting browser mutations. **Add a case here whenever you add a write route.** |
| [**`test_static_csp.py`**](test_static_csp.py) | Static CSS/JS and the nonce CSP (audit RT-34): every HTML route, local and on the read-only mirror, sends `script-src 'self' 'nonce-…'` with a fresh nonce; every `<script>` carries it and is a `/static` file or a JSON data block; no page has a `<style>` block, an `on*=` handler or a `javascript:` URL; every referenced `/static` URL serves immutable; a JSON block can't be closed by its data; the registry host serves `/static`. |
| [**`test_battleground.py`**](test_battleground.py) | The arena bridge: capture scrubbing and post-id merge, the verdict gate, extension CORS narrowness, schema parity, the MCP loop, and a grep keeping the panel's extension-API calls on the `ext` alias so the Firefox build keeps booting. Covers both ways to cast an arena — a registry card and a **typed-in custom card** (NULL slug, the double-cast 400, the slug clear on re-cast, and `get_arena` gating on `persona_body` rather than the slug). Also **pins `KNOWN_SITES` against the adapter list** so a new site adapter can't be half-registered, and covers the `/battleground` console — the list, the status filter, the verdict buttons tracking draft state, the hosted explainer, and the escaping of captured page content. |
| [**`test_availability.py`**](test_availability.py) | Which CLIs a machine has: the three declaration states (absent ≠ empty), declaration overriding detection in both directions, the `plan_seats` round-robin (**including the two-tool case that must not change**), the `/setup` page and its API, `/orchestrate` filtering, the hosted demo strip, the two-group nav rail, and **`CLI_BINARIES` ↔ `$Clis[…].Exe` parity** — detecting a CLI under a name we then fail to spawn is silent. |
| [**`test_topics.py`**](test_topics.py) | Topic → logo classification and the tie-break ordering in `web/topics.py`. |
| [**`test_model_personas.py`**](test_model_personas.py) | The `AI-Models` cards, the reserved-group casting guard (a random debate must never field "Claude Code" against a celebrity), and the Cast fallback. |
| [**`test_persona_avatars.py`**](test_persona_avatars.py) | Persona avatars: magic-byte validation (SVG stays out), the uploaded → file → silhouette resolution order, card↔image pairing on import, the "an edit must not delete the art" rule, and **persona column-list parity between `web/db.py` and `scripts/db_sync.py`** — a column the sidecar drops never reaches the mirror. |
| [**`test_conv_types.py`**](test_conv_types.py) | Conversation types: seat rules per type, the `conv_type` backfill, **schema-mirror parity across all three `SCHEMA` copies**, conversation column parity between `web/db.py` and `scripts/db_sync.py`, and the export's Type/Role rows. |
| [**`test_seats.py`**](test_seats.py) | The agent-id grammar (`codex-2`), per-seat config paths, Codex's `CODEX_HOME`, and **parity across `preflight._CHECKS` ↔ `SUPPORTED_CLIS` ↔ `add_agent_seat.SHAPES` ↔ `Resolve-AgentSeat`** — four lists that must agree or a seat exists in one place and not another. Also the seat root outside the repo (Python and PowerShell agree on it) and `--materialize`: local state kept, launcher rewritten, each folder trusted once. |
| [**`test_media_prompts.py`**](test_media_prompts.py) | The image and audio prompt builders and the `/prompts/{kind}.md` route. |
| [**`test_deliverable_flow.py`**](test_deliverable_flow.py) | The five process fixes drawn from live run #54: last-result-wins (and that the export's transcript **headings stay clean**, since three external consumers parse them), the reader collapsing superseded drafts, the guard stopping a non-lead ending a deliverable run before the deliverable exists (with its four allow-cases — lead, post-result, `blocked`, and transcript types), the relative quiet-for threshold, and the briefs matching what the server now enforces. |
| [**`test_mcp_turns.py`**](test_mcp_turns.py) | The turn engine, driving the real MCP tool functions against a real DB. Headline case is the **cap race**: `evaluate_stop()` used to end a run when the *first* agent hit `max_turns`, which in a round-robin is always agent 1 — so every later seat silently lost a turn, and a lead seated late lost the very turn it was briefed to post `signal='result'` on. Pins that all seats reach the cap, that the rotation **skips spent seats** (without which fixing the stop rule deadlocks the pointer), out-of-turn rejection, `done`/`blocked`/`result` semantics, continuous mode, and the no-conversation shapes. |
| [**`test_mcp_stdio.py`**](test_mcp_stdio.py) | The server over **its real transport**: launches `agent_chat_mcp.py` as a stdio subprocess and talks to it with the SDK's own client. Pins that the stateless **2026-07-28** protocol is negotiated (a server that can't answer `server/discover` costs Claude Code a slow first connect), that the 2025 `initialize` handshake is still served, and that two server processes play a seeded `max_turns=1` conversation to `complete` through one WAL file. Every other suite calls the tool coroutines directly and would miss an SDK that no longer serves. |
| [**`test_notifications.py`**](test_notifications.py) | **Settings.** The notification sink: template filling (unknown `{placeholder}` renders empty, malformed falls back to the literal), the four events, and **the transport against a real loopback `http.server` rather than a mocked `urlopen`** — the ntfy plain-text body with a templated `X-Title`, the one key that separates Discord from Slack, the full JSON payload for a raw webhook. Plus: seeding genuinely fires `started`, a dead endpoint cannot fail a seed, `send_test()` raises where `deliver()` swallows, an ntfy topic containing a slash is refused, and saving preserves hand-written folder/command sinks instead of clobbering them. Plus the **Delivery tab** (ownership by position, unknown keys preserved, a quoted path staying one argv entry, the command sink refused without its folder sink) and the **tab shell** (every tab renders, an unknown tab falls back, every legacy path points at a real tab). |
| [**`test_delivery.py`**](test_delivery.py) | Delivery sinks **and the stall watchdog** (detection thresholds, notify-once-and-re-arm, the `stalled` payload, opt-in-like-every-event, dry-run mode, and greps of the module + the health-check script to keep it read-only and agent-safe). The load-bearing one: **the folder sink's output is compared byte-for-byte against the real `render_export_zip()`**, so "unzipped == the zip" survives any future export change (and catches Windows text-mode CRLF rewriting). Plus: off unless configured, malformed config treated as absent, `complete`-only default events, a failing sink taking neither the conversation nor the next sink down, and that **all three completion paths call `deliver()`**. |
| [**`test_db_sync_watermarks.py`**](test_db_sync_watermarks.py) | The sidecar's two cursors, and the rule that **each runs on exactly one clock**. The push cursor used to fold in the mirror's `server_time`, so a local edit stamped behind it was never pushed and never would be — the watermark only grows. Headline case stamps an edit behind a year-2099 `server_time` and asserts the next tick ships it. Also pins the properties that made the old guard look reasonable: the pull cursor still advancing to `server_time`, a hosted-side delete still propagating, and the echo of a just-pulled row being **self-terminating** rather than ping-pong. Plus the `--force-push` rewind. |
| [**`test_orchestrate_form.py`**](test_orchestrate_form.py) | The `/orchestrate` form's **browser JS** (`src/web/static/js/orchestrate.js`), by string invariants — the half no other suite could see. Every `getElementById` and root-scoped `[name=…]` lookup in the script resolves against the rendered page (or is a documented conditional control that is null-guarded everywhere), every `.class` selector exists in the markup or in the chair-row template the script builds, no bulk query runs at document scope, and a class the script bulk-hides lives only inside the container that owns it — the invariant broken when `updatePersonaRows()` caught the moderator's rows and shipped the host seat picker invisible. **It does not run the JS**: re-check the page in a browser before trusting a green run. |
| [**`test_extension_browser.py`**](test_extension_browser.py) | The browser extension loaded unpacked into Chromium: Quick access signs in and every tab works at 360px, launch included (CLI checks stubbed). Skips without Playwright. |
| [**`test_orchestrate_browser.py`**](test_orchestrate_browser.py) | The same form's JS **actually run**, in Playwright's headless Chromium with no server (`page.route` serves the page and captures `POST /api/orchestrate`): two chairs on one tool derive `tool` / `tool-2`, the podcast host picker stays visible, a sixth seat on one tool is refused before any POST, a format switch clamps the chair list, and a launch posts the derived ids plus a custom persona card. Covers the chair engine only. **Skips without Playwright** (`requirements-dev.txt`, CI-only). |
| [**`test_inspect_tail.py`**](test_inspect_tail.py) | The `inspect_conversations tail` completion guard. |
| [**`test_homepage.py`**](test_homepage.py) | The homepage renders self-contained (no CDN, so it works offline), in the shared topbar / rail / source bar, with the `#resources` anchor every page's rail links to. |
| [**`test_site_homepage.py`**](test_site_homepage.py) | The static product homepage in `homepage/` (not the web UI's home): the demo, repo, org, cookie, changelog and roadmap links it exists for, the source bar first, every `blob/main/` link pointing at a file that exists, and `404.html` forwarding deep links to the `-demo` host. Also the docs-site pages (one sidebar, resolving links, no link to a moved guide) `llms.txt` (every docs page listed, every link resolving) and the README's first 25 lines (what it is, who it's for, how to try it). |
| [**`test_debate_launcher.py`**](test_debate_launcher.py) | `scripts\debate.ps1 -Format podcast` and `-Format collaborate` (a random task with its seats and preset, facilitator first, no personas unless asked, `-Preset` override), run for real with `-DryRun` against a temp DB: the host takes seat one and `--host`, guests follow, the topic and guest count come from `Podcast-Topics.md`, the guest bounds hold, a debate's seed line is unchanged, and the printed flags seed a `podcast` row with host/guest roles. **Skips** without `pwsh` or the project venv, so it skips in CI, which installs into the runner's Python. |
| [**`test_podcast_topics.py`**](test_podcast_topics.py) | The shape of `docs/chat-topics/Podcast-Topics.md`: `N. Title` + `- Guests: N` (the `debate.ps1` parser's shape with one word swapped), contiguous numbering, every guest count inside what `CONV_TYPES["podcast"]` seats, and **no yes/no propositions** — the debate library's openers (`Should…`, `Is…`, `Will…`) catch 99 of its 100 topics, which is the point. |
| [**`test_topic_libraries.py`**](test_topic_libraries.py) | The other two topic libraries: `Debate-Topics.md` (`N. Title` + `- Debaters: N` inside what a debate seats, contiguous numbering, unique titles, and `debate.ps1` defaulting to it) and `Collaboration-Topics.md` (`- Seats: N` inside what a collaboration seats, a `- Preset:` naming a real collaborate preset, and tasks rather than yes/no questions). |
| [**`test_login.py`**](test_login.py) | The `/login` form: a page redirects to it, a wrong password is refused, a right one sets a signed `rt_session` cookie and lands where you were going, `/logout` clears it, scripts still get HTTP Basic, `next` never leaves the site, sessions expire and die with a password change. |
| [**`test_persona_explorer.py`**](test_persona_explorer.py) | The public persona explorer (`/personas`, `/personas/{slug}`, card and zip downloads): the AI-Models group stays out of the grid, filters are GET params, a cover never renders broken. |
| [**`test_spawn_allowlist.py`**](test_spawn_allowlist.py) | The launch command a spawned seat gets: an allowlist, never a bypass flag; each seat's deny flags (Antigravity's `--sandbox --settings` rules) and OpenCode permission block; every seat starting in its folder outside the repo; the PID record line, `config/NO_SPAWN`, *close windows*, and a launch path with an apostrophe. Needs `pwsh`. |
| [**`test_healthcheck_app.py`**](test_healthcheck_app.py) | `scripts/healthcheck-app.ps1` signs in and checks a transcript, run for real against a stub server. Windows with `pwsh` only. |
| [**`test_maintain_app.py`**](test_maintain_app.py) | `scripts/maintain-app.ps1` fails loudly and prunes only its own backups, run for real against temp paths. Needs `pwsh` and the venv. |

## 📐 Conventions

- **Isolated temp DB per suite.** Never point a test at `db/chat.db`.
- **Do not mock SQLite.** The WAL multi-process behaviour is the thing under
  test — mocking it tests nothing.
- **`pytest` fixtures** for new suites, with the same tmp-DB principle.
- Tests import the `web_ui` re-exports (`ReadOnlyMiddleware`, `db_init`, …) —
  keep those working when moving code inside [`src/web/`](../src/README.md).

## 🕳️ Known gaps

Tracked in the Roadmap's *Expand the test suite* row — suggested next suites:
`test_web_routes.py` (export, stop/delete, SSE) and `test_personas.py`
(parser/import, malformed frontmatter, zip limits). Two earlier suggestions have
since shipped: `test_mcp_turns.py`, and the watermark half of `test_sync.py` as
[`test_db_sync_watermarks.py`](test_db_sync_watermarks.py) — the sidecar's
conflict resolution across a *live* remote is still uncovered.

## 🔗 Related

| Doc | Why |
|:---|:---|
| [`../src/README.md`](../src/README.md) | The modules under test and the invariants they must hold. |
| [`../docs/ROADMAP.md`](../docs/ROADMAP.md) | The coverage-expansion row. |
| [`../docs/app/README.md`](../docs/app/README.md) | Feature reference for the behaviour being pinned. |

---

<p align="center">
  <sub>← <a href="../README.md">Roundtable</a> · <a href="../docs/README.md">Documentation</a> · <a href="../src/README.md">Source</a></sub>
</p>
