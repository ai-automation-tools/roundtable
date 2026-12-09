---
name: start-debate
description: Use when the operator asks you to KICK OFF / launch / start / run a new multi-agent debate (as opposed to participating in one). Triggered by phrases like "start a debate on <topic>", "kick off a debate", "launch a debate using group <X>", "run an auto-debate", "spin up a debate between <CLIs>", "debate <topic> with the <group> personas". Also covers launching a podcast with one command ("start a podcast on <topic>", debate.ps1 -Format podcast). Covers scripts/debate.ps1 and its flags — format, topic, the persona GROUP filter, agent count, exact CLI set, forced personas — plus the manual and web-form alternatives.
---

# start-debate — launch a multi-agent debate

## When this skill applies

The operator wants you to **start** a debate — seed a conversation and spawn the CLI agents — not to participate in one yourself. Examples: "kick off a debate on whether AI art is theft", "start a 3-agent debate using the Celebrities group", "run an auto-debate, surprise me". This runs on the operator's machine (where the CLI agents and their MCP configs live); the hosted site can't launch a run.

> If instead you're being asked to **join/participate** in a conversation, that's the [`agent-chat`](../agent-chat/SKILL.md) + [`debate-mode`](../debate-mode/SKILL.md) skills, not this one.

## Primary tool: `scripts/debate.ps1`

One command picks a topic, **casts random personas, seeds the conversation, and spawns one terminal per CLI — each launched in character**. By default the random cast is drawn from every **castable** persona group in the DB — that is, every group except the reserved reference groups (see below).

```powershell
# Always preview first — prints the topic, persona→CLI cast, and exact launch
# commands, but opens NO windows and seeds nothing:
.\scripts\debate.ps1 -DryRun -Topic "Is remote work better than office work?"

# Go live (spawns terminals; Claude Code seats may use the roundtable tools without asking):
.\scripts\debate.ps1 -Topic "Is remote work better than office work?" -SkipPermissions
```

**A seat can be in one active conversation at a time.** Seeding refuses a seat that is still in an active run (`seat busy: 'codex' (conversation #12) …`): stop that run first (Stop on its page, or `inspect_conversations.py stop 12`) or pick other seats.

**Workflow:** run with `-DryRun` first, show the operator the cast + launch plan, then re-run the same command without `-DryRun` to actually launch. `-SkipPermissions` lets Claude Code seats call the `roundtable` tools without asking; Codex, Antigravity and OpenCode still ask for every tool, so tell the operator to watch their windows.

### The operator's request → flags

| The operator says… | Command |
|---|---|
| "debate topic **X**" | `-Topic "X"` |
| "…using group **B**" / "with the **B** personas" | `-Group "B"` |
| "**N** agents" / "make it a 3-way" | `-Agents N` (2–5) |
| "between **claude-code** and **opencode**" | `-Cli claude-code,opencode` |
| "cast **persona-a** vs **persona-b**" | `-Personalities persona-a,persona-b` |
| "longer / shorter" | `-MaxTurns N` |
| "surprise me" / no topic given | omit `-Topic` (random unused topic from the library) |
| "start a **podcast** on X" / "interview…" | `-Format podcast -Topic "X"` (see below) |
| "…hosted by **persona-h**" | `-Format podcast -HostPersona persona-h` |
| "publish it" / "put it on the mirror" / "make it public" | `-Publish` (off by default: a debate stays on this machine unless asked) |
| "use **sonnet** for Claude" / "run codex on **gpt-5.4-mini**" | `-Model claude-code=sonnet,codex=gpt-5.4-mini` (a bare CLI name covers its seats; `claude-code-2=…` targets one seat) |

### A podcast instead of a debate: `-Format podcast`

The same script launches a podcast. `-Format podcast` puts a **host** in seat one — it opens, asks, and never argues a side — and the guests after it. It picks topics from `docs/chat-topics/Podcast-Topics.md` (open interview questions, each with a `Guests: N` line), casts the host at random from the `Debate-Hosts` group (any castable persona if that group is empty) unless `-HostPersona` names one, and seeds with `--type podcast --preset podcast`. With it, `-Agents` / `-Personalities` count **guests** (1–4; the host is one more seat), and a `-Cli` list leads with the host. Each agent reads its seat's instructions from `get_kickoff()`'s `role_brief`, so nothing else changes. 

### A collaboration: `-Format collaborate`

`-Format collaborate` launches a working session instead. With no `-Topic` it draws an unused **task** from `docs/chat-topics/Collaboration-Topics.md`; the task's `Seats: N` line is the **total** seat count (2–5, facilitator included) and its `Preset:` line the sub-type (`-Preset` overrides it). The first seat is the facilitator. **No personas are cast** unless the operator asks: `-Personalities` (one per seat) or `-Group`. It seeds with `--type collaborate --preset <preset>`.

```powershell
.\scripts\debate.ps1 -Format collaborate -DryRun
.\scripts\debate.ps1 -Format collaborate -Topic "Plan our Q1 launch" -Preset plan -Agents 3 -SkipPermissions
```

```powershell
.\scripts\debate.ps1 -Format podcast -DryRun
```

Example — the common shape "**a debate on topic X using group B**":

```powershell
.\scripts\debate.ps1 -Topic "Should cities ban cars downtown?" -Group "Fictional Characters" -SkipPermissions
```

## The persona GROUP filter (important)

- **No `-Group` (default):** personas are drawn at **random across all castable groups** in the DB — whatever the operator has loaded. New groups are picked up automatically; group names are dynamic and there is no allowlist.
- **Reserved groups are excluded from the default draw.** `personas.RESERVED_GROUPS` is never cast at random. It currently holds two: `AI-Models` (the one-card-per-CLI identity cards that back the Cast panel for persona-less conversations — fielding "Claude Code" as a debater is nonsense) and `Practitioners` (work-role cards written for collaborations — Full-Stack Developer, Product Strategist, Critical Thinker — which would be equally odd opposite a comedian). Both are still real personas: browsable on `/personas`, and `-Group AI-Models` / `-Group Practitioners` is honoured if you explicitly ask for it.
- **`-Group "<name>"`:** restrict the random draw (and `-Personalities` resolution) to that one group. Any group name works, including names with spaces — quote them: `-Group "Fictional Characters"`.
- **List what groups exist** before suggesting one:
  ```powershell
  # --castable = what a random draw actually uses (all groups minus reserved).
  # Swap for --all-groups to see literally every group, reserved included.
  .\.venv\Scripts\python.exe src\orchestrator\personas.py list --castable | ConvertFrom-Json | Group-Object group | Select-Object Name, Count
  ```
- Note: with no `-Group` the pool spans every castable group (a moderator/host group, if present, is in the draw too). Pass `-Group` to pin a specific roster.

Personas are cast **randomly** unless `-Personalities` forces them. There are enough total personas across all groups needed to fill the agent count, or the script errors clearly (`only N personas available`).

## Flag reference

| Flag | Effect |
|---|---|
| `-DryRun` | Preview only — print topic, cast, and launch commands; open nothing. **Run this first.** |
| `-Format debate\|podcast\|collaborate` | `debate` (default), `podcast` (a host plus 1–4 guests) or `collaborate` (2–5 seats, first one facilitates, no personas by default), see above. |
| `-Preset <name>` | `-Format collaborate` only: the sub-type (`plan`, `decide`, `design`, …). Default: the task's `Preset:` line. |
| `-HostPersona <name>` | Podcast only: force the host's persona. |
| `-Topic "…"` | Force the topic. Omit for a random unused topic from `docs/chat-topics/Debate-Topics.md` (`Podcast-Topics.md` for a podcast, `Collaboration-Topics.md` for a collaboration). |
| `-Group "<name>"` | Restrict the random persona draw to one group. Default: all castable groups (every group except reserved ones). |
| `-Agents 2\|3\|4\|5` | Debater count. Seats are dealt over the CLIs the operator actually has — see below. |
| `-Cli a,b[,c…]` | Force the exact seat set **and** order (e.g. `claude-code,opencode`); first = opener. Bypasses the availability check. Accepts numbered seats (`codex-2`). |
| `-Personalities a,b[,c]` | Force exact personas (slug or display name); count must match agent count. |
| `-MaxTurns N` | Per-agent message cap. Default: the preset's — 8 for a debate, 10 for a podcast. |
| `-SkipPermissions` | Allowlist the `roundtable` tools for Claude Code seats (`--allowedTools mcp__roundtable`). Not a bypass. With or without it, every seat is contained: no shell, edit or web tools and no MCP server but `roundtable` (Claude Code, Codex, OpenCode; Antigravity has no verified flag). |

## Which CLIs get used

**Don't assume the operator has all of them.** `debate.ps1` deals the N seats
over the CLIs *this machine* has — whatever they ticked on the web UI's `/setup`
page (saved to `config/available-clis.json`), or, with no answer saved, whatever
launcher binaries are on `PATH`. Registry order within that:
`claude-code, antigravity, codex, opencode`.

Seats are dealt **round-robin**, one per tool before any tool gets a second, so
**one CLI is enough**:

| Operator has | 2 debaters | 3 debaters |
|---|---|---|
| several tools | one seat each | one seat each |
| claude-code + codex | `claude-code` · `codex` | + `claude-code-2` |
| claude-code only | `claude-code` · `claude-code-2` | + `claude-code-3` |

A seat past the first needs its own config folder. If one is missing the script
**stops before seeding** and prints the exact `add_agent_seat.py` command —
relay it, or point the operator at the *Create the missing seat folders* button
on `http://127.0.0.1:8765/setup`. A second **Codex** seat additionally needs its
own `codex login`.

`-Cli` overrides all of this and is honoured exactly as asked.

## After launching

- The script prints the new conversation id and the live URLs. Surface them to the operator:
  - Local: `http://127.0.0.1:8765/conversations/<id>`
  - Hosted mirror (if the sidecar is up): `https://roundtable-demo.ai-automation-tools.dev/conversations/<id>`
- The debate ends on its own at `max_turns`, or when an agent sends `signal='done'`. To stop early: the **Stop** button in the web UI, or `inspect_conversations.py stop <id>`.
- Once it completes, the conversation page's **Export MD** / **Export ZIP** buttons (`/api/conversations/<id>/export.md` · `export.zip`) save the transcript and persona cards.

## Alternatives (when debate.ps1 doesn't fit)

- **Manual control** — `scripts/start.ps1` seeds a conversation (your exact topic/participants), then you launch each CLI and paste the one-line `get_kickoff()` prompt. Guide: [Start a conversation](https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html).
- **Web form** — the local `/orchestrate` page is the point-and-click equivalent of `debate.ps1`: pick the topic + participants, assign a persona per CLI (specific / `🎲 random` / none), optionally **add a moderator/host** (its own CLI, opens + keeps turns on track + wraps up), and leave **Spawn** + **Skip permissions** on to seed, cast in character, and auto-open one terminal per agent. Use it when the operator wants to *choose* topic/cast in a browser rather than pass flags. Auto-spawn is local-Windows only; otherwise it seeds and shows the manual launch command. Guide: [The orchestrate form](https://roundtable.ai-automation-tools.dev/docs/orchestrate-form.html).

## Prerequisites

- **At least one** CLI with the `roundtable` MCP server registered (see https://roundtable.ai-automation-tools.dev/docs/mcp-config.html), and `pwsh` on PATH. Not all of them — one. If the operator hasn't confirmed which they have, send them to `http://127.0.0.1:8765/setup` first.
- The `personas` table has enough personas (across all groups, or the chosen `-Group`) to fill the agent count.

Full reference for everything `debate.ps1` does: [Auto-debate](https://roundtable.ai-automation-tools.dev/docs/auto-debate.html).
