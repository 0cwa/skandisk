'use strict';

// UI translations never modify the language inventory or its evidence. Catalog
// source hashes are verified independently by the packaging/test workflow.
(function (root) {
  const SCHEMA = 'uscan_site_localization_v1';
  const STORAGE_KEY = 'uscan-ui-locale-v1';
  const DEFINITIONS = Object.freeze({
    en: Object.freeze({label: 'English', htmlLang: 'en', formatLocale: 'en'}),
    sv: Object.freeze({label: 'Svenska', htmlLang: 'sv', formatLocale: 'sv'}),
    da: Object.freeze({label: 'Dansk', htmlLang: 'da', formatLocale: 'da'}),
    nb: Object.freeze({label: 'Norsk (bokmål)', htmlLang: 'nb', formatLocale: 'nb'}),
    project: Object.freeze({label: 'Skandisk', htmlLang: 'x-skandisk', formatLocale: 'en'}),
  });
  const LOCALES = Object.freeze(Object.keys(DEFINITIONS));
  const PLACEHOLDER = /\{([A-Za-z][A-Za-z0-9_]*)\}/g;
  let startup;

  function requireValue(condition, message) {
    if (!condition) throw new Error('Invalid localization catalog: ' + message);
  }

  function placeholders(text) {
    return [...new Set([...String(text).matchAll(PLACEHOLDER)].map(match => match[1]))].sort();
  }

  function normalizeLocale(value) {
    if (typeof value !== 'string') return null;
    const tag = value.trim().toLowerCase();
    if (tag === 'project' || tag === 'x-skandisk') return 'project';
    if (!/^[a-z]{2}(?:-[a-z0-9]{2,8})*$/.test(tag)) return null;
    const base = tag.split('-')[0];
    if (base === 'no') return 'nb'; // UI alias only; the translator rejects no.
    return ['en', 'sv', 'da', 'nb'].includes(base) ? base : null;
  }

  function resolveLocale({urlLocale = null, storedLocale = null, browserLanguages = []} = {}) {
    if (urlLocale !== null) {
      const locale = normalizeLocale(urlLocale);
      return locale ? {locale, reason: 'url', invalidUrl: false}
        : {locale: 'en', reason: 'invalid_url', invalidUrl: true};
    }
    const saved = normalizeLocale(storedLocale);
    if (saved) return {locale: saved, reason: 'preference', invalidUrl: false};
    for (const language of Array.isArray(browserLanguages) ? browserLanguages : []) {
      const locale = normalizeLocale(language);
      if (locale && locale !== 'project') return {locale, reason: 'browser', invalidUrl: false};
    }
    return {locale: 'en', reason: 'default', invalidUrl: false};
  }

  function validateCatalog(catalog) {
    requireValue(catalog && catalog.schema === SCHEMA, 'unsupported schema');
    requireValue(catalog.source_locale === 'en', 'source locale must be en');
    requireValue(catalog.locales && typeof catalog.locales === 'object', 'locales missing');
    requireValue(Object.keys(catalog.locales).sort().join('|') === [...LOCALES].sort().join('|'), 'locale inventory changed');
    requireValue(catalog.scope?.full_site_content === false && catalog.scope?.legacy_content_locale === 'en', 'content scope missing');
    const source = catalog.locales.en.messages;
    requireValue(source && typeof source === 'object' && !Array.isArray(source) && Object.keys(source).length > 0, 'source messages missing');
    for (const [key, entry] of Object.entries(source)) {
      requireValue(/^[a-z][a-zA-Z0-9_.]*$/.test(key), 'invalid message key');
      requireValue(entry && typeof entry.text === 'string' && entry.text.trim(), 'empty source message: ' + key);
      requireValue(/^[a-f0-9]{64}$/.test(entry.source_sha256), 'invalid source hash: ' + key);
      requireValue(entry.status === 'source' && entry.evidence_class === 'model_proposed', 'source evidence status: ' + key);
    }
    for (const locale of LOCALES) {
      const definition = catalog.locales[locale];
      const messages = definition?.messages;
      requireValue(definition?.html_lang === DEFINITIONS[locale].htmlLang, 'language tag mismatch: ' + locale);
      requireValue(messages && typeof messages === 'object' && !Array.isArray(messages), 'messages missing: ' + locale);
      for (const [key, entry] of Object.entries(messages)) {
        requireValue(Object.hasOwn(source, key), 'unknown message key: ' + key);
        requireValue(entry && typeof entry.text === 'string' && entry.text.trim(), 'empty message: ' + locale + '/' + key);
        requireValue(entry.source_sha256 === source[key].source_sha256, 'stale source hash: ' + locale + '/' + key);
        requireValue(entry.evidence_class === 'model_proposed', 'unsupported evidence class: ' + locale + '/' + key);
        requireValue(entry.status === (locale === 'en' ? 'source' : 'draft'), 'unsupported status: ' + locale + '/' + key);
        requireValue(JSON.stringify(placeholders(entry.text)) === JSON.stringify(placeholders(source[key].text)), 'placeholder mismatch: ' + locale + '/' + key);
      }
    }
    return catalog;
  }

  function coverage(catalog, requestedLocale) {
    const locale = normalizeLocale(requestedLocale) || 'en';
    const keys = Object.keys(catalog.locales.en.messages).sort();
    const messages = catalog.locales[locale].messages;
    const missing = keys.filter(key => !Object.hasOwn(messages, key));
    return Object.freeze({locale, total: keys.length, available: keys.length - missing.length,
      fallback: missing.length, missing, fullSiteContent: false, legacyContentLocale: 'en'});
  }

  function message(catalog, requestedLocale, key, params = {}) {
    const locale = normalizeLocale(requestedLocale) || 'en';
    if (!Object.hasOwn(catalog.locales.en.messages, key)) throw new Error('Unknown localization message: ' + key);
    const source = catalog.locales.en.messages[key];
    const own = catalog.locales[locale].messages[key];
    const entry = own || source;
    const needed = placeholders(source.text);
    if (Object.keys(params).sort().join('|') !== needed.join('|')) {
      throw new Error('Message parameters do not match: ' + key);
    }
    const actualLocale = own ? locale : 'en';
    return Object.freeze({
      text: entry.text.replace(PLACEHOLDER, (_, name) => String(params[name])),
      locale: actualLocale, lang: DEFINITIONS[actualLocale].htmlLang,
      fallback: !own, status: entry.status, evidenceClass: entry.evidence_class,
      sourceSha256: entry.source_sha256,
    });
  }

  function withLocale(value, requestedLocale, base = 'https://example.invalid/') {
    const locale = normalizeLocale(requestedLocale);
    if (!locale) throw new Error('Unsupported interface locale');
    const url = new URL(value, base);
    url.searchParams.set('lang', locale);
    return url.href;
  }

  function assetUrl(path, version) {
    if (typeof path !== 'string' || !path) return path;
    if (/^(?:https?:|data:|blob:|mailto:|#)/i.test(path)) return path;
    const v = version || (typeof document !== 'undefined' ? document.documentElement?.dataset?.assetVersion : '') || '';
    if (!v) return path;
    const hashIdx = path.indexOf('#');
    const hash = hashIdx >= 0 ? path.slice(hashIdx) : '';
    const base = hashIdx >= 0 ? path.slice(0, hashIdx) : path;
    if (/[?&]v=/.test(base)) return path;
    const sep = base.includes('?') ? '&' : '?';
    return `${base}${sep}v=${encodeURIComponent(v)}${hash}`;
  }

  function readShareRoute(value, routes = '') {
    const [page] = new URL(value).pathname.split('/').pop().split('.');
    return routes.split(' ').find(route => route.replace('/', '-') === page) || '';
  }

  function shareAddress(url, page, locale, route = '') {
    const directory = url.pathname.slice(0, url.pathname.lastIndexOf('/') + 1);
    const suffix = locale === 'en' ? '' : '.' + locale;
    const filename = page === 'index' && !route && !suffix ? '' : (route.replace('/', '-') || page) + suffix + '.html';
    url.pathname = directory + filename;
    return url.href;
  }

  function setText(element, translation) {
    if (!element) return;
    if (element.textContent !== translation.text) element.textContent = translation.text;
    element.lang = translation.lang;
    element.dataset.translationStatus = translation.status;
    element.dataset.translationFallback = String(translation.fallback);
  }

  function createController(catalog, environment) {
    validateCatalog(catalog);
    const {document, location, history, navigator} = environment;
    const {sharePage, shareRoutes} = document.documentElement.dataset;
    const explicitLocale = () => {
      const url = new URL(location.href);
      if (url.searchParams.has('lang')) return url.searchParams.get('lang');
      if (!sharePage) return null;
      const match = url.pathname.match(/\.([a-z]+)\.html$/);
      return match ? normalizeLocale(match[1]) : readShareRoute(url.href, shareRoutes) ? 'en' : null;
    };
    let stored = null;
    try { stored = environment.localStorage?.getItem(STORAGE_KEY); } catch { /* optional */ }
    let selection = resolveLocale({urlLocale: explicitLocale(),
      storedLocale: stored, browserLanguages: navigator?.languages || []});
    let locale = selection.locale;
    let practiceSpelling = new URL(location.href).searchParams.get('ortho');
    const translate = (key, params) => message(catalog, locale, key, params);
    let controller;

    function practiceAddress(href) {
      const url = new URL(href);
      if (['ae_oe', 'a_o'].includes(practiceSpelling)) url.searchParams.set('ortho', practiceSpelling);
      return url.href;
    }

    function setPracticeSpelling(value) {
      practiceSpelling = value;
      document.querySelectorAll('[data-locale-href="./practice/"]').forEach(link => {
        link.href = practiceAddress(link.href);
      });
    }

    function apply(scope = document) {
      scope.querySelectorAll('[data-i18n]').forEach(element => setText(element, translate(element.dataset.i18n)));
      for (const attribute of ['aria-label', 'placeholder', 'title']) {
        scope.querySelectorAll('[data-i18n-' + attribute + ']').forEach(element => {
          element.setAttribute(attribute, translate(element.getAttribute('data-i18n-' + attribute)).text);
        });
      }
      document.documentElement.lang = DEFINITIONS[locale].htmlLang;
      const titleKey = document.documentElement.dataset.i18nTitle;
      if (titleKey) document.title = translate(titleKey).text;
      scope.querySelectorAll('[data-locale-href]').forEach(link => {
        const href = withLocale(link.dataset.localeHref, locale, document.baseURI);
        const rawPath = link.dataset.localeHref.split(/[?#]/)[0];
        if (rawPath === './practice/') { link.href = practiceAddress(href); return; }
        const page = rawPath === './translation.html' ? 'translation' : rawPath === './dictionary.html' ? 'dictionary' : 'index';
        link.href = sharePage ? shareAddress(new URL(href), page, locale) : href;
      });
      scope.querySelectorAll('[data-legacy-fallback]').forEach(element => setText(element, translate('locale.legacyFallback')));
      scope.querySelectorAll('[data-locale-warning]').forEach(element => {
        element.hidden = !selection.invalidUrl;
        if (selection.invalidUrl) setText(element, translate('locale.invalid'));
      });
      scope.querySelectorAll('[data-locale-selector]').forEach(select => { select.value = locale; });
    }

    function syncShareRoute(route = '') {
      if (!sharePage || selection.invalidUrl) return;
      const url = new URL(location.href);
      const supportedRoute = (shareRoutes || '').split(' ').includes(route) ? route : '';
      if (supportedRoute && !url.hash) url.hash = supportedRoute;
      const address = shareAddress(url, sharePage, locale, supportedRoute);
      if (address !== location.href) {
        try { history.replaceState(history.state, '', address); } catch { /* optional in file previews */ }
      }
    }

    function setLocale(value, {persist = true, updateUrl = true} = {}) {
      const normalized = normalizeLocale(value);
      locale = normalized || 'en';
      selection = {locale, reason: normalized ? 'selection' : 'invalid_url', invalidUrl: !normalized};
      if (persist) {
        try { environment.localStorage?.setItem(STORAGE_KEY, locale); } catch { /* optional */ }
      }
      if (updateUrl) {
        try { history.replaceState(history.state, '', withLocale(location.href, locale)); } catch { /* file/preview URL may not support history */ }
        syncShareRoute(sharePage === 'index' ? readShareRoute(location.href, shareRoutes) : '');
      }
      apply();
      document.dispatchEvent(new environment.CustomEvent('uscan:localechange', {detail: {locale}}));
      return locale;
    }

    const selectors = [...document.querySelectorAll('[data-locale-selector]')];
    selectors.forEach(select => {
      select.replaceChildren();
      for (const id of LOCALES) {
        const option = document.createElement('option');
        option.value = id;
        option.textContent = DEFINITIONS[id].label;
        option.lang = DEFINITIONS[id].htmlLang;
        select.append(option);
      }
      select.addEventListener('change', () => setLocale(select.value));
    });
    environment.addEventListener?.('popstate', () => {
      const explicit = explicitLocale();
      if (explicit !== locale) setLocale(explicit ?? 'en', {persist: false, updateUrl: false});
    });
    controller = Object.freeze({catalog, get locale() { return locale; }, message: translate,
      setLocale, apply, syncShareRoute, setPracticeSpelling, coverage: () => coverage(catalog, locale), setText});
    apply();
    if (sharePage === 'translation' || sharePage === 'dictionary') syncShareRoute();
    document.querySelectorAll('[data-localization-status]').forEach(element => { element.hidden = true; });
    return controller;
  }

  async function init({catalogPath = './locales/catalog.json', environment = root} = {}) {
    if (startup) return startup;
    startup = (async () => {
      const docVersion = environment?.document?.documentElement?.dataset?.assetVersion;
      const response = await environment.fetch(assetUrl(catalogPath, docVersion));
      if (!response.ok) throw new Error('Localization catalog could not be loaded');
      const catalog = await response.json();
      return createController(catalog, environment);
    })();
    return startup;
  }

  const api = Object.freeze({SCHEMA, STORAGE_KEY, definitions: DEFINITIONS, locales: LOCALES,
    assetUrl, normalizeLocale, resolveLocale, placeholders, validateCatalog, coverage, message, withLocale, readShareRoute,
    setText, createController, init, ready: init});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else {
    root.UscanLocalization = api;
    const start = () => init().catch(() => {
      // Default English HTML remains usable when a catalog request fails.
      root.document.documentElement.lang = 'en';
      root.document.querySelectorAll('[data-localization-status]').forEach(element => {
        element.textContent = 'Could not load interface translations — showing English.';
        element.lang = 'en';
        element.hidden = false;
      });
      root.document.querySelectorAll('[data-locale-selector]').forEach(element => { element.disabled = true; });
    });
    if (root.document.readyState === 'loading') root.document.addEventListener('DOMContentLoaded', start, {once: true});
    else start();
  }
})(globalThis);
