'use strict';

(function () {
  const PAGE_SIZE = 50;
  const POS_FALLBACK = {
    N: 'Noun', V: 'Verb', A: 'Adjective', ADV: 'Adverb', PREP: 'Preposition',
    CONJ: 'Conjunction', PD: 'Pronoun / determiner', NUM: 'Numeral', INTJ: 'Interjection',
  };
  const AUDIENCE_FALLBACK = {
    en: 'English', da: 'Danish', sv: 'Swedish', no: 'Norwegian',
  };
  const SLOT_FALLBACK = {
    base: 'Base form',
    sg_ind: 'Singular indefinite', sg_def: 'Singular definite',
    pl_ind: 'Plural indefinite', pl_def: 'Plural definite',
    gen_sg_ind: 'Genitive sg. indef.', gen_sg_def: 'Genitive sg. def.',
    gen_pl_ind: 'Genitive pl. indef.', gen_pl_def: 'Genitive pl. def.',
    infinitive: 'Infinitive', present: 'Present', past: 'Past', supine: 'Supine',
    imperative: 'Imperative', present_participle: 'Present participle',
    past_participle: 'Past participle', passive_infinitive: 'Passive infinitive',
    passive_present: 'Passive present',
    common: 'Common singular', neuter: 'Neuter singular', plural: 'Plural',
    definite: 'Definite', comparative: 'Comparative', superlative: 'Superlative',
    subject: 'Subject', object: 'Object',
    possessive_common: 'Possessive (common)', possessive_neuter: 'Possessive (neuter)',
    possessive_plural: 'Possessive (plural)',
  };

  const state = {
    data: null,
    byId: new Map(),
    ortho: 'ae_oe',
    speaker: '',
    query: '',
    pos: '',
    band: '',
    label: '',
    conflictsOnly: false,
    page: 1,
  };

  let localeController = null;
  let activeAudio = null;
  const main = document.getElementById('v2-main');
  const dialog = document.getElementById('v2-dialog');
  const dialogContent = document.getElementById('v2-dialog-content');

  function assetUrl(path, version) {
    const ver = version || document.documentElement?.dataset?.assetVersion || '';
    if (window.UscanLocalization?.assetUrl) return window.UscanLocalization.assetUrl(path, ver);
    if (typeof path !== 'string' || !path || /^(?:https?:|data:|blob:|mailto:|#)/i.test(path)) return path;
    if (!ver) return path;
    const hashIdx = path.indexOf('#');
    const hash = hashIdx >= 0 ? path.slice(hashIdx) : '';
    const base = hashIdx >= 0 ? path.slice(0, hashIdx) : path;
    if (/[?&]v=/.test(base)) return path;
    return `${base}${base.includes('?') ? '&' : '?'}v=${encodeURIComponent(ver)}${hash}`;
  }

  function v2MediaVersion() {
    return (state.data?.source_dictionary_sha256 || '').slice(0, 12)
      || document.documentElement?.dataset?.assetVersion || '';
  }

  function resolveEntry(id) {
    if (!id || !state.data) return null;
    return state.byId.get(id) || state.data.entries.find(row => row.id === id) || null;
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function msg(key, fallback, params = {}) {
    if (localeController && Object.hasOwn(localeController.catalog.locales.en.messages, key)) {
      return localeController.message(key, params);
    }
    return {
      text: String(fallback ?? '').replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g, (_, name) => String(params[name])),
      lang: 'en',
    };
  }

  function t(key, fallback, params = {}) {
    return esc(msg(key, fallback, params).text);
  }

  function num(value) {
    const loc = window.UscanLocalization?.definitions?.[localeController?.locale]?.formatLocale || 'en';
    return Number(value).toLocaleString(loc);
  }

  function posName(pos) {
    return msg('v2dict.pos.' + pos, POS_FALLBACK[pos] || pos).text;
  }

  function slotName(slot) {
    return msg('v2dict.slot.' + slot, SLOT_FALLBACK[slot] || slot.replace(/_/g, ' ')).text;
  }

  function audienceName(code) {
    return msg('v2dict.aud.' + code, AUDIENCE_FALLBACK[code] || code).text;
  }

  function statusLabelText(label) {
    if (!label) return '';
    const key = 'v2dict.label.' + String(label).replace(/:/g, '_');
    const fallbacks = {
      shared: 'shared',
      check: 'check',
      'learn:sv': 'learn (SV)',
      'learn:da': 'learn (DA)',
      'learn:no': 'learn (NO)',
    };
    if (Object.hasOwn(fallbacks, label)) {
      return msg(key, fallbacks[label]).text;
    }
    return label;
  }

  function conflictKindName(kind) {
    if (!kind) return '';
    return msg('v2dict.conflictKind.' + kind, String(kind).replace(/_/g, ' ')).text;
  }

  function conflictSeverityName(sev) {
    const key = sev || 'note';
    return msg('v2dict.conflictSeverity.' + key, key).text;
  }

  function toOrtho(text) {
    if (state.ortho !== 'a_o') return text;
    return String(text ?? '').replace(/æ/g, 'ä').replace(/ø/g, 'ö').replace(/Æ/g, 'Ä').replace(/Ø/g, 'Ö');
  }

  function norm(text) {
    return String(text ?? '')
      .normalize('NFC')
      .toLowerCase()
      .replace(/ä/g, 'æ')
      .replace(/ö/g, 'ø')
      .trim();
  }

  const inflectionCache = new WeakMap();

  function getInflections(entry) {
    let set = inflectionCache.get(entry);
    if (set) return set;
    set = new Set();
    for (const af of entry.af || []) {
      const sl = af.sl;
      if (!sl) continue;
      for (const val of Object.values(sl)) {
        const n = norm(val);
        if (n) set.add(n);
      }
    }
    inflectionCache.set(entry, set);
    return set;
  }

  function displayForm(entry) {
    return state.ortho === 'a_o' ? (entry.o || toOrtho(entry.f)) : entry.f;
  }

  function displayAccepted(af) {
    return state.ortho === 'a_o' ? (af.o || toOrtho(af.f)) : af.f;
  }

  function conflictsForSpeaker(entry, speaker) {
    const list = entry.cf || [];
    if (!speaker) return list;
    return list.filter(c => c.a && Object.hasOwn(c.a, speaker));
  }

  function rankEntry(entry, q) {
    if (!q) return 0;
    if (entry.id.toLowerCase() === q || (entry.al || []).some(a => a.toLowerCase() === q)) return 0;
    const forms = entry.af.map(af => norm(af.f));
    const meaning = norm(entry.m);
    if (forms.includes(q) || meaning === q) return 1;
    if (getInflections(entry).has(q)) return 2;
    const natives = [...(entry.ne.sv || []), ...(entry.ne.da || []), ...(entry.ne.nb || [])].map(norm);
    if (natives.includes(q)) return 3;
    if (forms.some(f => f.startsWith(q)) || meaning.startsWith(q) || natives.some(n => n.startsWith(q))) return 4;
    if (forms.some(f => f.includes(q)) || meaning.includes(q) || natives.some(n => n.includes(q))) return 5;
    if ((entry.cf || []).some(c => norm(c.t).includes(q) || norm(c.nw).includes(q))) return 6;
    return Infinity;
  }

  function filteredEntries() {
    const q = norm(state.query);
    const out = [];
    for (let i = 0; i < state.data.entries.length; i++) {
      const e = state.data.entries[i];
      if (state.pos && e.p !== state.pos) continue;
      if (state.band && String(e.b) !== state.band) continue;
      if (state.label && e.l !== state.label) continue;
      if (state.conflictsOnly) {
        if (conflictsForSpeaker(e, state.speaker).length === 0) continue;
      }
      const r = rankEntry(e, q);
      if (!Number.isFinite(r)) continue;
      out.push({ e, r, i });
    }
    if (q) out.sort((a, b) => a.r - b.r || a.i - b.i);
    return out.map(x => x.e);
  }

  function labelMarkup(label) {
    const txt = esc(statusLabelText(label));
    if (label === 'shared') return `<span class="tag v2-shared">${txt}</span>`;
    return `<span class="tag pending">${txt}</span>`;
  }

  function conflictBadge(entry) {
    const relevant = conflictsForSpeaker(entry, state.speaker);
    if (!relevant.length) return '';
    const text = state.speaker
      ? msg('v2dict.conflictBadgeSpeaker', '{language} trap ({count})', {
          language: audienceName(state.speaker),
          count: num(relevant.length),
        }).text
      : msg('v2dict.conflictBadge', 'Conflict note ({count})', { count: num(relevant.length) }).text;
    return `<br><span class="tag v2-conflict">${esc(text)}</span>`;
  }

  function openEntry(id) {
    const e = resolveEntry(id);
    if (!e) return;
    if (activeAudio) {
      activeAudio.pause();
      activeAudio = null;
    }
    dialog.dataset.entryId = e.id;
    const altOrtho = e.o
      ? (state.ortho === 'a_o'
          ? msg('v2dict.modalAltOrthoAe', 'å æ ø spelling: {form}', { form: e.f }).text
          : msg('v2dict.modalAltOrthoAo', 'å ä ö spelling: {form}', { form: e.o }).text)
      : '';
    const conflicts = e.cf || [];
    const orderedConflicts = state.speaker
      ? [
          ...conflicts.filter(c => c.a && Object.hasOwn(c.a, state.speaker)),
          ...conflicts.filter(c => !c.a || !Object.hasOwn(c.a, state.speaker)),
        ]
      : conflicts;

    const isNonEn = Boolean(localeController?.locale && localeController.locale !== 'en');
    const refBadgeHtml = isNonEn
      ? ` <span class="tag v2-ref-tag">${t('v2dict.englishReferenceBadge', 'English reference')}</span>`
      : '';
    const refNotesHintHtml = isNonEn
      ? `<p class="example-note">${t('v2dict.englishReferenceNotesHint', 'Speaker notes below are English reference text.')}</p>`
      : '';

    const conflictHtml = orderedConflicts.length
      ? `<h3>${t('v2dict.modalConflictsHeading', 'False friends & speaker notes')}${refBadgeHtml}</h3>${refNotesHintHtml}${orderedConflicts.map(c => {
          const matchedSpeaker = state.speaker && c.a && Object.hasOwn(c.a, state.speaker);
          const audienceOrder = state.speaker
            ? [state.speaker, ...Object.keys(c.a || {}).filter(k => k !== state.speaker)]
            : Object.keys(c.a || {});
          const notes = audienceOrder
            .filter(k => c.a && c.a[k])
            .map(k => `<p><strong>${t('v2dict.speakerNoteLabel', '{language} speakers:', { language: audienceName(k) })}</strong> <span lang="en">${esc(c.a[k])}</span></p>`)
            .join('');
          const kindText = esc(conflictKindName(c.k));
          const sevText = esc(conflictSeverityName(c.s));
          const triggerHtml = c.t ? ` · “<span lang="x-skandisk">${esc(toOrtho(c.t))}</span>”` : '';
          return `<div class="v2-conflict-card${matchedSpeaker ? ' v2-conflict-highlight' : ''}"><div class="v2-conflict-meta">${kindText} · ${sevText}${triggerHtml}</div>${notes}</div>`;
        }).join('')}`
      : '';

    const formsHtml = e.af.map((af, idx) => {
      const formText = displayAccepted(af);
      const twin = af.o ? (state.ortho === 'a_o' ? ` (${af.f})` : ` (${af.o})`) : '';
      const morphBadge = af.cl === 'singular_only'
        ? `<span class="tag">${t('v2dict.morph.singularOnly', 'Singular only')}</span>`
        : af.cl === 'non_gradable'
          ? `<span class="tag">${t('v2dict.morph.nonGradable', 'Positive forms only (non-gradable)')}</span>`
          : '';
      const variants = af.sv && af.sv.length
        ? `<p class="example-note">${t('v2dict.modalSpeakerVariants', 'Accepted speaker variants: [{variants}]', { variants: af.sv.join(', ') })}</p>`
        : '';
      const slots = Object.entries(af.sl || {})
        .map(([k, v]) => `<dt>${esc(slotName(k))}</dt><dd lang="x-skandisk">${esc(toOrtho(v))}</dd>`)
        .join('');
      return `<div class="v2-form-card">
        <div class="v2-form-head">
          <strong lang="x-skandisk">${esc(formText)}</strong>
          ${twin ? `<span class="example-note" lang="x-skandisk">${esc(twin)}</span>` : ''}
          <span class="tag">${idx === 0 ? t('v2dict.modalPrimary', 'Primary form') : t('v2dict.modalAlternative', 'Accepted alternative')}</span>
          ${morphBadge}
          <span class="v2-ipa-cell">/${esc(af.ipa)}/</span>
        </div>
        ${variants}
        <dl>${slots}</dl>
      </div>`;
    }).join('');

    function formatWitness(item) {
      if (typeof item === 'string') {
        const corMatch = item.match(/^(.*?) \((COR\.[^)]+)\)$/);
        if (corMatch) {
          const [, word, sid] = corMatch;
          const corMsg = msg('v2dict.witnessCorRef', 'COR lemma reference');
          return `${esc(word)} (<code>${esc(sid)}</code> · <span lang="${esc(corMsg.lang)}">${esc(corMsg.text)}</span>)`;
        }
        return esc(item);
      }
      if (!item || typeof item !== 'object') return '';
      const word = esc(item.w || '');
      const sid = String(item.id || '');
      const meta = [];
      if (sid) meta.push(`<code>${esc(sid)}</code>`);
      if (item.cor || sid.startsWith('COR.')) {
        const corMsg = msg('v2dict.witnessCorRef', 'COR lemma reference');
        meta.push(`<span lang="${esc(corMsg.lang)}">${esc(corMsg.text)}</span>`);
      }
      if (item.pt) {
        const ptMsg = msg('v2dict.witnessPartial', 'partial');
        meta.push(`<span lang="${esc(ptMsg.lang)}">${esc(ptMsg.text)}</span>`);
      }
      if (Array.isArray(item.ex) && item.ex.length) {
        const exText = item.ex.map(x => `<code>${esc(x)}</code>`).join(', ');
        const exMsg = msg('v2dict.witnessUsageExamples', 'usage examples: {ids}', { ids: '__IDS__' });
        meta.push(`<span lang="${esc(exMsg.lang)}">${esc(exMsg.text).replace('__IDS__', exText)}</span>`);
      }
      return meta.length ? `${word} (${meta.join(' · ')})` : word;
    }

    const sourcesHtml = ['sv', 'da', 'nb'].map(lang => {
      const nameKey = { sv: 'source.swedish', da: 'source.danish', nb: 'source.bokmal' }[lang];
      const fallbackName = { sv: 'Swedish', da: 'Danish', nb: 'Norwegian Bokmål' }[lang];
      const dictTag = { sv: 'SALDO', da: 'DanNet / COR', nb: 'UiB' }[lang];
      const vals = ((e.se && e.se[lang]) || (e.ne && e.ne[lang]) || []).map(formatWitness).filter(Boolean);
      return `<dt>${t(nameKey, fallbackName)} (${dictTag})</dt><dd lang="${lang}">${vals.join(', ') || '—'}</dd>`;
    }).join('');

    const audioUrl = assetUrl(`./media/v2/skandisk-v2-${encodeURIComponent(e.id)}.mp3`, v2MediaVersion());
    const listenAria = msg('learner.words.listenTo', 'Listen to {word}', { word: displayForm(e) }).text;
    const aliasesHtml = e.al && e.al.length
      ? `<dt>${t('v2dict.modalAliases', 'Merged alias IDs')}</dt><dd><code>${e.al.map(esc).join(', ')}</code></dd>`
      : '';
    dialogContent.innerHTML = `
      <h2 id="v2-word-title" lang="x-skandisk">${esc(displayForm(e))}</h2>
      <div>
        <span class="tag">${esc(posName(e.p))}</span>
        ${labelMarkup(e.l)}
        <span class="tag">${t('v2dict.modalRankBand', 'Rank #{rank} · Band {band}', { rank: num(e.r), band: num(e.b) })}</span>
        ${altOrtho ? `<span class="tag">${esc(altOrtho)}</span>` : ''}
      </div>
      <h3>${t('learner.words.meaningHeading', 'Meaning')}${refBadgeHtml}</h3>
      <p class="definition" lang="en">${esc(e.m)}</p>
      <h3>${t('v2dict.modalAudioHeading', 'Audio (Piper TTS from v2 IPA)')}</h3>
      <audio controls preload="none" aria-label="${esc(listenAria)}" src="${esc(audioUrl)}"></audio>
      <p class="example-note">${t('v2dict.modalAudioNote', 'Synthetic citation-word audio rendered from /{ipa}/ using Norwegian Piper TTS (not a native recording).', { ipa: e.af[0]?.ipa || '' })}</p>
      ${conflictHtml}
      <h3>${t('v2dict.modalFormsHeading', 'Forms, pronunciation & inflections')}</h3>
      ${formsHtml}
      <h3>${t('v2dict.modalSourcesHeading', 'Source dictionaries')}</h3>
      <dl>${sourcesHtml}<dt>${t('v2dict.modalConceptId', 'Concept ID')}</dt><dd><code>${esc(e.id)}</code></dd>${aliasesHtml}</dl>
      <p class="example-note">${t('v2dict.modalDraftNote', 'Skandisk v2 draft (automated sense choices, rule-derived inflections, Norwegian-anchored clear IPA; not yet validated by native listeners).')}</p>
    `;
    if (!dialog.open) dialog.showModal();
  }

  function renderResults() {
    const matches = filteredEntries();
    const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
    state.page = Math.min(state.page, pages);
    const offset = (state.page - 1) * PAGE_SIZE;
    const shown = matches.slice(offset, offset + PAGE_SIZE);
    const host = document.getElementById('v2-results');

    const rowsHtml = shown.map(e => {
      const alts = e.af.slice(1).map(displayAccepted);
      const altText = alts.length ? `<span class="v2-alt-forms">${t('v2dict.altAlso', 'also: {forms}', { forms: alts.join(', ') })}</span>` : '';
      const ipa = e.af[0] ? `/${e.af[0].ipa}/` : '';
      const sv = (e.ne.sv || []).join(', ');
      const da = (e.ne.da || []).join(', ');
      const nb = (e.ne.nb || []).join(', ');
      const listenAria = msg('learner.words.listenTo', 'Listen to {word}', { word: displayForm(e) }).text;
      return `<tr>
        <td class="rank">${esc(num(e.r))}</td>
        <td>
          <button type="button" class="form-button" lang="x-skandisk" data-v2-word="${esc(e.id)}">${esc(displayForm(e))}</button>
          <button type="button" class="listen-link" data-v2-listen="${esc(e.id)}" aria-label="${esc(listenAria)}">${t('learner.words.listen', 'Listen ◖))')}</button>
          ${altText}
          ${conflictBadge(e)}
        </td>
        <td class="pos pos-col">${esc(posName(e.p))}</td>
        <td lang="en">${esc(e.m)}</td>
        <td class="v2-ipa-cell v2-ipa-col">${esc(ipa)}</td>
        <td class="v2-natives-cell v2-natives-col">
          <span lang="sv"><b>SV</b> ${esc(sv)}</span>
          <span lang="da"><b>DA</b> ${esc(da)}</span>
          <span lang="nb"><b>NO</b> ${esc(nb)}</span>
        </td>
        <td class="status-col">${labelMarkup(e.l)}</td>
      </tr>`;
    }).join('');

    const rangeText = shown.length ? `${num(offset + 1)}–${num(offset + shown.length)}` : '0';
    const orthoNotice = state.ortho === 'a_o'
      ? t('v2dict.orthoNoticeAo', 'Orthography: å ä ö (both letter sets accepted)')
      : t('v2dict.orthoNoticeAe', 'Orthography: å æ ø (both letter sets accepted)');

    host.innerHTML = `
      <div class="result-summary">
        <span>${t('v2dict.showingRange', 'Showing {range} of {total} concepts', { range: rangeText, total: num(matches.length) })}</span>
        <span>${orthoNotice}</span>
      </div>
      ${shown.length ? `
        <div class="table-wrap">
          <table class="word-table">
            <thead>
              <tr>
                <th class="rank" scope="col">${t('v2dict.colRank', 'Rank')}</th>
                <th scope="col">Skandisk</th>
                <th class="pos-col" scope="col">${t('learner.words.type', 'Type')}</th>
                <th scope="col">${t('learner.words.english', 'English')}</th>
                <th class="v2-ipa-col" scope="col">${t('learner.sounds.provisionalIpa', 'IPA')}</th>
                <th class="v2-natives-col" scope="col">${t('v2dict.colNatives', 'SV / DA / NO')}</th>
                <th class="status-col" scope="col">${t('learner.words.coverage', 'Status')}</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
        <div class="pagination">
          <button type="button" id="v2-prev" class="button small secondary"${state.page === 1 ? ' disabled' : ''}>${t('learner.page.previous', '← Previous')}</button>
          <span>${t('learner.page.number', 'Page {count} of {total}', { count: num(state.page), total: num(pages) })}</span>
          <button type="button" id="v2-next" class="button small secondary"${state.page === pages ? ' disabled' : ''}>${t('learner.page.next', 'Next →')}</button>
        </div>
      ` : `<div class="panel empty">${t('v2dict.emptyState', 'No concepts match these filters. Try clearing a filter or searching in Skandisk, English, Swedish, Danish, or Norwegian.')}</div>`}
    `;

    host.querySelectorAll('[data-v2-word]').forEach(btn => {
      btn.addEventListener('click', () => openEntry(btn.dataset.v2Word));
    });
    host.querySelectorAll('[data-v2-listen]').forEach(btn => {
      btn.addEventListener('click', () => {
        if (activeAudio) {
          activeAudio.pause();
          activeAudio = null;
        }
        const audio = new Audio(assetUrl(`./media/v2/skandisk-v2-${encodeURIComponent(btn.dataset.v2Listen)}.mp3`, v2MediaVersion()));
        activeAudio = audio;
        audio.play().catch(() => {});
      });
    });
    document.getElementById('v2-prev')?.addEventListener('click', () => { state.page--; renderResults(); });
    document.getElementById('v2-next')?.addEventListener('click', () => { state.page++; renderResults(); });
  }

  function formatAuditStep(step, formatLocale) {
    const err = Number(step.error_rows).toLocaleString(formatLocale);
    const rows = Number(step.rows).toLocaleString(formatLocale);
    const rate = step.error_rate ?? (step.rows ? step.error_rows / step.rows : 0);
    const pct = new Intl.NumberFormat(formatLocale, {
      style: 'percent',
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }).format(rate).replace(/\u00a0/g, ' ');
    return `${err}/${rows} (${pct})`;
  }

  function sameSampleSequence(audit) {
    if (!audit) return { steps: [], hasSequence: false, text: '' };
    const init = audit.initial_review;
    const hasInitial = Boolean(init && typeof init.error_rows === 'number' && typeof init.rows === 'number');
    let prev = [];
    if (Array.isArray(audit.previous_rechecks)) {
      prev = audit.previous_rechecks.filter(item => item && typeof item.error_rows === 'number' && typeof item.rows === 'number');
    } else if (hasInitial && typeof init.first_recheck_error_rows === 'number') {
      prev = [{
        rows: init.rows,
        error_rows: init.first_recheck_error_rows,
        error_rate: init.rows ? init.first_recheck_error_rows / init.rows : 0,
        passed: false,
      }];
    }
    const hasCurrent = typeof audit.error_rows === 'number' && typeof audit.rows === 'number';
    const current = hasCurrent ? [{
      rows: audit.rows,
      error_rows: audit.error_rows,
      error_rate: audit.error_rate,
      passed: audit.passed,
    }] : [];
    const steps = [...(hasInitial ? [init] : []), ...prev, ...current];
    const formatLocale = window.UscanLocalization?.definitions?.[localeController?.locale]?.formatLocale || 'en';
    return {
      steps,
      hasSequence: steps.length > 1,
      text: steps.map(step => formatAuditStep(step, formatLocale)).join(' → '),
    };
  }

  function renderPage() {
    if (!state.data) return;
    const s = state.data.summary;
    const formatLocale = window.UscanLocalization?.definitions?.[localeController?.locale]?.formatLocale || 'en';
    const pctNum = rate => Number((rate * 100).toFixed(1)).toLocaleString(formatLocale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
    const shared = s.labels.shared || 0;
    const sharedPct = pctNum(shared / s.concepts);
    const auditPct = pctNum(s.audit.error_rate);
    const top100Rate = typeof s.coverage.top_100.concepts === 'number'
      ? s.coverage.top_100.concepts
      : s.coverage.top_100.concepts.rate;
    const top100 = (top100Rate * 100).toFixed(0);
    const totalMorphIpa = (s.morphology?.cells || 0) + (s.ipa?.forms || 0);
    const missingMorphIpa = (s.morphology?.null_cells || 0) + (s.ipa?.null || 0);
    const missingPct = totalMorphIpa
      ? ((missingMorphIpa / totalMorphIpa) * 100).toFixed(missingMorphIpa ? 1 : 0)
      : '0';
    const seq = sameSampleSequence(s.audit);
    const isRecheck = (state.data.audit_details?.recheck ?? /recheck/i.test(s.audit.auditor || '')) || seq.hasSequence;
    const auditLimitPct = Math.round((s.audit.limit || 0.05) * 100);
    const statAuditKey = isRecheck
      ? (seq.hasSequence ? 'v2dict.statAuditWithInitial' : 'v2dict.statAudit')
      : 'v2dict.statAuditFresh';
    const statAuditFallback = isRecheck
      ? (seq.hasSequence
          ? 'Round {round} same-sample recheck · PASS: {sequence}'
          : 'Round {round} same-sample blind recheck ({errors}/{rows} PASS)')
      : 'Round {round} independent blind review ({errors}/{rows} PASS)';
    const statAuditParams = isRecheck && seq.hasSequence
      ? { round: num(s.audit.round), sequence: seq.text }
      : { round: num(s.audit.round), errors: num(s.audit.error_rows), rows: num(s.audit.rows) };
    const draftBodyKey = isRecheck
      ? (seq.hasSequence ? 'v2dict.draftNoticeBodyWithInitial' : 'v2dict.draftNoticeBody')
      : 'v2dict.draftNoticeBodyFresh';
    const draftBodyFallback = isRecheck
      ? (seq.hasSequence
          ? 'Skandisk v2 sense choices are automated drafts (Round {round} same-sample sequence after fixes: {sequence} against a {limit}% limit — all checks used the same sample and measure residual issues in that sample only, not fresh validation). Forms, inflections, IPA, and Piper audio have not yet been validated by native listeners.'
          : 'Skandisk v2 sense choices are automated drafts (cross-checked by Round {round} independent same-sample blind recheck at {errors}/{rows} = {pct}% against a {limit}% limit — residual issues in that same sample only). Forms, inflections, IPA, and Piper audio have not yet been validated by native listeners.')
      : 'Skandisk v2 sense choices are automated drafts (checked by Round {round} independent blind review at {errors}/{rows} = {pct}% against a {limit}% limit). Forms, inflections, IPA, and Piper audio have not yet been validated by native listeners.';
    const draftBodyParams = isRecheck && seq.hasSequence
      ? { round: num(s.audit.round), sequence: seq.text, limit: num(auditLimitPct) }
      : { round: num(s.audit.round), errors: num(s.audit.error_rows), rows: num(s.audit.rows), pct: auditPct, limit: num(auditLimitPct) };
    const mediaVer = v2MediaVersion();
    const posList = [...new Set(state.data.entries.map(e => e.p))].sort();
    const labelList = Object.keys(s.labels).sort();

    const uiLang = msg('v2dict.heading', 'Skandisk v2 Dictionary').lang;
    main.innerHTML = `
      <header class="page-heading">
        <span class="eyebrow" lang="${esc(uiLang)}">${t('v2dict.eyebrow', 'Skandisk v2 release dictionary')}</span>
        <h1 lang="${esc(uiLang)}">${t('v2dict.heading', 'Skandisk v2 Dictionary')}</h1>
        <p class="lead" lang="${esc(uiLang)}">${t('v2dict.intro', 'Search all {count} concepts with full inflection paradigms, Norwegian-anchored clear IPA, Piper audio, equal å æ ø / å ä ö spelling support, and false-friend warnings for English, Danish, Swedish, and Norwegian speakers.', { count: num(s.concepts) })}</p>
      </header>
      <section class="v2-stats" aria-label="${t('v2dict.statsLabel', 'Dictionary summary')}">
        <div><strong>${num(s.concepts)}</strong>${t('v2dict.statConcepts', 'Concepts ({forms} accepted forms)', { forms: num(s.accepted_forms) })}</div>
        <div><strong>${sharedPct}%</strong>${t('v2dict.statShared', 'Shared across SV / DA / NO ({shared})', { shared: num(shared) })}</div>
        <div><strong>${top100}%</strong>${t('v2dict.statTop100', 'Top-100 frequency proxy coverage')}</div>
        <div><strong>${missingPct}%</strong>${t('v2dict.statMissing', 'Missing inflections & IPA')}</div>
        <div><strong>${auditPct}%</strong>${t(statAuditKey, statAuditFallback, statAuditParams)}</div>
        <div><strong>${num(s.conflicts.entries_with_conflicts)}</strong>${t('v2dict.statConflicts', 'Entries with speaker conflict notes')}</div>
      </section>
      <p class="notice"><strong>${t('v2dict.draftNoticeTitle', 'Draft notice:')}</strong> ${t(draftBodyKey, draftBodyFallback, draftBodyParams)}</p>
      <div class="v2-controls-row">
        <div class="field">
          <span>${t('v2dict.letterSetLabel', 'Letter set (both accepted)')}</span>
          <div class="v2-ortho-toggle" role="group" aria-label="${t('v2dict.letterSetLabel', 'Letter set (both accepted)')}">
            <button type="button" id="v2-ortho-ae" aria-pressed="${state.ortho === 'ae_oe'}">å æ ø</button>
            <button type="button" id="v2-ortho-ao" aria-pressed="${state.ortho === 'a_o'}">å ä ö</button>
          </div>
        </div>
        <label class="field">
          ${t('v2dict.speakerLabel', 'Speaker language (conflict notes)')}
          <select id="v2-speaker">
            <option value="">${t('v2dict.speakerAll', 'All languages')}</option>
            <option value="en"${state.speaker === 'en' ? ' selected' : ''}>${t('v2dict.speakerEn', 'English speaker')}</option>
            <option value="da"${state.speaker === 'da' ? ' selected' : ''}>${t('v2dict.speakerDa', 'Danish speaker (Dansk)')}</option>
            <option value="sv"${state.speaker === 'sv' ? ' selected' : ''}>${t('v2dict.speakerSv', 'Swedish speaker (Svenska)')}</option>
            <option value="no"${state.speaker === 'no' ? ' selected' : ''}>${t('v2dict.speakerNo', 'Norwegian speaker (Norsk)')}</option>
          </select>
        </label>
        <label class="v2-checkbox-field">
          <input type="checkbox" id="v2-conflicts-only"${state.conflictsOnly ? ' checked' : ''}>
          ${t('v2dict.conflictsOnly', 'False friends & conflict notes only')}
        </label>
      </div>
      <div class="toolbar">
        <label class="field search-field" for="v2-search">
          ${t('learner.words.find', 'Search')}
          <input id="v2-search" type="search" placeholder="${t('v2dict.searchPlaceholder', 'Skandisk (å æ ø or å ä ö), English, Swedish, Danish, Norwegian, or ID…')}" value="${esc(state.query)}">
        </label>
        <label class="field">
          ${t('learner.words.partOfSpeech', 'Part of speech')}
          <select id="v2-pos">
            <option value="">${t('learner.words.allTypes', 'All types')}</option>
            ${posList.map(p => `<option value="${esc(p)}"${state.pos === p ? ' selected' : ''}>${esc(posName(p))}</option>`).join('')}
          </select>
        </label>
        <label class="field">
          ${t('v2dict.bandLabel', 'Frequency band')}
          <select id="v2-band">
            <option value="">${t('v2dict.bandAll', 'All bands')}</option>
            <option value="1"${state.band === '1' ? ' selected' : ''}>${t('v2dict.band1', 'Band 1 (top 250)')}</option>
            <option value="2"${state.band === '2' ? ' selected' : ''}>${t('v2dict.band2', 'Band 2 (251–750)')}</option>
            <option value="3"${state.band === '3' ? ' selected' : ''}>${t('v2dict.band3', 'Band 3 (751–1,500)')}</option>
            <option value="4"${state.band === '4' ? ' selected' : ''}>${t('v2dict.band4', 'Band 4 (1,501–{max})', { max: num(s.concepts) })}</option>
          </select>
        </label>
        <label class="field">
          ${t('learner.words.coverage', 'Status')}
          <select id="v2-label">
            <option value="">${t('v2dict.statusAll', 'All statuses')}</option>
            ${labelList.map(l => `<option value="${esc(l)}"${state.label === l ? ' selected' : ''}>${esc(statusLabelText(l))}</option>`).join('')}
          </select>
        </label>
      </div>
      <div id="v2-results" aria-live="polite"></div>
      <div class="v2-downloads-bar" aria-label="${t('learner.downloads.heading', 'Study offline with Anki')}">
        <a class="button small" href="${esc(assetUrl('./downloads/v2/skandisk-v2.apkg', mediaVer))}" download>${t('v2dict.dlAnki', 'Download v2 Anki deck (.apkg + audio) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-dictionary.tsv', mediaVer))}" download>${t('v2dict.dlTsv', 'Wordlist (.tsv) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-dictionary.jsonl.gz', mediaVer))}" download>${t('v2dict.dlFull', 'Full release (.jsonl.gz) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-conflicts.json', mediaVer))}" download>${t('v2dict.dlConflicts', 'Speaker conflicts (.json) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-summary.json', mediaVer))}" download>${t('v2dict.dlSummary', 'Build & audit summary (.json) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-audio-manifest.json', mediaVer))}" download>${t('v2dict.dlAudioManifest', 'Audio manifest (.json) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/v2/README.txt', mediaVer))}" download>${t('v2dict.dlNotes', 'Package notes (README.txt) ↓')}</a>
        <a class="button small secondary" href="${esc(assetUrl('./downloads/SOURCE_ATTRIBUTION.md'))}">${t('v2dict.dlAttribution', 'Source attribution (.md)')}</a>
      </div>
    `;

    document.getElementById('v2-ortho-ae').addEventListener('click', () => {
      state.ortho = 'ae_oe';
      localeController?.setPracticeSpelling?.(state.ortho);
      document.getElementById('v2-ortho-ae').setAttribute('aria-pressed', 'true');
      document.getElementById('v2-ortho-ao').setAttribute('aria-pressed', 'false');
      renderResults();
      if (dialog.open) openEntry(dialog.dataset.entryId);
    });
    document.getElementById('v2-ortho-ao').addEventListener('click', () => {
      state.ortho = 'a_o';
      localeController?.setPracticeSpelling?.(state.ortho);
      document.getElementById('v2-ortho-ae').setAttribute('aria-pressed', 'false');
      document.getElementById('v2-ortho-ao').setAttribute('aria-pressed', 'true');
      renderResults();
      if (dialog.open) openEntry(dialog.dataset.entryId);
    });
    document.getElementById('v2-speaker').addEventListener('change', ev => {
      state.speaker = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-conflicts-only').addEventListener('change', ev => {
      state.conflictsOnly = ev.target.checked;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-search').addEventListener('input', ev => {
      state.query = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-pos').addEventListener('change', ev => {
      state.pos = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-band').addEventListener('change', ev => {
      state.band = ev.target.value;
      state.page = 1;
      renderResults();
    });
    document.getElementById('v2-label').addEventListener('change', ev => {
      state.label = ev.target.value;
      state.page = 1;
      renderResults();
    });

    renderResults();
  }

  document.getElementById('v2-close')?.addEventListener('click', () => dialog.close());
  dialog?.addEventListener('click', ev => {
    if (ev.target === dialog) {
      const r = dialog.getBoundingClientRect();
      if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) dialog.close();
    }
  });

  document.addEventListener('uscan:localechange', () => {
    if (state.data) {
      renderPage();
      if (dialog.open && dialog.dataset.entryId) openEntry(dialog.dataset.entryId);
    }
  });

  const localeReady = window.UscanLocalization?.ready()
    .then(ctrl => { localeController = ctrl; })
    .catch(() => null) || Promise.resolve();

  Promise.all([
    localeReady,
    fetch(assetUrl('./data/v2-dictionary.json')).then(res => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    }),
  ])
    .then(([, data]) => {
      state.data = data;
      state.byId = new Map();
      for (const entry of data.entries || []) {
        state.byId.set(entry.id, entry);
        for (const aliasId of entry.al || []) state.byId.set(aliasId, entry);
      }
      for (const [aliasId, canonId] of Object.entries(data.aliases || {})) {
        if (!state.byId.has(aliasId) && state.byId.has(canonId)) {
          state.byId.set(aliasId, state.byId.get(canonId));
        }
      }
      const params = new URLSearchParams(location.search);
      if (params.get('q')) state.query = params.get('q');
      if (params.get('ortho') === 'a_o') state.ortho = 'a_o';
      if (['en', 'da', 'sv', 'no'].includes(params.get('speaker'))) state.speaker = params.get('speaker');
      if (params.get('conflicts') === '1') state.conflictsOnly = true;
      renderPage();
      const hashId = location.hash.startsWith('#c_') ? location.hash.slice(1) : '';
      const initialId = params.get('id') || hashId;
      if (initialId) openEntry(initialId);
    })
    .catch(() => {
      main.innerHTML = `<p class="notice error">${t('v2dict.loadError', 'Could not load the Skandisk v2 dictionary data. Open this site over HTTP or download the v2 wordlist (.tsv) directly.')}</p>`;
    });

  window.addEventListener('hashchange', () => {
    if (state.data && location.hash.startsWith('#c_')) openEntry(location.hash.slice(1));
  });
})();
