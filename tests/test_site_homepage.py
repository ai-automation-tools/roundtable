"""The static homepage in ``homepage/`` keeps the links it exists for.

``homepage/`` is published to GitHub Pages at roundtable.ai-automation-tools.dev
(``.github/workflows/homepage.yml``); the running app is on the ``-demo`` host.
Not to be confused with ``test_homepage.py``, which covers the web UI's own home
page. Nothing here runs the page's JS; it pins the HTML strings.

    .\\.venv\\Scripts\\python.exe tests\\test_site_homepage.py
"""

from __future__ import annotations

from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "homepage"
PAGE = (SITE / "index.html").read_text(encoding="utf-8")
NOT_FOUND = (SITE / "404.html").read_text(encoding="utf-8")

DEMO = "https://roundtable-demo.ai-automation-tools.dev"
REPO = "https://github.com/ai-automation-tools/roundtable"
BLOB = REPO + "/blob/main/"


def test_required_links():
    for href in (
        DEMO + "/",
        REPO,
        "#start",
        "https://ai-automation-tools.dev/",
        "https://ai-automation-tools.dev/cookies.html",
        BLOB + "docs/CHANGELOG.md",
        BLOB + "docs/ROADMAP.md",
    ):
        assert f'href="{href}"' in PAGE, href
    assert 'data-ail-consent="manage"' in PAGE
    assert '<script src="https://ai-automation-tools.dev/consent.js" defer></script>' in PAGE
    assert '<link rel="canonical" href="https://roundtable.ai-automation-tools.dev/" />' in PAGE


def test_source_bar_first_and_primary_cta_is_demo():
    body = PAGE.split("<body>", 1)[1]
    assert body.index('class="skip"') < body.index('class="src-bar"') < body.index('class="topbar"')
    assert f'class="btn btn-primary" href="{DEMO}/"' in PAGE


def test_blob_links_point_at_files_that_exist():
    root = SITE.parent
    for chunk in PAGE.split(f'href="{BLOB}')[1:]:
        rel = chunk.split('"', 1)[0]
        assert (root / rel).is_file(), rel


def test_self_contained_and_site_files():
    assert "cdn.tailwindcss.com" not in PAGE
    assert (SITE / "favicon.svg").is_file()
    assert (SITE / ".nojekyll").is_file()
    assert (SITE / "CNAME").read_text(encoding="utf-8").strip() == "roundtable.ai-automation-tools.dev"


def test_404_forwards_deep_links_to_demo():
    assert f"var DEMO = '{DEMO}';" in NOT_FOUND
    assert "location.pathname !== '/'" in NOT_FOUND
    assert "location.replace(DEMO + location.pathname + location.search + location.hash)" in NOT_FOUND
    assert f'href="{DEMO}/"' in NOT_FOUND  # no-JS fallback


def test_docs_carry_no_dead_host_or_machine_path():
    """Audit RT-30: the deploy command and bug template pointed at a host that
    answers 400, and the setup log carried one machine's absolute paths. The
    seat MCP configs are templates now (RT-01) and carry none either."""
    import subprocess
    root = SITE.parent
    # The doubled backslash is how a path reads in a JSON example (security sweep 2026-12-15).
    for needle in ("agent-chat-demo.ai-automation-tools.dev", "D:/AI_Agents", r"D:\AI_Agents", r"D:\\AI_Agents"):
        out = subprocess.run(["git", "grep", "-l", "-F", needle, "--", ".",
                              ":!docs/Local", ":!docs/changelog", ":!docs/roadmap",
                              ":!docs/CHANGELOG.md", ":!tests/test_site_homepage.py"],
                             cwd=root, capture_output=True, text=True).stdout.split()
        assert not out, (needle, out)


def test_docs_site_pages_share_one_sidebar_and_resolve():
    """The user docs are hand-edited HTML in homepage/docs/ with the sidebar
    repeated in every page, so a page added to one sidebar and not the rest,
    or a link to a page or heading that isn't there, is the drift to catch."""
    import re
    docs = SITE / "docs"
    pages = sorted(docs.glob("*.html"))
    assert len(pages) >= 20 and 'href="docs/"' in PAGE
    sidebars = {p.name: re.findall(r'<a href="([^"]+)" data-page', p.read_text(encoding="utf-8")) for p in pages}
    first = sidebars["index.html"]
    assert sorted(h for h in first if h != "./") == sorted(p.name for p in pages if p.name != "index.html")
    for name, nav in sidebars.items():
        assert nav == first, name
    ids = {p.name: set(re.findall(r'\sid="([^"]+)"', p.read_text(encoding="utf-8"))) for p in pages}
    ids["./"] = ids["index.html"]
    for p in pages:
        for ref in re.findall(r'(?:href|src)="([^"]+)"', p.read_text(encoding="utf-8")):
            ref = ref.replace("https://roundtable.ai-automation-tools.dev/docs/", "")
            if re.match(r"^[a-z]+:|^#$", ref):
                continue
            path, _, frag = ref.partition("#")
            path = path or p.name
            if path in ids:
                assert not frag or frag in ids[path], (p.name, ref)
            else:
                target = docs / path / "index.html" if path.endswith("/") else docs / path
                assert target.resolve().is_file(), (p.name, ref)


def test_no_link_to_a_moved_guide():
    """The user guides moved to the docs site on 2026-12-08 and their Markdown
    was deleted; a link to one of the old paths is a dead link."""
    import subprocess
    pattern = r"(\]\(|href=\")[^)\"]*(docs/guides|guides/[a-z-]+\.md|setup/INITIAL_SETUP|cli-mcp-config|docs/mcp-server\.md|per-cli/)"
    out = subprocess.run(["git", "grep", "-n", "-E", pattern], cwd=SITE.parent,
                         capture_output=True, text=True, encoding="utf-8").stdout
    stale = [l for l in out.splitlines() if "roundtable.ai-automation-tools.dev/docs" not in l]
    assert not stale, stale[:5]


def test_reference_pages_link_the_site_not_docs_app():
    """Settings, notifications, delivery and the kickoff presets moved to the
    docs site on 2026-12-10 (open question answered 2026-12-08); docs/app/ kept
    only the developer half. A user-facing link still sending people to the
    repo copy lands them on the code notes, not the guide."""
    import subprocess
    pages = r"docs/app/(settings|notifications|delivery|kickoff-prompts)\.md"
    hits = []
    for pattern, paths in ((r"blob/main/" + pages, ["."]),
                           (pages, ["homepage", "src/web", "skills"])):
        hits += subprocess.run(["git", "grep", "--untracked", "-n", "-E", pattern, "--", *paths,
                                ":!docs/changelog", ":!docs/roadmap", ":!docs/CHANGELOG.md"],
                               cwd=SITE.parent, capture_output=True, text=True,
                               encoding="utf-8").stdout.splitlines()
    assert not hits, hits[:5]
    for name in ("settings", "notifications", "delivery", "kickoff-presets"):
        assert (SITE / "docs" / f"{name}.html").is_file(), name


def test_llms_txt_links_every_docs_page_and_resolves():
    """homepage/llms.txt (llmstxt.org) is what AI assistants cite: an H1, a
    summary blockquote, then link lists. Every docs page is in it, and every
    link points at a page, repo file or host that exists."""
    import re
    text = (SITE / "llms.txt").read_text(encoding="utf-8")
    assert text.startswith("# Roundtable\n\n> "), text[:40]
    links = re.findall(r"^- \[[^\]]+\]\(([^)\s]+)\)", text, re.M)
    site_docs = "https://roundtable.ai-automation-tools.dev/docs/"
    listed = set()
    for url in links:
        if url.startswith(site_docs):
            page = url[len(site_docs):] or "index.html"
            assert (SITE / "docs" / page).is_file(), url
            listed.add(page)
        elif url.startswith(BLOB):
            assert (SITE.parent / url[len(BLOB):]).is_file(), url
        else:
            assert url == DEMO + "/", url
    assert DEMO + "/" in links and BLOB + "README.md" in links
    assert listed == {p.name for p in (SITE / "docs").glob("*.html")}


def test_readme_first_screen_answers_what_who_and_how():
    """The README's first 25 lines say what Roundtable is, who it's for and how
    to try it (Roadmap, Findability), and the flags in the one command exist."""
    import re
    root = SITE.parent
    top = "\n".join((root / "README.md").read_text(encoding="utf-8").splitlines()[:25])
    for needle in ("Claude Code and Codex debate over MCP", "local MCP server",
                   "**Who it's for:**", f"]({DEMO})", "/docs/setup.html)"):
        assert needle in top, needle
    command = re.search(r"`\.\\scripts\\debate\.ps1 ([^`]+)`", top)
    assert command, "no debate.ps1 command"
    params = (root / "scripts" / "debate.ps1").read_text(encoding="utf-8").split("param(", 1)[1]
    for flag in re.findall(r"-([A-Z]\w+)", command.group(1)):
        assert re.search(rf"\]\s+\${flag}\b", params), flag


def test_debate_ps1_flags_on_docs_pages_exist():
    """A docs page that shows a flag ``debate.ps1`` no longer takes hands the
    reader a command that fails. Covers every code block and inline snippet."""
    import html
    import re
    params = (SITE.parent / "scripts" / "debate.ps1").read_text(encoding="utf-8").split("param(", 1)[1]
    known = {m.lower() for m in re.findall(r"\]\s+\$(\w+)", params.split("\n)", 1)[0])}
    seen = set()
    for p in sorted((SITE / "docs").glob("*.html")):
        for block in re.findall(r"<code>(.*?)</code>", p.read_text(encoding="utf-8"), re.S):
            text = re.sub(r"`\n\s*", " ", html.unescape(block))
            for command in re.findall(r"^\.\\scripts\\debate\.ps1(.*)$", text, re.M):
                for flag in re.findall(r"\s-([A-Za-z]\w*)", re.sub(r'"[^"]*"', "", command)):
                    assert flag.lower() in known, (p.name, flag)
                seen.add(p.name)
    assert {"how-to-debate-claude-code-codex.html", "how-to-agent-code-review.html",
            "how-to-conversation-to-podcast.html"} <= seen, seen


def test_every_suite_is_in_the_tests_readme():
    readme = (SITE.parent / "tests" / "README.md").read_text(encoding="utf-8")
    missing = [f.name for f in (SITE.parent / "tests").glob("test_*.py")
               if f"`{f.name}`" not in readme]
    assert not missing, missing


def _main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for fn in tests:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"FAIL  {fn.__name__}: {exc!r}")
    print(f"\n{len(tests) - failures}/{len(tests)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_main())
