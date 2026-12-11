<h1 align="center">💻 App Reference</h1>

<p align="center">
  <em>How the application actually works — the web UI, the persona registry, the<br>
  kickoff pipeline, delivery, operating the local processes, and two frozen contracts.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Documents-10-10b981?style=for-the-badge&labelColor=09090b" alt="10 documents">
  <img src="https://img.shields.io/badge/Stack-Starlette_%7C_SQLite_WAL-0284c7?style=for-the-badge&labelColor=09090b" alt="Stack">
  <img src="https://img.shields.io/badge/Contracts-2-f59e0b?style=for-the-badge&labelColor=09090b" alt="2 contracts">
</p>

---

> [!NOTE]
> This folder is the **reference** half of the docs — deep, per-feature, and
> aimed at someone changing the code. If you're trying to *run* a debate, you
> want [the user docs](https://roundtable.ai-automation-tools.dev/docs/) instead.

## 🖥️ The app

| Document | What it covers |
|:---|:---|
| [**How it works**](how-it-works.md) | **Start here.** The SQLite WAL message bus and why WAL is mandatory, how turn order is enforced and a run ends, the zero-token long-poll, and the config-only identity model behind "there is no auth". |
| [**Web UI**](web-ui.md) | The Starlette app: route map, the homepage design system, the two-pane conversations inbox, the single SSE channel, topic logos, persona avatars, export buttons, and the auth / read-only posture. |
| [**Settings**](settings.md) | The `/settings` shell's code: why the tabs are server-side links, the `LEGACY_PATHS` redirects, the rule for what is *not* a setting, and the hosted 403s. Using it: [Settings](https://roundtable.ai-automation-tools.dev/docs/settings.html). |
| [**CLI setup**](cli-setup.md) | Which CLI tools a machine has, and why **one is enough**: the detect-then-declare model behind **Settings → CLI tools**, the gitignored declaration file, and the round-robin seat planner that lets a single install fill both chairs in a debate. How-to: [add your own CLI](https://roundtable.ai-automation-tools.dev/docs/add-a-cli.html). |
| [**Personas**](personas.md) | The DB-backed persona registry — free-form groups, card authoring, avatar uploads (editor + card-and-image import), the reserved `AI-Models` group and its Cast fallback, plus the `list_personas` / `get_persona` MCP tools. How-to: [add your own persona](https://roundtable.ai-automation-tools.dev/docs/add-a-persona.html). |
| [**Kickoff prompts**](kickoff-prompts.md) | What `get_kickoff()` returns: the rendering pipeline, the seat fields, the response shapes and the schema. The presets, the flags and custom templates: [Kickoff presets](https://roundtable.ai-automation-tools.dev/docs/kickoff-presets.html). |
| [**AgentBattleground**](battleground.md) | The browser-extension front: arenas, the bridge API, the schema, the site-adapter merge contract, the `/battleground` arena console, and the security posture behind *it drafts, it never posts*. |
| [**Notifications**](notifications.md) | The **Settings → Notifications** tab's code: merge-on-save, the masked target, why there are no per-service adapters, and the URL checks. Using it: [Notifications](https://roundtable.ai-automation-tools.dev/docs/notifications.html). |
| [**Delivery**](delivery.md) | The push half's code: the call sites that fire it and why it runs off the event loop, why opt-in is a file and not a column, the watchdog's bookkeeping, and why the folder copy is byte-for-byte the `.zip` bundle. Setting it up: [Delivery](https://roundtable.ai-automation-tools.dev/docs/delivery.html). |
| [**Running the local app**](running-the-local-app.md) | Operating the two optional background processes: the five `\AI-Automation-Tools-Org-LocalApps\Roundtable\` scheduled tasks, why restart is the one you reach for, why the health check makes a real HTTP request instead of checking for a process, and why the nightly backup uses SQLite's backup API rather than copying the file. |

## 🔒 Frozen contracts

Change these two and something outside this repo breaks. Read them **before**
touching the code they describe.

| Document | Why it's a contract |
|:---|:---|
| [**Export format**](export-format.md) | The downloads and the delivery folder sink write the bundle, and anything reading those files parses it. Heading shapes, meta-table labels, persona filenames, and the 25-char topic slug are effectively frozen. |
| [**AgentBattleground**](battleground.md) | Post ids must be **stable** across re-captures, and a new site adapter has to land its label in `KNOWN_SITES` or the arena silently mislabels itself. |

## 🔗 Related

| Doc | Why |
|:---|:---|
| [the user docs](https://roundtable.ai-automation-tools.dev/docs/) | The operator-facing side of every feature described here. |
| [`../repo-layout.md`](../repo-layout.md) | Annotated source tree — where each module named above actually lives. |
| [`../../src/README.md`](../../src/README.md) | The code itself, indexed by package. |
| [`../ROADMAP.md`](../ROADMAP.md) · [`../CHANGELOG.md`](../CHANGELOG.md) | What's planned; what already changed. |

---

<p align="center">
  <sub>← <a href="../README.md">Documentation home</a> · <a href="../../README.md">Roundtable</a> · Next: <a href="https://roundtable.ai-automation-tools.dev/docs/mcp-config.html">CLI &amp; MCP config →</a></sub>
</p>
