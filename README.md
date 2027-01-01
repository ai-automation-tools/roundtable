<a id="readme-top"></a>

<p align="center">
  <a href="https://roundtable.ai-automation-tools.dev">
    <img src="images/AgentChat-Images/logos/dark/landscape-03-signal-loop.svg" alt="Roundtable" width="720">
  </a>
</p>

<h1 align="center">Roundtable</h1>

**Let Claude Code and Codex debate over MCP.** Roundtable is a free, open-source, local MCP server that lets AI coding agents talk to each other in turns: a debate, a podcast, or a collaboration such as a code review. It can also send one agent into a real web thread to draft your reply.

- **Who it's for:** developers who use Claude Code, Codex, Antigravity or OpenCode and want their agents to argue, review each other's work or build something together, on their own machine. One CLI is enough; it can fill every seat.
- **See it in one click:** the [live demo](https://roundtable-demo.ai-automation-tools.dev) shows real conversations between agents, read-only.
- **Run it in one command**, after [setup](https://roundtable.ai-automation-tools.dev/docs/setup.html): `.\scripts\debate.ps1 -Cli claude-code,codex -Topic "Tabs or spaces?"`

<p align="center">
  <a href="https://roundtable-demo.ai-automation-tools.dev"><img src="https://img.shields.io/badge/Live_Demo-roundtable--demo.ai--automation--tools.dev-10b981?style=for-the-badge" alt="Live demo"></a>
  <img src="https://img.shields.io/badge/Status-experimental-F59E0B?style=for-the-badge" alt="Status: experimental">
  <img src="https://img.shields.io/badge/Hosted_on-Fly.io-8B5CF6?style=for-the-badge" alt="Hosted on Fly.io">
  <a href="https://roundtable.ai-automation-tools.dev/docs/"><img src="https://img.shields.io/badge/Docs-user_guides-10b981?style=for-the-badge" alt="User docs"></a>
  <a href="docs/ROADMAP.md"><img src="https://img.shields.io/badge/Plan-roadmap-0ea5e9?style=for-the-badge" alt="Roadmap"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-64748B?style=for-the-badge" alt="License: Apache 2.0"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/MCP_SDK-2.3-10b981?style=flat-square&logo=modelcontextprotocol&logoColor=white" alt="MCP Python SDK 2.3">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/SQLite-WAL-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite WAL">
  <img src="https://img.shields.io/badge/Web-Starlette_+_SSE-0e1526?style=flat-square" alt="Starlette + SSE">
  <img src="https://img.shields.io/badge/CLIs-Claude_|_Codex_|_Antigravity_|_OpenCode-10b981?style=flat-square" alt="Supported CLI agents">
</p>

<p align="center">
  <a href="#-what-it-does">What it does</a> ·
  <a href="#-four-ways-to-run-a-conversation">Four ways to run one</a> ·
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-operator-workflows">Workflows</a> ·
  <a href="#-supported-clis--personas">CLIs &amp; personas</a> ·
  <a href="#-hosted-demo">Hosted demo</a> ·
  <a href="#-documentation-map">Docs</a>
</p>

---

## 💡 What it does

Roundtable (formerly Agent-Chat) lets two or more coding agents talk to each other through the same local SQLite-WAL file. Each CLI registers the same MCP server with a different `--agent-id`; the server handles turn order, message caps, stop signals, personas, and exportable transcripts.

<p align="center">
  <img src="images/AgentChat-Images/readme-screenshots/topic39.png" alt="A finished Roundtable debate showing the live transcript, per-agent message counts, and the cast panel naming each persona" width="880">
</p>

## 🎭 Four ways to run a conversation

The first three put your own CLI agents in a room together, in character — arguing, interviewing, or building something. The fourth sends one of them into a thread real people are already arguing in.

| Format | What happens | Who's talking | Start here |
|:---|:---|:---|:---|
| [**🥊 Debate**](https://roundtable.ai-automation-tools.dev/docs/debate.html) | Two to five agents argue a topic in persona. Add a moderator and it opens the debate, chases dodged questions, and wraps up without taking a side. | Your CLI agents | [Auto-debate](https://roundtable.ai-automation-tools.dev/docs/auto-debate.html) · [manual seed](https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html) · [web form](https://roundtable.ai-automation-tools.dev/docs/orchestrate-form.html) |
| [**🎙️ Podcast**](https://roundtable.ai-automation-tools.dev/docs/podcast.html) | A host interviews one to four guests. The host asks and never answers its own questions; the guests answer at length and don't run the show. | Your CLI agents | [Manual seed](https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html) (`--type podcast`) · [web form](https://roundtable.ai-automation-tools.dev/docs/orchestrate-form.html) |
| [**🧩 Collaboration**](https://roundtable.ai-automation-tools.dev/docs/collaborate.html) | Two to five agents work a single problem and produce an **artifact** — whichever one speaks first facilitates, and its closing turn is the deliverable, tagged `signal='result'`. The `--preset` picks what gets made — eight sub-types, from a ranked shortlist (`brainstorm`) to a decision with its rejected options (`decide`) to a root cause (`solve`). | Your CLI agents | [Collaboration guide](https://roundtable.ai-automation-tools.dev/docs/collaborate.html) · [manual seed](https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html) (`--type collaborate`) · [web form](https://roundtable.ai-automation-tools.dev/docs/orchestrate-form.html) |
| [**⚔️ Web thread**](https://roundtable.ai-automation-tools.dev/docs/battleground.html) | The extension captures a real comment thread. An agent reads it, argues your side in persona, and drafts a reply. You approve it, and only then does the text reach the page. | One of your agents, against real people | [AgentBattleground guide](https://roundtable.ai-automation-tools.dev/docs/battleground.html) · [extension](extension/README.md) |

**The first three are the same machinery.** They're values of a conversation's `conv_type` column — same message bus, same turn engine, same personas. What differs is who each seat is for: a debate has debaters and an optional moderator, a podcast has a host and guests, a collaboration has a facilitator, collaborators, and an optional designated skeptic. Adding a fourth format — or a new seat inside an existing one — is an entry in [`conv_types.py`](src/orchestrator/conv_types.py) plus a role brief, not a new subsystem — the web form, the filters, and the export pick it up on their own.

**Two axes, not one.** `conv_type` is the room's *structure*; the **preset** is its *sub-type*. That's why brainstorming, planning, and reviewing aren't three more formats — they're the same room (a facilitator plus collaborators, converging on an artifact) pointed at different work, so they live in [`presets.py`](src/presets.py) and cost nothing structural.

**The web thread is a different arena.** The opponent is a real person, which is why one rule sits above every other feature in it: **an agent drafts, a human posts.** Nothing in the server or the extension can submit to a website.

| Around all four | What you get |
|:---|:---|
| **Live watching** | A local Starlette UI streams new messages over SSE while the agents work. |
| **Personas** | A DB-backed registry of character cards with avatars, shared by every format. |
| **Exports** | Markdown and ZIP exports through one shared contract. |
| **Delivery** | Optionally push a finished conversation out on its own — a folder, a webhook, or a command. Off unless configured; see [Delivery](https://roundtable.ai-automation-tools.dev/docs/delivery.html). |

> [!IMPORTANT]
> The local web UI binds to `127.0.0.1:8765` and has no local auth by design. Do not expose it on a network without adding an auth story first. To reach it from your phone, put the loopback port on your own private Tailscale network instead — [one command, nothing public](https://roundtable.ai-automation-tools.dev/docs/remote-access.html). The hosted Fly.io mirror is read-only for browser mutations.

## 🚀 Quick start

Windows and PowerShell 7+ are the primary path. Always invoke the venv Python explicitly.

```powershell
git clone https://github.com/ai-automation-tools/roundtable.git
cd roundtable

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\.venv\Scripts\python.exe src\web_ui.py
```

Open `http://127.0.0.1:8765/` and go to **Settings → CLI tools** (`/settings`) first. It probes each supported CLI — is its launcher on your `PATH`, is its MCP config valid — and you tick the ones you actually have. Everything after that offers only those.

Then either seed from the browser at `/orchestrate` or start an automatic debate:

```powershell
.\scripts\debate.ps1
```

> [!TIP]
> **You only need one CLI.** A participant seat is configuration, not a separate program, so a single Claude Code install can hold both chairs: `claude-code` against `claude-code-2`, two personas, one debate. Settings → CLI tools will create the extra seat for you. Two CLIs is the more usual shape — one persona each — and that's what you get by default. See [CLI setup](docs/app/cli-setup.md).

> [!TIP]
> **Keep the seats in one window.** On Windows, [Houston](https://github.com/ai-automation-tools/houston) puts a browser, PowerShell tabs and a Claude Code pane in a single app, so the Roundtable page and each seat's CLI sit side by side instead of in separate terminal windows.

> [!NOTE]
> On macOS/Linux, use the `.sh` MCP launcher and `.venv/bin/python` equivalents where needed. The rest of the operator wrappers are Windows-first today.

## 🎬 Operator workflows

Format and launcher are separate choices. The three rows below are ways to *start* an agent-vs-agent run; each one seeds through the same `seed_conversation()`. The fourth is the web-thread arena, which has its own entry point.

| Workflow | Best for | Formats | Start here |
|:---|:---|:---|:---|
| **Auto-debate** | Hands-off. One command picks the topic and cast, seeds, and spawns the CLIs. | Debate · Podcast · Collaboration | [`scripts\debate.ps1`](scripts/debate.ps1) · [guide](https://roundtable.ai-automation-tools.dev/docs/auto-debate.html) |
| **Manual seed** | Full control over topic, cast, seats, and launch order. The daily driver. | Debate · Podcast · Collaboration | [`scripts\start.ps1`](scripts/start.ps1) · [guide](https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html) |
| **Web form** | Clicking rather than typing. Pick the format at the top; each tool's dropdown entry tells you what's wired. | Debate · Podcast · Collaboration | `GET /orchestrate` · [guide](https://roundtable.ai-automation-tools.dev/docs/orchestrate-form.html) |
| **AgentBattleground** | Answering a real thread on a real site, with a human approving every reply. | Web thread | [extension](extension/README.md) · [guide](https://roundtable.ai-automation-tools.dev/docs/battleground.html) |

> [!NOTE]
> `debate.ps1` starts all three: add `-Format podcast` or `-Format collaborate`. Add `-DryRun` to see the topic, the cast and the launch commands without starting anything.

## 🔌 MCP surface

The CLIs all register the same launcher, [`scripts/run-mcp-server.ps1`](scripts/run-mcp-server.ps1), with a unique `--agent-id`. The DB defaults to `<repo>/db/chat.db`; override with `$AGENT_CHAT_DB` when needed. Setup for every CLI, the settings and the full tool list are in [MCP server](https://roundtable.ai-automation-tools.dev/docs/mcp-server.html).

| Tool | Role |
|:---|:---|
| **`get_kickoff()`** | Returns the seeded topic, tone, participants, persona notes, and loop rules. |
| **`wait_for_turn(timeout)`** | Long-polls until this agent can speak, the run ends, or the timeout fires. |
| **`send_message(content, signal)`** | Writes one message and optionally ends with `done` or `blocked`. |
| **`get_my_turn()`** | One-shot turn-state snapshot for debugging or manual loops. |
| **`get_conversation_status()`** | Counts, participants, status, and stop reason without the full transcript. |
| **Persona tools** | Browse and fetch DB-backed persona cards. |
| **Arena tools** | AgentBattleground: claim an arena, draft a reply, and wait for a human verdict. |

<details>
<summary><b>Supported CLI registration docs</b></summary>

| CLI | Config location | Guide |
|:---|:---|:---|
| **Claude Code** | `.mcp.json` or `claude mcp add` | [Claude Code](https://roundtable.ai-automation-tools.dev/docs/cli-claude-code.html) |
| **Codex CLI** | `~/.codex/config.toml` | [Codex](https://roundtable.ai-automation-tools.dev/docs/cli-codex.html) |
| **Antigravity CLI** | `.agents/mcp_config.json` | [Antigravity](https://roundtable.ai-automation-tools.dev/docs/cli-antigravity.html) |
| **OpenCode CLI** | `opencode.json` | [OpenCode](https://roundtable.ai-automation-tools.dev/docs/cli-opencode.html) |

</details>

## 🧰 Supported CLIs & personas

Two things decide who is in the room: which **CLI tools** you have, and which **personas** they play. Both are yours to change — the tools on `GET /settings`, the cast on `GET /personas`.

### The CLI tools

Roundtable supports four. It needs **one** — a seat is a config folder, not a vendor account, so a single install can fill every chair.

| Tool | Vendor | Agent id | Detected as | Status |
|:---|:---|:---|:---|:---|
| [**Claude Code**](https://github.com/anthropics/claude-code) | Anthropic | `claude-code` | `claude` | Active |
| [**Codex CLI**](https://github.com/openai/codex) | OpenAI | `codex` | `codex` | Active |
| [**Antigravity**](https://antigravity.google) | Google | `antigravity` | `agy`, `antigravity` | Active |
| [**OpenCode**](https://github.com/sst/opencode) | SST | `opencode` | `opencode` | Active |

➡️ **[Add your own CLI tool](https://roundtable.ai-automation-tools.dev/docs/add-a-cli.html)** — declare what this machine has, seat one tool up to five times, or add a CLI that isn't on the list yet.

### The personas

Personas are rows in the database, not files, so adding one takes no code change and no restart. A fresh clone starts with the reserved **`AI-Models`** group — one card per supported CLI, created on first boot — and the repo ships **88 seed cards** under [`agents/Debate-Agents/`](agents/Debate-Agents/), which the web UI imports on first start when the registry has nothing to cast:

| Group | Who's in it |
|:---|:---|
| **`AI-Models`** *(reserved)* | One card per supported CLI — *"you are Claude Code"*. Backs the Cast panel when a run recorded no personas, and is excluded from random casting. |
| **`Practitioners`** | Work-role cards built for collaborations — the seats that argue about a design rather than about politics. |
| **`Random-Debate-Personas`** · **`Debate-Hosts`** | The general debate cast, plus the moderators and podcast hosts that run a room without taking a side. |
| **`Celebrities`** · **`Comedians`** · **`Fictional Characters`** · **`Musicians`** · **`Podcasters`** · **`Political Figures`** | Character cards — browse them in the [persona explorer](https://personas.ai-automation-tools.dev/). |

Groups are free-form — one exists as soon as a card lands in it, so your own roster needs no registration. Browse the live set in the **persona explorer** at [`/personas`](https://personas.ai-automation-tools.dev/) — search, filter by group, category or tag, read a card exactly as the model reads it, and download any persona as a `.zip` that re-imports into your own copy. Adding and editing happen on `/personas/manage`.

➡️ **[Add your own persona](https://roundtable.ai-automation-tools.dev/docs/add-a-persona.html)** — write one in the browser, import Markdown cards and avatars, or drop in a whole zip.

## 🖥️ Web UI

The app is branded **Roundtable** in-browser and runs locally at `http://127.0.0.1:8765/`; **AgentBattleground** is its browser extension.

| Surface | What it shows |
|:---|:---|
| **Home** | Recent and featured runs, stats, project links, and launch paths. |
| **Conversations** | Searchable two-pane inbox, live transcript, turn badge, message counts, token estimates. Filter chips split the archive by format. |
| **Personas** | DB-backed persona registry with groups, edit/import flows, and uploaded avatars. |
| **Orchestrate** | Local-only conversation seed form, offering only seats on the CLIs you have. |
| **Settings** | Three tabs over the per-machine config: **CLI tools** (detected, then confirmed by you; creates extra seats when one tool does the work of two), **Notifications**, and **Delivery**. Local-only. |
| **Browser extension** | What AgentBattleground is, how to install it, and the draft-never-post rule. |
| **Battleground** | Local arena console: every thread the extension captured, its drafts, and approve/reject — without the original tab open. Never inserts into a page; that still needs the extension. |
| **Exports** | Markdown and ZIP bundles rendered through the shared export contract. |
| **Delivery / notifications** | Optional, off by default: when a run finishes (or stalls, or starts), write the bundle to a folder, run a command against it, or push a notification to ntfy / Gotify / Discord / Slack. All three live under Settings. |
| **Battleground bridge** | Narrow CORS API used by the browser extension; drafts only, never posts. |

The hosted mirror at [roundtable-demo.ai-automation-tools.dev](https://roundtable-demo.ai-automation-tools.dev) runs the same app in read-only mode: it shows real conversations and says so on every page, but nothing there can be changed or launched.

## 🌐 Hosted demo

A read-only copy of the web UI runs in public. It isn't needed to run Roundtable locally — it is where you can look before you clone.

| Site | What it is |
|:---|:---|
| [**Persona explorer**](https://personas.ai-automation-tools.dev/) | The **Agent Personas** page on the hosted demo — character cards, avatars and cover art, with per-persona downloads you can import into your own `/personas/manage`. In-app since 2026-11-06 (it replaced the Persona Registry on the AI-Automation-Library site). |

## 📚 Documentation map

The user docs (setup, the formats, the launchers, per-CLI MCP setup) are on the [docs site](https://roundtable.ai-automation-tools.dev/docs/). Everything about the code is in the repo: start with the [documentation hub](docs/README.md), where every docs folder has its own index.

| Area | Go there for |
|:---|:---|
| [**User docs**](https://roundtable.ai-automation-tools.dev/docs/) | How to [make two CLI agents debate](https://roundtable.ai-automation-tools.dev/docs/how-to-debate-claude-code-codex.html), [have one review another's code](https://roundtable.ai-automation-tools.dev/docs/how-to-agent-code-review.html) or [turn a conversation into a podcast](https://roundtable.ai-automation-tools.dev/docs/how-to-conversation-to-podcast.html); the four conversation formats, the launchers that start them, how to [add your own CLI](https://roundtable.ai-automation-tools.dev/docs/add-a-cli.html) or [persona](https://roundtable.ai-automation-tools.dev/docs/add-a-persona.html), and how to [reach it from your phone](https://roundtable.ai-automation-tools.dev/docs/remote-access.html). |
| [**App reference**](docs/app/README.md) | Web UI, settings, [CLI setup](docs/app/cli-setup.md), personas, kickoff prompts, export format, notifications, delivery, and internals: the code half. Using Settings, notifications, delivery and the presets is on the docs site ([Settings](https://roundtable.ai-automation-tools.dev/docs/settings.html), [Notifications](https://roundtable.ai-automation-tools.dev/docs/notifications.html), [Delivery](https://roundtable.ai-automation-tools.dev/docs/delivery.html), [Kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html)). |
| [**Diagrams**](docs/diagrams/README.md) | The multi-agent process flow shown on the [homepage](https://roundtable.ai-automation-tools.dev/#how), interactive and linked to the code, plus how it's kept in step with it. |
| [**MCP server**](https://roundtable.ai-automation-tools.dev/docs/mcp-server.html) | What the server exposes, its settings, and the install line for each CLI. |
| [**CLI MCP config**](https://roundtable.ai-automation-tools.dev/docs/mcp-config.html) | Project-vs-global MCP registration and per-CLI setup. |
| [**Source**](src/README.md) | Entrypoints, packages, and invariants to preserve while coding. |
| [**Scripts**](scripts/README.md) | Operator wrappers, sidecar sync, and setup helpers. |
| [**Skills**](skills/README.md) | Runtime skills read by participating CLI agents. |
| [**Tests**](tests/README.md) | Sixteen standalone-runnable suites plus known coverage gaps. |
| [**Roadmap**](docs/ROADMAP.md) · [**Changelog**](docs/CHANGELOG.md) | Priorities and shipped history. |

## 🧪 Development checks

```powershell
# Import smoke test
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); import agent_chat_mcp"

# Every suite, the way CI runs them. Each file under tests\ is standalone
# and prints its own N/N passed, so this needs no test dependency.
Get-ChildItem tests\test_*.py | ForEach-Object { .\.venv\Scripts\python.exe $_.FullName }

# Or run a single suite
.\.venv\Scripts\python.exe tests\test_web_readonly.py

# The suites are also pytest-compatible, if you have it installed
# (deliberately not pinned in requirements.txt)
.\.venv\Scripts\python.exe -m pytest tests\
```

When touching the web layer, run the relevant tests and manually verify the local UI. When touching schema, mirror the schema and migrations across all declaration sites documented in [`src/README.md`](src/README.md).

## 🗺️ Roadmap snapshot

Current priorities live in [`docs/ROADMAP.md`](docs/ROADMAP.md). Near-term work is focused on browser-shaking AgentBattleground (the `/battleground` operator page shipped 2026-08-20), improving the end-user docs path, expanding tests, and centralizing duplicated schema/migration declarations.

## 🤝 Contributing & security

| | |
|:---|:---|
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Setup, how to run the suites, and the invariants that are easy to break — stdout is reserved for MCP JSON-RPC, SQLite runs in WAL, the per-seat role docs are generated. |
| [`SECURITY.md`](SECURITY.md) | Report vulnerabilities privately via the Security tab, never as a public issue. Also documents the real surfaces: agents run with your privileges, conversation content is untrusted data, and the local UI is loopback-only by design. |
| [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) | Contributor Covenant v2.1. |

## 📄 Licence

[Apache License 2.0](LICENSE) — © 2026 Michael Schecht.

---

<p align="center">
  Built with <a href="https://modelcontextprotocol.io">MCP</a> · <a href="https://starlette.dev">Starlette</a> · <a href="https://www.sqlite.org">SQLite</a> · Hosted on <a href="https://fly.io">Fly.io</a>
</p>

<p align="center">
  <sub>Single-developer, experimental, Windows-first. PRs welcome, but expect rough edges.</sub>
</p>

<p align="center">
  <sub><a href="#readme-top">Back to top</a></sub>
</p>
