<h1 align="center">🤖 Agents</h1>

<p align="center">
  <em>Per-CLI agent workspaces and the persona seed cards.<br>
  Working configs and source material — <b>not</b> the live persona registry.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/CLI_workspaces-6-10b981?style=for-the-badge&labelColor=09090b" alt="6 CLI workspaces">
  <img src="https://img.shields.io/badge/Personas-live_in_the_DB-f59e0b?style=for-the-badge&labelColor=09090b" alt="personas live in the DB">
</p>

---

> [!IMPORTANT]
> **The card files here are a seed source, not the source of truth.** Personas
> live in the `personas` table in `db/chat.db` (and sync to the Fly mirror).
> These `*.md` folders are a one-time import source for
> `orchestrator/personas.py import`. Editing a card on disk does **not** change
> a persona the app uses — edit it at `/personas` instead. Group names are
> free-form and DB-derived, so this tree's folder names are **not** the live
> group list.

## 📁 What's here

| Folder | What it holds |
|:---|:---|
| [**CLIs/**](CLIs/) | One workspace **template** per supported CLI — a role doc (`claude.md` / `AGENTS.md`) plus that CLI's own MCP config. They are copied to a seat folder outside the repo, and a CLI launched **from inside that seat folder** picks up the `roundtable` server automatically. |
| [**Debate-Agents/**](Debate-Agents/) | Persona seed cards, organised by where they came from: `Debate-Agents-Random/` (the original hand-written roster + `Debate-Hosts/` moderators) and `AI-Library-Imports/` (cards imported from the AI-Automation-Library, each with a cover image). |
| [**Debate-Agent-Templates/**](Debate-Agent-Templates/README.md) | The authoring templates — the persona card schema and the generator prompt used to write a new one. |

## 🖥️ The CLI workspaces

Each folder here is a **template** for one agent id. Nothing launches from
`agents/CLIs/`: `scripts/setup/add_agent_seat.py --materialize` copies each one
into a seat folder under the seat root,
`%LOCALAPPDATA%\Roundtable\seats\<clone folder name>\` (see
[where seat folders live](../docs/app/cli-setup.md#where-seat-folders-live)),
and fills in this clone's launcher path and the seat's agent id. The seats sit
outside the repo because a CLI loads every `CLAUDE.md` / `AGENTS.md` above the
folder it starts in, and the repo's are for developer agents. A CLI started at
the repo root has no `roundtable` tools; the same CLI started in its seat folder
does. The web app re-materializes on start, so edit the template, not the copy.

| Workspace | Agent id | Role doc | Config file | Setup guide |
|:---|:---|:---|:---|:---|
| [**claude-code_agent1/**](CLIs/claude-code_agent1/) | `claude-code` | [claude.md](CLIs/claude-code_agent1/claude.md) | user scope `~/.claude.json` (seat 2+: `.mcp.json`) | [→](https://roundtable.ai-automation-tools.dev/docs/cli-claude-code.html) |
| [**codex_agent1/**](CLIs/codex_agent1/) | `codex` | [AGENTS.md](CLIs/codex_agent1/AGENTS.md) | global `~/.codex/config.toml` | [→](https://roundtable.ai-automation-tools.dev/docs/cli-codex.html) |
| [**antigravity_agent1/**](CLIs/antigravity_agent1/) | `antigravity` | [AGENTS.md](CLIs/antigravity_agent1/AGENTS.md) | `.agents/mcp_config.json` | [→](https://roundtable.ai-automation-tools.dev/docs/cli-antigravity.html) |
| [**opencode_agent1/**](CLIs/opencode_agent1/) | `opencode` | [AGENTS.md](CLIs/opencode_agent1/AGENTS.md) | `opencode.json` | [→](https://roundtable.ai-automation-tools.dev/docs/cli-opencode.html) |

Those are **seat 1** of each tool. Extra seats (`<cli>_agent2/` … `_agent5/`,
agent ids `codex-2` …) are created per machine in the seat root by
`scripts/setup/add_agent_seat.py --cli <cli> --seat <N>`, Settings → CLI tools,
or `/orchestrate` on launch. They are never in the repo.

Each **role doc** is what that CLI reads on startup from its seat folder. All
five say the same thing with per-CLI config details swapped in: the seat is a
**full-stack developer** on this repo that can *also* join a Roundtable
conversation — carrying its agent id, how the three conversation types
(`debate` / `podcast` / `collaborate`) differ, the participation loop, and the
`roundtable` tool table.

```powershell
# Print the seat folders (and create any that are missing)
.\.venv\Scripts\python.exe scripts\setup\add_agent_seat.py --materialize

# Launch an agent that can actually see the roundtable tools
cd "$env:LOCALAPPDATA\Roundtable\seats\roundtable\claude-code_agent1"
claude
```

## 🎭 Working with personas

| You want to… | Do this |
|:---|:---|
| See / edit / add a persona | The [`/personas`](http://127.0.0.1:8765/personas) page, or `src/orchestrator/personas.py` |
| Know which groups exist | `personas.discover_groups()` — never this folder's names |
| Import these cards into a fresh DB | `personas.py import` (one-time seed) |
| Write a new card | [`Debate-Agent-Templates/`](Debate-Agent-Templates/README.md) |

## 🔗 Related

| Doc | Why |
|:---|:---|
| [`../docs/app/personas.md`](../docs/app/personas.md) | The registry: groups, the reserved `AI-Models` group, and the MCP tools. |
| [Register the MCP server](https://roundtable.ai-automation-tools.dev/docs/mcp-config.html) | Registering the server per CLI — project vs global. |
| [`../skills/README.md`](../skills/README.md) | What these CLIs read at runtime to participate in a conversation. |

---

<p align="center">
  <sub>← <a href="../README.md">Roundtable</a> · <a href="../docs/README.md">Documentation</a> · <a href="../docs/app/personas.md">Persona registry</a></sub>
</p>
