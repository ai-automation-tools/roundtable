# Battleground and the browser extension

> Read before changing `/panel`, the bridge, the console or the arena MCP tools. Moved out of `AGENTS.md` verbatim on 2026-11-22 (audit RT-26) so every agent session doesn't load it; `AGENTS.md` keeps a one-line pointer.

## Battleground (`web/api/battleground.py` + `web/render/battleground.py` + the arena MCP tools)

Full reference: [`docs/app/battleground.md`](../app/battleground.md).

- **The extension is Roundtable; Battleground is one feature of it.** Renamed from AgentBattleground on 2027-01-01. The bridge API, env vars, tables, `/battleground` and the `battleground` skill keep their names.
- **The extension's code is in its own private repo** (since 2027-01-01): the panel, `capture.js` and its site adapters, composer insertion, manifests and icons. It is published, its code is not, so nothing here links that repo. Until it is in the Chrome Web Store, the pages say it is coming; then `/extension`, the home card, `README.md` and the docs site get the store link.
- **An installed extension updates on its own schedule.** Don't rename or remove a bridge route, a field or a `/panel` parameter it uses in one step.
- **Quick access is a sidebar, not the app squeezed into one.** The owner asked for the features without the full UI (2027-01-01), so the view frames `/panel`: one page with five tabs (`render/panel.py`, `static/js/panel.js`) over the same `/api/*` routes the full pages use. A new app feature goes there too, compactly, or gets a link to its full page; never point the frame at a full page. The app serves it, rather than the extension building it, so its requests are same-origin and the extension gets no rights over launch, persona or settings routes. `tests/test_panel_browser.py` drives every tab at 360px. Framing is limited to ids in `AGENT_CHAT_EXTENSION_IDS`, on HTML only; never widen it.
- **The invariant: it drafts, it never posts.** A reply is written as a `pending` draft; only an explicit operator verdict moves it; approving *types text into the page's existing composer* and stops. Nothing may submit to a website, open a composer, or click a post button — that's the line between this and astroturfing. Any change that lets a draft reach a page without a human action needs the user's explicit sign-off. The same reasoning killed a "Launch selected CLI" button: `/roster` returns a `launch` map the panel renders as a *copyable string*; nothing local spawns a process on an HTTP request.
- **The `/battleground` console renders; it does not act.** Its buttons call bridge routes that already existed (`/drafts/{id}/verdict`, `/arenas/{id}`, `/arenas/{id}/delete`) — no new write route, and **approving there does not insert into a page**, which needs the tab. Say so on the page, not just in the docs. Hosted, it renders an explainer rather than an empty list: the arena tables never sync, so "no arenas" there would read as the opposite of the guarantee.
- **House rules go in-band:** `_ARENA_RULES` ships with every `get_arena` payload so behavior doesn't depend on the `battleground` skill being installed. Keep it in sync with `skills/battleground/SKILL.md` — especially persona-voice-not-identity.
- **The two tables are local-only.** `battleground_arenas` / `battleground_drafts` are deliberately absent from the sync column lists and `scripts/db_sync.py`, so captured third-party content never reaches the mirror. Don't "fix" that.
- **Persona bodies are snapshotted** onto the arena row at capture time — editing a card must not retroactively change what a running arena's agent was told to be.
- **An arena can be cast with a persona that isn't in the registry.** `✎ custom instructions…` sends `persona_instructions`, landing in the same snapshot columns with **`persona_slug` NULL**. So: `get_arena` gates the persona on **`persona_body`, never `persona_slug`**; re-casting onto a custom card must pass `bg_update_arena`'s `clear_persona_slug`; and passing both `persona` and `persona_instructions` is a **400, not a precedence rule**. Never write a one-off card into the `personas` table.
- **Re-capture merges on post `id`** — that's the contract the extension's site adapters exist to satisfy: stable ids, the site's own comment id wherever possible, namespaced for third-party iframes (`disqus:501`). Ids invented per capture silently duplicate the thread on every refresh.
- **A new adapter starts here:** its label goes in `KNOWN_SITES` (`web/api/battleground.py`) before the extension ships it, or the bridge silently coerces the arena to `generic`. `tests/test_battleground.py` pins the labels; the extension's tests check each has an adapter.
- **CORS and the extension exemption stay narrow.** `ExtensionCorsMiddleware` echoes, and `CrossSiteWriteGuard` exempts, only an extension origin whose id is in `AGENT_CHAT_EXTENSION_IDS`, and only under `/api/battleground/`. Any other extension is just another site. The bridge token is **required**: no token configured means every bridge call is refused (`/healthz` and same-origin requests from the `/battleground` console excepted). Never widen either.

---

<p align="center">
  <a href="README.md">↩ Maintainer rules</a> ·
  <a href="../../AGENTS.md">AGENTS.md</a> ·
  <a href="../README.md">Docs home</a>
</p>
