# Open questions

Decisions the scheduled roadmap runs can't make on their own. Fill in an
`- Answer:` line and the next run applies it, then moves the entry to
**Answered**. Entries are never deleted.

## Open

### Ten merged weekly personas are not in the live DB: re-import them, or were they deleted on purpose?
- Asked: 2026-12-22 by agent-chat-content
- Context: The cards for marie-curie, niccolo-machiavelli, abraham-lincoln, ludwig-van-beethoven, marcus-aurelius, coach-dutch-halloran, frederick-douglass, richard-feynman, groucho-marx and jesse-owens are under `agents/Debate-Agents/Weekly-Additions/`, but the local `personas` table has no row for them in any group (checked 2026-12-22; cause unknown). Options: (1) the weekly content run imports them from their cards, without avatars unless you want new ones made; (2) they were removed on purpose, so delete the cards and lower the seed count. Recommendation: (1) if you did not delete them.
- Answer:

## Answered

### Should the user-facing pages under `docs/app/` move to the docs site too?
- Asked: 2026-12-08 by agent-chat-roadmap
- Context: The docs-site move (2026-12-08) took `docs/guides/`, `docs/setup/`, `docs/cli-mcp-config/` and `docs/mcp-server.md` to `homepage/docs/` and kept `docs/app/` in the repo, because `docs/README.md` files it under "Change the code" and `AGENTS.md` and the maintainer docs cite it as the rationale for the invariants. But the org playbook counts features, settings and troubleshooting as user docs, and some `docs/app/` pages are mostly that: `settings.md`, `notifications.md`, `running-the-local-app.md` (start/stop/health/backup tasks), `delivery.md` (setting up `config/delivery.json`) and `kickoff-prompts.md` (presets). Options: (1) leave `docs/app/` as developer docs, as now; (2) move those five as docs-site pages (a sixth sidebar group, *Reference*), leaving `how-it-works`, `web-ui`, `personas`, `battleground`, `cli-setup` and the `export-format` contract in the repo; (3) move all of `docs/app/`. Recommendation: (2). It puts what an operator configures on the site and leaves the internals and the frozen contract beside the code.
- Answer: Partly (Mike, 2026-12-08). The line is setup vs. use: docs that get someone from a clone to a running app (installing, configuring the install, running and restarting it) may stay in the repo; docs about using the app once it runs go on the docs site. So move the user-facing parts of `settings.md`, `notifications.md`, `delivery.md` and `kickoff-prompts.md` to `homepage/docs/` (developer-only reference in them stays in `docs/app/`, one copy of each fact), keep `running-the-local-app.md` in the repo, and repoint every link, in-app ones included. The docs-site playbook's *Setup docs* row says the same.
- Applied: 2026-12-10 by agent-chat-roadmap — four pages in a new *Reference* group on the docs site (`homepage/docs/settings.html`, `notifications.html`, `delivery.html`, `kickoff-presets.html`); the four `docs/app/` files keep only the developer half and open with a link to their page; `running-the-local-app.md` untouched; every user-facing link repointed, in-app ones included.

### `debate.ps1 -Format collaborate`: a task library, or a required `-Topic`? And cast personas or not?
- Asked: 2026-10-29 by agent-chat-roadmap
- Context: Roadmap row "Collaboration modes", sub-item (d), the last open part of the highest open item an unattended run can build. The podcast half shipped 2026-10-22 because `Podcast-Topics.md` gives each line a seat count. A collaboration's input is a task, not a proposition, and it usually runs without personas, so `debate.ps1`'s random topic + random cast pipeline doesn't fit as-is. Options: (1) `-Format collaborate` requires `-Topic` (the task) and `-Agents`, casts no personas unless `-Persona` is passed, and defaults the preset to `collaborate`'s default; (2) add a `docs/chat-topics/Collaborate-Tasks.md` library in the topic-file shape (`- Seats: N`, optional `- Preset:`) so it can pick at random like the other two formats. Recommendation: (1). It's smaller, a random task is rarely what an operator wants, and (2) can be added later without changing the flag.
- Answer: (2) A task library, picked at random when the operator doesn't pass `-Topic`. (Mike, 2026-11-05)
- Built: 2026-11-05 — `docs/chat-topics/Collaboration-Topics.md` (`- Seats: N` total + `- Preset:`) and `debate.ps1 -Format collaborate` (+ `-Preset`). No personas unless `-Personalities` or `-Group` asks; the first seat facilitates.

### Add Playwright as a test dependency so `/orchestrate`'s JS actually runs in a test?
- Asked: 2026-10-08 by agent-chat-roadmap
- Context: Roadmap row "The /orchestrate form has ~600 lines of browser JS and zero coverage", option (b). Option (a) shipped 2026-09-17 (`tests/test_orchestrate_form.py`, string invariants), so the script and the markup provably refer to the same page, but nothing executes the script: derived seat ids, the per-tool cap, format clamping and the custom-card flow are still untested. A headless Playwright smoke would cover that class, at the cost of the repo's "tests need nothing beyond the venv" rule (a pinned `playwright` plus a ~150 MB browser download in CI). Options: (1) add it as a CI-only dev dependency in a separate requirements file, so `requirements.txt` and the standalone runner stay untouched; (2) add it to `requirements.txt`; (3) don't, and keep re-checking the page by hand. Recommendation: (1), with the suite skipping cleanly when Playwright isn't installed.
- Answer: (1) Add Playwright as a CI-only dev dependency in a separate requirements file; `requirements.txt` and the standalone runner stay untouched, and the suite skips cleanly when Playwright isn't installed. (Mike, 2026-10-12)
- Applied: 2026-10-13 by agent-chat-upstream — recorded as the decision on the Roadmap row; building it is the roadmap routine's job (the upstream check does not build features).
- Built: 2026-10-29 by agent-chat-roadmap — `requirements-dev.txt` + `tests/test_orchestrate_browser.py`.

### One-command podcast launcher: a `-Format` flag on `debate.ps1`, or a separate `start-podcast` script and skill?
- Asked: 2026-10-08 by agent-chat-roadmap
- Context: Roadmap row "Podcast follow-ups", sub-item (1); the row says to decide this before building. `docs/chat-topics/Podcast-Topics.md` now exists in `debate.ps1`'s topic shape (`- Guests: N` for `- Debaters: N`), so either route can reuse the parser. A `-Format podcast` flag reuses the cast/seed/spawn pipeline and the existing `start-debate` skill, but `debate.ps1` gains a host-casting branch (from `Debate-Hosts`) and its name stops describing it. A separate launcher keeps each script single-purpose but duplicates the pipeline unless it's factored into `scripts/lib/`. Recommendation: `-Format` on `debate.ps1`, with `-TopicsGlob` defaulting by format.
- Answer: `-Format podcast` on `debate.ps1`, with `-TopicsGlob` defaulting by format; reuse the existing pipeline and the `start-debate` skill. (Mike, 2026-10-12)
- Applied: 2026-10-13 by agent-chat-upstream — recorded as the decision on the Roadmap row; building it is the roadmap routine's job (the upstream check does not build features).
