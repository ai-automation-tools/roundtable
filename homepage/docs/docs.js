// Docs pages: theme switch, phone menu, copy buttons, outline scrollspy, search.
// Loaded with defer, so the DOM is ready.

// Theme switch. THEME_DEFAULT must equal the pre-paint default in each page's <head>.
const THEME_KEY = 'agent-chat.theme', THEME_DEFAULT = 'dark';
const themeBtns = document.querySelectorAll('#themeSw button');
function setTheme(t) {
  const r = document.documentElement; r.classList.remove('light', 'dark'); r.classList.add(t);
  themeBtns.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.theme === t)));
  document.querySelector('meta[name="theme-color"]').setAttribute('content', t === 'light' ? '#fafafa' : '#060606');
}
setTheme(document.documentElement.classList.contains('light') ? 'light' : THEME_DEFAULT);
themeBtns.forEach(b => b.addEventListener('click', () => { setTheme(b.dataset.theme); try { localStorage.setItem(THEME_KEY, b.dataset.theme); } catch (e) {} }));

// Phone menu: the sidebar opens as a sheet under the top bar.
const menuBtn = document.getElementById('menuBtn'), docsNav = document.getElementById('docsNav');
function setMenu(open) {
  if (open) docsNav.style.top = document.querySelector('.topbar').getBoundingClientRect().bottom + 'px'; // below the bar, scrolled or not
  docsNav.classList.toggle('open', open); menuBtn.setAttribute('aria-expanded', String(open));
}
menuBtn.addEventListener('click', () => setMenu(!docsNav.classList.contains('open')));
docsNav.addEventListener('click', e => { if (e.target.closest('a')) setMenu(false); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && docsNav.classList.contains('open')) { setMenu(false); menuBtn.focus(); } });

// Copy buttons: the button's own text is the feedback, and a status region announces it.
const announcer = Object.assign(document.createElement('p'), { className: 'sr-only' });
announcer.setAttribute('role', 'status');
document.body.append(announcer);
const copyTimers = new WeakMap();
document.addEventListener('click', async e => {
  const btn = e.target.closest('.code .copy'); if (!btn) return;
  const text = btn.closest('.code').querySelector('pre').innerText.trim();
  let ok = true;
  try { await navigator.clipboard.writeText(text); } catch { ok = false; }
  clearTimeout(copyTimers.get(btn));
  btn.toggleAttribute('data-copied', ok);
  btn.textContent = ok ? 'Copied' : 'Copy failed';
  announcer.textContent = btn.textContent + (announcer.textContent === btn.textContent ? ' ' : '');
  copyTimers.set(btn, setTimeout(() => { btn.removeAttribute('data-copied'); btn.textContent = 'Copy'; announcer.textContent = ''; }, 1800));
});

// Outline scrollspy. CSS :target-current does the styling where supported; this keeps
// aria-current in step, and falls back to an IntersectionObserver elsewhere.
const tocLinks = [...document.querySelectorAll('.toc li a')];
if (tocLinks.length) {
  const mark = cur => tocLinks.forEach(a => { a.classList.toggle('target-current', a === cur); a.setAttribute('aria-current', String(a === cur)); });
  if (CSS.supports('scroll-target-group: auto')) {
    const sync = () => mark(document.querySelector('.toc a:target-current'));
    sync(); document.addEventListener('scrollend', sync);
  } else {
    const byId = new Map(tocLinks.map(a => [decodeURIComponent(a.hash.slice(1)), a]));
    const spy = new IntersectionObserver(entries => entries.forEach(en => { if (en.isIntersecting) mark(byId.get(en.target.id)); }), { rootMargin: '-10% 0px -75% 0px' });
    byId.forEach((_, id) => { const h = document.getElementById(id); if (h) spy.observe(h); });
  }
}

// Search: on first use, fetch every page in the sidebar and index its sections. No index file to keep.
const input = document.getElementById('searchInput'), panel = document.getElementById('searchResults');
const list = panel.querySelector('ul'), status = document.getElementById('searchStatus');
let sections;
function loadIndex() {
  sections ??= Promise.all([...docsNav.querySelectorAll('a[data-page]')].map(async a => {
    const page = a.textContent.trim(), href = a.getAttribute('href');
    const doc = new DOMParser().parseFromString(await (await fetch(href)).text(), 'text/html');
    const out = [{ href, page, title: page, text: doc.querySelector('.lede')?.textContent ?? '' }];
    doc.querySelectorAll('.prose :is(h2, h3)[id]').forEach(h => {
      let text = '';
      for (let n = h.nextElementSibling; n && !/^H[23]$/.test(n.tagName); n = n.nextElementSibling) text += ' ' + n.textContent;
      out.push({ href: href + '#' + h.id, page, title: h.textContent.trim(), text: text.replace(/\s+/g, ' ').trim() });
    });
    return out;
  })).then(pages => pages.flat());
  return sections;
}
function snippet(text, term) {
  const i = text.toLowerCase().indexOf(term);
  if (i < 0) return text.slice(0, 140);
  const start = Math.max(0, i - 50);
  return (start ? '…' : '') + text.slice(start, start + 160);
}
async function runSearch() {
  const q = input.value.trim().toLowerCase();
  if (!q) { panel.hidden = true; return; }
  panel.hidden = false;
  let all;
  try { all = await loadIndex(); } catch { status.textContent = 'Search needs the site served over http.'; list.replaceChildren(); return; }
  if (q !== input.value.trim().toLowerCase()) return; // a newer keystroke owns the panel
  const terms = q.split(/\s+/);
  const hits = all.map(s => {
    const title = s.title.toLowerCase(), body = s.text.toLowerCase();
    if (!terms.every(t => title.includes(t) || body.includes(t))) return null;
    return { s, score: terms.reduce((n, t) => n + (title.includes(t) ? 10 : 0) + (title.startsWith(t) ? 5 : 0), 0) };
  }).filter(Boolean).sort((a, b) => b.score - a.score).slice(0, 8);
  status.textContent = hits.length ? `${hits.length === 8 ? 'Top 8' : hits.length} result${hits.length === 1 ? '' : 's'}` : 'No results';
  list.replaceChildren(...hits.map(({ s }) => {
    const a = document.createElement('a'); a.href = s.href;
    const t = document.createElement('span'); t.className = 'hit-title'; t.textContent = s.title;
    const p = document.createElement('span'); p.className = 'hit-page'; p.textContent = s.page;
    const x = document.createElement('span'); x.className = 'hit-text'; x.textContent = snippet(s.text, terms[0]);
    a.append(t, p, x);
    const li = document.createElement('li'); li.append(a); return li;
  }));
}
input.addEventListener('input', runSearch);
input.addEventListener('focus', () => { loadIndex().catch(() => {}); if (input.value.trim()) panel.hidden = false; });
const closeSearch = () => { panel.hidden = true; };
document.addEventListener('click', e => { if (!e.target.closest('#search')) closeSearch(); });
document.getElementById('search').addEventListener('keydown', e => {
  const links = [...list.querySelectorAll('a')], i = links.indexOf(document.activeElement);
  if (e.key === 'Escape') { closeSearch(); input.focus(); }
  else if (e.key === 'ArrowDown') { e.preventDefault(); (links[i + 1] ?? links[0])?.focus(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); (i > 0 ? links[i - 1] : input).focus(); }
  else if (e.key === 'Enter' && e.target === input && links[0]) { e.preventDefault(); links[0].click(); }
});
list.addEventListener('click', e => { if (e.target.closest('a')) closeSearch(); });
document.addEventListener('keydown', e => {
  const typing = e.target.closest('input, textarea, select, [contenteditable]');
  if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) { e.preventDefault(); input.focus(); input.select(); }
});
