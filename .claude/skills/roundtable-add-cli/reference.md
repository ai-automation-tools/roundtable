# Add-a-CLI — file-by-file reference

Exact edits and config templates for each surface in the Step 4 checklist. Symbols are referenced by name because line numbers drift; grep for the symbol to find it. `<id>` = the new agent-id (e.g. `opencode`), `<Display>` = "OpenCode", `<Vendor>` = "SST".

---

## 1. `src/orchestrator/preflight.py` — canonical

Three edits:

- **`SUPPORTED_CLIS`** tuple — append `"<id>"`.
- **`check_<id>()`** — copy the existing checker whose config shape matches your CLI and change the path + the key the MCP block lives under. The four shapes already in the file:
  - `check_claude_code()` — seat dotfile `seats.seat_dir(agent_id) / ".mcp.json"`, JSON, block at `data["mcpServers"]["roundtable"]` (user scope `~/.claude.json` for seat 1).
  Every seat path goes through `seats.seat_dir()` — the seat folder is outside the repo (`<seat root>/<id>_agent<N>`), never `agents/CLIs/`.
  - `check_codex()` — **global** `~/.codex/config.toml`, TOML, block at `data["mcp_servers"]["roundtable"]`.
  - `check_antigravity()` — repo dotfolder JSON, `mcpServers.roundtable`.
  - `check_opencode()` — repo-root `opencode.json`, **top-level `mcp` key**, and it **normalizes a single `command` array** into `(command, args)` before calling `_check_mcp_entry`. Reuse this branch if your CLI uses a command array.
  All checkers end by delegating to `_check_mcp_entry(...)` — that CLI-agnostic helper validates command/args/launcher; do not duplicate its logic.
- **`_CHECKS`** dict — add `"<id>": check_<id>,`.

`run_preflight()` and `PreflightResult`/`PreflightFailure` need no change.

---

## 2. `src/web/render/home.py` — homepage (two lists + prose)

- **`_SUPPORTED_CLIS`** (drives the Supported-CLIs matrix table via `_render_homepage_clis_table()`). Entry shape:
  `("<Display>", "<Vendor>", "<id>", "<repo-or-home-url>", "Active", True)`.
  For a deprecated/fallback CLI use `"Deprecated · fallback", False` (greys the row).
- **`_CLI_RESOURCES`** (drives the "Supported CLIs" Resources tile via `_res_cli_row()`). Entry shape:
  `("<Display>", "<repo-url>", "<docs-url>")`. Use the tool's real docs URL.
- **Prose / stat updates:** search the file for `Six` and the standalone CLI-count `6` stat card and bump them (they're hardcoded in the hero + meta description + a stat tile). Grep: `grep -n "Six\|>6<" src/web/render/home.py`.

---

## 3. `src/web/render/orchestrate.py` — the /orchestrate form

- **`_ORCH_CLI_IDS`** tuple — append `"<id>"`.
- **Checkbox block** — the participant checkboxes are hand-written `<label><input value="<id>">…</label>` blocks, NOT generated from the tuple. Copy an existing block and change the value + label.

`src/web/api/orchestrate.py` validates `moderator_cli` against the imported `SUPPORTED_CLIS` — no change.

---

## 4. `src/orchestrator/model_personas.py` — AI-Models card

Add an entry to **`MODEL_CARDS`**, keyed by `<id>` (the key doubles as the slug):

```python
"<id>": (
    "<Display>",
    ["ai-model", "<vendor-lower>", "cli"],   # tags; add "deprecated" if fallback
    """<original 1–3 paragraph description of the tool — what it is, who makes it,
its strengths as a debate participant. NOT a copy of any vendor system prompt.""",
),
```

`ensure_model_personas()` creates it on web-UI boot (create-if-missing), so it lands in the reserved `AI-Models` group and backs the Cast panel automatically.

---

## 5. `scripts/lib/spawn-agents.ps1` — spawn registry (auto-spawn only)

Add an entry to the **`$Clis`** ordered hashtable. Shape per entry:

```powershell
'<id>' = @{
    Exe       = '<binary-on-PATH>'           # e.g. 'opencode run'
    PromptArg = '<how the opening prompt is passed>'   # {0} = quoted opening prompt; e.g. '-i {0}'
    Allow     = '<roundtable-only allowlist flag>'     # used only with -SkipPermissions; '' if none verified
    Deny      = '<containment flags>'                  # EVERY launch: no shell, writes, web or other MCP; '' if the seat config does it
}
```

**Never a blanket bypass.** `--dangerously-skip-permissions`, `--yolo` and `--auto` approve every
tool, and a seat reads text anyone could have written (persona cards, topics, peers' messages,
captured threads). `Allow` may only allowlist the `roundtable` MCP tools, and `Deny` (or, for a CLI
without verified flags, a `permission` block in the seat's own config, as OpenCode's
`opencode.json` has) must take away shell, file writes, web and every other MCP server (audit RT-01).
`tests/test_spawn_allowlist.py` fails on a bypass flag in any launch plan.

There is no `Dir`: `Resolve-AgentSeat` launches every seat from `<seat root>\<id>_agent<N>` (`Get-SeatRoot`, outside the repo) after `Invoke-SeatMaterialize` has copied the template there.

Order matters — it's the CLI preference order; the first entry is the default `--first`. **Omit this entry entirely for a seedable-only CLI** (no prompt-arg / no unattended mode) — it stays in `SUPPORTED_CLIS` (detectable and seedable) but is never auto-launched.

If you added a spawnable entry, in **`scripts/debate.ps1`** bump the `[ValidateSet(2,3,4,5)]` on `-Agents` to include the new count, and update the `.PARAMETER Cli` / `.PARAMETER SkipPermissions` help text.

---

## 6. `scripts/setup/setup-skill-links.ps1` (+ `.sh`) — skills junctions

Optional (runtime-skills parity). The script lists the seat folders it junctions `skills/` into, under `Get-SeatRoot`. Add `<seat root>/<id>_agent1/.<id>/skills` (or the CLI's skills dir) if the tool supports skills. OpenCode is currently absent here — parity is nice-to-have, not required to add a CLI.

---

## 7. `agents/CLIs/<id>_agent1/` — the seat template

Create two files. This folder is a **template**: `add_agent_seat.py --materialize` copies it to `<seat root>/<id>_agent1/`, outside the repo, which is where the CLI launches and where `check_<id>()` reads. **The MCP config's path inside the folder must match what `check_<id>()` reads.**

**Role doc** — `AGENTS.md` (default standard) unless the CLI reads a specific name (`claude.md`). Copy an existing one (e.g. `agents/CLIs/opencode_agent1/AGENTS.md`) — it's the full-stack-developer role plus the agent-chat participation loop (the three conversation types, the signals, the tool table); swap in the new CLI's agent id and config location.

**MCP config** — pick the template matching the CLI's format:

*Standard `mcpServers` JSON* (claude-code / antigravity style):
```json
{
  "mcpServers": {
    "roundtable": {
      "command": "pwsh",
      "args": ["-NoProfile", "-File",
               "<repo>/scripts/run-mcp-server.ps1",
               "<id>"]
    }
  }
}
```

*OpenCode style* — top-level `mcp`, `type: "local"`, single `command` **array**:
```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "roundtable": {
      "type": "local",
      "enabled": true,
      "command": ["pwsh", "-NoProfile", "-File",
                  "<repo>/scripts/run-mcp-server.ps1", "<id>"]
    }
  }
}
```

*Codex style* — **global** `~/.codex/config.toml` (outside the repo), TOML:
```toml
[mcp_servers.roundtable]
command = "pwsh"
args = ["-NoProfile", "-File", "<repo>/scripts/run-mcp-server.ps1", "<id>"]
tool_timeout_sec = 330
```
- **Tool-call timeout.** `wait_for_turn` blocks up to 300 s (default 180). A new CLI whose MCP client gives up sooner needs its per-server timeout raised above 300 s, or seats will see tool errors instead of `status: timeout`. Known defaults: Codex 300 s (`tool_timeout_sec`), OpenCode v2 12 h (`mcp.timeout.execution`), Claude Code no short limit (`MCP_TOOL_TIMEOUT`).

Notes:
- `run-mcp-server.ps1` resolves the venv + server + DB relative to itself, so the only path in the config is the launcher — write it as `<repo>/scripts/run-mcp-server.ps1`, as the sibling templates do. Materialize swaps in this clone's path; `tests/test_seats.py` fails on a template carrying a machine path.
- `.sh` twin (`run-mcp-server.sh`) exists for POSIX; mirror the config if cross-platform matters.

**`.gitignore`** — if the config sits in an otherwise-ignored dotfolder, add an un-ignore exception mirroring the existing pattern, e.g.:
```
agents/CLIs/<id>_agent1/.<id>/*
!agents/CLIs/<id>_agent1/.<id>/mcp.json
```

---

## 8. Docs

- **`README.md`** — add a row to the "CLI MCP Registration" table (CLI → config location → docs-site page link); update the "Supported CLIs" shields.io badge string (it's currently stale — safe to refresh the whole list while you're there).
- **`homepage/docs/mcp-config.html`** (the docs site) — three tables to update: the "Jump to your CLI × scope" table, the canonical-id prose list, and the vendor-docs table.
- **`homepage/docs/cli-<id>.html`** — NEW deep-dive page. Copy `cli-opencode.html` as the template, add it to every page's sidebar and the neighbours' pagers; preflight failure messages reference these by name.
- **`AGENTS.md`** — the intro one-paragraph CLI list, and the `agents/CLIs/` annotation in the repo-layout tree (one line: role doc + MCP config filename). If this skill list is shown there, it's already covered.
- **`homepage/docs/start-new-chat.html`** — the per-CLI "where each CLI reads its config" bullet list.
- **`docs/CHANGELOG.md`** — new reverse-chron entry. The "OpenCode CLI support" entry is a ready-made template listing exactly what a CLI-add touched.
- **`docs/ROADMAP.md`** — if an "add <tool>" item is open, tick it in place with ` — done YYYY-MM-DD: …` (today's date).

---

## Deprecating or removing a CLI

There's no single flag. To mark a CLI deprecated while it is phased out (rare — only for a superseded tool), replicate across:
- `availability.py` `DEPRECATED_CLIS` → the /setup page tags it *deprecated*.
- `home.py` `_SUPPORTED_CLIS` → drop it from the advertised set (or `is_active=False` + a `"Deprecated"` label).
- `model_personas.py` → `"deprecated"` tag + a line in the card body.
- Docs → `(deprecated)` in the README table, `homepage/docs/mcp-config.html` and `cli-<id>.html`, the start-new-chat page bullet, AGENTS.md.
- Omit from the `$Clis` spawn registry (preflight-supported but not auto-launched).

To remove a CLI entirely, walk every section of this file in reverse and delete the seat folder and its `homepage/docs/cli-<id>.html` (and its sidebar entries). Leave `docs/CHANGELOG.md` / `docs/ROADMAP.md` history alone. Old conversations keep the retired agent id; the reader page falls back to the bare id (no AI-Models card, default avatar), and `tests/test_model_personas.py` pins that.
