// /panel: Roundtable as a quick-access sidebar (the extension's Quick access
// view). Five tabs routed on the URL fragment, each a compact control over the
// same /api routes the full pages use: #chats, #chats/12, #new, #personas,
// #personas/<slug>, #arenas, #arenas/3, #settings. Values go in as text; the
// only HTML inserted is message bodies the server has already rendered safe.
(function () {
  const DATA = JSON.parse(document.getElementById('panel-data').textContent);
  const main = document.getElementById('main');
  const toastBox = document.getElementById('toast');
  const TYPES = DATA.convTypes;

  // --- helpers --------------------------------------------------------------

  // h('button', {class: 'x', onclick: fn}, 'text', node, …)
  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'value' || k === 'checked') el[k] = v;
      else el.setAttribute(k, v === true ? '' : v);
    }
    el.append(...kids.flat().filter((c) => c !== null && c !== undefined && c !== false));
    return el;
  }
  const field = (text, control) => h('label', null, text, control);
  const check = (text, props) => h('label', { class: 'check' }, h('input', { type: 'checkbox', ...props }), h('span', null, text));
  const options = (pairs = []) => pairs.map(([value, text]) => h('option', { value }, text));
  const select = (props, pairs) => {
    const el = h('select', props, options(pairs));
    if (props && props.value !== undefined) el.value = props.value;
    return el;
  };
  const full = (href, text) => h('a', { href, target: '_blank', rel: 'noopener' }, text + ' ↗');

  let toastTimer;
  function toast(text, bad) {
    clearTimeout(toastTimer);
    toastBox.textContent = text;
    toastBox.className = bad ? 'bad' : '';
    toastTimer = setTimeout(() => { toastBox.textContent = ''; }, bad ? 9000 : 3500);
  }

  async function api(path, body) {
    const res = await fetch(path, body === undefined ? undefined : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    // Signed out since the page loaded: a reload goes through the sign-in page.
    // Not for the bridge, whose 401 can mean other things and would loop.
    if (res.status === 401 && DATA.signOut && !path.startsWith('/api/battleground')) location.reload();
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok === false) {
      throw Object.assign(new Error(data.error || 'HTTP ' + res.status), { data });
    }
    return data;
  }

  // A button that runs an async action: ignores clicks while it runs (without
  // `disabled`, which would drop keyboard focus), errors in the toast.
  function button(text, run, props) {
    const el = h('button', { type: 'button', ...props }, text);
    el.addEventListener('click', async () => {
      if (el.ariaBusy === 'true') return;
      el.ariaBusy = 'true';
      try { await run(); } catch (e) { toast(e.message, true); } finally { el.ariaBusy = null; }
    });
    return el;
  }
  // Two clicks for anything that can't be undone; the first one arms it.
  function confirmButton(text, run) {
    let armed = 0;
    const el = button(text, async () => {
      if (!armed) {
        el.textContent = 'Really ' + text.toLowerCase() + '?';
        el.classList.add('armed');
        armed = setTimeout(disarm, 4000);
        return;
      }
      disarm();
      await run();
    });
    function disarm() {
      clearTimeout(armed);
      armed = 0;
      el.textContent = text;
      el.classList.remove('armed');
    }
    return el;
  }
  async function copy(text) {
    await navigator.clipboard.writeText(text);
    toast('Copied.');
  }

  function parseJson(raw) {
    if (raw && typeof raw === 'object') return raw;
    try { return JSON.parse(raw) || {}; } catch { return {}; }
  }
  const count = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`;
  const typeLabel = (key) => (TYPES[key] || { label: key }).label;

  // --- routing ----------------------------------------------------------------

  // Timers and streams belonging to the view on screen; closed on the way out.
  let cleanup = [];
  let visit = 0;
  const VIEWS = { chats, new: launch, personas, arenas, settings };

  async function route() {
    const [tab, ...rest] = location.hash.slice(1).split('/');
    const key = Object.hasOwn(VIEWS, tab) ? tab : 'chats';
    const arg = decodeURIComponent(rest.join('/'));
    const mine = ++visit;
    cleanup.forEach((fn) => fn());
    cleanup = [];
    for (const a of document.querySelectorAll('.tabs a')) {
      if (a.dataset.tab === key) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
    // A view calls show() itself, and not at all once the user has moved on.
    const live = () => mine === visit;
    const show = (...nodes) => { if (live()) main.replaceChildren(...nodes.flat()); };
    try {
      await VIEWS[key](arg, show, live);
    } catch (e) {
      show(h('p', { class: 'err' }, e.message), h('button', { type: 'button', onclick: route }, 'Try again'));
    }
  }
  const every = (ms, fn) => {
    const t = setInterval(() => { if (!document.hidden) fn().catch(() => {}); }, ms);
    cleanup.push(() => clearInterval(t));
  };

  // A searchable list: `rows()` gives [{text, node}], redrawn on load and typing.
  function searchList(placeholder, empty) {
    const q = h('input', { type: 'search', placeholder, 'aria-label': placeholder });
    const ul = h('ul', { class: 'list' });
    const none = h('p', { class: 'muted', hidden: true }, empty);
    let rows = [];
    function draw(next) {
      if (next) rows = next;
      const words = q.value.toLowerCase().split(/\s+/).filter(Boolean);
      const hits = rows.filter((r) => words.every((w) => r.text.toLowerCase().includes(w)));
      // ponytail: 100 rows, search reaches the rest; page it if that gets old.
      ul.replaceChildren(...hits.slice(0, 100).map((r) => h('li', null, r.node())));
      none.hidden = hits.length > 0;
    }
    q.addEventListener('input', () => draw());
    return { q, ul, none, draw };
  }

  // --- chats --------------------------------------------------------------------

  const FIELDS = 'id,topic,status,conv_type,participants,participant_personas,message_count';
  let liveOnly = false;

  async function chats(id, show, live) {
    if (/^\d+$/.test(id)) return chat(Number(id), show, live);
    const list = searchList('Search conversations', 'No conversations here yet.');
    const liveBtn = h('button', { type: 'button', 'aria-pressed': String(liveOnly) }, 'Live');
    async function load() {
      const all = await api('/api/conversations?fields=' + FIELDS);
      if (!live()) return;
      list.draw(all.filter((c) => !liveOnly || c.status === 'active').map((c) => ({
        text: `#${c.id} ${c.topic} ${c.conv_type} ${c.status}`,
        node: () => h('a', { href: '#chats/' + c.id },
          h('strong', null, c.topic),
          h('span', { class: 'muted' },
            c.status === 'active' && h('span', { class: 'live' }, '● Live · '),
            `#${c.id} · ${typeLabel(c.conv_type)} · ${count(c.message_count, 'message')}`)),
      })));
    }
    liveBtn.addEventListener('click', () => {
      liveOnly = !liveOnly;
      liveBtn.setAttribute('aria-pressed', String(liveOnly));
      load().catch((e) => toast(e.message, true));
    });
    await load();
    show(h('div', { class: 'bar' }, list.q, liveBtn), list.ul, list.none);
    every(10000, load);
  }

  async function chat(id, show, live) {
    const rows = await api('/api/conversations?fields=' + FIELDS);
    const c = rows.find((r) => r.id === id);
    if (!c) throw new Error(`Conversation #${id} doesn't exist.`);
    const cast = parseJson(c.participant_personas);
    const name = (agent) => (cast[agent] && cast[agent].persona_name) || agent;
    const url = '/api/conversations/' + id;
    const status = h('p', { class: 'muted', role: 'status' });
    const log = h('div', { role: 'log', 'aria-label': 'Transcript' });
    const stop = confirmButton('Stop', async () => {
      const r = await api(url + '/stop', {});
      toast('Stopped.');
      if (r.seat_windows) windows.hidden = false;
    });
    const windows = confirmButton('Close CLI windows', async () => {
      const r = await api(url + '/close-windows', {});
      toast(`Closed ${count(Object.keys(r.closed).length, 'window')}.`);
      windows.hidden = true;
    });
    windows.hidden = true;
    const prompt = (kind) => button(`Copy ${kind === 'images' ? 'image' : 'audio'} prompt`, async () => {
      const res = await fetch(`${url}/prompts/${kind}.md`);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      await copy(await res.text());
    });
    function done() {
      stop.hidden = true;
      status.textContent = `#${id} · ${typeLabel(c.conv_type)} · finished`;
    }
    status.textContent = `#${id} · ${typeLabel(c.conv_type)}`;
    show(
      h('div', { class: 'bar' }, h('a', { href: '#chats' }, '← Chats'), h('span', { class: 'grow' }),
        full('/conversations/' + id, 'Full page')),
      h('h2', null, c.topic), status,
      h('div', { class: 'bar' }, stop, windows),
      h('details', null, h('summary', null, 'Export and more'),
        h('div', { class: 'bar' },
          h('a', { class: 'btn', href: url + '/export.md', download: true }, 'Markdown'),
          h('a', { class: 'btn', href: url + '/export.zip', download: true }, 'Zip'),
          prompt('images'), prompt('audio'),
          confirmButton('Delete', async () => {
            await api(url + '/delete', {});
            toast(`Deleted #${id}.`);
            location.hash = '#chats';
          }))),
      log);
    if (!live()) return;

    // The stream replays from the first message, so it is the only loader.
    let last = 0;
    const es = new EventSource(url + '/stream?since=0');
    cleanup.push(() => es.close());
    es.addEventListener('message', (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id <= last) return;  // a reconnect replays
      last = m.id;
      const atEnd = innerHeight + scrollY >= document.documentElement.scrollHeight - 80;
      const body = h('div', { class: 'body' });
      body.innerHTML = m.content_html;  // rendered by the server with raw HTML off
      log.append(m.sender === 'system'
        ? h('details', null, h('summary', null, 'Kickoff'), body)
        : h('article', { class: 'msg' },
          h('header', null, h('b', null, name(m.sender)),
            m.signal === 'result' && h('span', { class: 'live' }, 'Result')),
          body));
      if (atEnd && c.status === 'active') scrollTo(0, document.documentElement.scrollHeight);
    });
    es.addEventListener('turn', (ev) => {
      const turn = JSON.parse(ev.data).current_turn;
      status.replaceChildren(h('span', { class: 'live' }, '● Live'),
        turn ? ` · ${name(turn)}'s turn` : '');
    });
    es.addEventListener('complete', () => { es.close(); done(); });
    if (c.status !== 'active') done();
  }

  // --- new ------------------------------------------------------------------------

  const PERSONA_OPTIONS = () => [
    ...options([['__none__', 'No persona'], ['__random__', '🎲 Random']]),
    ...DATA.roster.filter((g) => g.personas.length).map((g) =>
      h('optgroup', { label: g.group }, options(g.personas.map((p) => [p.slug, p.name])))),
  ];
  const toolSelect = (label) => select({ 'aria-label': label }, DATA.clis.map((c) => [c, c]));
  let form;  // kept between tabs, so a half-filled launch survives a look elsewhere

  async function launch(arg, show) {
    if (!DATA.clis.length) {
      show(h('p', null, 'No CLI tools are set up on this machine. '), h('a', { href: '#settings' }, 'Choose them in Settings'));
      return;
    }
    form = form || buildForm();
    show(form);
  }

  function buildForm() {
    const topic = h('textarea', { rows: 2, required: true, maxlength: DATA.topicMax });
    topic.value = (new URLSearchParams(location.search).get('topic') || '').slice(0, DATA.topicMax);
    const type = select({ onchange: retype }, Object.entries(TYPES).map(([k, t]) => [k, t.label]));
    const preset = select({ onchange: fillTurns });
    const presetField = field('Style', preset);
    const turns = h('input', { type: 'number', min: 1, max: 50, required: true });
    const minutes = h('input', { type: 'number', min: 1, max: 1440, placeholder: 'none' });
    const hostOn = h('input', { type: 'checkbox', onchange: relabel });
    const hostLabel = h('span');
    const hostCheck = h('label', { class: 'check' }, hostOn, hostLabel);
    const hostTool = toolSelect('Host tool');
    const hostPersona = h('select', { 'aria-label': 'Host persona' }, PERSONA_OPTIONS());
    const hostLegend = h('legend');
    const hostSeat = h('fieldset', null, hostLegend, h('div', { class: 'seat' }, hostTool, hostPersona));
    const seats = h('div');
    const seatsLegend = h('legend');
    const add = h('button', { type: 'button', onclick: () => { addSeat(); relabel(); } }, '+ Add a seat');
    const first = h('select');
    const firstField = field('First speaker', first);
    const brief = h('textarea', { rows: 3, placeholder: 'Background the agents read first' });
    const spawn = h('input', { type: 'checkbox', checked: true });
    const allow = h('input', { type: 'checkbox' });
    const publish = h('input', { type: 'checkbox' });
    const deliver = h('input', {
      type: 'checkbox', checked: !!DATA.delivery.forced, disabled: !!DATA.delivery.forced,
    });
    const problem = h('div', { class: 'err', role: 'alert' });
    const go = h('button', { class: 'primary wide' }, 'Start conversation');
    const tick = (input, text) => h('label', { class: 'check' }, input, h('span', null, text));

    const spec = () => TYPES[type.value];
    const bounds = () => (spec().leadNeedsOwnSeat
      ? [spec().minMembers, spec().maxMembers] : [spec().minParticipants, spec().maxParticipants]);
    const hosted = () => spec().leadNeedsOwnSeat && (spec().leadRequired || hostOn.checked);

    function addSeat() {
      const row = h('div', { class: 'seat' });
      row.tool = toolSelect('Tool');
      row.tool.value = DATA.clis[seats.children.length % DATA.clis.length];
      row.persona = h('select', { 'aria-label': 'Persona' }, PERSONA_OPTIONS());
      row.del = h('button', { type: 'button', 'aria-label': 'Remove this seat', onclick: () => { row.remove(); relabel(); } }, '×');
      row.model = h('input', { placeholder: 'Model (blank = default)', 'aria-label': 'Model', maxlength: 100, spellcheck: 'false' });
      row.roleSel = h('select', { 'aria-label': 'Role' });
      row.more = h('details', { class: 'wide' }, h('summary', null, 'Model and role'), row.model, row.roleSel);
      row.tool.addEventListener('change', relabel);
      row.append(row.tool, row.persona, row.del, row.more);
      seats.append(row);
    }

    // Seat ids as the server expects them: the second chair on one tool is
    // 'codex-2', counting the host first. Same rule as js/orchestrate.js.
    function room() {
      const n = {};
      const next = (tool) => { n[tool] = (n[tool] || 0) + 1; return n[tool] === 1 ? tool : `${tool}-${n[tool]}`; };
      const host = hosted() ? next(hostTool.value) : null;
      const ids = [...seats.children].map((r) => next(r.tool.value));
      const over = Object.keys(n).filter((t) => n[t] > DATA.maxSeatsPerCli);
      return { host, ids, over };
    }

    function relabel() {
      const t = spec();
      const [lo, hi] = bounds();
      const rows = [...seats.children];
      seatsLegend.textContent = `${t.membersLabel} (${lo}–${hi})`;
      add.disabled = rows.length >= hi;
      rows.forEach((r) => { r.del.disabled = rows.length <= lo; });
      hostCheck.hidden = !t.leadNeedsOwnSeat || t.leadRequired;
      hostLabel.textContent = 'Add a ' + t.leadLabel.toLowerCase();
      hostSeat.hidden = !hosted();
      const keep = first.value;
      first.replaceChildren(...options([['', t.leadNeedsOwnSeat ? 'First seat' : `First seat (${t.leadLabel.toLowerCase()})`],
        ...room().ids.map((s) => [s, s])]));
      first.value = [...first.options].some((o) => o.value === keep) ? keep : '';
      firstField.hidden = hosted();
    }

    function retype() {
      const t = spec();
      const [lo, hi] = bounds();
      while (seats.children.length > hi) seats.lastChild.remove();
      while (seats.children.length < lo) addSeat();
      preset.replaceChildren(...options([...t.presets.map((p) => [p, DATA.presets[p].label]), ['', 'None (paste the prompt yourself)']]));
      preset.value = t.defaultPreset || '';
      for (const r of seats.children) fillRoles(r);
      hostLegend.textContent = t.leadLabel;
      hostTool.setAttribute('aria-label', t.leadLabel + ' tool');
      hostPersona.setAttribute('aria-label', t.leadLabel + ' persona');
      fillTurns();
      relabel();
    }
    function fillRoles(row) {
      row.roleSel.replaceChildren(...options([['', spec().memberLabel], ...spec().extraRoles.map((r) => [r.role, r.label])]));
      row.roleSel.hidden = !spec().extraRoles.length;
    }
    function fillTurns() { turns.value = preset.value ? DATA.presets[preset.value].max_turns : 10; }
    add.addEventListener('click', () => fillRoles(seats.lastChild));

    async function submit(ev) {
      ev.preventDefault();
      problem.replaceChildren();
      const { host, ids, over } = room();
      if (over.length) {
        problem.textContent = `${over.join(', ')} can hold at most ${DATA.maxSeatsPerCli} seats.`;
        return;
      }
      const rows = [...seats.children];
      const per = (pick) => Object.fromEntries(rows.map((r, i) => [ids[i], pick(r)]).filter(([, v]) => v));
      go.disabled = true;
      go.textContent = 'Checking the CLIs…';
      try {
        const r = await api('/api/orchestrate', {
          topic: topic.value.trim(),
          conv_type: type.value,
          preset: preset.value || null,
          participants: ids,
          personas: per((x) => x.persona.value),
          models: per((x) => x.model.value.trim()),
          roles: per((x) => x.roleSel.value),
          moderator: host ? { cli: host, persona: hostPersona.value } : null,
          first: (!host && first.value) || null,
          max_turns: Number(turns.value) || null,
          max_minutes: Number(minutes.value) || null,
          kickoff: brief.value.trim() || null,
          spawn: spawn.checked,
          skip_permissions: allow.checked,
          publish: publish.checked,
          deliver_locally: deliver.checked && !deliver.disabled,
        });
        form = null;  // launched: the next one starts clean, and can't be sent twice
        history.replaceState(null, '', location.pathname + location.hash);
        const s = r.spawn || {};
        if (s.status === 'unavailable' || s.status === 'error') {
          toast(`Created, but no agents were started: ${s.detail}`, true);
        }
        location.hash = '#chats/' + r.conversation_id;
      } catch (e) {
        const failed = ((e.data && e.data.preflight) || []).filter((p) => !p.ok);
        problem.replaceChildren(h('p', null, failed.length ? 'A CLI failed its check; nothing was started.' : e.message),
          ...failed.flatMap((p) => p.failures.map((f) => h('p', null, `${p.cli}: ${f.detail}`))));
        problem.scrollIntoView({ block: 'nearest' });
        go.disabled = false;
        go.textContent = 'Start conversation';
      }
    }

    const el = h('form', { onsubmit: submit },
      field('Topic', topic),
      h('div', { class: 'two' }, field('Format', type), presetField),
      hostCheck, hostSeat,
      h('fieldset', null, seatsLegend, seats, h('div', { class: 'bar' }, add)),
      h('details', null, h('summary', null, 'More options'),
        field('Brief', brief),
        h('div', { class: 'two' }, field('Turns per agent', turns), field('Time limit (minutes)', minutes)),
        firstField,
        tick(spawn, 'Open a CLI window for each agent'),
        tick(allow, 'Let Claude Code use the roundtable tools without asking'),
        tick(publish, 'Publish to the public mirror'),
        DATA.delivery.available && tick(deliver, 'Deliver a copy when it finishes'),
        h('p', { class: 'muted' }, full('/orchestrate', 'Full launch form'))),
      problem, go);
    retype();
    return el;
  }

  // --- personas ---------------------------------------------------------------------

  async function personas(slug, show, live) {
    if (slug) return persona(slug, show);
    const all = await api('/api/personas');
    const list = searchList('Search personas', 'No persona matches.');
    list.draw(all.map((p) => ({
      text: `${p.name} ${p.group}`,
      node: () => h('a', { href: '#personas/' + encodeURIComponent(p.slug) },
        h('strong', null, p.name), h('span', { class: 'muted' }, p.group)),
    })));
    show(h('div', { class: 'bar' }, list.q, h('a', { class: 'btn', href: '#personas/+' }, '+ New')), list.ul, list.none,
      h('p', { class: 'muted' }, full('/personas/manage', 'Import cards and portraits')));
  }

  async function persona(slug, show) {
    const fresh = slug === '+';  // never a real slug
    const url = '/api/personas' + (fresh ? '' : '/' + encodeURIComponent(slug));
    const p = fresh ? { name: '', group: '', tags: [], body: '' } : await api(url);
    const name = h('input', { value: p.name, required: true, maxlength: 200 });
    const group = h('input', { value: p.group, list: 'groups', placeholder: 'Default group' });
    const tags = h('input', { value: (p.tags || []).join(', '), placeholder: 'comma, separated' });
    const body = h('textarea', { rows: 8, required: true });
    body.value = p.body;
    const save = h('button', { class: 'primary' }, fresh ? 'Create' : 'Save');
    show(
      h('div', { class: 'bar' }, h('a', { href: '#personas' }, '← Personas'), h('span', { class: 'grow' }),
        !fresh && full('/personas/' + encodeURIComponent(slug), 'Full page')),
      h('h2', null, fresh ? 'New persona' : p.name),
      h('form', {
        onsubmit: async (ev) => {
          ev.preventDefault();
          save.disabled = true;
          try {
            const r = await api(url, { name: name.value, group: group.value, tags: tags.value, body: body.value });
            toast('Saved.');
            await refreshRoster();
            location.hash = '#personas/' + encodeURIComponent(r.slug);
          } catch (e) { toast(e.message, true); } finally { save.disabled = false; }
        },
      },
      field('Name', name), field('Group', group),
      h('datalist', { id: 'groups' }, DATA.roster.map((g) => h('option', { value: g.group }))),
      field('Tags', tags), field('Character card', body),
      h('div', { class: 'bar' }, save,
        !fresh && button('Copy card', () => copy(body.value)),
        !fresh && confirmButton('Delete', async () => {
          await api(url + '/delete', {});
          toast('Deleted.');
          await refreshRoster();
          location.hash = '#personas';
        }))));
  }

  // The launch form's pickers, after a card is added, renamed or removed. An
  // open form keeps its choices, except a persona that no longer exists.
  async function refreshRoster() {
    const groups = new Map();
    for (const p of await api('/api/personas')) {
      if (!groups.has(p.group)) groups.set(p.group, []);
      groups.get(p.group).push(p);
    }
    DATA.roster = [...groups].map(([group, list]) => ({ group, personas: list }));
    if (!form) return;
    for (const sel of form.querySelectorAll('select[aria-label$="ersona"]')) {
      const keep = sel.value;
      sel.replaceChildren(...PERSONA_OPTIONS());
      sel.value = keep;
      if (!sel.value) sel.value = '__none__';
    }
  }

  // --- arenas -----------------------------------------------------------------------

  async function arenas(id, show, live) {
    if (/^\d+$/.test(id)) return arena(Number(id), show, live);
    const list = searchList('Search arenas', 'No arenas yet. Capture a thread under “This page”.');
    async function load() {
      const { arenas: all } = await api('/api/battleground/arenas');
      if (!live()) return;
      list.draw(all.map((a) => ({
        text: `#${a.id} ${a.title} ${a.site} ${a.status}`,
        node: () => h('a', { href: '#arenas/' + a.id },
          h('strong', null, a.title),
          h('span', { class: 'muted' },
            a.pending_count > 0 && h('span', { class: 'warn' }, `${a.pending_count} to review · `),
            `#${a.id} · ${a.site} · ${a.status}`)),
      })));
    }
    await load();
    show(h('div', { class: 'bar' }, list.q), list.ul, list.none);
    every(10000, load);
  }

  async function arena(id, show, live) {
    const url = '/api/battleground/arenas/' + id;
    let seen = '';
    async function load(force) {
      const d = await api(url);
      const stamp = JSON.stringify([d.arena.updated_at, d.arena.status, d.drafts.map((x) => [x.id, x.status])]);
      // Never redraw over a note being typed.
      if (!live() || (force !== true && (stamp === seen || document.activeElement.tagName === 'INPUT'))) return;
      seen = stamp;
      const a = d.arena;
      const reload = () => load(true);
      const open = a.status === 'open';
      show(
        h('div', { class: 'bar' }, h('a', { href: '#arenas' }, '← Arenas'), h('span', { class: 'grow' }),
          full('/battleground/' + id, 'Full page')),
        h('h2', null, a.title),
        h('p', { class: 'muted' }, `#${a.id} · ${a.site} · ${a.status} · ${a.agent_id || 'any agent'}`,
          a.persona_name && ` as ${a.persona_name}`),
        h('div', { class: 'bar' },
          /^https?:/.test(a.url) && h('a', { class: 'btn', href: a.url, target: '_blank', rel: 'noopener noreferrer' }, 'Open thread ↗'),
          button(open ? 'Close arena' : 'Reopen', async () => { await api(url, { status: open ? 'closed' : 'open' }); await reload(); }),
          confirmButton('Delete', async () => {
            await api(url + '/delete', {});
            toast(`Deleted arena #${id}.`);
            location.hash = '#arenas';
          })),
        h('details', null, h('summary', null, `Captured thread (${count(a.thread.length, 'post')})`),
          a.thread.map((p) => h('div', { class: 'msg' }, h('header', null, h('b', null, p.author)), h('p', { class: 'pre' }, p.text)))),
        d.drafts.length ? [...d.drafts].reverse().map((x) => draft(x, reload))
          : h('p', { class: 'muted' }, 'No drafts yet.'));
    }
    await load(true);
    every(5000, load);
  }

  function draft(d, reload) {
    const verdict = (body) => api(`/api/battleground/drafts/${d.id}/verdict`, body).then(reload);
    const note = h('input', { 'aria-label': 'What to change', placeholder: 'What should change?' });
    const text = d.posted_text || d.content;
    return h('section', { class: 'card' },
      h('h3', null, `Draft #${d.id}`, h('span', { class: d.status === 'pending' ? 'warn' : 'muted' }, d.status)),
      h('p', { class: 'pre' }, text),
      d.verdict_note && h('p', { class: 'muted' }, 'Your note: ' + d.verdict_note),
      d.status === 'pending' && note,
      h('div', { class: 'bar' },
        d.status === 'pending' && button('Approve', () => verdict({ verdict: 'approved' }), { class: 'primary' }),
        d.status === 'pending' && button('Send back', () => verdict({ verdict: 'rejected', note: note.value.trim() || null })),
        d.status === 'approved' && button('I posted it', () => verdict({ verdict: 'posted', posted_text: text })),
        button('Copy', () => copy(text))),
      d.status === 'pending' && h('p', { class: 'muted' }, 'Approving here records it only. To type it into the page, approve under “This page”.'));
  }

  // --- settings ---------------------------------------------------------------------

  async function settings(arg, show) {
    const [setup, notify, delivery] = await Promise.all(
      ['/api/setup', '/api/notifications', '/api/settings/delivery'].map((u) => api(u)));
    const EVENT_LABELS = { started: 'Started', result: 'Result posted', complete: 'Finished', stalled: 'Stalled' };
    const eventBoxes = (on) => {
      const boxes = DATA.events.map((e) => h('input', { type: 'checkbox', value: e, checked: on.includes(e) }));
      return {
        el: h('fieldset', null, h('legend', null, 'Tell me when a conversation is'),
          boxes.map((b) => h('label', { class: 'check' }, b, h('span', null, EVENT_LABELS[b.value] || b.value)))),
        get: () => boxes.filter((b) => b.checked).map((b) => b.value),
      };
    };

    const clis = setup.clis.map((c) => h('input', { type: 'checkbox', value: c.cli, checked: c.available }));
    const cliCard = h('section', { class: 'card' }, h('h3', null, 'CLI tools'),
      setup.clis.map((c, i) => h('label', { class: 'check' }, clis[i],
        h('span', null, c.cli, h('span', { class: 'muted' }, c.ready ? ' · ready' : c.detected ? ' · found, needs setup' : ' · not found')))),
      h('div', { class: 'bar' }, button('Save', async () => {
        const r = await api('/api/setup', { available: clis.filter((b) => b.checked).map((b) => b.value) });
        DATA.clis = r.available;
        form = null;  // its tool pickers are out of date
        toast('Saved.');
      }, { class: 'primary' })));

    const svc = select({ value: notify.service }, Object.entries(DATA.services).map(([k, s]) => [k, s.label]));
    const target = h('input', { value: notify.target, autocomplete: 'off', spellcheck: 'false' });
    const targetName = h('span');
    const server = h('input', { value: notify.server });
    const serverField = field('Server', server);
    const nOn = check('Send notifications', { checked: notify.enabled && notify.delivery_enabled });
    const nEvents = eventBoxes(notify.events);
    function service() {
      const s = DATA.services[svc.value];
      targetName.textContent = s.target;
      target.placeholder = s.placeholder;
      serverField.hidden = !s.server;
    }
    svc.addEventListener('change', () => {
      const same = svc.value === notify.service;
      target.value = same ? notify.target : '';
      server.value = same ? notify.server : DATA.services[svc.value].server;
      service();
    });
    service();
    const nBody = () => ({
      service: svc.value, target: target.value.trim(), server: server.value.trim(),
      events: nEvents.get(), enabled: nOn.querySelector('input').checked,
    });
    const notifyCard = h('section', { class: 'card' }, h('h3', null, 'Notifications'), nOn,
      field('Service', svc), h('label', null, targetName, target), serverField, nEvents.el,
      h('div', { class: 'bar' },
        button('Save', async () => { await api('/api/notifications', nBody()); toast('Saved.'); }, { class: 'primary' }),
        button('Send a test', async () => { await api('/api/notifications/test', nBody()); toast('Test sent.'); })));

    const f = delivery.folder;
    const dOn = check('Save finished conversations to a folder', { checked: f.enabled && delivery.delivery_enabled });
    const path = h('input', { value: f.path, spellcheck: 'false' });
    const scope = select({ value: f.scope }, [['all', 'Every conversation'], ['opt-in', 'Only ones I tick']]);
    const withResult = check('Include the result as its own file', { checked: f.include_result });
    const c = delivery.command;
    const deliveryCard = h('section', { class: 'card' }, h('h3', null, 'Delivery'), dOn,
      field('Folder', path), field('Which ones', scope), withResult,
      h('div', { class: 'bar' }, button('Save', async () => {
        await api('/api/settings/delivery', {
          folder: {
            enabled: dOn.querySelector('input').checked, path: path.value.trim(), scope: scope.value,
            include_result: withResult.querySelector('input').checked, events: f.events,
          },
          // Not edited here. Sent back as it was so the server still checks it
          // against the folder; "present: false" leaves an absent one absent.
          command: c.configured ? { enabled: c.enabled, argv: c.argv, timeout: c.timeout, events: c.events } : { present: false },
        });
        toast('Saved.');
      }, { class: 'primary' }), full('/settings?tab=delivery', 'Run a command')));

    show(cliCard, notifyCard, deliveryCard,
      h('p', null, full('/conversations', 'Open the full app'), DATA.signOut && ' · ',
        DATA.signOut && h('a', { href: '/logout?next=/panel' }, 'Sign out')));
  }

  // ?topic= (the extension's "Start a conversation about this page") opens the
  // launch form with it filled in. It never launches.
  if (!location.hash && new URLSearchParams(location.search).get('topic')) {
    history.replaceState(null, '', location.pathname + location.search + '#new');
  }
  addEventListener('hashchange', async () => {
    scrollTo(0, 0);
    const inMain = main.contains(document.activeElement);
    await route();
    // The link that was clicked is gone; keep keyboard focus in the view.
    if (inMain && !main.contains(document.activeElement)) main.focus({ preventScroll: true });
  });
  route();
})();
