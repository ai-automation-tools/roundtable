"""start_conversation.py - Seed a new conversation for the roundtable MCP server.

Run this from PowerShell or WSL before prompting your agents. It writes a row
into the same SQLite DB the MCP server reads from, so when the agents call
get_my_turn() they discover the new conversation.

The DB path defaults to <repo>/db/chat.db (resolved from this script's
location), so the typical invocation skips --db-path entirely. Override via
the `AGENT_CHAT_DB` env var or an explicit `--db-path <path>` flag (flag
wins).

This is a thin argparse wrapper around ``orchestrator.seeding.seed_conversation``;
the Web UI's POST /api/orchestrate handler calls the same function so the
seeding logic has a single source of truth.

Examples:

    # Default DB (recommended): <repo>/db/chat.db
    python src/start_conversation.py ^
        --topic "Compare MCP vs A2A for peer agent communication" ^
        --participants claude-code,codex ^
        --first claude-code ^
        --mode turns ^
        --max-turns 10

    # Explicit override
    python src/start_conversation.py --db-path D:/custom/chat.db --topic "..." \
        --participants claude-code,codex --mode continuous --max-turns 10
"""

import argparse
import json
import sys
from pathlib import Path

# When invoked as a script (``python src/start_conversation.py``), sys.path
# does not yet include this file's parent, so the sibling ``orchestrator``
# package can't be imported. Add it before the first import.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from orchestrator import seeding  # noqa: E402
from orchestrator.conv_types import (  # noqa: E402
    CONV_TYPE_KEYS,
    DEFAULT_CONV_TYPE,
    get_conv_type,
)
from presets import PRESET_NAMES, get_preset  # noqa: E402
from schema import resolve_db_path  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Start a new roundtable conversation.")
    p.add_argument("--db-path", default=None,
                   help="Path to the shared SQLite database file. Defaults to "
                        "$AGENT_CHAT_DB, or <repo>/db/chat.db resolved relative "
                        "to this script.")
    p.add_argument("--topic", required=True,
                   help="The topic or task the agents should discuss.")
    p.add_argument("--participants", required=True,
                   help="Comma-separated list of agent ids (e.g., 'claude-code,codex'). "
                        "Order matters in turns mode — turn rotates through this list.")
    p.add_argument("--mode", choices=["turns", "continuous"], default=None,
                   help="'turns' enforces strict alternation, 'continuous' lets either "
                        "agent post anytime. Default: 'turns' (or the preset's default "
                        "when --preset is set).")
    p.add_argument("--max-turns", type=int, default=None,
                   help="Per-agent message cap. Conversation completes when any agent "
                        "hits this number. Default: 10 (or the preset's default when "
                        "--preset is set).")
    p.add_argument("--max-minutes", type=int, default=None,
                   help="Wall-clock cap: the run ends with end_reason 'time limit' on "
                        "the first agent call after this many minutes. Default: none.")
    p.add_argument("--first", default=None,
                   help="Which agent goes first in turns mode. Defaults to the first "
                        "agent in --participants. Must be the --host when one is set.")
    p.add_argument("--type", dest="conv_type", choices=CONV_TYPE_KEYS,
                   default=DEFAULT_CONV_TYPE,
                   help="Conversation structure. 'debate' (default) is 2-5 debaters with "
                        "an optional moderator; 'podcast' is one host plus 1-4 guests; "
                        "'collaborate' is one facilitator plus 1-4 collaborators working "
                        "toward a deliverable. Sets who each seat is, not the tone — see "
                        "--preset for that (a collaboration's --preset picks what it "
                        "produces: brainstorm, plan, code-review).")
    p.add_argument("--host", default=None,
                   help="Agent id that holds the lead seat — the podcast host, the debate "
                        "moderator, or the collaboration's facilitator. Must be in "
                        "--participants, and speaks first. Defaults to the first "
                        "participant for a type that requires one (podcast, collaborate); "
                        "a debate has no moderator unless you name one.")
    p.add_argument("--role", action="append", default=None, metavar="AGENT=ROLE",
                   help="Give one seat a role other than the type's default. Repeatable. "
                        "Use it for the extra seats a type offers — today that is a "
                        "collaboration's 'skeptic', one collaborator briefed to look for "
                        "what is wrong (e.g. --role codex=skeptic). The lead seat is set "
                        "with --host, not here.")
    p.add_argument("--kickoff", default=None,
                   help="Optional. A system message inserted as the first message in "
                        "the conversation. Use this to give the agents extra context "
                        "or constraints beyond the topic.")
    p.add_argument("--preset", choices=PRESET_NAMES, default=None,
                   help="Apply a named kickoff preset (tone + mode + max_turns defaults). "
                        f"Choices: {', '.join(PRESET_NAMES)}. Triggers rendering of the "
                        "canonical kickoff template (prompts/Kickoff/kickoff.md) which agents "
                        "fetch via the get_kickoff() MCP tool.")
    p.add_argument("--tone", default=None,
                   help="Override the {{TONE_INSTRUCTION}} substitution in the rendered "
                        "kickoff template. Use with or without --preset. Pass a complete "
                        "sentence — see prompts/Kickoff/kickoff.md for examples.")
    p.add_argument("--kickoff-template-file", default=None,
                   help="Path to a custom kickoff template (Markdown with a ```text fenced "
                        "block, or plain text). Defaults to prompts/Kickoff/kickoff.md.")
    p.add_argument("--participant-personas-file", default=None,
                   help="Path to a JSON file mapping agent_id -> {persona_slug, persona_name, "
                        "persona_body}. Stored verbatim on the conversation so a debate's cast "
                        "(tool + personality) is self-describing in the DB and exports. "
                        "Written by scripts/debate.ps1; optional.")
    p.add_argument("--publish", action="store_true",
                   help="Let the sync sidecar copy this conversation to the public mirror. "
                        "Off by default: it stays on this machine (audit RT-07). Change it "
                        "later with `inspect_conversations publish <id> [--off]`.")
    args = p.parse_args()

    try:
        db_path = resolve_db_path(args.db_path)
    except ValueError as e:
        raise SystemExit(str(e)) from None

    participant_personas = None
    if args.participant_personas_file:
        try:
            with open(args.participant_personas_file, encoding="utf-8") as f:
                participant_personas = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            print(f"ERROR: could not read --participant-personas-file: {e}", file=sys.stderr)
            return 2

    participants = [a.strip() for a in args.participants.split(",") if a.strip()]

    # Resolve preset defaults. Precedence: explicit flag > preset default > script default.
    preset_data = get_preset(args.preset) if args.preset else None
    mode = args.mode if args.mode is not None else (preset_data["mode"] if preset_data else "turns")
    max_turns = args.max_turns if args.max_turns is not None else (preset_data["max_turns"] if preset_data else 10)
    tone = args.tone or (preset_data["tone"] if preset_data else None)

    # --host names the lead seat; everyone else takes the type's member role.
    # Left unset, seeding derives roles from seat order (participants[0] leads
    # when the type requires one). The lead opens, so it is also --first.
    conv_type = get_conv_type(args.conv_type)
    participant_roles = None
    first = args.first
    if args.host:
        if args.host not in participants:
            print(f"ERROR: --host {args.host!r} is not in --participants", file=sys.stderr)
            return 2
        participant_roles = {args.host: conv_type.lead_role}
        first = args.host if first is None else first

    # --role names an extra seat. Once one is named the map stops being partial
    # for a type that requires a lead, so the lead (explicit --host, else the
    # first participant) is written down alongside it — otherwise seeding sees
    # a map with a skeptic and no facilitator and refuses it.
    for pair in (args.role or []):
        agent, sep, role = pair.partition("=")
        agent, role = agent.strip(), role.strip()
        if not sep or not agent or not role:
            print(f"ERROR: --role {pair!r} must look like AGENT=ROLE", file=sys.stderr)
            return 2
        if agent not in participants:
            print(f"ERROR: --role names {agent!r}, which is not in --participants",
                  file=sys.stderr)
            return 2
        if role not in conv_type.roles:
            print(f"ERROR: {role!r} is not a role a {conv_type.key} assigns; "
                  f"choices: {', '.join(conv_type.roles)}", file=sys.stderr)
            return 2
        if participant_roles is None:
            participant_roles = {}
            if conv_type.lead_required:
                participant_roles[first or participants[0]] = conv_type.lead_role
        participant_roles[agent] = role

    try:
        result = seeding.seed_conversation(
            db_path=db_path,
            topic=args.topic,
            participants=participants,
            mode=mode,
            max_turns=max_turns,
            first=first,
            preset=args.preset,
            tone=tone,
            kickoff_template_file=args.kickoff_template_file,
            initial_system_message=args.kickoff,
            participant_personas=participant_personas,
            conv_type=conv_type.key,
            participant_roles=participant_roles,
            max_minutes=args.max_minutes,
            publish=args.publish,
        )
    except seeding.SeedError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    print(f"Started conversation #{result.conversation_id}")
    print(f"  topic        : {result.topic}")
    print(f"  type         : {result.conv_type}")
    print(f"  participants : {result.participants}")
    lead = next((a for a, r in result.participant_roles.items()
                 if r == conv_type.lead_role), None)
    if lead:
        print(f"  {conv_type.lead_label.lower():<13}: {lead}")
    for extra in conv_type.extra_roles:
        held = sorted(a for a, r in result.participant_roles.items() if r == extra.role)
        if held:
            print(f"  {extra.label.lower():<13}: {', '.join(held)}")
    print(f"  mode         : {result.mode}")
    print(f"  public       : {'yes (synced to the mirror)' if args.publish else 'no (this machine only)'}")
    print(f"  max_turns    : {result.max_turns} (per agent)")
    if result.mode == "turns":
        print(f"  first turn   : {result.first}")
    if result.preset:
        print(f"  preset       : {result.preset}")
    if result.kickoff_rendered:
        print(f"  kickoff      : rendered ({len(result.kickoff_rendered)} chars) — agents fetch via get_kickoff()")
    print()
    if result.kickoff_rendered:
        print("Now paste this two-line prompt into each agent's CLI (substitute the agent id):")
        print()
        print('  "You\'re agent <id> on the roundtable MCP server.')
        print('   Call get_kickoff() and follow the instructions it returns."')
    else:
        print("Next: see https://roundtable.ai-automation-tools.dev/docs/start-new-chat.html#3-prompt-each-agent for the kickoff prompt to paste into each CLI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
