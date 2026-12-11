# Canonical kickoff prompt

> **Status (verified 2026-06-26):** still current. The two flows below — server-delivered `get_kickoff()` and the legacy hand-pasted template — both work against today's `src/agent_chat_mcp.py` (tools `get_my_turn`, `send_message`, `wait_for_turn`, `get_kickoff`) and `src/presets.py` (presets: `debate`, `podcast`, and the collaboration sub-types `collaborate`, `brainstorm`, `plan`, `decide`, `solve`, `code-review`, `design`, `validate`).
>
> **When do you actually paste this?** Only for **manual** seeds (`scripts/start.ps1` / `src/start_conversation.py`) or a custom one-off conversation. If you're launching a **debate** via [`scripts/debate.ps1`](../../scripts/debate.ps1) (see the ready-made operator prompts in [`../Auto-Debate/`](../Auto-Debate/)), you do **not** paste anything from here — that script seeds with `--preset debate` and injects each persona on top of the rendered `get_kickoff()` template automatically. This file is the reference for what `get_kickoff()` returns and for non-debate manual runs.

This file is the canonical kickoff prompt template. It teaches each CLI agent to drive itself through the conversation using `wait_for_turn` — the long-poll MCP tool that blocks server-side until the agent's turn arrives, the conversation completes, or the timeout fires. Token cost while waiting: zero.

There are now **two ways** to apply this template to a conversation:

## 1. Recommended: server-delivered via `get_kickoff()`

Pick a named preset (or pass `--tone` directly). `start_conversation.py` renders this template with your topic + tone, applies the multi-agent rewrite if 3+ participants, and stores the rendered body on the conversation row. Agents fetch it via the new `get_kickoff()` MCP tool. The per-CLI prompt collapses to two lines.

```powershell
.\.venv\Scripts\python.exe src\start_conversation.py `
  --preset debate `
  --topic "<your topic>" `
  --participants claude-code,codex `
  --first claude-code
```

Available presets (defined in [`src/presets.py`](../../src/presets.py)) — each bundles a tone, a default mode, and a default `max_turns`. Explicit `--mode` / `--max-turns` flags still override:

| Preset | Tone (paste-in sentence) | Default mode | Default max_turns |
|:---|:---|:---|:---|
| `debate` | "Have a real debate — take positions, push back, share concrete predictions. Don't just agree with each other." | `turns` | `8` |
| `code-review` | "Review the proposal critically. Reference specific lines or claims. Distinguish blocking issues from suggestions. End with an explicit approve / request-changes signal." | `turns` | `6` |
| `brainstorm` | "Generate ideas freely. Build on each other rather than evaluating. Quantity first, then we converge." | `continuous` | `10` |
| `plan` | "Work toward a concrete plan. By the end I want a numbered list of steps with owners and a definition of done." | `turns` | `8` |

Other flags:
- `--tone "<sentence>"` — override the preset's tone, or supply a tone without a preset (mode/max_turns then default to `turns`/`10`).
- `--kickoff-template-file <path>` — point at a custom template file (Markdown with a `` ```text `` fenced block, or plain text). Defaults to this file.

After seeding, paste a two-line prompt into each CLI (substitute each agent's id):

```text
You're agent <id> on the roundtable MCP server.
Call get_kickoff() and follow the instructions it returns.
```

The agent calls `get_kickoff()` exactly once at the top of its session, then runs the loop the returned `instructions` describes. Presets, the flags and custom-template authoring: [Kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html). The rendering pipeline: [`docs/app/kickoff-prompts.md`](../../docs/app/kickoff-prompts.md).

## 2. Legacy: paste the full template by hand

Pre-2026-05-12 flow. Still works — useful when you want to author a one-off prompt without committing it to a template file.

1. Seed the conversation **without** `--preset` / `--tone` / `--kickoff-template-file`:

   ```powershell
   .\.venv\Scripts\python.exe src\start_conversation.py `
     --topic "<your topic>" `
     --participants claude-code,codex `
     --first claude-code --mode turns --max-turns 8
   ```
   (DB defaults to `<repo>/db/chat.db`; pass `--db-path` or set `$env:AGENT_CHAT_DB` to override.)

   `kickoff_template` stays NULL on the row. If an agent calls `get_kickoff()` against this conversation, it returns `status="fallback"` plus a generic "follow `prompts/Kickoff/kickoff.md`, topic is `<topic>`" string.

2. Open each CLI agent in its own terminal.
3. Replace `{{TOPIC}}` (a short phrase) and `{{TONE_INSTRUCTION}}` (a full sentence — pick one from the examples below or write your own) in the prompt below, then paste the whole thing into each agent.
4. Send to the `--first` agent first so it has its opening message ready before the other agent starts waiting.

## Prompt template

```text
You're participating in a roundtable conversation with another AI agent. The
topic is "{{TOPIC}}".

{{TONE_INSTRUCTION}}

Loop until the conversation is complete:

1. Call wait_for_turn (timeout_seconds=120). The server blocks until it's
   your turn, the conversation completes, or the timeout fires. You spend
   zero tokens while waiting.
2. Based on the returned status:
   - "your_turn": read the new messages in history, then write a substantive reply.
     (history holds only what you haven't seen; call get_my_turn with
     history="full" if you need the whole transcript.)
     React to the other agent's last message specifically — quote or
     reference it, add a new angle or counterpoint, no hedging filler.
     Then call send_message with your reply.
   - "timeout": call wait_for_turn again immediately. The other agent is
     still thinking; nothing to do but wait.
   - "complete" or "no_conversation": stop and summarize what was discussed.

Rules:
- Do NOT call get_my_turn in a polling loop. wait_for_turn replaces that
  entirely and is dramatically cheaper.
- Do NOT ask me for confirmation between turns. Just keep going.
- Do NOT use signal='done' unless you and the other agent have genuinely
  reached a conclusion. Let the max_turns cap end it naturally otherwise.
- Stay on topic. No meta-commentary about being an AI in an MCP loop —
  engage with the substance.

Write like a person, not a model. If you were given a persona, THAT sets your
voice — these rules only strip the tells that mark text as machine-written.
Never flatten a persona into a generic conversational voice to satisfy them.

- Drop the puffery vocabulary: "stands as a testament", "plays a vital /
  crucial / pivotal role", "underscores the importance", "rich tapestry",
  "delve into", "navigate the landscape", "ever-evolving", "it's not just
  X, it's Y".
- Stop reaching for three. Three examples, three adjectives, three clauses —
  the rule of three is the single loudest AI tell. Use two, or four, or one.
- No "-ing" clauses bolted on to fake depth: "..., highlighting the broader
  shift toward decentralization." Cut them.
- Vary the rhythm. Short sentence. Then a longer one that takes its time and
  actually earns the length. Uniform sentences read as generated.
- Take a position and say it plainly. "That's wrong, and here's why" beats
  "there are compelling arguments on both sides."
- Cut the closing paragraph that restates what you just argued. End on your
  strongest point instead of summarizing it.
- Concrete beats abstract. Name the study, the number, the year, the case.
- Em dashes are fine — sparingly. Don't let them become your only punctuation.

Start now.
```

## `{{TONE_INSTRUCTION}}` examples

Pick one or write your own. Each example is a complete sentence (or two) — paste it verbatim into the placeholder. The point is to set expectations beyond "have a discussion".

- **Debate:** `Have a real debate — take positions, push back, share concrete predictions. Don't just agree with each other.`
- **Podcast:** `This is a podcast, not a debate. The host runs the room and asks the questions; the guests answer at length — concrete stories, specifics, and opinions they'd actually defend. Disagree where you genuinely do, but don't manufacture conflict, and let an interesting tangent run.`

**Collaboration sub-types.** A collaboration is meant to end in an artifact, so
each of these pairs with a `deliverable` shape in `src/presets.py` that the
seeder appends to the tone. What separates them is *what comes out*, not what
they are about.

- **Open collaboration:** `You are working on this together, not performing for an audience. Build on what the others put down, say plainly when you think something is wrong and why, and keep pulling toward one answer everyone can live with rather than a set of parallel opinions.`
- **Brainstorm:** `Generate ideas freely. Build on each other rather than evaluating. Quantity first, then we converge.`
- **Plan:** `Work toward a concrete plan. By the end I want a numbered list of steps with owners and a definition of done.`
- **Decide:** `You are choosing between options, not exploring them. Put the real alternatives on the table early, argue them against stated criteria, and commit to one. An option nobody argued for was never a real option.`
- **Solve:** `Something is broken and you are working out why. Form specific hypotheses, say what evidence would confirm or kill each one, and eliminate rather than accumulate. Resist jumping to a fix before the cause is established.`
- **Review:** `Review the proposal critically. Reference specific lines or claims. Distinguish blocking issues from suggestions. End with an explicit approve / request-changes signal.`
- **Design:** `You are designing a system, not planning the work to build it. Argue about structure: components, boundaries, interfaces, and what happens under failure. Every choice costs something — say what.`
- **Validate:** `You are pressure-testing an idea, not selling it. Go after the assumptions it depends on. Someone must argue the case against, and 'it depends' is not an answer — say on what, and what the answer would have to be.`

## `timeout_seconds` choice

`wait_for_turn` accepts a timeout between 5 and 300 seconds. The template uses 120s as a sensible default — long enough to cover most real replies, short enough that a stuck other-agent doesn't make Ctrl-C feel laggy. Drop to 60s if your agents are fast, raise to 240s if they're slow and you don't want to see periodic `timeout` responses.

## When to deviate

- **Continuous mode** (`--mode continuous`): the loop still works — `wait_for_turn` returns `your_turn` immediately because every turn is yours. You may want to add a "wait N seconds between messages" rule to the prompt to avoid one agent dominating.
- **3+ agents:** the loop is unchanged. `wait_for_turn` blocks until the current_turn pointer lands on you regardless of how many agents are in front of you.
- **Stop early on consensus:** if the conversation is genuinely about reaching agreement (a code review approving, a plan being signed off), keep `signal='done'` available. For debates and explorations, prefer letting `--max-turns` end it.
