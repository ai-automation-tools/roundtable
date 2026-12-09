"""add_agent_seat.py — make the seat folders: materialize them, or add a seat.

A **seat** is one participant slot. Seat 1 of a tool is the bare CLI id
(`codex`, launched from ``<seat root>/codex_agent1/``); seat 2 is `codex-2`,
launched from ``<seat root>/codex_agent2/``. The seat root is outside the repo
(``orchestrator.seats.seat_root()``, audit RT-01): a CLI loads every CLAUDE.md /
AGENTS.md above where it starts, and the repo's would turn a debater into a
developer of this codebase.

**Materialize** (``--materialize``) copies the tracked templates under
``agents/CLIs/<cli>_agent1/`` (role doc + MCP config) into the seat root,
points each config at this clone's ``scripts/run-mcp-server.ps1``, and
pre-trusts the folder in each CLI's own config (Claude Code, Codex,
Antigravity) so a spawned window never stops
on a "do you trust this folder?" dialog. It is idempotent and keeps whatever
local state a seat has (``.claude/``, ``.codex/``, ``.agents/settings.json``).
The spawn layer runs it (from this command line) before every launch; the web
app runs it in process with ``trust=False``, so only a launch ever writes to a
CLI's user config.

**Adding a seat** (``--cli X --seat N``) is the rest of this docstring.
Identity is config-only — the seat folder's MCP config passes its own
``--agent-id`` to the launcher — so its whole job is:

1. create ``<seat root>/<cli>_agent<N>/``,
2. copy seat 1's MCP config (and its role doc) into it,
3. rewrite the agent id inside that copy.

Step 2 has three sources, because two tools keep no config in the seat folder:
Codex's seat 1 is the global ``~/.codex/config.toml``, and **Claude Code's may
be registered at user scope with no project file at all** — that one is
synthesized from the ``roundtable`` entry in ``~/.claude.json``. See
:func:`_seat_one_config_text`.

Run it once per extra seat, per machine. Seat folders hold this machine's
launcher path, so they are setup, not source, and live outside the repo.

    .\\.venv\\Scripts\\python.exe scripts\\setup\\add_agent_seat.py --materialize
    .\\.venv\\Scripts\\python.exe scripts\\setup\\add_agent_seat.py --cli claude-code --seat 2
    .\\.venv\\Scripts\\python.exe scripts\\setup\\add_agent_seat.py --cli codex --seat 2 --dry-run

**Codex is the awkward one.** Its loader ignores per-folder config by default,
so a second Codex seat only gets its own agent id by relocating Codex's entire
user root with ``CODEX_HOME`` — which moves *credentials* too. This script seeds
``<seat root>/codex_agent<N>/.codex/config.toml`` from the global
``~/.codex/config.toml``, but you must run ``codex login`` once against the new
home (or copy ``auth.json`` into it) before that seat can talk to anything. The
spawn layer sets ``CODEX_HOME`` for seat 2+ automatically.

Subagent card trees (`.claude/agents/`, `.codex/agents/`) are **not** copied —
personas live in the DB now and those folders are a legacy import source.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT / "src"))

from orchestrator import preflight, seats  # noqa: E402

_SCRIPTS_DIR = _REPO_ROOT / "scripts"


def _claude_user_entry() -> Optional[dict]:
    """Claude Code's user-scope ``roundtable`` entry, or None.

    Delegates to ``preflight`` rather than re-reading ``~/.claude.json``: that
    module already decides what counts as a valid user-scope registration, and
    a second opinion here is how the two drift apart.
    """
    entry, _path = preflight._claude_user_scope_entry()
    return entry


@dataclass(frozen=True)
class CliShape:
    """Where a tool's MCP config lives and how its roundtable entry is shaped.

    ``config_rel`` is relative to the seat folder. ``role_docs`` are copied
    verbatim so the new seat reads the same brief.

    Two tools don't keep a seat-1 config in the seat folder, and each says so
    here rather than in a branch further down:

    ``source_override``
        An absolute path to copy from — Codex, whose seat 1 *is* the global
        ``~/.codex/config.toml``.
    ``user_scope_entry``
        A callable returning the ``roundtable`` entry registered at user scope,
        for a tool whose seat 1 may legitimately have no file at all. Claude
        Code: ``claude mcp add --scope user`` writes one entry to
        ``~/.claude.json``, and a project-scope ``.mcp.json`` next to it makes
        Claude Code raise an approval prompt on every launch (which silently
        stalls a spawned agent — it cost 30 minutes of run #51), so the seat-1
        template deliberately has none to clone. See
        ``agents/CLIs/claude-code_agent1/MCP-NOTE.md``.
    """
    config_rel: str
    fmt: str                      # 'json' | 'toml'
    json_path: tuple[str, ...] = ()   # keys down to the roundtable entry
    command_is_array: bool = False    # OpenCode packs exe+args into one list
    source_override: Optional[Path] = None
    user_scope_entry: Optional[Callable[[], Optional[dict]]] = None
    role_docs: tuple[str, ...] = ()


SHAPES: dict[str, CliShape] = {
    "claude-code": CliShape(".mcp.json", "json", ("mcpServers", "roundtable"),
                            user_scope_entry=_claude_user_entry,
                            role_docs=("claude.md", "CLAUDE.md")),
    "antigravity": CliShape(".agents/mcp_config.json", "json",
                            ("mcpServers", "roundtable"), role_docs=("AGENTS.md",)),
    "opencode":    CliShape("opencode.json", "json", ("mcp", "roundtable"),
                            command_is_array=True, role_docs=("AGENTS.md",)),
    "codex":       CliShape(".codex/config.toml", "toml",
                            source_override=Path.home() / ".codex" / "config.toml",
                            role_docs=("AGENTS.md",)),
}


class SeatSetupError(RuntimeError):
    """Anything that should stop the run with a readable message."""


def _seat_one_config_text(cli: str, shape: CliShape, src_dir: Path) -> tuple[str, str]:
    """The config text seat N is cloned from, and a label saying where it came from.

    Three sources, in the order they are tried:

    1. ``source_override`` — Codex's global ``~/.codex/config.toml``.
    2. The seat-1 folder's own config — every normally-registered tool.
    3. ``user_scope_entry`` — a **synthesized** minimal config wrapping the
       entry the tool registered at user scope.

    (3) is what makes a second Claude Code seat possible at all. Its seat-1
    folder is expected to have no ``.mcp.json`` (see ``CliShape``), so cloning
    a file that must not exist used to fail with ``seat 1's config not found``
    on every machine — including a fresh clone, where the file is gitignored
    as well. Only the ``roundtable`` entry is carried across: ``~/.claude.json``
    is the operator's whole Claude Code state (project histories, other MCP
    servers, settings) and none of that belongs in a seat folder.
    """
    if shape.source_override is not None:
        if not shape.source_override.exists():
            raise SeatSetupError(f"seat 1's config not found at {shape.source_override}")
        return shape.source_override.read_text(encoding="utf-8"), str(shape.source_override)

    own = src_dir / shape.config_rel
    if own.exists():
        return own.read_text(encoding="utf-8"), str(own)

    if shape.user_scope_entry is not None:
        entry = shape.user_scope_entry()
        if entry:
            doc: dict = {}
            node = doc
            for key in shape.json_path[:-1]:
                node[key] = {}
                node = node[key]
            node[shape.json_path[-1]] = entry
            return json.dumps(doc, indent=2) + "\n", f"{cli}'s user-scope registration"
        raise SeatSetupError(
            f"{cli} isn't registered anywhere this can copy from: no "
            f"{own} and no roundtable entry at user scope. Register seat 1 "
            f"first — see https://roundtable.ai-automation-tools.dev/docs/mcp-config.html"
        )

    raise SeatSetupError(f"seat 1's config not found at {own}")


def _rewrite_json(text: str, shape: CliShape, old_id: str, new_id: str) -> str:
    """Return ``text`` with the roundtable entry's agent id set to ``new_id``.

    The agent id is the launcher's first positional argument, so it's found by
    locating the launcher path and taking the element after it — not by blind
    string replacement, which would also hit an id that appears in a comment or
    another server's config.
    """
    data = json.loads(text)
    node = data
    for key in shape.json_path:
        if not isinstance(node, dict) or key not in node:
            raise SeatSetupError(
                f"config has no {'.'.join(shape.json_path)} entry to copy"
            )
        node = node[key]

    if shape.command_is_array:
        argv = node.get("command")
        if not isinstance(argv, list):
            raise SeatSetupError("expected 'command' to be an array of strings")
        argv = list(argv)
        node["command"] = _replace_agent_arg(argv, old_id, new_id)
    else:
        args = node.get("args")
        if not isinstance(args, list):
            raise SeatSetupError("expected an 'args' list of strings")
        node["args"] = _replace_agent_arg(list(args), old_id, new_id)

    return json.dumps(data, indent=2) + "\n"


def _replace_agent_arg(argv: list, old_id: str, new_id: str) -> list:
    """Set the launcher's agent-id argument to ``new_id``, and the launcher
    itself to this clone's copy of it.

    Prefers the element after the launcher script path; falls back to replacing
    an element that is exactly the old id, and appends when the launcher is the
    last element (a config that relies on the launcher's default). The tracked
    templates carry ``<repo>/scripts/run-mcp-server.ps1``; any launcher whose
    file name exists under this clone's ``scripts/`` is pointed there.
    """
    launcher_idx = next(
        (i for i, a in enumerate(argv)
         if isinstance(a, str) and a.endswith((".ps1", ".sh"))),
        None,
    )
    if launcher_idx is not None:
        ours = _SCRIPTS_DIR / Path(argv[launcher_idx].replace("\\", "/")).name
        if ours.exists():
            argv[launcher_idx] = ours.as_posix()
        if launcher_idx + 1 < len(argv):
            argv[launcher_idx + 1] = new_id
        else:
            argv.append(new_id)
        return argv
    for i, a in enumerate(argv):
        if a == old_id:
            argv[i] = new_id
            return argv
    raise SeatSetupError(
        f"could not find the agent-id argument in {argv!r} — expected a "
        f"'.ps1'/'.sh' launcher path followed by the agent id"
    )


# The roundtable args block inside a TOML config: everything from the section
# header up to the next section header (or EOF).
_TOML_SECTION_RE = re.compile(
    r"(\[mcp_servers\.roundtable\].*?)(?=\n\[|\Z)", re.DOTALL
)


def _rewrite_toml(text: str, old_id: str, new_id: str) -> str:
    """Set the agent id inside a TOML ``[mcp_servers.roundtable]`` block.

    Edits the text rather than round-tripping through a TOML writer: the file
    is the operator's whole Codex config and everything outside this one block
    — comments, ordering, unrelated servers — must survive byte-for-byte.
    """
    m = _TOML_SECTION_RE.search(text)
    if not m:
        raise SeatSetupError(
            "no [mcp_servers.roundtable] section found in the source config"
        )
    section = m.group(1)
    quoted_old = f'"{old_id}"'
    if quoted_old not in section:
        raise SeatSetupError(
            f'[mcp_servers.roundtable] does not pass "{old_id}" as its agent id; '
            f"edit the copy by hand"
        )
    # Only the *last* occurrence is the positional agent id (the launcher path
    # earlier in args could theoretically contain the same token).
    head, sep, tail = section.rpartition(quoted_old)
    new_section = head + f'"{new_id}"' + tail
    return text[:m.start(1)] + new_section + text[m.end(1):]


def _allow_agent_chat_tools(seat_dir: Path) -> Path:
    """Pre-approve the roundtable tools in a Claude Code seat's local settings.

    Seat 1's hand-kept ``settings.local.json`` allowlists them; a generated seat
    had nothing, so it prompted on every ``send_message`` — a spawned debater
    stalls until someone clicks. Merges rather than overwrites: the operator may
    already have added their own rules to the file.
    """
    path = seat_dir / ".claude" / "settings.local.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    allow = doc.setdefault("permissions", {}).setdefault("allow", [])
    changed = False
    if "mcp__roundtable" not in allow:
        allow.append("mcp__roundtable")   # server-wide rule: every roundtable tool
        changed = True
    # The seat's .mcp.json is project scope; without this Claude Code asks to
    # approve the server itself on launch.
    enabled = doc.setdefault("enabledMcpjsonServers", [])
    if "roundtable" not in enabled:
        enabled.append("roundtable")
        changed = True
    if changed or not path.exists():
        _write_text(path, json.dumps(doc, indent=2) + "\n")
    return path


# ---------------------------------------------------------------------------
# Materialize: templates -> seat root, plus each CLI's folder trust
# ---------------------------------------------------------------------------

def _write_text(path: Path, text: str) -> bool:
    """Write ``text`` atomically, only when it differs. True if written."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return True


def claude_trust_key(folder: Path) -> str:
    """The ``projects`` key Claude Code files a folder under: forward slashes."""
    return folder.as_posix()


def agy_settings_file() -> Path:
    """Antigravity CLI's user settings, which hold ``trustedWorkspaces``."""
    return Path.home() / ".gemini" / "antigravity-cli" / "settings.json"


def codex_trust_key(folder: Path) -> str:
    """The ``[projects."<key>"]`` Codex files a folder under: ``normcase``'d."""
    return os.path.normcase(str(folder))


def _trust_folder(agent_id: str, folder: Path) -> Optional[Path]:
    """Mark ``folder`` trusted in the CLI's own user config, if it isn't yet.

    A spawned seat opens a real console, and each CLI asks "do you trust this
    folder?" the first time it starts somewhere new: Claude Code's workspace
    trust dialog (``-p`` would skip it, the visible window would not), Codex's
    folder-access screen (shown even with ``--sandbox`` and
    ``--ask-for-approval``), and Antigravity's ``trustedWorkspaces`` check.
    Any of them stalls a seat. Only the one entry is added; a missing config
    file means the CLI isn't set up here, and nothing is created. OpenCode has
    no trust prompt. Returns the file written, if any.
    """
    cli = seats.seat_cli(agent_id)
    if cli == "codex":
        path = (preflight.codex_home(agent_id) or Path.home() / ".codex") / "config.toml"
        if not path.exists():
            return None
        key = codex_trust_key(folder)
        header = f"[projects.'{key}']" if "'" not in key else f"[projects.{json.dumps(key)}]"
        if key in tomllib.loads(path.read_text(encoding="utf-8")).get("projects", {}):
            return None
        text = path.read_text(encoding="utf-8").rstrip("\n")
        _write_text(path, f'{text}\n\n{header}\ntrust_level = "trusted"\n')
        return path
    if cli == "claude-code":
        path = preflight.claude_user_config()
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        entry = data.setdefault("projects", {}).setdefault(claude_trust_key(folder), {})
        if entry.get("hasTrustDialogAccepted") is True:
            return None
        entry["hasTrustDialogAccepted"] = True
    elif cli == "antigravity":
        path = agy_settings_file()
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        trusted = data.setdefault("trustedWorkspaces", [])
        if str(folder) in trusted:
            return None
        trusted.append(str(folder))
    else:
        return None
    # ASCII-escaped on purpose: ~/.claude.json can hold lone surrogates (a
    # half emoji in a pasted prompt), which UTF-8 can't encode. Same JSON.
    _write_text(path, json.dumps(data, indent=2) + "\n")
    return path


def _check_seat_root(root: Path) -> None:
    """Refuse a seat root inside the repo; warn about anything else above it."""
    if root.resolve().is_relative_to(_REPO_ROOT.resolve()):
        raise SeatSetupError(
            f"seat root {root} is inside the repo, so every seat would load the "
            f"repo's AGENTS.md/CLAUDE.md. Point ${seats.SEATS_DIR_ENV} elsewhere."
        )
    above = seats.instruction_files_above(root)
    if above:
        print(f"WARNING: seats under {root} will also see "
              f"{', '.join(map(str, above))}", file=sys.stderr)


def default_seats() -> list[str]:
    """Seat 1 of every tool, plus each extra seat whose folder exists."""
    return [s for cli in seats.SUPPORTED_CLIS
            for s in seats.seats_for(cli, seats.MAX_SEATS_PER_CLI)
            if seats.seat_index(s) == 1 or seats.seat_dir(s).is_dir()]


def materialize(agent_ids: Optional[Iterable[str]] = None, *,
                trust: bool = True) -> list[Path]:
    """Bring each seat folder up to date with its template. Idempotent.

    Per seat: copy the template's role docs, write its MCP config (from the
    template when it has one, else the seat's own) with this clone's launcher
    and the seat's agent id, allow the roundtable tools for a Claude Code seat,
    and pre-trust the folder. Nothing else in the folder is touched, so local
    state (``.claude/``, ``.codex/``, ``.agents/settings.json``) survives.

    An extra seat whose folder doesn't exist is skipped: creating one is
    :func:`add_seat`'s job. Returns the folders materialized.
    """
    root = seats.seat_root()
    _check_seat_root(root)
    done: list[Path] = []
    for aid in (default_seats() if agent_ids is None else agent_ids):
        parsed = seats.parse_seat(aid)
        if parsed is None:
            raise SeatSetupError(f"unrecognised agent id {aid!r}")
        cli, index = parsed
        dst = seats.seat_dir(aid)
        if index > 1 and not dst.is_dir():
            continue
        shape, tpl = SHAPES[cli], seats.template_dir(cli)
        dst.mkdir(parents=True, exist_ok=True)
        for doc in shape.role_docs:
            if (tpl / doc).exists():
                _write_text(dst / doc, (tpl / doc).read_text(encoding="utf-8"))
        if shape.fmt == "json":
            src = next((p for p in (tpl / shape.config_rel, dst / shape.config_rel)
                        if p.exists()), None)
            if src is not None:
                text = _rewrite_json(src.read_text(encoding="utf-8"), shape, cli, aid)
                _write_text(dst / shape.config_rel, text)
        if cli == "claude-code":
            _allow_agent_chat_tools(dst)
        if trust:
            _trust_folder(aid, dst)
        done.append(dst)
    return done


def add_seat(cli: str, seat: int, *, force: bool = False,
             dry_run: bool = False) -> Path:
    """Create ``<seat root>/<cli>_agent<seat>/``. Returns the new folder."""
    if cli not in SHAPES:
        raise SeatSetupError(
            f"unknown CLI {cli!r}; supported: {', '.join(sorted(SHAPES))}"
        )
    if not 2 <= seat <= seats.MAX_SEATS_PER_CLI:
        raise SeatSetupError(
            f"seat must be 2..{seats.MAX_SEATS_PER_CLI} (seat 1 already exists "
            f"as the bare '{cli}')"
        )
    shape = SHAPES[cli]
    new_id = seats.seat_id(cli, seat)
    src_dir = seats.template_dir(cli)
    dst_dir = seats.seat_dir(new_id)
    _check_seat_root(seats.seat_root())

    text, src_label = _seat_one_config_text(cli, shape, src_dir)

    dst_config = dst_dir / shape.config_rel
    if dst_config.exists() and not force:
        raise SeatSetupError(
            f"{dst_config} already exists — pass --force to overwrite it"
        )

    if shape.fmt == "json":
        out = _rewrite_json(text, shape, cli, new_id)
    else:
        out = _rewrite_toml(text, cli, new_id)

    copied_docs = [d for d in shape.role_docs if (src_dir / d).exists()]

    print(f"seat        : {new_id}")
    print(f"folder      : {dst_dir}")
    print(f"config      : {dst_config}  (from {src_label})")
    if copied_docs:
        print(f"role docs   : {', '.join(copied_docs)}")
    if dry_run:
        print("\n--dry-run: nothing written. Config would read:\n")
        print(out)
        return dst_dir

    _write_text(dst_config, out)
    # Role docs and roundtable permissions: the same step every spawn runs, so
    # a new seat and a materialized one can't differ. Folder trust is left to
    # that spawn-time run: this is also called in-process by the web app.
    materialize([new_id], trust=False)

    print("\nwritten.")
    if cli == "codex":
        print(
            f"\nNEXT — Codex seats need their own credentials. This folder is the\n"
            f"seat's CODEX_HOME, and it has no auth yet:\n"
            f"    $env:CODEX_HOME = '{dst_dir / '.codex'}'; codex login\n"
            f"The spawn layer sets CODEX_HOME for seat 2+ automatically."
        )
    return dst_dir


def main() -> int:
    p = argparse.ArgumentParser(
        description="Materialize the seat folders, or create an extra seat for a CLI tool.",
    )
    p.add_argument("--materialize", nargs="*", metavar="AGENT_ID",
                   help="bring seat folders up to date with their templates "
                        "(default: seat 1 of every tool plus each existing extra seat)")
    p.add_argument("--cli", choices=sorted(SHAPES),
                   help="the CLI tool to add a seat for")
    p.add_argument("--seat", type=int,
                   help=f"seat number, 2..{seats.MAX_SEATS_PER_CLI} "
                        f"(seat 1 is the existing bare id)")
    p.add_argument("--force", action="store_true",
                   help="overwrite an existing config for this seat")
    p.add_argument("--dry-run", action="store_true",
                   help="print what would be written and exit")
    args = p.parse_args()
    if args.materialize is None and (args.cli is None or args.seat is None):
        p.error("pass --materialize, or both --cli and --seat")
    try:
        if args.materialize is not None:
            for folder in materialize(args.materialize or None):
                print(folder)
            return 0
        add_seat(args.cli, args.seat, force=args.force, dry_run=args.dry_run)
    except SeatSetupError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
