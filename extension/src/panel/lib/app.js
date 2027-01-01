/**
 * Roundtable extension — the Quick access view.
 *
 * It shows `/panel`, a small page the local web UI serves for exactly this:
 * five tabs (Chats, New, Personas, Arenas, Settings) built for a sidebar, not
 * the app's full pages squeezed into one. Add a feature there
 * (`src/web/static/js/panel.js`) and the extension needs no update.
 *
 * The server allows the frame only for an extension id in
 * `AGENT_CHAT_EXTENSION_IDS`. The pages' requests are the app's own,
 * same-origin, so none of this uses the bridge or its token.
 */

import { ext, $, say, state } from './state.js';
import { extensionId } from './bridge.js';
import { persistSettings } from './settings.js';

/** The address the frame was last sent to; empty until it has loaded once. */
let current = '';

export function showView(view) {
  const app = view === 'app';
  $('page-view').classList.toggle('hidden', app);
  $('app-view').classList.toggle('hidden', !app);
  for (const [id, on] of [['view-page', !app], ['view-app', app]]) {
    if (on) $(id).setAttribute('aria-current', 'page');
    else $(id).removeAttribute('aria-current');
  }
  state.settings.view = view;
  return persistSettings();
}

/** Why the app can't be framed right now, or '' when it can. A refused frame
 *  is a blank box that says nothing, so ask first and put it in words. */
async function frameProblem() {
  const { bridgeUrl } = state.settings;
  let res;
  try {
    res = await fetch(`${bridgeUrl}/panel`, {
      method: 'HEAD', credentials: 'omit', cache: 'no-store',
    });
  } catch {
    return `No answer from ${bridgeUrl}. Start the Roundtable web UI, then try again.`;
  }
  if (res.status === 404) {
    return 'This Roundtable is older than the extension. Update the repo and restart the web UI.';
  }
  if ((res.headers.get('content-security-policy') || '').includes(location.origin)) return '';
  return 'Roundtable is running but doesn’t allow this extension to show it. Add ' +
    `${extensionId()} to AGENT_CHAT_EXTENSION_IDS in the repo’s .env. If it’s ` +
    'already there, restart the web UI: it is older than this extension.';
}

/**
 * Show Quick access. With a `topic`, open its launch form filled in; without
 * one, keep whatever the frame already has open.
 */
export async function openApp(topic) {
  await showView('app');
  if (!topic && current) return;
  const problem = await frameProblem();
  $('app-problem').classList.toggle('hidden', !problem);
  $('app-frame').classList.toggle('hidden', Boolean(problem));
  say('app-msg', problem, 'warn');
  if (problem) {
    current = '';
    return;
  }
  const url = new URL('/panel', state.settings.bridgeUrl);
  // The sign-in page hides its outer chrome when it is embedded.
  url.searchParams.set('embed', '1');
  if (topic) {
    url.searchParams.set('topic', topic);
    url.searchParams.set('t', Date.now());  // the same page twice still reloads the frame
  }
  current = url.href;
  $('app-frame').src = current;
}

export function openAppInTab() {
  return ext.tabs.create({ url: new URL('/conversations', state.settings.bridgeUrl).href });
}

/** The launch form with the page you're on as the topic. Fills it only. */
export function discussPage() {
  const { title, url } = state.tab;
  const topic = [title, url].filter(Boolean).join(' — ');
  return openApp(topic);
}
