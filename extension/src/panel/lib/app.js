/**
 * Roundtable extension — the whole app, inside the panel.
 *
 * The App view is a frame on the local web UI, not a second copy of it: the
 * transcripts, the launch form, personas, arenas and settings are the server's
 * own pages, and the app's own nav rail (icons only at this width) moves
 * between them. A page added to the web UI is in the extension the same day.
 *
 * The server allows the frame only for an extension id in
 * `AGENT_CHAT_EXTENSION_IDS`. The pages' requests are the app's own,
 * same-origin, so none of this uses the bridge or its token.
 */

import { ext, $, say, state } from './state.js';
import { extensionId } from './bridge.js';
import { persistSettings } from './settings.js';

/** The last address sent to the frame, for "Open in a tab". */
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
    res = await fetch(`${bridgeUrl}/extension`, {
      method: 'HEAD', credentials: 'omit', cache: 'no-store',
    });
  } catch {
    return `No answer from ${bridgeUrl}. Start the Roundtable web UI, then try again.`;
  }
  if ((res.headers.get('content-security-policy') || '').includes(location.origin)) return '';
  return 'Roundtable is running but doesn’t allow this extension to show it. Add ' +
    `${extensionId()} to AGENT_CHAT_EXTENSION_IDS in the repo’s .env. If it’s ` +
    'already there, restart the web UI: it is older than this extension.';
}

/**
 * Show the app. With a `path`, go to that page; without one, keep whatever
 * the frame already has open.
 */
export async function openApp(path) {
  await showView('app');
  if (!path && current) return;
  const problem = await frameProblem();
  $('app-problem').classList.toggle('hidden', !problem);
  $('app-frame').classList.toggle('hidden', Boolean(problem));
  say('app-msg', problem, 'warn');
  if (problem) {
    current = '';
    return;
  }
  const url = new URL(path || '/conversations', state.settings.bridgeUrl);
  current = url.href;
  // The app hides its source bar and theme switch when it is embedded.
  url.searchParams.set('embed', '1');
  $('app-frame').src = url.href;
}

export function openAppInTab() {
  return ext.tabs.create({ url: current || state.settings.bridgeUrl });
}

/** /orchestrate with the page you're on as the topic. Fills the form only. */
export function discussPage() {
  const { title, url } = state.tab;
  const topic = [title, url].filter(Boolean).join(' — ');
  return openApp(`/orchestrate?topic=${encodeURIComponent(topic)}`);
}
