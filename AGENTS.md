# Roundtable — agent instructions

Every coding agent working on this repo reads this file; Claude-only notes are under
[*Claude Code only*](#claude-code-only) at the end.

## What this project is

**Roundtable** is a local MCP server that lets two or more CLI agents (Claude Code, Codex, Antigravity, OpenCode) hold structured, turn-based conversations. Each CLI registers the same `agent_chat_mcp.py` with a different `--agent-id` and the same `--db-path`; one SQLite file is the message bus. The server enforces turn order, per-agent caps and the `done` / `blocked` stop signals.

- **No auth on the MCP server.** Anything running it with `--agent-id X` *is* X. Fine for local CLIs you control; don't propose network exposure without an auth design.
- **No secrets in the repo.** `.mcp.json` uses `${...}` substitution; never inline a key.
- Priorities: [`docs/ROADMAP.md`](docs/ROADMAP.md), read first. Full rules per area and the complete "where everything is" table: [`docs/maintainers/`](docs/maintainers/README.md). Annotated tree: [`docs/repo-layout.md`](docs/repo-layout.md); module map: [`src/README.md`](src/README.md). A new top-level concern updates `docs/repo-layout.md` and the README's layout tree.

**Seats.** `agents/CLIs/<cli>_agent1/` are templates for each CLI's seat. Seats launch from `%LOCALAPPDATA%\Roundtable\seats\<clone>\<cli>_agent<N>`, outside the repo (`$AGENT_CHAT_SEATS_DIR`; `add_agent_seat.py --materialize` copies them there). The four role docs are generated: edit `scripts/setup/gen_agent_role_docs.py`, never the output. Live personas are DB rows; `agents/Debate-Agents/` are one-time seed cards.

**Two skill trees.** [`skills/`](skills/) is read by the participating CLIs at runtime (junctioned into seat folders by `scripts/setup/setup-skill-links.ps1`); [`.claude/skills/`](.claude/skills/) by Claude Code working on this repo. Both are owned and edited here.

## Environment traps

- **Python venv:** always invoke `.\.venv\Scripts\python.exe ...`, never rely on activation. **On Windows that launcher re-execs the base interpreter**, so a running process reports `C:\Python312\python.exe` to WMI while being the venv. Never identify one of this app's processes by `ExecutablePath`: match the command line against this clone's path, as `healthcheck-app.ps1` / `startup-app.ps1` / `stop-app.ps1` do (pinned by `tests/test_availability.py`; `start.ps1` is exempt, it counts launchers).
- **Deps** are pinned exactly in `requirements.txt`. Upgrade by regenerating the full pin set with `pip freeze`, not by hand-editing lines. If you installed `requirements-dev.txt` (CI-only Playwright pins), take `playwright`, `greenlet` and `pyee` back out of a fresh freeze.
- **Git identity:** the GitHub noreply address (`225616888+michaelschecht@users.noreply.github.com`). GitHub rejects pushes carrying a personal email (GH007).
- **Paths:** `scripts/run-mcp-server.ps1` resolves the venv and server relative to itself, and the DB defaults to `<repo>/db/chat.db` (`$AGENT_CHAT_DB` overrides). Don't add **new** hardcoded paths; if you touch existing ones, change all sites in one PR.

## The rules by area — read the full file before changing that area

Each line is the part most often broken; [`docs/maintainers/`](docs/maintainers/README.md) holds the detail.

- **Database + MCP server** → [`sqlite-and-mcp.md`](docs/maintainers/sqlite-and-mcp.md). **Never `print()` to stdout in `src/agent_chat_mcp.py`**: stdout is the JSON-RPC stream; use `logging` or `sys.stderr`. **SQLite stays in WAL mode**: several agent processes write the same file. DDL lives **only** in `src/schema.py` (a test fails on `CREATE TABLE` elsewhere); a column change needs a `MIGRATIONS` row, the `*_COLUMNS` list if it syncs, every reader, and a CHANGELOG note. A conversation leaves `active` only through `schema.complete_conversation()`; check-then-write runs in `schema.write_txn()`. One rule picks the DB file: `schema.resolve_db_path()`. Tools resolve the conversation through `my_conversation()`; turn payloads carry a history delta; the per-agent cap ends a run when **every** seat is spent.
- **Web UI** → [`web-ui.md`](docs/maintainers/web-ui.md) and the `roundtable-web-ui` skill. Starlette only; `web_ui.py` is the entrypoint and holds the route table. Handlers are plain `def` (read a body with `web.api.request_json`). Bind `127.0.0.1` only — never `0.0.0.0`; remote access is `tailscale serve` + basic auth. Every local write needs the write secret; every `Host` is allowlisted (tests use `base_url="http://127.0.0.1:8765"`). One `h1` per page. No inline `<script>`, `<style>` or `on*=` handler: pages carry a nonce CSP, and CSS/JS live in `src/web/static/`. `/orchestrate` seeds through `seeding.seed_conversation()` and picks **tools**, never seat ids. Export output is a frozen contract (`docs/app/export-format.md`).
- **Battleground + the browser extension** → [`battleground.md`](docs/maintainers/battleground.md) and the `roundtable-panel` skill. The extension has its own private repo (since 2027-01-01); this one owns what it talks to: the bridge and `/panel`, its Quick access view. **Never link that repo here**; pages say "coming to the Chrome Web Store" until there is a store link. A new or changed app feature updates `/panel` too (`render/panel.py`, `js/panel.js`, 360px wide) or links to its full page from there; never frame a full page. Battleground drafts, it **never posts**; nothing may reach a page without a human action. The arena tables never sync. `tests/test_panel_browser.py` drives every tab.
- **Delivery + watchdog** → [`delivery.md`](docs/maintainers/delivery.md). Off unless `config/delivery.json` exists; `deliver()` never raises; every way a run ends calls it, outside the write transaction, only when `complete_conversation()` returned True (`deliver_later()` on an event loop). The watchdog is read-only and never touches an agent.
- **Conversation types, presets, personas** → [`conv-types-and-personas.md`](docs/maintainers/conv-types-and-personas.md). A `conv_type` only when the seats differ; a flavour is a preset. A deliverable is `signal='result'`, last one wins. Random casting goes through `list_debater_personas()`.
- **Testing** → [`testing.md`](docs/maintainers/testing.md). Every `tests/test_*.py` is pytest-compatible and standalone-runnable; CI runs them on Windows/3.12 and Ubuntu/3.14 plus `ruff --select E9,F`. Use a temp DB (`AGENT_CHAT_DB`), never `db/chat.db`, and **do not mock SQLite**.

## Docs, git and deploying

Full rules: [`docs-git-deploy.md`](docs/maintainers/docs-git-deploy.md).

- **`docs/ROADMAP.md`** is the priority list of *open* items: close one in place (`- [x] … — done YYYY-MM-DD: …`, `/close-roadmap-item`), never delete one; done items are archived in [`docs/roadmap/`](docs/roadmap/README.md). **`docs/CHANGELOG.md`** holds the current month, newest first; earlier months are in [`docs/changelog/`](docs/changelog/README.md). Add an entry for any user-visible or schema change.
- Docs are a tree of `README.md` indexes — a new doc gets a row in its folder's README. When moving files under `docs/` or `agents/`, also update the README doc index and relative `../` paths inside the moved files.
- **`skills/` must stay in sync with behaviour** (the CLIs read it at runtime); a new skill also needs its `.gitignore` line. Role briefs live in `_ROLE_BRIEFS` plus the `<type>-mode` skill.
- **The process-flow diagram is pinned to code.** When conversation-life code moves, fix `docs/diagrams/process-flow.json`'s ranges and run `scripts/build_diagram.py --pin-head` after committing the code.
- **Git:** work on `mike_desktop` or a feature branch, PR into `main`; never push to `main` directly. Short imperative subjects, no conventional commits; one Roadmap item per PR. Never commit `.venv/`, `db/*.db*`, `.env*`, `.mcp.json`, local `.claude/` state, or a seat 2+ folder.
- **Deploy:** CI deploys the hosted mirror (Fly app `agent-chat-mikesailab`) on a merge to `main` only when it touches the web UI (`src/web_ui.py`, `src/web/`), `requirements.txt`, `fly.toml`, `Dockerfile` or the avatars, after `test`, `test-linux` and `lint` pass — so **merging a web change is the deploy**. Any other change that should reach the mirror needs `fly deploy --app agent-chat-mikesailab` (or `gh workflow run deploy-fly.yml`); a manual deploy is outward-facing, so confirm first. A new synced column: deploy the web app before restarting the sidecar.

## Docs site

The user docs live at [roundtable.ai-automation-tools.dev/docs/](https://roundtable.ai-automation-tools.dev/docs/), in this
repo's `homepage/docs/` (one HTML page per guide, published with the homepage by `homepage.yml`). This repo has no user
guide: a change a user can see is not finished until the page that describes it is true. `docs/app/`,
`docs/maintainers/` and the rest of `docs/` are about the code and stay here.

**A change needs a docs update when it** adds a feature or changes how one behaves; fixes a bug the docs describe,
work around or list as a known limit; adds, renames or removes a setting, `.env` variable, file location, command,
script flag, web page, MCP tool or tool argument; or changes what the security model allows. A refactor, a test or a
change no user can notice needs none.

| The change touches | Page in `homepage/docs/` |
|:---|:---|
| Install, the venv, the web UI's first run, `.env` | `setup.html` |
| Registering the `roundtable` server with a CLI, scopes, seat folders | `mcp-config.html`; the CLI's own `cli-claude-code.html`, `cli-codex.html`, `cli-antigravity.html`, `cli-opencode.html` |
| An MCP tool, its arguments, the server's env vars or launcher | `mcp-server.html` |
| A conversation format: debate, podcast, collaboration, the web thread | `debate.html`, `podcast.html`, `collaborate.html`, `online-forums.html` |
| `debate.ps1`'s `-Cli`, `-Format`, `-Preset` or `-SkipPermissions`, what a launched seat may read, the audio and image prompts | The task pages: `how-to-debate-claude-code-codex.html`, `how-to-agent-code-review.html`, `how-to-conversation-to-podcast.html` |
| `start.ps1` / `start_conversation.py`, `debate.ps1`, the `/orchestrate` form | `start-new-chat.html`, `auto-debate.html`, `orchestrate-form.html` |
| The browser extension (Quick access, This page) and the `/battleground` console | `battleground.html` |
| Personas, `/personas/manage`, card import | `add-a-persona.html` |
| Settings → CLI tools, extra seats, a new CLI | `add-a-cli.html` (and a `cli-<id>.html` page for a new CLI) |
| `tailscale serve`, the host allowlist, basic auth | `remote-access.html` |
| The `/settings` shell, what is and isn't a setting | `settings.html` |
| Settings → Notifications, the four events, webhook body modes | `notifications.html` |
| Delivery sinks, `config/delivery.json`, `scope` / opt-in, stall alerts, `inspect_conversations deliver` / `watch` | `delivery.html` |
| A preset, `--tone` / `--kickoff-template-file`, the kickoff template, `get_kickoff`'s seat fields | `kickoff-presets.html` |
| What the browser extension reads, sends, stores or asks permission for (its code is in its own repo) | `extension-privacy.html`, with a new date. The store listing links it: never move it |
| A new format or launcher | A page of its own, a card on `index.html` |

**How:** the pages change in the same PR as the code. Edit the HTML by hand per the `docs-site` skill; never re-run
the converter over them. A link that sends a user to documentation (web UI, an error message, `--help`, a preflight
failure, a skill, the homepage) points at the page, deep-linking the section `id`, never at a repo path. Every PR body
says **`Docs site:`**: `same PR`, or `no change` with the reason.

## Claude Code only

- Maintainer skills in `.claude/skills/` (`roundtable-schema`, `-export-contract`, `-web-ui`, `-panel`, `-add-cli`, `-conv-types`, `-delivery`, `-run-triage`) auto-load when you touch their files. Also `.claude/agents/agent-chat-docs-sync` (audit a diff for doc drift) and the commands `/smoke-test`, `/deploy-fly` and `/close-roadmap-item`.
- **Seat 1 for Claude Code keeps no project `.mcp.json`.** It registers `roundtable` at user scope; a project
  `.mcp.json` makes Claude Code prompt for approval on every launch and stalls a spawned agent.
