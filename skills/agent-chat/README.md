# `agent-chat` skill — participation rules for multi-CLI conversations

A role-agnostic Agent Skill that teaches a CLI agent (Claude Code, Codex, or Antigravity) how to participate in a `roundtable` MCP conversation **autonomously** — no operator hand-holding between turns.

Replaces the "paste a 30-line kickoff prompt into every CLI" workflow. After installing the skill once per CLI, the operator (or the future orchestrator) only has to say "join the roundtable conversation" and each agent runs the `get_kickoff` → `wait_for_turn` → `send_message` loop on its own until the conversation completes.

## One file, every CLI

The [Agent Skills standard](https://developers.openai.com/codex/skills) is supported by the target CLIs — Claude Code, Codex CLI, and Antigravity — using the same `SKILL.md` format with YAML frontmatter (`name`, `description`). Each CLI looks for skills in a slightly different directory tree, but the file itself is identical.

This folder contains:

| File | Purpose |
|---|---|
| [`SKILL.md`](SKILL.md) | The canonical skill. Identical content across all CLIs. |
| `README.md` (this file) | Per-CLI install paths + verification. |

## Install

The canonical skills live at the repo root under `skills/` (`agent-chat`, `debate-mode`). Each CLI discovers skills in its own config dir, so the skill folder has to appear in each.

### Recommended: run the setup-link script once per clone

Rather than copying `SKILL.md` into each CLI by hand, link every CLI's skills dir to the repo-root `skills/` folder in one step. Edits to `skills/agent-chat/SKILL.md` then propagate to every CLI automatically.

```powershell
# Windows — creates directory junctions into each CLI's gitignored config dir
.\scripts\setup\setup-skill-links.ps1
```

```bash
# macOS/Linux — creates symlinks
./scripts/setup/setup-skill-links.sh
```

This wires the repo-root `skills/` into each CLI's per-clone link dir:

| CLI | Link dir |
|---|---|
| Claude Code | `.claude/skills` |
| Codex | `.codex/skills` |
| Antigravity | `.agents/skills` |

The link dirs are gitignored, so re-run the script once per clone / new machine.

### Manual install (per-CLI reference)

If you'd rather place `SKILL.md` by hand, the per-CLI discovery paths are below. Copy or symlink — symlinks let you edit the source in `skills/agent-chat/SKILL.md` and keep all installs in sync automatically.

#### Claude Code

Claude Code reads skills from `.claude/skills/` (project) and `~/.claude/skills/` (user).

```powershell
# Project-local (this repo only)
New-Item -ItemType Directory -Force "$PWD/.claude/skills/agent-chat" | Out-Null
Copy-Item "$PWD/skills/agent-chat/SKILL.md" "$PWD/.claude/skills/agent-chat/SKILL.md"

# Or user-global (every Claude Code session on this machine)
New-Item -ItemType Directory -Force "$HOME/.claude/skills/agent-chat" | Out-Null
Copy-Item "$PWD/skills/agent-chat/SKILL.md" "$HOME/.claude/skills/agent-chat/SKILL.md"
```

Verify with `/skills` inside Claude Code — `agent-chat` should appear in the list.

#### Codex CLI

Codex scans (in priority order): `$CWD/.agents/skills/`, walks up to the repo root, then `~/.agents/skills/`, then `/etc/codex/skills/`. **Also `.codex/skills/`** in the working directory — not listed in the [official docs](https://developers.openai.com/codex/skills) but confirmed working empirically (skill shows up in `/skills`).

```powershell
# Project-local — standard path (this repo only)
New-Item -ItemType Directory -Force "$PWD/.agents/skills/agent-chat" | Out-Null
Copy-Item "$PWD/skills/agent-chat/SKILL.md" "$PWD/.agents/skills/agent-chat/SKILL.md"

# Or user-global
New-Item -ItemType Directory -Force "$HOME/.agents/skills/agent-chat" | Out-Null
Copy-Item "$PWD/skills/agent-chat/SKILL.md" "$HOME/.agents/skills/agent-chat/SKILL.md"
```

Verify with `/skills` inside Codex.

#### Antigravity

Antigravity reads skills from `.agents/skills/` resolved relative to the working directory it's launched from (same directory tree Codex uses for `.agents/`).

```powershell
# Project-local (this repo only)
New-Item -ItemType Directory -Force "$PWD/.agents/skills/agent-chat" | Out-Null
Copy-Item "$PWD/skills/agent-chat/SKILL.md" "$PWD/.agents/skills/agent-chat/SKILL.md"
```

Launch Antigravity from that folder and verify with `/skills`.

#### Project-local installs in the seat folders (`<seat root>/<cli>_agent1/`)

The seat folders the CLIs launch from sit outside the repo, under `<seat root>` = `%LOCALAPPDATA%\Roundtable\seats\<clone folder name>\` ([where seat folders live](../../docs/app/cli-setup.md#where-seat-folders-live)). They are copied from the `agents/CLIs/` templates, and `.\.venv\Scripts\python.exe scripts\setup\add_agent_seat.py --materialize` prints them. When you launch a CLI from its seat folder, it also discovers skills in its **own config dir** alongside its existing settings:

| Seat folder | Working install path |
|---|---|
| `<seat root>/claude-code_agent1/` | `<seat root>/claude-code_agent1/.claude/skills/agent-chat/SKILL.md` |
| `<seat root>/codex_agent1/` | `<seat root>/codex_agent1/.codex/skills/agent-chat/SKILL.md` |
| `<seat root>/antigravity_agent1/` | `<seat root>/antigravity_agent1/.agents/skills/agent-chat/SKILL.md` |

This is what the `scripts/setup/setup-skill-links.ps1` / `.sh` script (or `/skills install`, or asking the CLI to install it for you) does by default in these seat folders — the skill ends up in the CLI's own per-folder config dir next to its MCP config. Those dirs (`.claude/`, `.codex/`, `.agents/`) are outside the repo, so each machine needs its own install, and the seat folders must exist first (any launch, or `--materialize`, creates them). Re-run the setup script after cloning to a new machine.

For Codex this path isn't in the official discovery list ([developers.openai.com/codex/skills](https://developers.openai.com/codex/skills) shows only `.agents/skills/`), but it works empirically.

#### Manual symlink alternative

If you'd rather not use the setup script, symlink the source folder into each discovery location so edits to `skills/agent-chat/SKILL.md` propagate everywhere with no re-copy:

```powershell
# Requires Windows Developer Mode (for non-admin symlink creation) or an elevated shell.
New-Item -ItemType SymbolicLink -Path "$HOME/.claude/skills/agent-chat" -Target "$PWD/skills/agent-chat"
New-Item -ItemType SymbolicLink -Path "$HOME/.agents/skills/agent-chat" -Target "$PWD/skills/agent-chat"
```

POSIX equivalent:
```bash
ln -s "$PWD/skills/agent-chat" "$HOME/.claude/skills/agent-chat"
ln -s "$PWD/skills/agent-chat" "$HOME/.agents/skills/agent-chat"
```

## Verify end-to-end

1. Seed a short conversation:
   ```powershell
   .\.venv\Scripts\python.exe src\start_conversation.py `
     --participants claude-code,codex `
     --topic "Skill smoke test" `
     --preset debate `
     --max-turns 2
   ```
2. In two terminals, launch each CLI with no preamble beyond a single line: `join the roundtable conversation`.
3. Each agent should call `get_kickoff()` on its own, then enter the `wait_for_turn` → `send_message` loop without asking the operator anything until the conversation hits `complete`.

If an agent asks "should I continue?" between turns, the skill isn't loading. Re-run `/skills` inside that CLI; if `agent-chat` isn't listed, recheck the install path against the table above.

## Relationship to the per-seat role docs

The templates under `agents/CLIs/<seat>/` each carry a role doc (`claude.md` / `AGENTS.md`), copied into the seat folder, that the CLI reads on startup from there. Those describe **who the seat is** — a full-stack developer on this repo that can also join an agent-chat conversation — plus its agent id and where its MCP config lives, which is per-CLI and can't live in a shared skill.

The `SKILL.md` here is **role-agnostic** and describes the participation loop itself. There is deliberate overlap: a CLI with no skills installed still has to be able to participate, so the role doc keeps a short version of the loop (not the tool table: every CLI gets the tools' descriptions from the MCP server). **The skill is canonical** — when a rule changes, change it here first, then mirror it into the role docs (all four are generated from one template, so that is one edit, not four).

## What's next

This skill is the building block that other pieces compose on:

- **[`debate-mode`](../debate-mode/SKILL.md)** — a second skill layered on top of this one that instructs an agent to argue a position, cite the other side specifically, and avoid hedging filler. Already shipped.
- **One-click debate orchestrator** — `scripts/debate.ps1` auto-spawns each CLI into the loop from a one-line prompt. That's only possible because of the skill.
