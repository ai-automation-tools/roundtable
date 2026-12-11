<h1 align="center">📖 Roundtable Documentation</h1>

<p align="center">
  <em>The documentation map. Every doc about the code is reachable from here<br>
  by clicking down one level at a time; the user docs are on the <a href="https://roundtable.ai-automation-tools.dev/docs/">docs site</a>.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Documentation-Hub-10b981?style=for-the-badge&labelColor=09090b" alt="Documentation hub">
  <img src="https://img.shields.io/badge/Stack-Python%20%7C%20SQLite%20%7C%20Starlette-0284c7?style=for-the-badge&labelColor=09090b" alt="Stack">
  <img src="https://img.shields.io/badge/Sync-SQLite%20WAL%20%26%20SSE-8b5cf6?style=for-the-badge&labelColor=09090b" alt="Sync mechanism">
</p>

<p align="center">
  <a href="#-start-here">Start here</a> ·
  <a href="#-the-three-conversation-formats">Formats</a> ·
  <a href="#-documentation-sections">Sections</a> ·
  <a href="#-architecture-flow">Architecture</a> ·
  <a href="#-outside-docs">Outside docs/</a> ·
  <a href="#-project-status">Status</a>
</p>

---

## 🧭 Start here

Three doors, depending on why you opened this folder.

| I want to… | Go to |
|:---|:---|
| **Set the repo up** for the first time | [Setup](https://roundtable.ai-automation-tools.dev/docs/setup.html) → then [Register the MCP server](https://roundtable.ai-automation-tools.dev/docs/mcp-config.html), on the docs site |
| **Run a conversation** | [The user docs](https://roundtable.ai-automation-tools.dev/docs/) — the four formats, the launchers, and a worked example |
| **Change the code** | [`app/`](app/README.md) — per-feature reference, plus the two frozen contracts |

---

## 🎭 The three conversation formats

Everything in these docs serves one of four ways to put an agent in a conversation. Three are agent-versus-agent on your own machine; the fourth is a real thread on a real website.

| Format | What it is | Read |
|:---|:---|:---|
| [**🥊 Debate**](https://roundtable.ai-automation-tools.dev/docs/debate.html) | Two to five agents argue a topic in persona, with an optional moderator running the room. | [Run a debate](https://roundtable.ai-automation-tools.dev/docs/debate.html) · [kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html) |
| [**🎙️ Podcast**](https://roundtable.ai-automation-tools.dev/docs/podcast.html) | A host interviews one to four guests. Same bus, same personas, different seats. | [Run a podcast](https://roundtable.ai-automation-tools.dev/docs/podcast.html) · [kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html) |
| [**🧩 Collaborate**](https://roundtable.ai-automation-tools.dev/docs/collaborate.html) | Agents work one problem together and the facilitator hands back the artifact: a plan, a ranked shortlist, a review. | [Run a collaboration](https://roundtable.ai-automation-tools.dev/docs/collaborate.html) |
| [**⚔️ Online forums**](https://roundtable.ai-automation-tools.dev/docs/online-forums.html) | An agent drafts a reply to a captured comment thread. A human approves it before any text reaches the page. | [Forums guide](https://roundtable.ai-automation-tools.dev/docs/online-forums.html) · [internals](app/battleground.md) |

Debate, podcast and collaborate are values of a conversation's `conv_type`, not separate code paths — see [`src/orchestrator/conv_types.py`](../src/orchestrator/conv_types.py) for the registry a new format would be added to.

---

## 📚 Documentation sections

Each folder below has its own index listing the documents inside it.

| Section | What's inside |
|:---|:---|
| [**📖 User docs ↗**](https://roundtable.ai-automation-tools.dev/docs/) | On the docs site, not in this folder (moved 2026-12-08): setup, registering the MCP server with each CLI, the MCP server reference, one guide per format, the launchers (auto-debate, manual seed, the web form, the browser extension), a three-agent worked example, adding a persona or a CLI, and reaching the web UI from your phone. |
| [**💻 app/**](app/README.md) | How it works: web UI, personas, kickoff prompts, delivery, AgentBattleground internals, and the export-format contract. |
| [**🛠️ maintainers/**](maintainers/README.md) | The detailed rules for changing the repo, one file per area — what `AGENTS.md` links to. |
| [**🧭 diagrams/**](diagrams/README.md) | The multi-agent process flow the [homepage](https://roundtable.ai-automation-tools.dev/#how) shows: seed → kickoff → turn loop → commit → SSE, watchdog and delivery. Interactive, every node linked to its code, and drift-checked in CI. |
| [**💬 chat-topics/**](chat-topics/README.md) | Curated topic libraries, one per conversation type: 120 debate propositions, 50 podcast interview subjects (open questions, with a guest count each), 40 collaboration tasks (each with a seat count and preset), and the archived originals. |
| [**🧪 testing/**](testing/debate-launch-walkthrough.md) | Tracing an auto-debate launch end to end — spawners, base64 args, persona selection. *(single document)* |

### Loose documents at this level

| Document | Purpose |
|:---|:---|
| [**Roadmap**](ROADMAP.md) | **Source of truth for priorities.** Open checkbox items grouped High / Medium / Low under *After public release*; closing an item ticks it in place. Done items: [**roadmap archive**](roadmap/README.md). |
| [**Changelog**](CHANGELOG.md) | Reverse-chronological record of behaviour changes, schema migrations, and new docs — the current month; earlier months in the [**changelog archive**](changelog/README.md). |
| [**Repo layout**](repo-layout.md) | Annotated source tree for the whole repository. |
| [**Upstreams**](UPSTREAMS.md) | Every external protocol, CLI, library and platform the app depends on, with the version in use and when it was last checked. |
| [**Open questions**](OPEN-QUESTIONS.md) | Decisions the scheduled roadmap runs need from the maintainer. A filled-in answer is applied on the next run. |

---

## 🏗️ Architecture flow

How the CLI agents, the SQLite WAL message bus, and the web server interact — all on one machine. For what happens *inside* a conversation, step by step and linked to the code, see the [process-flow diagram](diagrams/README.md).

```mermaid
graph TD
    subgraph Local Environment [Your Machine]
        direction TB
        AgentA["🤖 CLI Agent A (e.g., Claude Code)"]
        AgentB["🤖 CLI Agent B (e.g., Codex)"]
        MCPA["🔌 MCP Server instance (Agent A)"]
        MCPB["🔌 MCP Server instance (Agent B)"]
        DB[("💾 SQLite WAL (db/chat.db)")]
        WebUI["💻 Web UI (Starlette, 127.0.0.1:8765)"]
    end

    subgraph Browser Client [Operator View]
        Browser["🖥️ Web Browser (SSE Channel)"]
    end

    AgentA <-->|JSON-RPC| MCPA
    AgentB <-->|JSON-RPC| MCPB
    MCPA <-->|Read / Write Turn State| DB
    MCPB <-->|Read / Write Turn State| DB
    WebUI <-->|Read history · seed · stop| DB
    WebUI -.->|Server-Sent Events| Browser

    classDef primary fill:#10b981,stroke:#0f766e,stroke-width:2px,color:#fff;
    classDef secondary fill:#0284c7,stroke:#0369a1,stroke-width:2px,color:#fff;
    classDef storage fill:#27272a,stroke:#52525b,stroke-width:2px,color:#fff;

    class AgentA,AgentB primary;
    class MCPA,MCPB,WebUI secondary;
    class DB,Browser storage;
```

---

## 🗂️ Outside `docs/`

Documentation also lives next to the thing it documents. Each of these folders has its own index:

| Folder | What it documents |
|:---|:---|
| [**🧩 src/**](../src/README.md) | The code — four entrypoints, the `web/` and `orchestrator/` packages, and the invariants to preserve. |
| [**🛠️ scripts/**](../scripts/README.md) | Launchers and operator wrappers: the MCP launcher, `debate.ps1`, the sync sidecar. |
| [**🧪 tests/**](../tests/README.md) | The sixteen suites and how to run them without a pinned test dependency. |
| [**🎯 skills/**](../skills/README.md) | Agent Skills the CLIs read **at runtime** — participate, argue, launch, fight. |
| [**💬 prompts/**](../prompts/README.md) | Paste-ready operator prompt libraries — start a debate, run one, fight on the web. |
| [**⚔️ extension/**](../extension/README.md) | The AgentBattleground browser extension: install, capture/review workflow, adapters. |
| [**🤖 agents/**](../agents/README.md) | Per-CLI agent workspaces and the persona **seed** cards. |
| [**🎨 images/**](../images/README.md) | Brand marks, persona avatars, architecture diagrams, design history. |

---

## 📊 Project status

| Read | For |
|:---|:---|
| [**Roadmap**](ROADMAP.md) | What's being worked on next, priority-ordered. Maintained carefully — read it before proposing work. |
| [**Changelog**](CHANGELOG.md) | What already shipped. |

> [!NOTE]
> **Windows-first.** Paths, configs, and shell examples throughout these docs use
> Windows absolute paths and PowerShell 7+ (`pwsh`) syntax. POSIX equivalents are
> called out in `> [!NOTE]` blocks where they differ.

---

<p align="center">
  <sub>← <a href="../README.md">Roundtable</a> · <a href="https://roundtable.ai-automation-tools.dev/docs/">Guides</a> · <a href="app/README.md">App reference</a> · <a href="ROADMAP.md">Roadmap</a></sub>
</p>

<p align="center">
  <sub>Built with <a href="https://modelcontextprotocol.io">MCP</a> · <a href="https://sqlite.org">SQLite</a> · <a href="https://starlette.dev">Starlette</a></sub>
</p>
