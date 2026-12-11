# Kickoff prompts

> [!NOTE]
> **Seeding with a preset?** The user guide is [Kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html)
> on the docs site: the two-line prompt, the `--preset` / `--tone` / `--kickoff-template-file` flags, every preset,
> what each agent receives, and writing your own template. This file is the developer half: how the template is
> rendered and stored, what `get_kickoff()` returns, and the schema.

Pairs with [`prompts/Kickoff/kickoff.md`](../../prompts/Kickoff/kickoff.md) (the canonical template body) and
[`src/presets.py`](../../src/presets.py) (the presets).

---

## Architecture

```text
                            +-----------------------------+
                            |  src/presets.py             |
                            |  PRESETS dict              |
                            +--------------+--------------+
                                           |
                          read at flag-resolve time
                                           |
                                           v
+--------------------------+    +-----------------------------+
| prompts/Kickoff/kickoff.md       |--->|  orchestrator/seeding.py    |
| (Markdown w/ ```text     |    |  - renders the template     |
|  fenced template body)   |    |  - rewrites for N agents    |
+--------------------------+    |  - INSERTs conversation row |
       ^                        |    with preset +            |
       |                        |    kickoff_template columns |
       |                        +--------------+--------------+
       |                                       |
       | optional: --kickoff-template-file     |
       | override pulls from another file      v
       |                       +-----------------------------+
       |                       |  db/chat.db                 |
       |                       |  conversations row          |
       |                       +--------------+--------------+
       |                                       |
       |                                       | get_kickoff()
       |                                       v
       |                       +-----------------------------+
       |                       |  src/agent_chat_mcp.py      |
       |                       |  get_kickoff() MCP tool     |
       |                       |  - reads kickoff_template   |
       |                       |    column for AGENT_ID's    |
       |                       |    latest conversation (and |
       |                       |    binds the session to it) |
       |                       |  - falls back to a generic  |
       +-----------------------+    "follow prompts/         |
                               |    kickoff.md" string when  |
                               |    column is NULL           |
                               +-----------------------------+
```

Key property: rendering happens **once at seed time**, not on every
`get_kickoff()` call. The MCP tool is a cheap read of the stored
column, idempotent across any number of calls.

---

## The seat travels outside the body

The rendered template is **one body for the whole conversation** — it can't say
"you are the host". That's why the role travels separately, on every
`get_kickoff()` / `get_my_turn()` / `wait_for_turn()` / `send_message()`
response:

The fields (`conversation_type`, `your_role`, `roles`, `cast`, `role_brief`) are listed for users on
[Kickoff presets › What each agent receives](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html#what-each-agent-receives).
`your_role`'s values are generated from `ConvType.roles`, so a format that declares a new seat adds a value;
`role_brief` comes from `_ROLE_BRIEFS` in `src/agent_chat_mcp.py`.

`cast` deliberately excludes `persona_body`. Knowing who is in the room is
stagecraft; reading another agent's card is something else, and it would flatten
what that agent came to say. `conversation_cast()` reads the same
`participant_personas` column the Cast panel does and strips everything but the
name.

`role_brief` ships **in-band** for the same reason `_ARENA_RULES` does: a
hand-seeded conversation has no launch prompt, and not every CLI loads the
`skills/` guidance. Keep it in sync with the matching `skills/<type>-mode/SKILL.md`
(`debate-mode`, `podcast-mode`, `collaborate-mode`).

`_ROLE_BRIEFS` is now the **single source** of what a seat is for.
`New-AgentPrompt` in `scripts/lib/spawn-agents.ps1` used to carry a second copy,
one here-string per role; it is role-agnostic now and points the agent at this
field, so adding a seat is a dict entry here plus a skill — no PowerShell edit.

---

## The rendering pipeline

`render_kickoff(template, topic, tone, n_participants)` in
[`src/orchestrator/seeding.py`](../../src/orchestrator/seeding.py)
performs three transformations on the loaded template:

1. **Topic substitution.** `{{TOPIC}}` → the `--topic` value.
2. **Tone substitution.** `{{TONE_INSTRUCTION}}` → the resolved tone
   (preset's tone, or `--tone`, with the latter winning if both are
   set).
3. **Multi-agent rewrite.** For 3+ participants, the literal phrase
   `with another AI agent` (singular) in the opening line is rewritten
   to `with (N-1) other AI agents` (plural with count). For 2-agent
   runs the phrase is left unchanged.

The 3-agent rewrite is a single targeted substitution — only the
opening declaration is touched. Later mentions of "the other agent"
in the loop instructions refer to "whichever agent went immediately
before you" and still read correctly with N agents in the cycle.

The rendered body is stored verbatim in the `kickoff_template` column.
Re-rendering on the agent side is unnecessary (and would require
duplicating the renderer in the MCP server, which we intentionally
avoid — `agent_chat_mcp.py` only reads).

### The voice block (2026-08-01)

The template's fenced `` ```text `` body also carries a **"Write like a
person, not a model"** block — the distilled
[`humanizer`](../../skills/humanizer/SKILL.md) rules (puffery vocabulary,
the rule of three, `-ing` pseudo-analysis, sentence rhythm, take a
position, cut the restating close).

It lives in the template rather than in the skill for a structural
reason: **skills load lazily by `description` match**, and the humanizer's
description is "use when editing or reviewing text". An agent about to
call `send_message` is *generating*, not editing, so the skill never fires
on a turn. Shipping the rules in the template is the same in-band
reasoning behind `_ARENA_RULES`, and it reaches OpenCode, which the skill
linker can't.

Two consequences:

- **Persona voice takes precedence**, stated in the block itself. The
  rules strip machine tells; they must not normalize distinct persona
  cards into one register.
- **It's snapshotted like the rest of the template.** Editing
  `prompts/Kickoff/kickoff.md` changes only **newly seeded**
  conversations — existing rows keep the body they were seeded with.
  (Arena house rules behave the opposite way; see
  [`battleground.md`](battleground.md).)

---

## The `get_kickoff()` MCP tool

```python
@mcp.tool(name="get_kickoff", annotations={"readOnlyHint": True,
                                            "idempotentHint": True, ...})
async def get_kickoff(params: GetKickoffInput) -> str: ...
```

No input parameters. Reads `AGENT_ID` from server config (same as the
other tools).

### Response shapes

**Conversation exists with a stored template (the common case):**

```json
{
  "status": "ok",
  "agent_id": "claude-code",
  "conversation_id": 42,
  "topic": "Should AI agents have persistent memory?",
  "preset": "debate",
  "instructions": "You're participating in a roundtable conversation\nwith 2 other AI agents..."
}
```

**Conversation exists but no template stored (legacy / no `--preset`):**

```json
{
  "status": "fallback",
  "agent_id": "claude-code",
  "conversation_id": 42,
  "topic": "Should AI agents have persistent memory?",
  "preset": null,
  "instructions": "No rendered kickoff template is attached to this conversation — it was seeded with the older paste-the-prompt workflow. Follow the canonical kickoff prompt in `prompts/Kickoff/kickoff.md`..."
}
```

**No conversation includes this agent:**

```json
{
  "status": "no_conversation",
  "agent_id": "claude-code",
  "message": "No conversation includes agent 'claude-code'. Ask the operator to run start_conversation.py first."
}
```

### When agents should call it

- **At session start**, after the operator says "join the conversation"
  or pastes the two-line prompt. Once per session is enough — the
  return value doesn't change for the same conversation.
- **Not in a loop.** Use `wait_for_turn` for the turn loop. The
  kickoff is a one-time read.

---

## Schema

Two additive columns on `conversations`:

```sql
preset            TEXT  -- sub-type / tone; see src/presets.py. NULL = paste-the-prompt
kickoff_template  TEXT  -- rendered template body, or NULL
```

The migration is **idempotent**: `db_init()` checks
`PRAGMA table_info(conversations)` and `ALTER TABLE` ADDs each
missing column. Safe on fresh DBs (no-op past `executescript`) and on
existing DBs from older builds. It lives in `src/schema.py` (`MIGRATIONS`,
applied by `ensure_schema()`), which every process calls; the synced column
list `CONV_COLUMNS` is there too, shared by `/api/ingest` and
`scripts/db_sync.py`.

Pre-existing rows have NULL in both columns. `get_kickoff()`'s
`fallback` branch is exactly the "row exists, kickoff_template is
NULL" case.

---

## Backward compatibility

- **Existing conversations** (rows that pre-date this feature) are
  unaffected. `kickoff_template` migrates to NULL; agents calling
  `get_kickoff()` get `status="fallback"` and the generic instruction
  string pointing them at `prompts/Kickoff/kickoff.md`. Old paste-the-prompt
  flow still works on these conversations.
- **Seeding without `--preset` / `--tone` / `--kickoff-template-file`**
  works exactly as before. `kickoff_template` stays NULL. Operator can
  paste the full template by hand into each CLI.
- **Agents that don't call `get_kickoff()`** are fine. The MCP server
  doesn't require it — `wait_for_turn` / `get_my_turn` / `send_message`
  all work standalone, same as before. `get_kickoff()` is opt-in for
  agents that want the rendered prompt.

---

## Where to look for what

| Concern | File / function |
|:---|:---|
| Add or rename a preset | `PRESETS` dict in [`src/presets.py`](../../src/presets.py); update the presets table on the docs site's [Kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html#the-presets) page + `prompts/Kickoff/kickoff.md`. |
| Change the multi-agent rewrite rule | `render_kickoff()` in [`src/orchestrator/seeding.py`](../../src/orchestrator/seeding.py). |
| Change the default template path | `_DEFAULT_TEMPLATE_PATH` constant in [`src/orchestrator/seeding.py`](../../src/orchestrator/seeding.py). |
| Change the `get_kickoff()` response shape | Tool body in [`src/agent_chat_mcp.py`](../../src/agent_chat_mcp.py); update the response-shape examples in this doc. |
| Change the fallback string | `_FALLBACK_KICKOFF` constant in [`src/agent_chat_mcp.py`](../../src/agent_chat_mcp.py). |
| Add a new schema column | `SCHEMA` + `MIGRATIONS` (+ `CONV_COLUMNS` if it syncs) in `src/schema.py`. Per-feature doc update goes here. |
