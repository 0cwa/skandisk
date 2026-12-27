import {readings} from './readings.mjs';
import {htmlLang, makeCatalog, switchCourse} from './course.mjs';
import {previousLessons, validated, validatedPrefs, storage, limitBytes} from './progress.mjs';
import {newProgress, startStudy} from './schedule.mjs';
import {json, loadLocale, selectLanguage} from './locale.mjs';
import {views, progressPage, settingsPage, preview, button, link, fill} from './views.mjs';
import {session} from './practice.mjs';
import {pack, play, register, silence} from './offline.mjs';

const root = document.querySelector('#main');
const query = new URLSearchParams(location.search);
const settingsDraftKey = 'skandisk-practice-pending-settings';
const filter = {term: '', page: 1, focus: 'any', band: ''};
let data, labels, locale, p, db, current, view, candidate, previous;
let offline = 'offlineWait', saved = 'saved', restoring = false;
let settingsPending = false;
let saveTicket = 0, languageTicket = 0, previewTicket = 0;
const route = () => (location.hash.slice(1) || 'today').split('/');
const focus = () => {
  const heading = root.querySelector('h1') || root;
  document.title = heading.textContent + ' · Skandisk';
  heading.tabIndex = -1;
  heading.focus({preventScroll: true});
  window.scrollTo(0, 0);
};

function status() {
  if (restoring) return;
  const u = locale.ui;
  const warning = document.querySelector('#storage');
  const state = document.querySelector('#save-state');
  if (state && state.textContent !== u[saved]) state.textContent = u[saved];
  warning.innerHTML = saved === 'unsaved' || saved === 'transient'
    ? '<div class="bar">' + u[saved] + (db ? button('retry', u.trySave) : '') + button('export', u.download) + '</div>' : '';
}

async function save() {
  if (!db || restoring) return;
  const ticket = ++saveTicket;
  saved = 'saving';
  status();
  try {
    await db.save(p);
    if (ticket === saveTicket) {
      saved = 'saved';
      if (settingsPending) clearSettingsDraft();
    }
  } catch {
    if (ticket === saveTicket) saved = 'unsaved';
  }
  status();
}

function refreshLinks() {
  view = views(data, locale, p);
  syncAddress();
  document.querySelector('#footer').innerHTML = view.footer(offline, saved);
}

function show() {
  if (restoring) return;
  silence();
  current = candidate = null;
  const [kind, id, skill] = route();
  const u = locale.ui;
  refreshLinks();
  document.documentElement.lang = htmlLang(locale.lang);
  document.querySelector('#skip').textContent = u.skip;
  document.querySelector('#header').innerHTML = view.header(kind);
  status();
  const pages = {today: view.today, course: view.path, words: () => view.words(filter),
    progress: () => progressPage(view, p, locale, Date.now()), settings: () => settingsPage(view, p, !!db)};
  const canonical = Object.hasOwn(data.aliases, id) ? data.aliases[id] : id;
  if (Object.hasOwn(pages, kind)) root.innerHTML = pages[kind]();
  else if (kind === 'word' && data.entries.has(canonical)) root.innerHTML = view.word(data.entries.get(canonical));
  else if (kind === 'read' && !id) root.innerHTML = view.library();
  else if (['read', 'go', 'extend', 'train', 'review', 'repair', 'new', 'placement', 'check', 'hear', 'sounds'].includes(kind)) {
    current = session({data, locale, p, root, view, save, focus, kind, id: canonical, skill,
      play: (...args) => play(...args, u)});
  } else root.innerHTML = '<h1>' + u.notFound + '</h1>' + link('today', u.today);
  if (previous && kind === 'settings') document.querySelector('#previous').hidden = false;
  focus();
}

function syncAddress() {
  const url = new URL(location.href);
  url.searchParams.set('lang', locale.lang);
  url.searchParams.set('ortho', p.prefs.spelling);
  if (url.href !== location.href) history.replaceState(null, '', url);
}

// Reload can interrupt IndexedDB before the revision check finishes. Keep
// just the settings absent from the URL for this tab's immediate reload.
function rememberSettings(event) {
  if (event.persisted || restoring || !settingsPending || saved !== 'saving') return;
  const {sound, retention, reviews, fresh} = p.prefs;
  try {
    const {revision, writer} = db;
    sessionStorage.setItem(settingsDraftKey, JSON.stringify({revision, writer, sound, retention, reviews, fresh}));
  } catch { /* Optional when browser storage is restricted. */ }
}

function clearSettingsDraft() {
  settingsPending = false;
  try { sessionStorage.removeItem(settingsDraftKey); } catch { /* Optional. */ }
}

function recoverSettings() {
  try {
    const raw = sessionStorage.getItem(settingsDraftKey);
    if (!raw) return;
    if (performance.getEntriesByType('navigation')[0]?.type !== 'reload') return clearSettingsDraft();
    if (!db) return;
    const {revision, writer, sound, retention, reviews, fresh} = JSON.parse(raw);
    if (!Number.isSafeInteger(revision) || revision < 0) return clearSettingsDraft();
    const prefs = validatedPrefs({...p.prefs, sound, retention, reviews, fresh}, data);
    // Writes are serialized. At most one can have committed before its
    // completion event reached the departing tab.
    const ownCommit = writer && writer === db.openedWriter && db.revision === revision + 1;
    if (revision !== db.revision && !ownCommit) {
      // Remove this stale tab's choices before loading the newer language.
      // A retry after a load error must also respect the newer preferences.
      query.delete('lang');
      query.delete('ortho');
      const url = new URL(location.href);
      url.search = query;
      history.replaceState(null, '', url);
      return clearSettingsDraft();
    }
    p.prefs = prefs;
    // Keep the draft through startup errors until the replay is durable.
    settingsPending = true;
  } catch { clearSettingsDraft(); }
}

function acceptLocale(next) {
  if (locale?.lang !== next.lang && ['risk', 'glossed'].includes(filter.focus)) {
    filter.focus = 'any';
    filter.page = 1;
  }
  locale = next;
  switchCourse(p, locale);
  document.querySelector('meta[name=description]').content = locale.ui.title + ' · ' + locale.ui.pathLead;
  syncAddress();
}

async function preference(input) {
  const key = input.name;
  if (key === 'lang') {
    const ticket = ++languageTicket;
    let next;
    try { next = await loadLocale(input.value, labels, data.lessons); }
    catch {
      if (ticket === languageTicket) failure(locale.ui);
      return;
    }
    if (ticket !== languageTicket) return;
    acceptLocale(next);
    show();
    document.querySelector('#lang')?.focus();
  } else if (key === 'spelling') {
    p.prefs.spelling = input.value;
    // Keep an in-flight language selection visible and editable.
    refreshLinks();
  } else if (key === 'sound') p.prefs.sound = input.checked;
  else if (['retention', 'reviews', 'fresh'].includes(key)) p.prefs[key] = Number(input.value);
  settingsPending = true;
  save();
}

function list(page = 1) {
  filter.page = page;
  const results = document.querySelector('#results');
  results.innerHTML = view.list(filter);
  document.querySelector('#search-status').textContent = results.querySelector('[data-count]')?.textContent || locale.ui.none;
  return results;
}

function download(value) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value)], {type: 'application/json'}));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'skandisk-' + new Date().toISOString().slice(0, 10) + '.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

async function inspect(file) {
  const ticket = ++previewTicket;
  const result = root.querySelector('#restore');
  candidate = null;
  root.querySelector('#preview')?.remove();
  result.replaceChildren();
  if (!file) return;
  try {
    if (file.size > limitBytes) throw new RangeError();
    const text = await file.text();
    if (!result.isConnected || ticket !== previewTicket) return;
    candidate = validated(JSON.parse(text), data);
    result.insertAdjacentHTML('beforebegin', preview(view, candidate));
    root.querySelector('#preview').focus();
  } catch {
    if (ticket === previewTicket) result.textContent = locale.ui.badFile;
  }
}

async function restore() {
  if (!candidate || !db || restoring) return;
  const value = candidate;
  candidate = null;
  languageTicket++;
  // Freeze edits while loading the replacement language as well as during
  // the transaction. Rebuild the requested route even after a Back gesture.
  restoring = true;
  const controls = document.querySelectorAll('#skip, #header, #storage, #preferences, #main button, #backup, #footer');
  for (const control of controls) control.inert = true;
  const result = root.querySelector('#restore');
  result.textContent = locale.ui.saving;
  let next;
  try {
    next = await loadLocale(value.prefs.lang, labels, data.lessons);
    previous = await db.save(value, true);
  } catch { next = null; }
  restoring = false;
  for (const control of controls) control.inert = false;
  if (next) {
    clearSettingsDraft();
    p = db.progress;
    acceptLocale(next);
    saved = 'saved';
  } else if (route()[0] === 'settings') {
    // Keep the preview, live region and keyboard position for a retry.
    candidate = value;
    root.querySelector('#lang').value = locale.lang;
    status();
    result.textContent = locale.ui.restoreFailed;
    root.querySelector('[data-do="restore"]').focus({preventScroll: true});
    result.scrollIntoView({block: 'nearest'});
    return;
  }
  show();
  if (route()[0] === 'settings') root.querySelector('#restore').textContent = locale.ui.restored;
}

async function action(key, target) {
  if (restoring) return;
  if (key === 'export') return download(p);
  if (key === 'retry') return save();
  if (current) return current.action(key, target);
  const u = locale.ui;
  switch (key) {
    case 'enable':
      startStudy(p, root.querySelector('#exposure').value, Date.now());
      save();
      location.hash = 'check';
      break;
    case 'more': list(filter.page + 1).focus(); break;
    case 'prev': list(filter.page - 1).focus(); break;
    case 'import': root.querySelector('#backup').click(); break;
    case 'backup': download(previous); break;
    case 'restore': await restore(); break;
    case 'cancel': await inspect(null); break;
    case 'play':
    case 'slow': {
      const player = target.closest('.player');
      await play(data.entries.get(player.dataset.audio), key === 'slow', player, u);
      break;
    }
    case 'cache':
      await pack(data.entries, (status, count) => {
        const text = root.querySelector('#cache-status');
        const control = root.querySelector('[data-do="cache"]');
        if (!text || !control) return;
        text.textContent = status === 'caching' ? fill(u.caching, {count, total: data.entries.size})
          : status === 'paused' ? '' : u[status];
        control.textContent = status === 'caching' ? u.pause : u.cacheAudio;
        control.disabled = status === 'cacheDone';
      });
      break;
  }
}

function bind() {
  document.querySelector('#skip').onclick = event => { event.preventDefault(); focus(); };
  document.addEventListener('click', event => {
    const target = event.target.closest('button[data-do]');
    if (target && event.detail <= 1) action(target.dataset.do, target);
  });
  document.addEventListener('keydown', event => {
    if (event.repeat && event.key === 'Enter' && event.target.tagName !== 'TEXTAREA') event.preventDefault();
    current?.interact();
  });
  document.addEventListener('visibilitychange', () => {
    current?.interact();
    if (!document.hidden && route()[0] === 'today') show();
  });
  root.addEventListener('input', event => {
    current?.interact();
    const field = event.target;
    if (field.id === 'search') { filter.term = field.value; list(); }
    else if (field.id === 'band' || field.id === 'focus') { filter[field.id] = field.value; list(); }
  });
  root.addEventListener('submit', event => event.preventDefault());
  root.addEventListener('change', event => {
    if (restoring) return;
    const input = event.target;
    if (input.form?.id === 'preferences') preference(input);
    if (input.id === 'backup') { inspect(input.files[0]); input.value = ''; }
  });
  window.addEventListener('hashchange', () => { languageTicket++; show(); });
  window.addEventListener('pagehide', rememberSettings);
  window.addEventListener('pageshow', event => { if (event.persisted) show(); });
}

function failure(u) {
  root.innerHTML = '<section class="panel"><h1>' + u.failure + '</h1><a href="">' + u.reload + '</a></section>';
  root.querySelector('a').onclick = event => { event.preventDefault(); location.reload(); };
  focus();
}

async function start() {
  let guide;
  try { guide = localStorage.getItem('uscan-ui-locale-v1'); } catch { /* Optional. */ }
  let lang = selectLanguage(query.get('lang'), guide, ...navigator.languages);
  document.documentElement.lang = htmlLang(lang);
  try {
    const [dictionary, evidence, lessons, copy, phrases] = await Promise.all([
      json('../data/v2-dictionary.json'), json('./data/evidence.json'), json('../lessons-v2.json'), json('../locales/catalog.json'),
      json('./audio/manifest.json'),
    ]);
    data = makeCatalog(dictionary, evidence, lessons.lessons);
    data.phrases = phrases;
    data.readings = readings;
    labels = copy;
    try {
      db = await storage(data);
      p = db.progress;
    } catch { p = newProgress(); saved = 'transient'; }
    // The optional undo copy must never replace a valid current record.
    if (db) previous = await db.previous().catch(() => undefined);
    const before = {history: p.history.length, ...p.prefs};
    recoverSettings();
    previousLessons(p, data.lessons, key => localStorage.getItem(key));
    if (db?.existing) lang = selectLanguage(query.get('lang'), p.prefs.lang, lang);
    document.documentElement.lang = htmlLang(lang);
    const requestedSpelling = query.get('ortho');
    if (['ae_oe', 'a_o'].includes(requestedSpelling)) p.prefs.spelling = requestedSpelling;
    acceptLocale(await loadLocale(lang, labels, data.lessons));
    bind();
    show();
    // Opening another tab to read a word should not invalidate the first
    // tab's revision. Only write a new preference or imported history here.
    if (!db?.existing || before.history !== p.history.length ||
        Object.keys(p.prefs).some(key => before[key] !== p.prefs[key])) save();
    else if (settingsPending) clearSettingsDraft();
    register(status => {
      if (offline === status) return;
      offline = status;
      document.querySelector('#offline').textContent = locale.ui[status];
    });
  } catch {
    try {
      const {ui} = await import('./locales/ui.' + lang + '.mjs');
      failure(ui);
    } catch { failure({failure: 'Skandisk', reload: '↻ Skandisk'}); }
  }
}
start();
