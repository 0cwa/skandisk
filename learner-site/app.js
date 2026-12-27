'use strict';

const main = document.querySelector('main');
const dialog = document.querySelector('#word-dialog');
const state = { curriculum: null, v2Dict: null, v2Pronunciation: null, v2Ortho: 'ae_oe', lessons: [], pronunciation: [], lessonPronunciationByExample: new Map(), errors: [], page: 1, search: '', pos: '', status: '', stream: '', completed: [], learned: [], quizAnswers: {}, lessonSearch: '', pronunciationSearch: '', pronunciationCategory: '', pronunciationPage: 1, pronunciationMeta: {}, lessonMeta: {}, pronunciationById: new Map(), articulationGuide: null };
const PAGE_SIZE = 35;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const assetUrl = (path, version) => {
  const ver = version || document.documentElement?.dataset?.assetVersion || '';
  return window.UscanLocalization?.assetUrl ? window.UscanLocalization.assetUrl(path, ver) : path;
};
const v2MediaVersion = () => (state.v2Dict?.source_dictionary_sha256 || '').slice(0, 12) || document.documentElement?.dataset?.assetVersion || '';
const resolveV2Entry = id => {
  if (!state.v2Dict?.entries || !id) return null;
  const resolvedId = state.v2Dict.aliases?.[id] || id;
  return state.v2Dict.entries.find(e => e.id === resolvedId) || null;
};
let learnerLocale;
let learnerReady = false;
let wordVoiceClips = {};
let sourceFormComparisons = [];
let phraseVoiceClips = {};
const lessonTranslations = new Map();
const v2PronunciationTranslations = new Map();

function interfaceMessage(key, fallback, params = {}) {
  const catalogKey = 'learner.' + key;
  if (Object.hasOwn(learnerLocale?.catalog.locales.en.messages || {}, catalogKey)) {
    return learnerLocale.message(catalogKey, params);
  }
  return {
    text: String(fallback ?? '').replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g, (_, name) => String(params[name])),
    lang: 'en',
  };
}

function interfaceText(key, fallback, params) {
  return esc(interfaceMessage(key, fallback, params).text);
}

function sameSampleSequence(audit, formatLocale) {
  if (!audit) return {steps: [], hasSequence: false, text: ''};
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
  const loc = formatLocale || window.UscanLocalization?.definitions?.[learnerLocale?.locale]?.formatLocale || 'en';
  const formatStep = step => {
    const err = Number(step.error_rows).toLocaleString(loc);
    const rows = Number(step.rows).toLocaleString(loc);
    const rate = step.error_rate ?? (step.rows ? step.error_rows / step.rows : 0);
    const pct = new Intl.NumberFormat(loc, {
      style: 'percent',
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }).format(rate).replace(/\u00a0/g, ' ');
    return `${err}/${rows} (${pct})`;
  };
  return {
    steps,
    hasSequence: steps.length > 1,
    text: steps.map(formatStep).join(' → '),
  };
}

function dictionaryAuditParams() {
  const summary = state.v2Dict?.summary;
  if (!summary) return {recheck: true, hasSequence: false, sequence: '', round: '–', errors: '–', rows: '–', sharedPct: '–', auditPct: '–', concepts: '–'};
  const {audit} = summary;
  const seq = sameSampleSequence(audit);
  const recheck = (state.v2Dict?.audit_details?.recheck ?? /recheck/i.test(audit.auditor || '')) || seq.hasSequence;
  const formatLocale = window.UscanLocalization?.definitions?.[learnerLocale?.locale]?.formatLocale || 'en';
  const formatPct = rate => Number((100 * rate).toFixed(1)).toLocaleString(formatLocale, {minimumFractionDigits: 1, maximumFractionDigits: 1});
  return {
    recheck,
    hasSequence: seq.hasSequence,
    sequence: seq.text,
    round: interfaceNumber(audit.round),
    errors: interfaceNumber(audit.error_rows),
    rows: interfaceNumber(audit.rows),
    sharedPct: formatPct(summary.labels.shared / summary.concepts),
    auditPct: formatPct(audit.error_rate),
    concepts: interfaceNumber(summary.concepts),
  };
}

function interfaceCopy(key, fallback, params) {
  const message = interfaceMessage(key, fallback, params);
  return `<span lang="${message.lang}">${esc(message.text)}</span>`;
}

function interfaceNumber(value) {
  const locale = window.UscanLocalization?.definitions[learnerLocale?.locale]?.formatLocale || 'en';
  return Number(value).toLocaleString(locale);
}

function localizedLesson(lesson) {
  const locale = learnerLocale?.locale;
  const copy = lessonTranslations.get(locale)?.[lesson.id];
  if (state.lessonMeta.edition === 'machine-recommended-0.2' || state.lessonMeta.edition === 'skandisk-v2') {
    const rule = value => window.UscanEditionContract?.lessonRule?.(state.lessonMeta.edition, lesson.id, value) ?? value;
    const bundle = lessonTranslations.get(locale);
    const boundCopy = bundle?.edition === state.lessonMeta.edition
      ? bundle.lessons?.[lesson.id] : null;
    if (!boundCopy || !Array.isArray(boundCopy.rules) || boundCopy.rules.length !== lesson.rules.length
        || !Array.isArray(boundCopy.examples) || boundCopy.examples.length !== lesson.examples.length) {
      return {...lesson, rules: lesson.rules.map(rule), lang: 'en'};
    }
    const htmlLang = window.UscanLocalization.definitions[locale].htmlLang;
    const quiz = boundCopy.quiz && Array.isArray(boundCopy.quiz.options)
        && boundCopy.quiz.options.length === lesson.quiz.options.length
      ? {...boundCopy.quiz, answer: lesson.quiz.answer} : null;
    return {
      ...lesson,
      lang: htmlLang,
      localeCopy: {
        htmlLang,
        title: boundCopy.title !== null,
        summary: boundCopy.summary !== null,
        rules: boundCopy.rules.map(value => value !== null),
        examples: boundCopy.examples.map(example => ({
          translation: example.translation !== null,
          note: example.note !== null,
          evidence_label: example.evidence_label != null,
        })),
        quiz: Boolean(quiz),
        quizOptions: quiz ? quiz.options.map(() => true) : [],
      },
      title: boundCopy.title ?? lesson.title,
      summary: boundCopy.summary ?? lesson.summary,
      rules: lesson.rules.map((value, index) => rule(boundCopy.rules[index] ?? value)),
      examples: lesson.examples.map((example, index) => ({
        ...example,
        translation: boundCopy.examples[index].translation ?? example.translation,
        note: boundCopy.examples[index].note ?? example.note,
        evidence_label: boundCopy.examples[index].evidence_label ?? example.evidence_label,
      })),
      quiz: quiz || lesson.quiz,
    };
  }
  if (!copy || typeof copy.title !== 'string' || typeof copy.summary !== 'string'
      || !Array.isArray(copy.rules) || copy.rules.length !== lesson.rules.length
      || !Array.isArray(copy.examples) || copy.examples.length !== lesson.examples.length
      || !Array.isArray(copy.quiz?.options) || copy.quiz.options.length !== lesson.quiz.options.length) {
    return {...lesson, lang: 'en'};
  }
  return {
    ...lesson,
    lang: window.UscanLocalization.definitions[locale].htmlLang,
    title: copy.title,
    summary: copy.summary,
    rules: copy.rules,
    examples: lesson.examples.map((example, index) => ({
      ...example,
      displayForm: copy.examples[index]?.displayForm,
      translation: copy.examples[index]?.translation ?? example.translation,
      note: copy.examples[index]?.note ?? example.note,
    })),
    quiz: {...copy.quiz, answer: lesson.quiz.answer},
  };
}

function localizedV2Pronunciation() {
  const base = state.v2Pronunciation;
  if (!base) return null;
  const locale = learnerLocale?.locale;
  const bundle = v2PronunciationTranslations.get(locale);
  const htmlLang = bundle && window.UscanLocalization?.definitions?.[locale]?.htmlLang
    ? window.UscanLocalization.definitions[locale].htmlLang : 'en';
  if (!bundle) return {...base, lang: 'en'};
  return {
    ...base,
    lang: htmlLang,
    claim_boundary: bundle.claim_boundary || base.claim_boundary,
    rules: base.rules.map(r => {
      const tr = bundle.rules?.[r.id];
      return tr ? {...r, title: tr.title || r.title, rule: tr.rule || r.rule} : r;
    }),
    categories: base.categories.map(c => {
      const tr = bundle.categories?.[c.ipa];
      return tr ? {
        ...c,
        plain_name: tr.plain_name || c.plain_name,
        how_to_make: tr.how_to_make || c.how_to_make,
        common_confusion: tr.common_confusion || c.common_confusion,
      } : c;
    }),
  };
}

async function refreshLearnerLocale({focus = false} = {}) {
  if (!learnerReady) return;
  const locale = learnerLocale?.locale;
  if (['sv', 'da', 'nb', 'project'].includes(locale)) {
    const loads = [];
    if (state.lessonMeta.edition === 'skandisk-v2'
        || state.lessonMeta.edition === 'historical-v1.0-experimental-teaching'
        || state.lessonMeta.edition === 'machine-recommended-0.2' || successorEdition()) {
      if (!lessonTranslations.has(locale)) {
        const path = state.lessonMeta.edition === 'skandisk-v2'
          ? `./locales/lessons/skandisk-v2/${locale}.json`
          : state.lessonMeta.edition === 'machine-recommended-0.2'
          ? `./locales/lessons/machine-recommended-0.2/${locale}.json`
          : `./locales/lessons/${locale}.json`;
        loads.push(loadJson(assetUrl(path)).catch(() => null).then(data => lessonTranslations.set(locale, data)));
      }
    }
    if (state.v2Pronunciation && !v2PronunciationTranslations.has(locale)) {
      loads.push(loadJson(assetUrl(`./locales/v2-pronunciation/${locale}.json`)).catch(() => null)
        .then(data => v2PronunciationTranslations.set(locale, data)));
    }
    if (loads.length) await Promise.all(loads);
    if (learnerLocale.locale !== locale) return;
  }
  route({focus});
}
const textValue = value => Array.isArray(value) ? value.join('; ') : value && typeof value === 'object' ? JSON.stringify(value) : String(value ?? '');
const norm = value => textValue(value).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase();
const entries = () => state.curriculum?.entries || [];
const hasEnglishText = entry => Boolean(entry.english_gloss || entry.english_definition);
const unresolved = entry => entry.text_preview_eligible === false || /unresolved/i.test(entry.english_status || '');
const previewMetadata = () => state.curriculum?.preview_metadata || {};
const isExpandedPreview = () => Boolean(previewMetadata().preview_id && previewMetadata().preview_id === state.curriculum?.preview_id);
const frequencyPreview = () => state.curriculum?.frequency_intent_preview || null;
const previewStats = () => {
  const frequency = frequencyPreview();
  const meta = previewMetadata(), counts = state.curriculum?.counts || {}, readiness = state.curriculum?.successor_readiness || {};
  if (frequency) return {retained: 0, added: Number(frequency.new_entries) || 0,
    updated: Number(frequency.compatible_updates) || 0,
    packageNotes: Number(frequency.package_cards) || 0,
    recommendationRows: Number(frequency.package_cards) || 0, examples: 0, citationTargets: 0};
  const retained = (meta.retained_candidate_ids || []).length;
  const added = (meta.accepted_candidate_ids || []).length;
  const updated = (meta.updated_compatible_candidate_ids || []).length;
  return {retained, added, updated,
    packageNotes: retained + added + updated,
    recommendationRows: Number(counts.successor_recommendations) || retained + added + updated,
    examples: Number(readiness.examples_supplied) || 0,
    citationTargets: Number(readiness.pronunciation_targets_selected) || 0};
};
const isSuccessorAddition = entry => entry.inventory_origin === 'successor-recommended-meanings-0.1' ||
  previewMetadata().accepted_candidate_ids?.includes(entry.candidate_id) ||
  previewMetadata().updated_compatible_candidate_ids?.includes(entry.candidate_id);
const isPreviewRecord = entry => window.UscanPreviewCatalog?.isPreviewRecord(state.curriculum, entry) || isSuccessorAddition(entry);
const translated = entry => hasEnglishText(entry) && !unresolved(entry);
const validLessonId = id => ({'first-sentences':'simple-clauses','articles-and-nouns':'nouns','word-order':'verb-second','verbs-and-time':'verbs-time'}[id] || id);
const studyCount = () => entries().filter(translated).length;
let progressKey = 'uscan-historical-v1-learning-v1';
let progressMigrationComplete = false;
let storageAvailable = true;
const successorEdition = () => window.UscanEditionContract?.isSuccessorEdition(state.curriculum) || false;
const successorDownloads = () => window.UscanEditionContract?.successorDownloads(state.curriculum) || {};
const isCurrent = () => successorEdition() || state.curriculum?.schema === 'uscan_learner_edition_0_2' || /^machine-recommended/.test(state.curriculum?.edition || '');
const editionLabel = () => state.curriculum?.edition_label || (isCurrent() ? 'Learner Edition 0.2 (automated)' : interfaceMessage("edition.historical", "Historical Preview · v1.0").text);
const packageUrl = key => successorEdition()
  ? successorDownloads()[key === 'apkg' ? 'fresh_apkg' : key]
  : state.curriculum?.downloads?.[key] || ({apkg:'./downloads/universal-skandinavian-preview.apkg',tsv:'./downloads/universal-skandinavian-preview.tsv',readme:'./downloads/README.txt'})[key];
function migrateLessonProgress(saved, historicalLessons) {
  const completed = Array.isArray(saved.completed) ? saved.completed : [];
  const learned = Array.isArray(saved.learned) ? saved.learned : [];
  const answers = saved.quizAnswers && typeof saved.quizAnswers === 'object' && !Array.isArray(saved.quizAnswers)
    ? saved.quizAnswers : {};
  const historicalById = new Map((historicalLessons || []).map(lesson => [lesson.id, lesson]));
  return {
    completed: [...new Set(completed)].filter(id => state.lessons.some(lesson => lesson.id === id)),
    learned,
    quizAnswers: Object.fromEntries(Object.entries(answers).filter(([id, answer]) => {
      const previous = historicalById.get(id)?.quiz;
      const current = state.lessons.find(lesson => lesson.id === id)?.quiz;
      return Number.isInteger(answer) && answer >= 0 && previous && current
        && previous.question === current.question
        && previous.answer === current.answer
        && previous.explanation === current.explanation
        && Array.isArray(previous.options) && Array.isArray(current.options)
        && answer < current.options.length
        && previous.options.length === current.options.length
        && previous.options.every((option, index) => option === current.options[index]);
    })),
  };
}

async function restoreProgress() {
  progressKey = isCurrent() ? 'uscan-' + (state.curriculum.edition_id || state.curriculum.edition) + '-learning-v1' : 'uscan-historical-v1-learning-v1';
  try {
    let encoded = localStorage.getItem(progressKey);
    progressMigrationComplete = encoded ? JSON.parse(encoded).migrationComplete === true : false;
    if (successorEdition() && !progressMigrationComplete) {
      const sources = window.UscanEditionContract.progressMigrationKeys(state.curriculum);
      let historicalLessons = null;
      for (const source of sources) {
        const previousEncoded = localStorage.getItem(source);
        if (!previousEncoded) continue;
        if (!historicalLessons) {
          historicalLessons = await loadJson(assetUrl('./lessons.json')).then(data => data.lessons || data)
            .catch(() => null);
        }
        if (!Array.isArray(historicalLessons)) break;
        const migrated = migrateLessonProgress(JSON.parse(previousEncoded), historicalLessons);
        const latestEncoded = localStorage.getItem(progressKey);
        const existing = latestEncoded ? JSON.parse(latestEncoded) : {};
        if (existing.migrationComplete === true) {
          progressMigrationComplete = true;
          encoded = latestEncoded;
          break;
        }
        const merged = {
          completed: [...new Set([...(migrated.completed || []), ...(existing.completed || [])])],
          learned: [...new Set([...(migrated.learned || []), ...(existing.learned || [])])],
          quizAnswers: {...(migrated.quizAnswers || {}), ...(existing.quizAnswers || {})},
          migrationComplete: true,
        };
        encoded = JSON.stringify(merged);
        if (encoded !== JSON.stringify(existing)) localStorage.setItem(progressKey, encoded);
        progressMigrationComplete = true;
        break;
      }
    }
    const saved = JSON.parse(encoded || '{}');
    progressMigrationComplete = saved.migrationComplete === true;
    state.completed = Array.isArray(saved.completed) ? saved.completed : [];
    state.learned = Array.isArray(saved.learned) ? saved.learned : [];
    state.quizAnswers = saved.quizAnswers && typeof saved.quizAnswers === 'object' && !Array.isArray(saved.quizAnswers) ? saved.quizAnswers : {};
    if (!localStorage.getItem(progressKey) && (state.completed.length || state.learned.length || Object.keys(state.quizAnswers).length)) saveProgress();
  } catch { storageAvailable = false; }
}
function saveProgress() { try { localStorage.setItem(progressKey, JSON.stringify({completed: state.completed, learned: state.learned, quizAnswers: state.quizAnswers, ...(successorEdition() ? {migrationComplete: progressMigrationComplete} : {})})); } catch { storageAvailable = false; } }
function storageNote() { return storageAvailable ? interfaceCopy("storage.saved", "Saved locally in this browser.") : interfaceCopy("storage.unavailable", "Browser storage is off, so progress won't be saved after you close this tab."); }
function statusLabel(entry) {
  if (unresolved(entry)) return interfaceMessage("words.underReviewDeck", "Under review (not in Anki deck)").text;
  const raw = textValue(entry.english_status);
  if (raw === 'machine_proposed') return interfaceMessage("words.autoDraft", "Draft").text;
  if (raw === 'machine_recommended' || raw === 'recommended') return 'Recommended meaning';
  return raw ? raw.replace(/_/g, ' ') : translated(entry) ? 'English draft' : 'No English meaning yet';
}
function detailStatusLabel(entry) {
  return successorEdition() ? statusLabel(entry)
    : isCurrent() && translated(entry) ? 'Recommended meaning' : statusLabel(entry);
}
function heading(kicker, title, description, section) {
  const stats = previewStats();
  const frequency = frequencyPreview();
  const notice = frequency
    ? `<aside class="notice">Local preview · 1,960 base entries plus ${stats.added} new words. The ${stats.packageNotes}-card Anki add-on updates ${stats.updated} existing notes and adds the new ones.</aside>`
    : state.curriculum?.recommended_meaning_preview
    ? `<aside class="notice">Local preview · ${stats.retained} retained entries and ${stats.added + stats.updated} reviewed meaning updates. Import the ${stats.packageNotes}-card Anki add-on after Learner Edition 0.2.</aside>`
    : state.curriculum?.context_preview
    ? '<aside class="notice">Development preview · <a href="./development.html">View adjective and calendar-time proposals</a>. These drafts are not yet part of the study deck.</aside>'
    : '';
  return `${notice}<header class="page-heading"><span class="eyebrow">${section ? interfaceCopy("heading." + section, kicker) : esc(kicker)}</span><h1>${section ? interfaceCopy(section + ".heading", title) : esc(title)}</h1><p class="lead">${section ? interfaceCopy(section + ".intro", description) : esc(description)}</p></header>`;
}
function arrow() { return '<span aria-hidden="true">→</span>'; }
function unavailable() { return state.errors.includes('curriculum') ? '<p class="notice error">Could not load the wordlist. Open this folder with a local web server and check that data/curriculum.json is present. Grammar lessons are still available.</p>' : ''; }
function overview() {
  const next = state.lessons.find(l => !state.completed.includes(l.id)) || state.lessons[0];
  const counts = state.curriculum?.counts;
  const stats = previewStats();
  const frequency = frequencyPreview();
  const practiceLink = frequency ? `${stats.packageNotes} Anki cards →` : state.curriculum?.recommended_meaning_preview ? `${stats.packageNotes} Anki cards →` : interfaceMessage("home.deck", "Get the Anki deck →").text;
  const practiceCopy = frequency
    ? `This local preview has ${Number(counts?.total || 0).toLocaleString('en')} entries in total. Import the ${stats.packageNotes}-card add-on after the Edition 0.2, expanded preview, and R5 decks; it updates ${stats.updated} existing notes and adds ${stats.added} new ones.`
    : state.curriculum?.recommended_meaning_preview
    ? `Import the ${stats.packageNotes}-card add-on after Learner Edition 0.2. It adds ${stats.retained + stats.added} entries (${stats.retained} carried over from preview 0.1 and ${stats.added} new) and updates ${stats.updated} existing Edition 0.2 notes. If you already imported preview 0.1, its ${stats.retained} note IDs stay intact and only ${stats.added} new notes are added. Total entries in this preview: ${Number(counts?.total || 0).toLocaleString('en')}.`
    : interfaceMessage("home.practiceIntro", "Download an Anki deck for spaced repetition, or grab the .tsv wordlist for your own tools.").text;
  const v2Count = state.v2Dict?.summary?.concepts || 3201;
  main.innerHTML = `<section class="hero"><div><span class="eyebrow">${interfaceCopy("home.eyebrow", "A shared Scandinavian language")}</span><h1>${interfaceCopy("home.heading", "Learn Skandisk")}</h1><p class="lead">${interfaceCopy("home.intro", "Grammar lessons, a searchable 3,201-concept v2 dictionary, Piper TTS audio, a v2 translator, and Anki decks for a shared language built from Swedish, Danish, and Norwegian.")}</p><div class="actions"><a class="button" href="./practice/" data-locale-href="./practice/">${interfaceCopy("nav.practice", "Practice")} ${arrow()}</a><a class="button secondary" href="./dictionary.html" data-locale-href="./dictionary.html">${interfaceCopy("home.v2DictCta", "Browse v2 Dictionary ({count} words)", {count: interfaceNumber(v2Count)})} ${arrow()}</a><a class="button secondary" href="#learn/${esc(next?.id || '')}">${state.completed.length ? interfaceCopy("home.resume", "Continue lessons") : interfaceCopy("home.begin", "Start learning")}</a><a class="button secondary" href="./translation.html" data-locale-href="./translation.html">${interfaceCopy("home.v2TranslateCta", "Translate (v2)")}</a></div></div><div class="hero-art"><div class="atlas-contours" aria-hidden="true">
    <div class="atlas-contour atlas-contour-north">${'<span></span>'.repeat(6)}</div>
    <div class="atlas-contour atlas-contour-south">${'<span></span>'.repeat(6)}</div>
  </div><div class="study-card"><div class="card-label">Skandisk</div><div class="word" lang="x-skandisk">ni</div><div class="translation">${interfaceCopy("home.sampleMeaning", "you · plural subject")}</div><div class="card-bottom"><span><i class="dot"></i>${interfaceCopy("home.sampleType", "pronoun")}</span><a href="#learn/first-words">${interfaceCopy("home.sampleLesson", "First Words")} ${arrow()}</a></div></div></div></section><aside class="edition-note"><strong>${interfaceCopy("home.v2BannerTitle", "Skandisk v2 live across the site")}</strong><p>${interfaceCopy("home.v2BannerBody", "{count} concepts, 14 v2 lessons, Piper TTS audio, v2 Anki deck, and v2 translator with å æ ø / å ä ö support.", {count: interfaceNumber(v2Count)})} <a href="./dictionary.html" data-locale-href="./dictionary.html">${interfaceCopy("home.v2BannerOpen", "Open v2 Dictionary →")}</a> · <a href="#about">${interfaceCopy("home.edition", "About this edition")}</a></p></aside><div class="section-heading"><h2>${interfaceCopy("home.where", "Start here")}</h2><a class="text-link" href="#learn">${interfaceCopy("home.course", "All lessons →")}</a></div><section class="grid three" aria-label="${interfaceText("home.sections", "Main sections")}"><a class="feature-card" href="#learn"><span class="card-index">01 / ${interfaceCopy("lesson.course", "Grammar course")}</span><h3>${interfaceCopy("home.grammarTitle", "Grammar")}</h3><p>${interfaceCopy("home.grammarIntro", "Explanations, examples, and a quick quiz for each topic.")}</p><span class="card-link">${interfaceCopy("home.grammarCount", "{count} lessons", {count:interfaceNumber(state.lessons.length)})} →</span></a><a class="feature-card" href="./dictionary.html" data-locale-href="./dictionary.html"><span class="card-index">02 / ${interfaceCopy("heading.words", "Vocabulary")}</span><h3>${interfaceCopy("home.v2CardTitle", "v2 Dictionary")}</h3><p>${interfaceCopy("home.v2CardIntro", "Search {count} concepts in Skandisk (å æ ø or å ä ö), English, Swedish, Danish, or Norwegian with full paradigms, Piper audio, and false-friend warnings.", {count: interfaceNumber(v2Count)})}</p><span class="card-link">${interfaceCopy("home.v2CardCount", "{count} concepts", {count: interfaceNumber(v2Count)})} →</span></a><a class="feature-card" href="#pronunciation"><span class="card-index">03 / ${interfaceCopy("heading.sounds", "Pronunciation")}</span><h3>${interfaceCopy("home.soundsTitle", "Pronunciation")}</h3><p>${interfaceCopy("home.soundsIntro", "IPA sound guide and text-to-speech audio, with Swedish, Danish, and Norwegian voices to compare.")}</p><span class="card-link">${interfaceCopy("home.soundsLink", "Open sound guide →")}</span></a></section>${unavailable()}<div class="section-heading"><h2>${interfaceCopy("home.practice", "Study offline with Anki")}</h2><a class="text-link" href="#downloads">${esc(practiceLink)}</a></div><p class="lead" style="font-size:14px">${interfaceCopy("home.v2PracticeCopy", "Download the Skandisk v2 Anki deck (3,201 concepts with embedded Piper TTS audio, full inflections, and false-friend notes), or grab the .tsv / .jsonl.gz files.")}</p>`;
}
function grammarRoute(id, previousAnswer) {
  const lessons = state.lessons.map(localizedLesson);
  const lesson = lessons.find(l => l.id === id) || lessons.find(l => !state.completed.includes(l.id)) || lessons[0];
  if (!lesson) { main.innerHTML = heading('Grammar', 'Lessons could not be loaded', 'Make sure lessons.json is present and open this folder through a local web server.'); return; }
  const idx = lessons.indexOf(lesson);
  const done = state.completed.includes(lesson.id);
  const options = lessons.map((l,i) => `<option lang="${l.lang}" value="${esc(l.id)}"${l.id === lesson.id ? ' selected' : ''}>${i+1}. ${esc(l.title)}${state.completed.includes(l.id) ? ' ✓' : ''}</option>`).join('');
  const hasSleepEntry = entries().some(entry => entry.candidate_id === 'usl02_core_sleep' && entry.form === 'sove');
  main.innerHTML = `<div class="learning-layout"><aside class="lesson-sidebar"><h2>${interfaceCopy("lesson.course", "Grammar course")}</h2><label class="sr-only" for="lesson-search">${interfaceCopy("lesson.find", "Filter lessons")}</label><input id="lesson-search" type="search" placeholder="${interfaceText("lesson.search", "Filter lessons…")}" value="${esc(state.lessonSearch)}" style="width:100%;margin-bottom:12px"><nav class="lesson-nav" aria-label="${interfaceText("lesson.course", "Grammar course")}">${lessons.map((l,i) => `<a href="#learn/${esc(l.id)}" data-lesson-title="${esc(norm(l.id + ' ' + l.title + ' ' + l.summary))}"${l.id === lesson.id ? ' aria-current="page"' : ''}><span class="lesson-num">${state.completed.includes(l.id) ? '✓' : String(i+1).padStart(2,'0')}</span><span lang="${l.lang}">${esc(l.title)}</span></a>`).join('')}</nav><label class="sr-only" for="lesson-select">${interfaceCopy("lesson.choose", "Choose a lesson")}</label><select id="lesson-select" class="mobile-lesson-select">${options}</select><div class="lesson-progress"><span>${interfaceCopy("lesson.progress", "Completed: {count} of {total}", {count:interfaceNumber(state.completed.length),total:interfaceNumber(state.lessons.length)})}</span><progress max="${state.lessons.length}" value="${state.completed.length}" aria-label="${interfaceText("lesson.progressLabel", "Course completion")}"></progress><span>${storageNote()}</span></div></aside><article class="lesson-main" lang="${lesson.lang}"><span class="eyebrow">${interfaceCopy("lesson.number", "Lesson {count} of {total}", {count:interfaceNumber(idx+1),total:interfaceNumber(state.lessons.length)})} · ${esc(lesson.duration || '5 min')}</span><h1>${esc(lesson.title)}</h1><p class="lead">${esc(lesson.summary)}</p>${learnerLocale && learnerLocale.locale !== "en" && lesson.lang === "en" ? `<p class="translation-help">${interfaceCopy("lesson.english", "This lesson is shown in English.")}</p>` : ""}<section class="panel"><h2>${interfaceCopy("lesson.rule", "Key rules")}</h2><ul class="rule-list">${lesson.rules.map(r => `<li>${esc(r)}</li>`).join('')}</ul></section><section class="panel"><h2>${interfaceCopy("lesson.skandiskExamples", "Skandisk examples")}</h2>${lesson.examples.map(e => `<div class="example">${e.pattern ? `<span class="pattern-tag">${interfaceCopy("lesson.pattern", "Template · brackets mark slots")}</span>` : e.evidence_label ? `<span class="pattern-tag">${esc(e.evidence_label)}</span>` : ''}<p class="example-form" lang="x-skandisk">${esc(e.displayForm ?? e.form)}</p><p class="example-translation">${esc(e.translation)}</p>${e.note ? `<p class="example-note">${esc(e.note)}</p>` : ''}${lesson.id === 'verbs-time' && (e.form === 'at lese / jeg leser' || e.form.startsWith('at sove /')) && hasSleepEntry ? `<button type="button" class="button small secondary" data-open-word="usl02_core_sleep">${interfaceCopy('words.openVerbExample', 'Open the sove word details')}</button>` : ''}</div>`).join('')}</section><section class="panel" aria-labelledby="quiz-title"><h2 id="quiz-title">${interfaceCopy("lesson.quiz", "Quick check")}</h2><p style="font-size:14px">${esc(lesson.quiz.question)}</p><div class="quiz-options">${lesson.quiz.options.map((o,i) => `<button data-answer="${i}">${esc(o)}</button>`).join('')}</div><p class="quiz-feedback" role="status" aria-live="polite"></p></section><p class="lesson-source">${interfaceCopy(state.lessonMeta.edition === 'skandisk-v2' ? "lesson.v2Source" : isCurrent() ? "lesson.successorSource" : "lesson.historicalSource", state.lessonMeta.edition === 'skandisk-v2' ? "Based on Skandisk v2" : isCurrent() ? "Based on Learner Edition 0.2" : "Based on historical v1.0 rules")}: <span class="lesson-source-names" lang="en">${esc(lesson.source.join(', '))}</span>. ${interfaceCopy("lesson.sourceNote", "Explanations and full example sentences were written for teaching; source notes cover the underlying forms and rules.")}</p><div class="lesson-actions"><button class="button secondary" id="complete-lesson">${done ? interfaceCopy("lesson.undo", "✓ Completed · undo") : interfaceCopy("lesson.complete", "Mark complete")}</button>${idx < lessons.length-1 ? `<a class="button" href="#learn/${esc(lessons[idx+1].id)}">${interfaceCopy("lesson.next", "Next lesson →")}</a>` : `<a class="button" href="./dictionary.html" data-locale-href="./dictionary.html">${interfaceCopy("lesson.openV2Dict", "Open v2 Dictionary →")}</a>`}</div></article></div>`;
  document.querySelectorAll('.lesson-main .example').forEach((element, index) => {
    const markup = lessonPronunciationMarkup(lesson.id, lesson.examples[index].form);
    if (markup) element.insertAdjacentHTML('beforeend', markup);
  });
  document.querySelectorAll('[data-open-word="usl02_core_sleep"]').forEach(button => button.addEventListener('click', () => {
    dialog.dataset.returnFocusEntry = button.dataset.openWord;
    openWord(button.dataset.openWord);
  }));
  if (lesson.localeCopy) {
    const tagText = (element, text, lang) => {
      element.replaceChildren(Object.assign(document.createElement('span'), {lang, textContent: text}));
    };
    tagText(document.querySelector('.lesson-main h1'), lesson.title,
      lesson.localeCopy.title ? lesson.localeCopy.htmlLang : 'en');
    tagText(document.querySelector('.lesson-main .lead'), lesson.summary,
      lesson.localeCopy.summary ? lesson.localeCopy.htmlLang : 'en');
    document.querySelectorAll('.rule-list li').forEach((element, index) =>
      tagText(element, lesson.rules[index], lesson.localeCopy.rules[index] ? lesson.localeCopy.htmlLang : 'en'));
    document.querySelectorAll('.lesson-main .example').forEach((element, index) => {
      tagText(element.querySelector('.example-translation'), lesson.examples[index].translation,
        lesson.localeCopy.examples[index].translation ? lesson.localeCopy.htmlLang : 'en');
      const note = element.querySelector('.example-note');
      if (note) tagText(note, lesson.examples[index].note,
        lesson.localeCopy.examples[index].note ? lesson.localeCopy.htmlLang : 'en');
    });
    tagText(document.querySelector('.quiz-options').previousElementSibling, lesson.quiz.question,
      lesson.localeCopy.quiz ? lesson.localeCopy.htmlLang : 'en');
    document.querySelectorAll('.quiz-options button').forEach((button, index) =>
      tagText(button, lesson.quiz.options[index], lesson.localeCopy.quizOptions[index] ? lesson.localeCopy.htmlLang : 'en'));
  }
  document.querySelector('#lesson-select').addEventListener('change', e => { location.hash = 'learn/' + e.target.value; });
  bindVoicePlayers(main);
  const filterLessons = () => { const query = norm(state.lessonSearch); document.querySelectorAll('[data-lesson-title]').forEach(a => { a.hidden = !a.dataset.lessonTitle.includes(query); }); const select = document.querySelector('#lesson-select'); [...select.options].forEach(o => { const l = lessons.find(l => l.id === o.value); o.hidden = !norm(l.id + ' ' + l.title + ' ' + l.summary).includes(query); }); };
  document.querySelector('#lesson-search').addEventListener('input', e => { state.lessonSearch = e.target.value; filterLessons(); }); filterLessons();
  const answers = [...document.querySelectorAll('[data-answer]')];
  function showAnswer(button, {save = true} = {}) {
    const answer = Number(button.dataset.answer);
    const correct = Number(button.dataset.answer) === lesson.quiz.answer;
    answers.forEach(answer => answer.classList.remove('correct', 'incorrect'));
    button.classList.add(correct ? 'correct' : 'incorrect');
    if (save) {
      state.quizAnswers[lesson.id] = answer;
      saveProgress();
    }
    const response = correct ? interfaceMessage('lesson.correct', 'Correct.')
      : interfaceMessage('lesson.retry', 'Not quite — try again.');
    const feedback = document.querySelector('.quiz-feedback');
    if (lesson.localeCopy) {
      const status = Object.assign(document.createElement('span'), {lang: response.lang, textContent: response.text});
      const explanation = Object.assign(document.createElement('span'), {
        lang: lesson.localeCopy.quiz ? lesson.localeCopy.htmlLang : 'en',
        textContent: ' ' + lesson.quiz.explanation,
      });
      feedback.replaceChildren(status, explanation);
    } else feedback.textContent = response.text + ' ' + lesson.quiz.explanation;
  }
  answers.forEach(button => button.addEventListener('click', () => showAnswer(button)));
  const savedAnswer = state.quizAnswers[lesson.id];
  const selected = answers.find(button => button.dataset.answer === String(savedAnswer))
    || answers.find(button => button.dataset.answer === previousAnswer);
  if (selected) showAnswer(selected, {save: false});
  document.querySelector('#complete-lesson').addEventListener('click', () => { state.completed = state.completed.includes(lesson.id) ? state.completed.filter(id => id !== lesson.id) : [...state.completed, lesson.id]; saveProgress(); grammarRoute(lesson.id); });
}
function lessonPronunciationMarkup(lessonId, exampleText) {
  const record = state.lessonPronunciationByExample.get(lessonId + '\u001f' + exampleText);
  const words = (record?.words || []).map(reference =>
    entries().find(entry => entry.candidate_id === reference.candidate_id)).filter(Boolean);
  const wordReadings = words.length ? `<details class="lesson-word-voices">
    <summary>${interfaceCopy('lesson.wordPronunciation', 'Word pronunciation')}</summary>
    <ul>${words.map(word => `<li><span class="lesson-pronunciation-form" lang="x-skandisk">${esc(word.form)}</span>
      <span class="ipa">/${esc(word.ipa_proposal)}/</span>
      <span class="lesson-pronunciation-evidence">${interfaceCopy('lesson.unverifiedSynthetic', 'TTS audio (unverified draft)')}</span>
      ${wordVoiceMarkup(word, word.audio_url)}</li>`).join('')}</ul>
  </details>` : '';
  const phraseAudio = phraseVoiceMarkup(exampleText);
  const exampleAudio = record?.example_audio;
  const sentenceAudio = phraseAudio || (exampleAudio
    ? `<section class="lesson-example-audio"><strong>${interfaceCopy('lesson.audioIllustrative', 'Listen (Norwegian TTS)')}</strong>
        ${audioMarkup(exampleAudio.audio_url, exampleText)}<p>${interfaceCopy('lesson.audioCaveat', 'Text-to-speech using a Norwegian voice.')}</p></section>` : '');
  return wordReadings || sentenceAudio ? `<div class="lesson-pronunciation">${sentenceAudio}${wordReadings}</div>` : '';
}
function posLabel(pos) {
  return interfaceMessage('words.pos.' + pos, pos).text;
}

function streamLabel(stream) {
  const key = stream === 'grammar_functions' ? 'grammarFunctions' : stream;
  return interfaceMessage('words.stream.' + key, stream.replace(/_/g, ' ')).text;
}

function wordlist() {
  const positions = [...new Set(entries().map(e => textValue(e.pos)).filter(Boolean))].sort();
  const streams = [...new Set(entries().map(e => textValue(e.stream)).filter(Boolean))].sort();
  main.innerHTML = `${heading('Vocabulary', 'Wordlist', 'Search in Skandisk or English, or read through in order. Click any word for forms, audio, and dictionary sources.', "words")}<p class="notice"><strong>${interfaceCopy("words.v2NoticeTitle", "New — Skandisk v2 Dictionary (3,201 concepts):")}</strong> ${interfaceCopy("words.v2NoticeBody", "Full inflections, Norwegian-anchored clear IPA, Piper audio, å æ ø / å ä ö toggle, and false-friend warnings for English, Danish, Swedish, and Norwegian speakers.")} <a href="./dictionary.html" data-locale-href="./dictionary.html">${interfaceCopy("home.v2BannerOpen", "Open v2 Dictionary →")}</a> ${interfaceCopy("words.v2NoticeLegacy", "(The archived 0.4 Anki & TTS wordlist remains below.)")}</p><div class="toolbar"><label class="field search-field" for="word-search">${interfaceCopy("words.find", "Search")}<input id="word-search" type="search" placeholder="${interfaceText("words.searchPlaceholder", "Word, English meaning, or entry ID…")}" value="${esc(state.search)}"></label><label class="field">${interfaceCopy("words.partOfSpeech", "Part of speech")}<select id="pos-filter"><option value="">${interfaceText("words.allTypes", "All types")}</option>${positions.map(p => `<option${state.pos === p ? ' selected' : ''} value="${esc(p)}">${esc(posLabel(p))}</option>`).join('')}</select></label><label class="field">${interfaceCopy("words.coverage", "Status")}<select id="status-filter"><option value="">${interfaceText("words.all", "All entries")}</option><option value="translated"${state.status === 'translated' ? ' selected' : ''}>${successorEdition() ? interfaceMessage("words.autoDraft", "Draft").text : isCurrent() ? "Recommended meaning" : interfaceText("words.draft", "Has English draft")}</option><option value="unresolved"${state.status === 'unresolved' ? ' selected' : ''}>${interfaceText("words.unresolved", "Under review")}</option><option value="missing"${state.status === 'missing' ? ' selected' : ''}>${interfaceText("words.noEnglish", "No English yet")}</option><option value="learned"${state.status === 'learned' ? ' selected' : ''}>${interfaceText("words.learned", "Marked learned")}</option></select></label>${streams.length > 1 ? `<label class="field">${interfaceCopy("words.stream", "Section")}<select id="stream-filter"><option value="">${interfaceText("words.allStreams", "All sections")}</option>${streams.map(s => `<option${state.stream === s ? ' selected' : ''} value="${esc(s)}">${esc(streamLabel(s))}</option>`).join('')}</select></label>` : ''}</div>${unavailable()}<div id="word-results" aria-live="polite" aria-atomic="false"></div><p class="storage-note">${interfaceCopy("words.studyNote", "The list starts with basic grammar words and works outward.")} ${storageNote()}</p>`;
  document.querySelector('#word-search').addEventListener('input', e => {state.search = e.target.value; state.page = 1; renderWords();});
  [['#pos-filter','pos'],['#status-filter','status'],['#stream-filter','stream']].forEach(([selector,key]) => { document.querySelector(selector)?.addEventListener('change',e => {state[key] = e.target.value; state.page = 1; renderWords();}); });
  renderWords();
}
function renderWords() {
  const q = norm(state.search).trim();
  const filtered = UscanSearch.search(entries(), q).filter(e => (!state.pos || textValue(e.pos) === state.pos) && (!state.stream || textValue(e.stream) === state.stream) && (!state.status || (state.status === 'translated' ? translated(e) : state.status === 'missing' ? !hasEnglishText(e) : state.status === 'unresolved' ? unresolved(e) : state.learned.includes(e.candidate_id))));
  const pages = Math.max(1,Math.ceil(filtered.length/PAGE_SIZE)); state.page = Math.min(state.page,pages);
  const offset = (state.page-1)*PAGE_SIZE;
  const shown = filtered.slice(offset,offset+PAGE_SIZE);
  const retrievalNotice = q && !UscanSearch.hasDirectMatch(filtered, q) ? `<p class="notice">${interfaceCopy("words.direct", "No exact match for that word, English gloss, or entry ID. The partial matches below are related text hits and may not match the meaning you want.")}</p>` : '';
  document.querySelector('#word-results').innerHTML = `<div class="result-summary"><span>${q ? interfaceCopy("words.matchCount", "Matches: {count}", {count:interfaceNumber(filtered.length)}) : interfaceCopy("words.items", "Entries: {count}", {count:interfaceNumber(filtered.length)})}</span><span>${interfaceCopy("words.marked", "Marked learned: {count}", {count:interfaceNumber(state.learned.length)})}</span></div>${retrievalNotice}${shown.length ? `<div class="table-wrap"><table class="word-table"><thead><tr><th class="rank" scope="col">${interfaceCopy("words.order", "Order")}</th><th scope="col">${interfaceCopy("words.word", "Word")}</th><th class="pos-col" scope="col">${interfaceCopy("words.type", "Type")}</th><th scope="col">${interfaceCopy("words.english", "English")}</th><th class="status-col" scope="col">${interfaceCopy("words.study", "Progress")}</th></tr></thead><tbody>${shown.map(e => `<tr><td class="rank">${esc(e.learning_sequence ?? e.sequence ?? '—')}</td><td><button class="form-button" lang="x-skandisk" data-word="${esc(e.candidate_id)}">${esc(e.form)}</button>${isPreviewRecord(e) ? '<br><span class="tag">Preview update</span>' : ''}${wordAudio(e) ? `<br><button class="listen-link" data-listen="${esc(e.candidate_id)}" aria-label="${interfaceText("words.listenTo", "Listen to {word}", {word:e.form})}">${interfaceCopy("words.listen", "Listen ◖))")}</button>` : ''}${e.stream === 'grammar_functions' ? `<br><span class="tag">${interfaceCopy("words.grammarRole", "Core grammar")}</span>` : ''}</td><td class="pos pos-col">${esc(posLabel(e.pos))}</td><td lang="en">${translated(e) ? esc(e.english_gloss || e.english_definition) : unresolved(e) ? `<span class="tag pending">${interfaceCopy("words.unresolved", "Under review")}</span>` : `<span class="tag pending">${interfaceCopy("words.noEnglish", "No English yet")}</span>`}</td><td class="status-col">${state.learned.includes(e.candidate_id) ? `<span class="tag done">${interfaceCopy("words.done", "Learned ✓")}</span>` : `<span class="pos">${interfaceCopy("words.pending", "Not yet")}</span>`}</td></tr>`).join('')}</tbody></table></div><div class="pagination"><button class="button small secondary" id="prev-page"${state.page===1?' disabled':''}>${interfaceCopy("page.previous", "← Previous")}</button><span>${interfaceCopy("page.number", "Page {count} of {total}", {count:interfaceNumber(state.page),total:interfaceNumber(pages)})}</span><button class="button small secondary" id="next-page"${state.page===pages?' disabled':''}>${interfaceCopy("page.next", "Next →")}</button></div>` : `<div class="panel empty">${interfaceCopy("words.none", "No words match these filters. Try a shorter search or clear a filter.")}</div>`}`;
  document.querySelectorAll('[data-listen]').forEach(b => b.addEventListener('click', () => openWord(b.dataset.listen)));
  document.querySelectorAll('[data-word]').forEach(b => b.addEventListener('click', () => openWord(b.dataset.word)));
  document.querySelector('#prev-page')?.addEventListener('click', () => {state.page--; renderWords();});
  document.querySelector('#next-page')?.addEventListener('click', () => {state.page++; renderWords();});
}
function safeAudioUrl(value) { if (typeof value !== 'string' || !value.trim()) return ''; try {const url = new URL(value,location.href); return ['http:','https:'].includes(url.protocol) ? url.href : '';} catch {return '';} }
function audioMarkup(url, form, label = interfaceMessage("sounds.synthLabel", "Synthetic pronunciation draft").text) { const safe = safeAudioUrl(url); return safe ? `<audio controls preload="none" aria-label="${esc(label)}: ${esc(form)}" src="${esc(safe)}"></audio>` : ''; }
function wordProposal(e) { return state.pronunciationById.get(e.candidate_id) || e.pronunciation_record || {}; }
function wordAudio(e) { const p = wordProposal(e); return p.audio_url || e.audio_url || (e.audio_filename ? './media/' + e.audio_filename : ''); }
function wordIpa(e) { const p = wordProposal(e); return p.ipa_proposal || e.ipa_proposal || ''; }
function inflectionMarkup(e) {
  const inflection = e.project_inflection;
  const labels = {infinitive:'Infinitive',present:'Present',past:'Past',common:'Common singular',neuter:'Neuter singular',plural:'Plural',comparative:'Comparative',superlative:'Superlative',indefinite_singular:'Indefinite singular',definite_singular:'Definite singular',indefinite_plural:'Indefinite plural',definite_plural:'Definite plural'};
  const slots = inflection && typeof inflection === 'object' ? Object.entries(inflection).filter(([key,value]) => key !== 'basis' && typeof value === 'string' && value.trim()) : [];
  const note = e.countability === 'mass' ? '<p class="example-note">Mass noun: used without en/et.</p>' : e.grammatical_number === 'plural' ? "<p class=\"example-note\">Plural-only: don't use en/et with it.</p>" : '';
  return slots.length || note ? `<h3>Word forms</h3>${note}${slots.length ? `<dl>${slots.map(([key,value]) => `<dt>${esc(labels[key] || key.replace(/_/g,' '))}</dt><dd>${esc(value)}</dd>`).join('')}</dl><p class="example-note">Audio only covers the base word.</p>${inflection.basis ? `<p class="example-note">${esc(inflection.basis)}</p>` : ''}` : ''}` : '';
}
function successorReadinessMarkup(e) {
  const readiness = e.successor_readiness;
  if (!isPreviewRecord(e) || !readiness) return '';
  const describe = item => {
    const status = textValue(item?.status);
    const evidence = textValue(item?.evidence_class).replace(/_/g, '-');
    const value = status === 'machine_recommended' || status === 'recommended' ? 'Recommended'
      : status === 'selected' ? 'Selected'
      : status === 'invariant_expression' ? 'Fixed phrase'
      : status === 'not_supplied' ? 'Not included'
      : status === 'not_evaluated' ? 'Not checked'
      : status.replace(/_/g, ' ');
    return [value, evidence].filter(Boolean).join(' · ');
  };
  const pronunciationStatus = textValue(readiness.pronunciation?.status);
  const pronunciation = pronunciationStatus === 'citation_target_selected_unverified'
    ? 'Base-word IPA drafted (unverified); other forms open'
    : pronunciationStatus.startsWith('citation_common_singular_target_selected')
    ? 'Base-word IPA drafted; other forms open'
    : pronunciationStatus === 'not_evaluated' ? 'Not checked' : pronunciationStatus.replace(/_/g, ' ');
  const rows = [
    ['Meaning', describe(readiness.meaning)],
    ['Spelling', describe(readiness.written_form)],
    ['Inflection', describe(readiness.inflection)],
    ['Pronunciation', pronunciation],
    ['Audio', describe(readiness.audio)],
    ['Examples', describe(readiness.examples)],
  ];
  return `<section class="successor-readiness" aria-label="Preview status"><h3>Preview status</h3><dl>${rows.map(([label,value]) => `<dt>${esc(label)}</dt><dd>${esc(value || 'Not checked')}</dd>`).join('')}</dl></section>`;
}
const languageName = code => ({sv:'Swedish',da:'Danish',no:'Bokmål',nb:'Bokmål'})[code] || code || 'Source';
function sourceSenseMarkup(senses) {
  const supplied = Object.entries(senses || {}).filter(([,value]) => textValue(value).trim());
  return supplied.length ? `<dl>${supplied.map(([code,value]) => `<dt>${esc(languageName(code))}</dt><dd>${esc(textValue(value))}</dd>`).join('')}</dl>` : '';
}
function sourceReferenceMarkup(references) {
  const objects = (Array.isArray(references) ? references : []).filter(ref => ref && typeof ref === 'object');
  const unique = [...new Map(objects.map(ref => [JSON.stringify(ref),ref])).values()];
  return unique.length ? `<ul class="caution-list source-references">${unique.map(ref => {
    const country = ref.language || ref.country;
    const resource = ref.source || ref.resource_id || ref.resource || '';
    const id = ref.native_id || ref.source_sense_id || ref.member_id || ref.sense_id || '';
    const form = ref.form || ref.native_form || '';
    return `<li><strong>${esc(languageName(country))}${resource ? ' · ' + esc(resource) : ''}</strong>${form ? ': ' + esc(form) : ''}${id ? ` <span class="source-id">(${esc(id)})</span>` : ''}${ref.relation_to_intent ? ` · ${esc(ref.relation_to_intent)}` : ''}${ref.selected_definition_paraphrase ? `<br>${esc(ref.selected_definition_paraphrase)}` : ''}</li>`;
  }).join('')}</ul>` : '';
}
function meaningEvidenceMarkup(e) {
  const predecessor = typeof e.legacy_candidate_id === 'string' && e.legacy_candidate_id.trim() ? e.legacy_candidate_id : '';
  const replacement = Boolean(e.meaning_identity_changed && predecessor);
  const added = e.inventory_origin === 'core-addition-0.2' || e.meaning_namespace === 'normative-core-0.2';
  const clarification = e.source_clarification;
  const basis = e.selected_source_basis;
  const refs = [...(Array.isArray(e.evidence_refs) ? e.evidence_refs : []),...(Array.isArray(e.meaning_review_refs) ? e.meaning_review_refs : []),...(Array.isArray(basis?.evidence_refs) ? basis.evidence_refs : [])];
  const historical = e.historical_selected_senses || {sv:e.selected_sense_sv,da:e.selected_sense_da,nb:e.selected_sense_nb};
  const historicalMarkup = sourceSenseMarkup(historical);
  const currentSenses = basis && typeof basis === 'object' ? sourceSenseMarkup(basis.selected_senses) : '';
  const nativeForms = basis && typeof basis === 'object' ? sourceSenseMarkup(basis.native_forms || basis.native_forms_by_country) : '';
  const currentRefs = sourceReferenceMarkup(refs);
  const related = basis && typeof basis === 'object' ? basis.related_intent : null;
  const relatedMarkup = related ? `<section class="related-intent"><h3>Related shared meaning</h3><p><strong>${esc(related.scope || 'Scope unavailable')}</strong></p><p>${esc(related.relationship_statement || '')}</p><dl><dt>Evidence type</dt><dd>${esc(related.relationship_evidence_class || 'Not listed')}</dd><dt>Same native sense across snapshots</dt><dd>${esc(textValue(related.native_sense_identity_across_snapshots) || 'Unknown')}</dd><dt>Shared meaning ID</dt><dd>${esc(related.stable_shared_intent_id || 'Not listed')}</dd></dl></section>` : '';
  const basisText = typeof basis === 'string' ? `<p>${esc(basis)}</p>` : '';
  return `<h3>Source notes</h3>${added ? '<p>Added in this learner edition with source backing.</p>' : ''}${relatedMarkup}${basisText}${currentSenses}${nativeForms}${clarification ? '' : currentRefs}${clarification ? `<h3>Source clarification · same meaning</h3><p>${esc(clarification.uncertainty_note || 'Updated source references without changing this entry’s meaning.')}</p>${sourceReferenceMarkup(clarification.evidence_refs)}` : ''}${historicalMarkup && (replacement || clarification || !isCurrent()) ? `<h3>${isCurrent() ? 'Earlier v1.0 source references' : 'Selected source senses'}</h3>${historicalMarkup}` : ''}${replacement ? `<p>This edition assigns a new meaning or phrasing under a new entry ID. The earlier entry was ${esc(predecessor)}, and its source disagreements remain in the record.</p>` : ''}${basis && typeof basis === 'object' ? `<details><summary>Raw source metadata</summary><pre class="source-basis">${esc(JSON.stringify(basis,null,2))}</pre></details>` : ''}${!basis && !currentRefs && !historicalMarkup ? '<p>No source reference recorded.</p>' : ''}`;
}
function formAliasesMarkup(e) {
  const aliases = (Array.isArray(e.form_aliases) ? e.form_aliases : [])
    .filter(alias => alias && alias.searchable === true && typeof alias.form === 'string' && alias.form.trim());
  if (!aliases.length) return '';
  return `<section class="form-aliases"><h3>Previous spelling</h3>${aliases.map(alias =>
    `<div><p><strong>${esc(alias.form)}</strong>${alias.label ? ` · ${esc(alias.label)}` : ''}</p>${alias.note ? `<p>${esc(alias.note)}</p>` : ''}${sourceReferenceMarkup(alias.source_refs)}</div>`
  ).join('')}</section>`;
}
function exampleMarkup(e) {
  if (successorEdition()) {
    if (e.example_evidence_class !== 'model_proposed' || !e.example || !e.example_translation) return '';
    return `<h3>Example sentence</h3><section class="bound-example"><p>${esc(e.example)}</p><p>${esc(e.example_translation)}</p>${phraseVoiceMarkup(e.example)}</section>`;
  }
  if (!state.curriculum?.context_preview && !state.curriculum?.recommended_meaning_preview) return '';
  const rows = Array.isArray(e.example_bindings) ? e.example_bindings : [];
  if (!rows.length) return `<h3>${interfaceCopy("lesson.example", "Examples")}</h3><p class="example-note">No example sentence is linked to this word yet.</p>`;
  return '<h3>Example sentences</h3><p class="example-note">Audio above covers the base word.</p>' + rows.map(row => {
    const points = Array.from(String(row.form || ''));
    const [start, end] = Array.isArray(row.span) ? row.span : [];
    const valid = Number.isInteger(start) && Number.isInteger(end) && start >= 0 && start < end && end <= points.length && points.slice(start,end).join('') === row.surface;
    const focus = valid ? esc(points.slice(0,start).join('')) + '<mark>' + esc(points.slice(start,end).join('')) + '</mark>' + esc(points.slice(end).join('')) : esc(row.form);
    return `<section class="bound-example"><p>${focus}</p><p>${esc(row.translation)}</p><p class="example-note">${esc(row.slot)} · ${esc(row.example_id)}</p><details><summary>Why this example matches</summary><p>${esc(row.rationale)}</p></details></section>`;
  }).join('');
}
function wordVoiceMarkup(entry, norwegianUrl) {
  const alternatives = Object.hasOwn(wordVoiceClips, entry.candidate_id) ? wordVoiceClips[entry.candidate_id] : null;
  return alternatives && norwegianUrl
    ? voiceComparisonMarkup(entry.form, {...alternatives, no: norwegianUrl})
    : audioMarkup(norwegianUrl, entry.form);
}

function phraseVoiceMarkup(text) {
  if (!Object.hasOwn(phraseVoiceClips, text)) return '';
  return `<section class="lesson-example-audio">
    <strong>${interfaceCopy('lesson.audioComparisons', 'Listen (TTS)')}</strong>
    ${voiceComparisonMarkup(text, phraseVoiceClips[text])}
    <p>${interfaceCopy('lesson.audioComparisonsNote', 'Three text-to-speech voices reading the same Skandisk sentence.')}</p>
  </section>`;
}

function voiceComparisonMarkup(text, sources) {
  const listen = interfaceMessage('words.listenTo', 'Listen to {word}', {word: text});
  const voices = [
    ['source.swedish', 'Swedish', sources.sv],
    ['source.danish', 'Danish', sources.da],
    ['source.bokmal', 'Norwegian Bokmål', sources.no],
  ];
  return `<div class="word-voice-comparison">${voices.map(([key, fallback, url]) => {
    const name = learnerLocale?.message(key) ?? {text: fallback, lang: 'en'};
    const source = safeAudioUrl(url);
    return source ? `<div>
      <span class="word-voice-name" lang="${esc(name.lang)}">${esc(name.text)}</span>
      <button type="button" class="button small secondary reference-play" aria-pressed="false" aria-label="${esc(listen.text)} · ${esc(name.text)}">${interfaceCopy('words.listen', 'Listen ◖))')}</button>
      <audio hidden preload="none" src="${esc(source)}"></audio>
    </div>` : '';
  }).join('')}</div>`;
}

function sourceFormComparisonMarkup(entry) {
  const rows = sourceFormComparisons.filter(row => row.candidate_id === entry.candidate_id && row.target_form === entry.form);
  if (!rows.length) return '';
  const labels = {
    da: ['source.danish', 'Danish'],
    nb: ['source.bokmal', 'Norwegian Bokmål'],
    sv: ['source.swedish', 'Swedish'],
  };
  return `<details class="source-form-comparison">
    <summary>${interfaceCopy('words.compareSourceForms', 'Compare source forms')}</summary>
    <dl>${rows.map(({language, form, witness_ids: witnessIds = []}) => {
      const [key, fallback] = labels[language];
      const name = learnerLocale?.message(key) ?? {text: fallback, lang: 'en'};
      const stem = form.slice(0, -1);
      const spelling = form !== entry.form && stem && stem === entry.form.slice(0, -1)
        ? `${esc(stem)}<mark>${esc(form.at(-1))}</mark>`
        : esc(form);
      return `<dt lang="${esc(name.lang)}">${esc(name.text)}</dt><dd lang="${language}" data-witness-ids="${esc(witnessIds.join(' '))}">${spelling}</dd>`;
    }).join('')}</dl>
  </details>`;
}

function openWord(id) {
  const e = entries().find(e => e.candidate_id === id); if (!e) return;
  const wasOpen = dialog.open;
  const evidenceWasOpen = wasOpen && dialog.querySelector('.entry-evidence')?.open;
  const comparisonWasOpen = wasOpen && dialog.dataset.entryId === id && dialog.querySelector('.source-form-comparison')?.open;
  const scrollTop = dialog.scrollTop;
  dialog.dataset.entryId = id;
  const cautions = Array.isArray(e.cautions) ? e.cautions : textValue(e.cautions).split(/\s*;\s*/).filter(Boolean);
  const audio = wordAudio(e), ipa = wordIpa(e);
  const support = e.country_support || e.selected_source_basis?.country_support;
  const sourceComparison = sourceFormComparisonMarkup(e);
  document.querySelector('#word-content').innerHTML = `<h2 id="word-title" lang="x-skandisk">${esc(e.form)}</h2><span class="tag">${esc(e.pos ? posLabel(e.pos) : 'Type unlisted')}</span> <span class="tag${translated(e) ? '' : ' pending'}">${esc(detailStatusLabel(e))}</span><h3>${unresolved(e) ? interfaceCopy("words.provisionalMeaning", "Provisional meaning (under review)") : interfaceCopy("words.meaningHeading", "Meaning")}</h3><p class="definition" lang="en">${e.english_gloss ? esc(e.english_gloss) : interfaceCopy("words.noEnglish", "No English yet")}</p>${e.english_definition && e.english_definition !== e.english_gloss ? `<p>${esc(e.english_definition)}</p>` : ''}${formAliasesMarkup(e)}${/\bsig$/.test(e.form) ? '<p><span class="tag">Fixed reflexive phrase</span> <strong>sig</strong> is part of this verb, not something to add to other verbs.</p>' : ''}<h3>${interfaceCopy("heading.sounds", "Pronunciation")}</h3>${ipa ? `<p class="ipa">${interfaceCopy("sounds.provisionalIpa", "IPA")} /${esc(ipa)}/</p>` : e.project_ipa ? `<p class="ipa">${interfaceCopy("sounds.projectIpa", "Project IPA")} /${esc(e.project_ipa)}/</p>` : `<p>${interfaceCopy("sounds.noIpa", "No IPA draft yet.")}</p>`}${audio ? `${wordVoiceMarkup(e, audio)}<p class="example-note">${interfaceCopy("sounds.synthNote", "Text-to-speech audio generated from the IPA above.")}</p>` : `<p>${interfaceCopy("sounds.noAudio", "No audio sample for this word yet.")}</p>`}${inflectionMarkup(e)}${exampleMarkup(e)}<h3>${interfaceCopy("words.prerequisites", "Related lessons")}</h3>${Array.isArray(e.prerequisite_lessons) && e.prerequisite_lessons.length ? `<p>${e.prerequisite_lessons.map(validLessonId).filter(id => state.lessons.some(l => l.id === id)).map(id => `<a href="#learn/${esc(id)}">${esc(localizedLesson(state.lessons.find(l => l.id === id)).title)}</a>`).join(' · ') || interfaceCopy("words.noneListed", "None listed.")}</p>` : `<p>${interfaceCopy("words.noneListed", "None listed.")}</p>`}<details class="entry-evidence"><summary>${sourceComparison ? interfaceCopy("words.sourcesAndComparisons", "Sources and comparisons") : interfaceCopy("words.meaningNotes", "Sources & word details")}</summary>${sourceComparison}${e.uncertainty_note ? `<p>${esc(e.uncertainty_note)}</p>` : '<p>Based on the dictionary sources below.</p>'}${support ? `<dl>${Object.entries(support).map(([country,value]) => `<dt>${esc(({sv:'Swedish',da:'Danish',no:'Bokmål',nb:'Bokmål'})[country] || country)}</dt><dd>${esc(textValue(value))}</dd>`).join('')}</dl>` : ''}${meaningEvidenceMarkup(e)}${cautions.length ? `<ul class="caution-list">${cautions.map(c => `<li>${esc(textValue(c))}</li>`).join('')}</ul>` : ''}${isCurrent() ? `<p>${state.curriculum.downloads?.meaning_review ? `<a href="${esc(state.curriculum.downloads.meaning_review)}">Meaning review</a> · ` : ''}<a href="${esc(state.curriculum.downloads?.meaning_overlay || './data/curriculum.json')}">Versioned meaning choices</a></p>` : unresolved(e) ? '<p><a href="./downloads/native-meaning-review.json">Native meaning review</a> · <a href="./downloads/english-semantic-challenge.json">English meaning notes</a></p>' : ''}<dl><dt>${interfaceCopy("words.gender", "Gender")}</dt><dd>${esc(e.grammatical_number === 'plural' ? 'Plural only' : e.gender || 'Not listed')}</dd><dt>${interfaceCopy("words.inflectionClass", "Inflection class")}</dt><dd>${esc(textValue(e.inflection_class).replace(/_/g, ' ') || 'Not listed')}</dd><dt>${interfaceCopy("words.entryId", "Entry ID")}</dt><dd>${esc(e.candidate_id)}</dd>${e.selected_source_basis?.stable_shared_intent_id ? `<dt>Shared meaning ID</dt><dd>${esc(e.selected_source_basis.stable_shared_intent_id)}</dd>` : ''}<dt>${interfaceCopy("words.order", "Order")}</dt><dd>${esc(e.learning_sequence ?? e.sequence ?? 'Not listed')}</dd><dt>${interfaceCopy("words.stream", "Section")}</dt><dd>${esc(textValue(e.stream) || 'Not listed')}</dd></dl></details>${translated(e) ? `<label class="check-label"><input id="learned-check" type="checkbox"${state.learned.includes(id)?' checked':''}> ${interfaceCopy("words.learnAction", "Mark as learned")}</label>` : '<p class="notice">This word is excluded from the Anki deck while its meaning is under review.</p>'}<p class="storage-note">${storageNote()}</p>`;
  document.querySelector('#word-content').insertAdjacentHTML('beforeend', successorReadinessMarkup(e));
  bindVoicePlayers(dialog);
  document.querySelector('#learned-check')?.addEventListener('change', ev => {state.learned = ev.target.checked ? [...new Set([...state.learned,id])] : state.learned.filter(x => x!==id); saveProgress(); if (location.hash.startsWith('#words')) renderWords();});
  if (wasOpen) {
    const evidence = dialog.querySelector('.entry-evidence');
    if (evidence) evidence.open = Boolean(evidenceWasOpen);
    const comparison = dialog.querySelector('.source-form-comparison');
    if (comparison) comparison.open = Boolean(comparisonWasOpen);
    dialog.scrollTop = scrollTop;
  } else {
    dialog.showModal();
  }
}
function projectProposals() {
  const linked = new Map(state.pronunciation.filter(p => p.scope === 'project_candidate').map(p => [p.candidate_id,p]));
  return entries().map(e => ({...linked.get(e.candidate_id), candidate_id:e.candidate_id,form:e.form,english_gloss:e.english_gloss,ipa_proposal:wordIpa(e),audio_url:wordAudio(e),category:wordProposal(e).category || e.pronunciation_record?.category || '',target_phones:wordProposal(e).target_phones || e.pronunciation_record?.target_phones || []})).filter(p => p.ipa_proposal || p.audio_url);
}
function containsPhone(proposal, category) {
  return Array.isArray(proposal.target_phones) && proposal.target_phones.some(phone => typeof phone === 'string' ? phone === category.ipa || phone === category.category_id : phone.category_id === category.category_id || phone.ipa === category.ipa);
}
function usedPhoneCategories(proposals) {
  const supplied = Array.isArray(state.pronunciationMeta.categories) ? state.pronunciationMeta.categories : [];
  return supplied.filter(c => proposals.some(p => containsPhone(p,c)));
}
function articulationMarkup(categories,proposals) {
  const guide = state.articulationGuide;
  return `<details><summary>Browse the ${categories.length} sound categories in this wordlist</summary><div class="phone-guide">${categories.map(c => {
    const item = guide?.entries?.find(g => g.ipa === c.ipa);
    const original = item?.example?.candidate_id;
    const example = proposals.find(p => p.candidate_id === original && containsPhone(p,c)) || proposals.find(p => containsPhone(p,c));
    return `<details class="phone-category"><summary><strong>/${esc(c.ipa)}/</strong><span>${esc(item?.plain_name || c.type)}</span></summary>${item?.how_to_make ? `<p>${esc(item.how_to_make)}</p>` : ''}${item?.common_confusion ? `<p class="example-note">Compare: ${esc(item.common_confusion)}</p>` : ''}${example ? `<p class="phone-example">Try <button class="listen-link" data-guide-entry="${esc(example.candidate_id)}">${esc(example.form)}</button> /${esc(example.ipa_proposal)}/</p>` : ''}<button class="button small secondary" data-phone-category="${esc(c.category_id)}">Words with /${esc(c.ipa)}/ →</button></details>`;
  }).join('')}</div><p class="example-note">Adapted from the <a href="https://www.internationalphoneticassociation.org/content/ipa-chart" target="_blank" rel="noopener noreferrer">2015 IPA chart</a> (<a href="https://www.internationalphoneticassociation.org/IPAcharts/common_files/pdfs/pdfs_IPA_charts_E/IPA_Kiel.pdf" target="_blank" rel="noopener noreferrer">PDF</a>) as a quick reference. <a href="${esc(state.curriculum?.pronunciation_guide_path || './pronunciation-guide.json')}">Guide metadata &amp; sources</a>.</p></details>`;
}
function bindVoicePlayers(container) {
  const referencePlayers = container.querySelectorAll('.reference-play + audio');
  for (const audio of referencePlayers) {
    const button = audio.previousElementSibling;
    const updatePlayback = () => button.setAttribute('aria-pressed', String(!audio.paused && !audio.ended));
    audio.addEventListener('play', updatePlayback);
    audio.addEventListener('pause', updatePlayback);
    audio.addEventListener('ended', updatePlayback);
    button.addEventListener('click', () => {
      if (!audio.paused) {
        audio.pause();
        return;
      }
      for (const other of referencePlayers) if (other !== audio) other.pause();
      audio.play().catch(updatePlayback);
    });
  }
}

function nativeComparisonMarkup(references) {
  if (!references.length) {
    return `<p>${interfaceCopy("sounds.noNative", "No source-language audio clips available.")}</p>`;
  }

  const columns = [
    {language: 'sv', lang: 'sv', key: 'source.swedish', label: 'Swedish'},
    {language: 'da', lang: 'da', key: 'source.danish', label: 'Danish'},
    {language: 'no', lang: 'nb', key: 'source.bokmal', label: 'Norwegian Bokmål'},
  ].map(column => ({
    ...column,
    heading: learnerLocale?.message(column.key) ?? {text: column.label, lang: 'en'},
  }));
  const groups = new Map();
  for (const clip of references) {
    const families = new Set(clip.source_witnesses?.map(witness => witness.intent_family).filter(Boolean));
    // Only a shared, unambiguous source family establishes a comparison row.
    const key = families.size === 1 ? [...families][0] : clip;
    if (!groups.has(key)) groups.set(key, new Map());
    const row = groups.get(key);
    if (!row.has(clip.language)) row.set(clip.language, []);
    row.get(clip.language).push(clip);
  }

  const missing = interfaceCopy("sounds.noAudio", "No audio sample for this word yet.");
  const headers = columns.map(({heading}) => `<th scope="col" lang="${esc(heading.lang)}">${esc(heading.text)}</th>`).join('');
  const rows = [...groups.values()].sort((a, b) => b.size - a.size).map(row => `<tr>${columns.map(column => {
    const clips = row.get(column.language);
    if (!clips) return `<td class="reference-missing"><span aria-hidden="true">—</span><span class="sr-only">${missing}</span></td>`;
    return `<td>${clips.map(clip => {
      const source = safeAudioUrl(clip.audio_url);
      const label = interfaceText('words.listenTo', 'Listen to {word}', {word: clip.form});
      return `<div class="reference-clip">
        <strong lang="${column.lang}">${esc(clip.form)}</strong>
        ${clip.ipa ? `<p>${interfaceCopy('sounds.sourceNotation', 'Source transcription')} /${esc(clip.ipa)}/</p>` : ''}
        ${source ? `<button type="button" class="button small secondary reference-play" aria-pressed="false" aria-label="${label} · ${esc(column.heading.text)}">${interfaceCopy('words.listen', 'Listen ◖))')}</button>
          <audio hidden preload="none" src="${esc(source)}"></audio>` : missing}
      </div>`;
    }).join('')}</td>`;
  }).join('')}</tr>`).join('');
  const notes = [...new Set(references.map(clip => clip.description).filter(Boolean))];
  return `<div class="table-wrap reference-comparison"><table aria-labelledby="native-references"><thead><tr>${headers}</tr></thead><tbody>${rows}</tbody></table></div>${notes.length ? `<ul class="reference-notes" lang="en">${notes.map(note => `<li>${esc(note)}</li>`).join('')}</ul>` : ''}`;
}

function v2PronunciationEntries() {
  if (!state.v2Dict?.entries?.length) return null;
  const mediaVer = v2MediaVersion();
  return state.v2Dict.entries.map(e => ({
    id: e.id,
    form: state.v2Ortho === 'a_o' ? (e.o || e.f.replace(/æ/g, 'ä').replace(/ø/g, 'ö')) : e.f,
    raw_form: e.f,
    english_gloss: e.m,
    ipa_proposal: e.af[0]?.ipa || '',
    variants: e.af[0]?.sv || [],
    audio_url: assetUrl(`./media/v2/skandisk-v2-${encodeURIComponent(e.id)}.mp3`, mediaVer),
    rank: e.r,
  }));
}

function v2ArticulationMarkup(guide) {
  const categories = guide?.categories || [];
  const guideLang = guide?.lang || 'en';
  return `<details open><summary>${interfaceCopy("sounds.v2BrowsePhones", "Browse the {total} Skandisk v2 IPA sounds ({vowels} vowels, {consonants} consonants)", {total: interfaceNumber(categories.length), vowels: interfaceNumber(guide.counts.vowels), consonants: interfaceNumber(guide.counts.consonants)})}</summary><div class="phone-guide">${categories.map(c => {
    const ex = c.examples?.[0];
    const exId = ex ? (resolveV2Entry(ex.id)?.id || ex.id) : '';
    return `<details class="phone-category"><summary><strong>/${esc(c.ipa)}/</strong><span lang="${esc(guideLang)}">${esc(c.plain_name)}</span></summary><p lang="${esc(guideLang)}">${esc(c.how_to_make)}</p>${c.common_confusion ? `<p class="example-note">${interfaceCopy("sounds.v2CompareLabel", "Compare:")} <span lang="${esc(guideLang)}">${esc(c.common_confusion)}</span></p>` : ''}${ex ? `<p class="phone-example">${interfaceCopy("sounds.v2ExampleLabel", "Example:")} <a href="./dictionary.html?id=${esc(exId)}" data-locale-href="./dictionary.html?id=${esc(exId)}" lang="x-skandisk">${esc(ex.form)}</a> /${esc(ex.ipa)}/ <span lang="en">(${esc(ex.meaning)})</span></p>` : ''}<button class="button small secondary" data-phone-category="${esc(c.ipa)}">${interfaceCopy("sounds.v2WordsWith", "Words with /{ipa}/ ({count}) →", {ipa: c.ipa, count: interfaceNumber(c.word_count)})}</button></details>`;
  }).join('')}</div><p class="example-note"><span lang="${esc(guideLang)}">${esc(guide.claim_boundary)}</span> <a href="${esc(assetUrl('./data/v2-pronunciation.json'))}">${interfaceCopy("sounds.v2GuideJson", "v2 guide JSON")}</a>.</p></details>`;
}

function pronunciation() {
  const references = state.pronunciation.filter(p => p.scope === 'native_reference_control');
  const v2Guide = localizedV2Pronunciation();
  const v2Words = v2PronunciationEntries();
  if (v2Guide && v2Words) {
    const guideLang = v2Guide.lang || 'en';
    const vowelKind = interfaceMessage("sounds.vowelKind", "vowel").text;
    const consonantKind = interfaceMessage("sounds.consonantKind", "consonant").text;
    const categories = v2Guide.categories.map(c => ({id: c.ipa, label: `/${c.ipa}/ · ${c.type === 'vowel' ? vowelKind : consonantKind} (${interfaceNumber(c.word_count)})`}));
    main.innerHTML = `${heading('Pronunciation', 'Pronunciation', `Skandisk v2 Norwegian-anchored clear IPA guide, ${interfaceNumber(v2Words.length)} Piper TTS clips, and Swedish, Danish, and Norwegian voice comparisons.`, "sounds")}<section class="panel prose sound-guide"><h2>${interfaceCopy("sounds.v2GuideHeading", "How Skandisk v2 sounds")}</h2><p lang="${esc(guideLang)}">${esc(v2Guide.claim_boundary)}</p><dl>${v2Guide.rules.map(r => `<dt lang="${esc(guideLang)}">${esc(r.title)}</dt><dd><span lang="${esc(guideLang)}">${esc(r.rule)}</span> <span class="example-note" lang="x-skandisk">(${esc(r.examples.join(' · '))})</span></dd>`).join('')}</dl>${v2ArticulationMarkup(v2Guide)}</section><section aria-labelledby="project-proposals"><div class="section-heading"><h2 id="project-proposals">${interfaceCopy("sounds.v2ProjectHeading", "Word audio (Skandisk v2)")}</h2><span class="text-link">${interfaceCopy("sounds.audioCount", "With audio: {count}", {count:interfaceNumber(v2Words.length)})}</span></div><p class="notice">${interfaceCopy("sounds.v2DraftNote", "Every v2 word clip is synthesized directly from its exact v2 IPA using Piper Norwegian Talesyntese medium (automated draft, not validated by native listeners).")}</p><div class="toolbar"><label class="field search-field">${interfaceCopy("sounds.find", "Search sounds")}<input id="pronunciation-search" type="search" placeholder="${interfaceText("sounds.searchPlaceholder", "Word, English meaning, IPA, or concept ID…")}" value="${esc(state.pronunciationSearch)}"></label><label class="field">${interfaceCopy("sounds.category", "Sound")}<select id="pronunciation-category"><option value="">${interfaceText("sounds.all", "All sounds")}</option>${categories.map(c => `<option value="${esc(c.id)}"${c.id === state.pronunciationCategory ? ' selected' : ''}>${esc(c.label)}</option>`).join('')}</select></label><label class="field">${interfaceCopy("sounds.v2LetterSet", "Letter set")}<select id="pronunciation-ortho"><option value="ae_oe"${state.v2Ortho === 'ae_oe' ? ' selected' : ''}>å æ ø</option><option value="a_o"${state.v2Ortho === 'a_o' ? ' selected' : ''}>å ä ö</option></select></label></div><div id="pronunciation-results" aria-live="polite"></div></section><section aria-labelledby="native-references"><div class="section-heading"><h2 id="native-references">${interfaceCopy("sounds.native", "Swedish, Danish & Norwegian voice samples")}</h2><span class="text-link">${interfaceCopy("sounds.clipCount", "Clips: {count}", {count:interfaceNumber(references.length)})}</span></div><p>${interfaceCopy("sounds.nativeDetails", "Synthetic TTS voices reading comparable words in Swedish, Danish, and Norwegian Bokmål (unreviewed drafts; Danish clips use a research-only noncommercial Lessac base).")}</p><details><summary>${interfaceCopy("sounds.openNative", "Show comparison clips")}</summary>${nativeComparisonMarkup(references)}</details></section>`;
    bindVoicePlayers(main);
    document.querySelector('#pronunciation-search').addEventListener('input', e => {state.pronunciationSearch=e.target.value; state.pronunciationPage=1; renderPronunciations();});
    document.querySelector('#pronunciation-category')?.addEventListener('change', e => {state.pronunciationCategory=e.target.value; state.pronunciationPage=1; renderPronunciations();});
    document.querySelector('#pronunciation-ortho')?.addEventListener('change', e => {state.v2Ortho=e.target.value; renderPronunciations();});
    document.querySelectorAll('[data-phone-category]').forEach(b => b.addEventListener('click', () => {state.pronunciationCategory=b.dataset.phoneCategory; state.pronunciationPage=1; document.querySelector('#pronunciation-category').value=state.pronunciationCategory; renderPronunciations(); document.querySelector('#project-proposals').scrollIntoView({block:'start'});}));
    renderPronunciations();
    return;
  }
  const proposals = projectProposals();
  const phoneCategories = usedPhoneCategories(proposals);
  const categories = phoneCategories.length ? phoneCategories.map(c => ({id:c.category_id,label:`/${c.ipa}/ · ${c.type}`,ipa:c.ipa})) : [...new Set(proposals.map(p => textValue(p.category)).filter(Boolean))].sort().map(c => ({id:c,label:c.replace(/_/g,' ')}));
  main.innerHTML = `${heading('Pronunciation', 'Pronunciation', 'Read the IPA guide, listen to text-to-speech clips, and compare Swedish, Danish, and Norwegian voices.', "sounds")}<section class="panel prose sound-guide"><h2>${interfaceCopy("sounds.guide", "How to read the sounds")}</h2><p>${interfaceCopy("sounds.guideIntro", "Sounds are written in IPA between slashes. Listen along while comparing the spelling to the IPA.")}</p><dl><dt>${interfaceCopy("sounds.vowels", "Vowels")}</dt><dd>${interfaceCopy("sounds.vowelDetails", "Watch tongue position (front vs. back) and lip rounding. Spelling is a rough guide, so check the IPA for å, ä, and ø.")}</dd><dt>${interfaceCopy("sounds.stress", "Length & stress")}</dt><dd>${interfaceCopy("sounds.stressDetails", "A colon (ː) marks a long sound and ˈ marks primary stress. Words without those marks haven't been fully marked yet.")}</dd><dt>${interfaceCopy("sounds.consonants", "Consonants")}</dt><dd>${interfaceCopy("sounds.consonantDetails", "Say consonant clusters sound by sound. /ʃ/ and /ç/ only show up in specific words, not every sk or k.")}</dd><dt>${interfaceCopy("sounds.whole", "Base words only")}</dt><dd>${interfaceCopy("sounds.wordDetails", "Audio and IPA apply to the base word shown, not its inflected forms.")}</dd></dl>${phoneCategories.length ? articulationMarkup(phoneCategories,proposals) : ''}</section><section aria-labelledby="project-proposals"><div class="section-heading"><h2 id="project-proposals">${interfaceCopy("sounds.project", "Word audio")}</h2><span class="text-link">${interfaceCopy("sounds.audioCount", "With audio: {count}", {count:interfaceNumber(proposals.filter(p => safeAudioUrl(p.audio_url)).length)})}</span></div><p class="notice">${interfaceCopy("sounds.draftNote", "The IPA and Piper TTS audio clips here are experimental, automated drafts. None have been validated by native listeners.")}</p><div class="toolbar"><label class="field search-field">${interfaceCopy("sounds.find", "Search sounds")}<input id="pronunciation-search" type="search" placeholder="${interfaceText("sounds.searchPlaceholder", "Word, English meaning, IPA, or entry ID…")}" value="${esc(state.pronunciationSearch)}"></label>${categories.length ? `<label class="field">${interfaceCopy("sounds.category", "Sound")}<select id="pronunciation-category"><option value="">${interfaceText("sounds.all", "All sounds")}</option>${categories.map(c => `<option value="${esc(c.id)}"${c.id === state.pronunciationCategory ? ' selected' : ''}>${esc(c.label)}</option>`).join('')}</select></label>` : ''}</div><div id="pronunciation-results" aria-live="polite"></div></section><section aria-labelledby="native-references"><div class="section-heading"><h2 id="native-references">${interfaceCopy("sounds.native", "Swedish, Danish & Norwegian voice samples")}</h2><span class="text-link">${interfaceCopy("sounds.clipCount", "Clips: {count}", {count:interfaceNumber(references.length)})}</span></div><p>${interfaceCopy("sounds.nativeDetails", "Synthetic TTS voices reading comparable words in Swedish, Danish, and Norwegian Bokmål (unreviewed drafts; Danish clips use a research-only noncommercial Lessac base).")}</p><details><summary>${interfaceCopy("sounds.openNative", "Show comparison clips")}</summary>${nativeComparisonMarkup(references)}</details></section>`;
  bindVoicePlayers(main);
  document.querySelector('#pronunciation-search').addEventListener('input', e => {state.pronunciationSearch=e.target.value; state.pronunciationPage=1; renderPronunciations();});
  document.querySelector('#pronunciation-category')?.addEventListener('change', e => {state.pronunciationCategory=e.target.value; state.pronunciationPage=1; renderPronunciations();});
  document.querySelectorAll('[data-guide-entry]').forEach(b => b.addEventListener('click', () => openWord(b.dataset.guideEntry)));
  document.querySelectorAll('[data-phone-category]').forEach(b => b.addEventListener('click', () => {state.pronunciationCategory=b.dataset.phoneCategory; state.pronunciationPage=1; document.querySelector('#pronunciation-category').value=state.pronunciationCategory; renderPronunciations(); document.querySelector('#project-proposals').scrollIntoView({block:'start'});}));
  renderPronunciations();
}
function renderPronunciations() {
  const v2Words = v2PronunciationEntries();
  if (state.v2Pronunciation && v2Words) {
    const q = norm(state.pronunciationSearch).trim();
    const sym = state.pronunciationCategory;
    const found = v2Words.filter(p => (!q || norm([p.form, p.raw_form, p.english_gloss, p.ipa_proposal, p.id].join(' ')).includes(q)) && (!sym || p.ipa_proposal.includes(sym)));
    const pages = Math.max(1, Math.ceil(found.length / PAGE_SIZE));
    state.pronunciationPage = Math.min(state.pronunciationPage, pages);
    const offset = (state.pronunciationPage - 1) * PAGE_SIZE;
    document.querySelector('#pronunciation-results').innerHTML = `<p class="result-summary">${interfaceCopy("sounds.resultCount", "Words: {count}", {count:interfaceNumber(found.length)})}${found.length ? ` · ${interfaceCopy("sounds.resultRange", "Showing {first}–{last}", {first:interfaceNumber(offset+1),last:interfaceNumber(Math.min(offset+PAGE_SIZE,found.length))})}` : ''}</p>${found.length ? `<div class="grid three audio-grid">${found.slice(offset, offset + PAGE_SIZE).map(p => `<article class="panel audio-card"><h3 lang="x-skandisk">${esc(p.form)}</h3><p lang="en">${esc(p.english_gloss)}</p><p class="ipa">/${esc(p.ipa_proposal)}/${p.variants.length ? ` <span class="example-note">[${esc(p.variants.join(', '))}]</span>` : ''}</p>${audioMarkup(p.audio_url, p.form)}<a class="button small secondary" href="./dictionary.html?id=${esc(p.id)}" data-locale-href="./dictionary.html?id=${esc(p.id)}">${interfaceCopy("sounds.v2EntryDetails", "v2 entry details →")}</a></article>`).join('')}</div><div class="pagination"><button id="previous-sounds" class="button small secondary"${state.pronunciationPage===1 ? ' disabled' : ''}>${interfaceCopy("page.previous", "← Previous")}</button><span>${interfaceCopy("page.number", "Page {count} of {total}", {count:interfaceNumber(state.pronunciationPage),total:interfaceNumber(pages)})}</span><button id="next-sounds" class="button small secondary"${state.pronunciationPage===pages ? ' disabled' : ''}>${interfaceCopy("page.next", "Next →")}</button></div>` : `<p class="panel empty">${interfaceCopy("sounds.none", "No matching words. Try another search or clear the sound filter.")}</p>`}`;
    learnerLocale?.apply(document.querySelector('#pronunciation-results'));
    document.querySelector('#previous-sounds')?.addEventListener('click', () => {state.pronunciationPage--;renderPronunciations();});
    document.querySelector('#next-sounds')?.addEventListener('click', () => {state.pronunciationPage++;renderPronunciations();});
    return;
  }
  const q = norm(state.pronunciationSearch).trim();
  const selectedCategory = state.pronunciationMeta.categories?.find(c => c.category_id === state.pronunciationCategory);
  const found = projectProposals().filter(p => (!q || norm([p.form,p.english_gloss,p.ipa_proposal,p.candidate_id].join(' ')).includes(q)) && (!state.pronunciationCategory || (selectedCategory ? containsPhone(p,selectedCategory) : textValue(p.category) === state.pronunciationCategory)));
  const pages = Math.max(1,Math.ceil(found.length/PAGE_SIZE)); state.pronunciationPage = Math.min(state.pronunciationPage,pages);
  const offset = (state.pronunciationPage-1)*PAGE_SIZE;
  document.querySelector('#pronunciation-results').innerHTML = `<p class="result-summary">${interfaceCopy("sounds.resultCount", "Words: {count}", {count:interfaceNumber(found.length)})}${found.length ? ` · ${interfaceCopy("sounds.resultRange", "Showing {first}–{last}", {first:interfaceNumber(offset+1),last:interfaceNumber(Math.min(offset+PAGE_SIZE,found.length))})}` : ''}</p>${found.length ? `<div class="grid three audio-grid">${found.slice(offset,offset+PAGE_SIZE).map(p => `<article class="panel audio-card"><h3>${esc(p.form)}</h3><p lang="en">${esc(p.english_gloss)}</p>${p.ipa_proposal ? `<p class="ipa">/${esc(p.ipa_proposal)}/</p>` : `<p>${interfaceCopy("sounds.noIpa", "No IPA draft yet.")}</p>`}${wordVoiceMarkup(p, p.audio_url)}<button class="button small secondary" data-proposal-entry="${esc(p.candidate_id)}">${interfaceCopy("dictionary", "Word details")} →</button></article>`).join('')}</div><div class="pagination"><button id="previous-sounds" class="button small secondary"${state.pronunciationPage===1 ? ' disabled' : ''}>${interfaceCopy("page.previous", "← Previous")}</button><span>${interfaceCopy("page.number", "Page {count} of {total}", {count:interfaceNumber(state.pronunciationPage),total:interfaceNumber(pages)})}</span><button id="next-sounds" class="button small secondary"${state.pronunciationPage===pages ? ' disabled' : ''}>${interfaceCopy("page.next", "Next →")}</button></div>` : `<p class="panel empty">${interfaceCopy("sounds.none", "No matching words. Try another search or clear the sound filter.")}</p>`}`;
  bindVoicePlayers(document.querySelector('#pronunciation-results'));
  document.querySelectorAll('[data-proposal-entry]').forEach(b => b.addEventListener('click', () => openWord(b.dataset.proposalEntry)));
  document.querySelector('#previous-sounds')?.addEventListener('click', () => {state.pronunciationPage--;renderPronunciations();});
  document.querySelector('#next-sounds')?.addEventListener('click', () => {state.pronunciationPage++;renderPronunciations();});
}
function downloads() {
  if (successorEdition()) {
    const files = successorDownloads();
    const links = [
      ['fresh_apkg', 'downloads.freshDeck', 'New Anki deck', 'downloads.freshDeckDetails', "Use this if you don't already have an older Skandisk deck in Anki."],
      ['upgrade_apkg', 'downloads.upgradeDeck', 'Upgrade existing deck', 'downloads.upgradeDeckDetails', 'Updates an older Skandisk 0.1 or 0.2 deck while keeping your review history. Back up first and check the package notes.'],
      ['frequency_preview_upgrade_apkg', 'downloads.frequencyUpgradeDeck', 'Upgrade from frequency preview', 'downloads.frequencyUpgradeDeckDetails', 'Only if you imported the earlier frequency preview with sentence cards (see package notes).'],
    ].filter(([key]) => files[key]);
    const deckCards = links.map(([key, titleKey, title, descriptionKey, description]) => `<article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.packageKind", "Spaced repetition")}</span><h2>${interfaceCopy(titleKey, title)}</h2><p>${interfaceCopy(descriptionKey, description)}</p><a class="button" href="${esc(files[key])}" download>${interfaceCopy("downloads.downloadAnki", "Download .apkg ↓")}</a></article>`).join('');
    const tsvCard = files.tsv ? `<article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.tableKind", "Plain text table")}</span><h2>${interfaceCopy("downloads.wordlistFile", "Wordlist (.tsv)")}</h2><p>${interfaceCopy("downloads.tsvIntro", "Tab-separated table for spreadsheets or your own flashcard tools.")}</p><a class="button secondary" href="${esc(files.tsv)}" download>${interfaceCopy("downloads.downloadTsv", "Download .tsv ↓")}</a></article>` : '';
    const readmeCard = files.readme ? `<article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.docsKind", "Documentation")}</span><h2>${interfaceCopy("downloads.notes", "Package notes")}</h2><p>${interfaceCopy("downloads.notesDetails", "Import steps, upgrade notes, and what's in the package.")}</p><a class="button secondary" href="${esc(files.readme)}" download>${interfaceCopy("downloads.readNotes", "Read package notes ↓")}</a></article>` : '';
    const manifest = files.manifest ? `<p><a href="${esc(files.manifest)}">${interfaceCopy("about.manifestLink", "Edition & file manifest")}</a></p>` : '';
    const attribution = files.attribution ? `<p><a href="${esc(files.attribution)}">${interfaceCopy("about.attribution", "Source attribution")}</a></p>` : '';
    const auditInfo = dictionaryAuditParams();
    const v2Count = state.v2Dict?.summary?.concepts || 3201;
    const countLabel = interfaceNumber(v2Count);
    const mediaVer = v2MediaVersion();
    const sectionBodyKey = auditInfo.recheck
      ? (auditInfo.hasSequence ? "downloads.v2SectionBodyWithInitial" : "downloads.v2SectionBody")
      : "downloads.v2SectionBodyFresh";
    const sectionBodyFallback = auditInfo.recheck
      ? (auditInfo.hasSequence
          ? "Full v2 release dictionary ({sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; Round {round} same-sample sequence after fixes: {sequence} — residual issues in that sample only, not fresh validation). Meanings, IPA, and Piper TTS audio remain automated drafts and have not yet been validated by native listeners."
          : "Full v2 release dictionary ({sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; passed Round {round} independent same-sample blind recheck at {errors}/{rows} = {auditPct}%). Meanings, IPA, and Piper TTS audio remain automated drafts and have not yet been validated by native listeners.")
      : "Full v2 release dictionary ({sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; passed Round {round} independent blind review at {errors}/{rows} = {auditPct}%). Meanings, IPA, and Piper TTS audio remain automated drafts and have not yet been validated by native listeners.";
    const summaryLinkKey = auditInfo.recheck
      ? (auditInfo.hasSequence ? "downloads.v2LinkSummaryWithInitial" : "downloads.v2LinkSummary")
      : "downloads.v2LinkSummaryFresh";
    const summaryLinkFallback = auditInfo.recheck
      ? (auditInfo.hasSequence
          ? "Build summary & Round {round} same-sample recheck receipt: {sequence} (.json) ↓"
          : "Build summary & Round {round} same-sample recheck receipt (.json) ↓")
      : "Build summary & Round {round} blind review receipt (.json) ↓";
    const sectionParams = auditInfo.recheck && auditInfo.hasSequence
      ? {sharedPct: auditInfo.sharedPct, round: auditInfo.round, sequence: auditInfo.sequence}
      : {sharedPct: auditInfo.sharedPct, round: auditInfo.round, errors: auditInfo.errors, rows: auditInfo.rows, auditPct: auditInfo.auditPct};
    const summaryLinkParams = auditInfo.recheck && auditInfo.hasSequence
      ? {round: auditInfo.round, sequence: auditInfo.sequence}
      : {round: auditInfo.round};
    const aliasIds = Object.keys(state.v2Dict?.aliases || {}).sort();
    const aliasBrowseQuery = aliasIds.length ? `-is:suspended (${aliasIds.map(id => `ConceptId:${id}`).join(' OR ')})` : '';
    const aliasUpgradeMarkup = aliasIds.length ? `<details class="v2-alias-upgrade"><summary>${interfaceCopy("downloads.v2AliasUpgradeSummary", "Upgrading from an earlier v2 deck ({count} retired alias notes)", {count: interfaceNumber(aliasIds.length)})}</summary><p>${interfaceCopy("downloads.v2AliasUpgradeBody", "Before upgrading, back up your Anki collection or export any personal edits that predate this deck revision. Importing skandisk-v2.apkg with Anki’s default “if newer” update policy updates canonical notes whose deck revision is newer while keeping your review history and preserving any private edits you made more recently. The {count} retired duplicate alias notes remain in your collection so no learner history is deleted. To find and optionally suspend (rather than delete) unsuspended retired alias notes in Anki: open Browse, paste the search query below (which excludes already-suspended notes so repeating Ctrl+J cannot unsuspend them), select all matching notes, and press Ctrl+J (Toggle Suspend).", {count: interfaceNumber(aliasIds.length)})}</p><div class="v2-alias-query-row"><code class="v2-alias-query">${esc(aliasBrowseQuery)}</code><button type="button" class="button small secondary v2-alias-copy">${interfaceCopy("downloads.v2AliasCopyBtn", "Copy Anki Browse query")}</button><span class="v2-alias-copy-status" role="status"></span></div><p><strong>${interfaceCopy("downloads.v2AliasMapLabel", "Retired alias → canonical concept IDs:")}</strong></p><ul class="v2-alias-list">${aliasIds.map(aid => {
      const canonId = state.v2Dict.aliases[aid];
      const canonEntry = resolveV2Entry(canonId);
      const canonForm = canonEntry ? ` (<span lang="x-skandisk">${esc(canonEntry.f)}</span>)` : '';
      return `<li><code>${esc(aid)}</code> → <a href="./dictionary.html?id=${esc(canonId)}" data-locale-href="./dictionary.html?id=${esc(canonId)}"><code>${esc(canonId)}</code>${canonForm}</a></li>`;
    }).join('')}</ul></details>` : '';
    main.innerHTML = `${heading('Downloads', 'Study offline with Anki', 'Download the Skandisk v2 Anki deck (with embedded Piper audio) or grab the v2 wordlist and structured release files.', "downloads")}<section id="v2-downloads" class="prose"><h2>${interfaceCopy("downloads.v2SectionHeading", `Skandisk v2 (${countLabel} concepts · current release)`)}</h2><p>${interfaceCopy(sectionBodyKey, sectionBodyFallback, sectionParams)}</p>${aliasUpgradeMarkup}</section><section class="grid three"><article class="panel download-card v2-download-card"><span class="eyebrow">${interfaceCopy("downloads.v2RecommendedKind", "Recommended · Spaced repetition")}</span><h2>${interfaceCopy("downloads.v2AnkiTitle", "Skandisk v2 Anki deck")}</h2><p>${interfaceCopy("downloads.v2AnkiDesc", `All ${countLabel} v2 concepts with embedded Piper TTS MP3 audio, å æ ø & å ä ö spellings, full inflections, IPA, and en/da/sv/no false-friend notes.`)}</p><a class="button" href="${esc(assetUrl('./downloads/v2/skandisk-v2.apkg', mediaVer))}" download>${interfaceCopy("downloads.v2AnkiBtn", "Download v2 .apkg ↓")}</a></article><article class="panel download-card v2-download-card"><span class="eyebrow">${interfaceCopy("downloads.tableKind", "Plain text table")}</span><h2>${interfaceCopy("downloads.v2TsvTitle", "Skandisk v2 wordlist (.tsv)")}</h2><p>${interfaceCopy("downloads.v2TsvDesc", `Tab-separated table of all ${countLabel} concepts for spreadsheets or your own flashcard tools.`)}</p><a class="button secondary" href="${esc(assetUrl('./downloads/v2/skandisk-v2-dictionary.tsv', mediaVer))}" download>${interfaceCopy("downloads.v2TsvBtn", "Download v2 .tsv ↓")}</a></article><article class="panel download-card v2-download-card"><span class="eyebrow">${interfaceCopy("downloads.docsKind", "Documentation")}</span><h2>${interfaceCopy("downloads.v2NotesTitle", "Skandisk v2 package notes")}</h2><p>${interfaceCopy("downloads.v2NotesDesc", "Anki import guide, card fields, Piper TTS provenance, and draft caveats.")}</p><a class="button secondary" href="${esc(assetUrl('./downloads/v2/README.txt', mediaVer))}" download>${interfaceCopy("downloads.v2NotesBtn", "Read v2 notes ↓")}</a></article></section><div class="prose"><ul><li><a href="./dictionary.html" data-locale-href="./dictionary.html">${interfaceCopy("downloads.v2LinkDict", "Browse the interactive v2 Dictionary →")}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-dictionary.jsonl.gz', mediaVer))}" download>${interfaceCopy("downloads.v2LinkJsonl", "Skandisk v2 full release (.jsonl.gz — inflections, IPA, sense IDs & conflicts) ↓")}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-conflicts.json', mediaVer))}" download>${interfaceCopy("downloads.v2LinkConflicts", "Per-language speaker conflict index (.json — English, Danish, Swedish, Norwegian) ↓")}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-summary.json', mediaVer))}" download>${interfaceCopy(summaryLinkKey, summaryLinkFallback, summaryLinkParams)}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-audio-manifest.json', mediaVer))}" download>${interfaceCopy("downloads.v2LinkAudioManifest", `Piper TTS MP3 audio manifest (.json, ${countLabel} clips) ↓`)}</a></li></ul><h2>${interfaceCopy("downloads.legacyHeading", "Legacy 0.4 preview & upgrade decks")}</h2><p>${interfaceCopy("downloads.legacyDesc", "Kept for learners upgrading an earlier Skandisk 0.1 or 0.2 Anki deck.")}</p></div><section class="grid three legacy-decks">${deckCards}${tsvCard}${readmeCard}</section><div class="prose"><h2>${interfaceCopy("downloads.included", "What’s in the download")}</h2><p>${state.v2Dict ? interfaceCopy("downloads.v2SectionHeading", `Skandisk v2 (${countLabel} concepts · current release)`) : esc(editionLabel())}</p>${manifest}${attribution}<p>${interfaceCopy("downloads.progressDetails", "Progress on this site is stored in your browser and doesn't sync with Anki.")}</p></div>`;
    if (aliasIds.length) {
      const copyBtn = main.querySelector('.v2-alias-copy');
      const statusEl = main.querySelector('.v2-alias-copy-status');
      copyBtn?.addEventListener('click', () => {
        const markCopied = () => {
          if (!statusEl) return;
          const msg = interfaceMessage("downloads.v2AliasCopied", "Copied");
          statusEl.lang = msg.lang;
          statusEl.textContent = msg.text;
        };
        if (navigator.clipboard?.writeText) {
          Promise.resolve(navigator.clipboard.writeText(aliasBrowseQuery)).then(markCopied, () => {});
        }
      });
    }
    return;
  }
  const total = entries().length.toLocaleString('en');
  const cards = studyCount().toLocaleString('en');
  const successor = state.curriculum?.recommended_meaning_preview === true;
  const frequency = frequencyPreview();
  const stats = previewStats();
  const added = stats.added;
  const packageCards = successor ? stats.packageNotes.toLocaleString('en') : cards;
  const withheld = entries().filter(unresolved).length;
  const pronunciationCopy = frequency ? 'This add-on includes no new IPA or audio.' : `${stats.citationTargets} base-word IPA targets are drafted (unverified); no new audio is included.`;
  const exampleCopy = frequency ? 'This add-on includes no new examples; earlier preview examples stay as they are.' : stats.examples ? `${stats.examples} example sentences were written from the edition’s chosen forms and grammar rules; source references back the meanings, not the full sentences.` : 'No example sentences are included.';
  const packageCopy = frequency ? `Import the Learner Edition 0.2, expanded preview, and R5 decks first. This ${packageCards}-card add-on updates ${stats.updated} existing notes by ID and adds ${added} new notes.` : successor ? `Import the Learner Edition 0.2 deck first. This ${packageCards}-card add-on keeps ${stats.retained} earlier preview notes, updates ${stats.updated} existing notes by ID, and adds ${added} new notes.` : interfaceMessage("downloads.ankiIntro", "Import the deck into Anki and study in the suggested order. Each card includes its English draft status and word notes.").text;
  const tsvCopy = frequency ? `Contains the same ${packageCards} rows: ${stats.updated} updates and ${added} new entries. The full local wordlist has ${total} entries.` : successor ? `Contains the same ${packageCards} add-on rows (retained, updated, and new). It is not the full ${total}-entry wordlist.` : interfaceMessage("downloads.tsvIntro", "A plain table for spreadsheets or custom flashcard tools. Keep the entry IDs and status columns intact if you edit it.").text;
  const inclusion = frequency ? `This local preview has ${total} entries in total. The add-on includes ${packageCards} notes: ${stats.updated} updates to existing notes and ${added} new entries. Meanings and spellings are automated drafts, with no new inflections, IPA, audio, or examples. ${exampleCopy}` : successor ? `This preview has ${total} entries: 1,913 from Learner Edition 0.2 (including ${stats.updated} updated entries), ${stats.retained} carried over from preview 0.1, and ${added} new entries. The add-on contains ${packageCards} cards. Meanings and spellings remain automated drafts. ${pronunciationCopy} ${exampleCopy}` : interfaceCopy("downloads.historicalInclusion", "The wordlist has {total} entries and the Anki deck has {cards} cards. Meanings, IPA, and audio are experimental, automated drafts; native-speaker agreement and comprehension have not been measured.", {total,cards});
  const importSteps = frequency ? `<li>Import the Learner Edition 0.2 <code>.apkg</code>.</li><li>Import the expanded preview 0.2 <code>.apkg</code>.</li><li>Import the R5 three-card add-on.</li><li>Import this ${packageCards}-card add-on. It updates ${stats.updated} existing notes by ID and adds ${added} new ones without resetting your review history or schedules.</li><li>${pronunciationCopy} ${exampleCopy}</li>` : successor ? `<li>Import the Learner Edition 0.2 <code>.apkg</code> first.</li><li>Import this ${packageCards}-card preview <code>.apkg</code> next. It updates ${stats.updated} existing notes by ID, keeps ${stats.retained} earlier preview notes, and adds ${added} new ones without resetting your schedules.</li><li>${pronunciationCopy} ${exampleCopy}</li>` : `<li><a href="https://apps.ankiweb.net/" target="_blank" rel="noopener noreferrer">${interfaceCopy("downloads.installAnki", "Install Anki")}</a>. ${interfaceCopy("downloads.installFile", "Download the .apkg file above.")}</li><li>${interfaceCopy("downloads.importFile", "In Anki, choose File → Import and select the .apkg file.")}</li><li>${state.curriculum?.context_preview ? 'Back up your collection before importing. Note IDs and card order stay stable, though live Anki Desktop updates have not been tested for this preview. Check the package notes before importing.' : interfaceCopy("downloads.startDeck", "Study new cards in the supplied order. When updating a deck, your review history and schedules are kept. See the package notes.")}</li>`;
  main.innerHTML = `${heading('Downloads', 'Study offline with Anki', 'Import the Skandisk flashcards into Anki, or download the tab-separated wordlist for your own tools.', "downloads")}<section class="grid three"><article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.packageKind", "Spaced repetition")}</span><h2>${successor ? `${packageCards} Anki cards` : interfaceCopy("downloads.deck", "Anki deck")}</h2><p>${packageCopy}</p><a class="button" href="${esc(packageUrl('apkg'))}" download>${interfaceCopy("downloads.downloadAnki", "Download .apkg ↓")}</a><span class="download-meta">${interfaceCopy("downloads.recognitionCount", "Recognition cards: {count}", {count:packageCards})}${successor ? ' · add-on deck' : ` · ${esc(editionLabel())}`}</span></article><article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.tableKind", "Plain text table")}</span><h2>${successor ? `${packageCards}-row wordlist` : interfaceCopy("downloads.wordlistFile", "Wordlist (.tsv)")}</h2><p>${tsvCopy}</p><a class="button secondary" href="${esc(packageUrl('tsv'))}" download>${interfaceCopy("downloads.downloadTsv", "Download .tsv ↓")}</a><span class="download-meta">${successor ? `${packageCards} rows` : interfaceCopy("downloads.studyCount", "Study words: {count}", {count:cards})} · UTF-8 TSV</span></article><article class="panel download-card"><span class="eyebrow">${interfaceCopy("downloads.docsKind", "Documentation")}</span><h2>${interfaceCopy("downloads.notes", "Package notes")}</h2><p>${interfaceCopy("downloads.notesDetails", "Import instructions, what is included, source attribution, and how missing meanings or audio are handled.")}</p><a class="button secondary" href="${esc(packageUrl('readme'))}" download>${interfaceCopy("downloads.readNotes", "Read package notes ↓")}</a><span class="download-meta">${interfaceCopy("downloads.packText", "Plain text · included with this download")}</span></article></section><div class="prose">${withheld ? `<h2>${interfaceCopy("downloads.underReview", "Words under review")}</h2><p>${interfaceCopy("downloads.reviewDescription", "Entries held out of Anki while their meanings are under review: {count}. Filter the wordlist by “Under review” to see them.", {count:interfaceNumber(withheld)})}</p>` : `<h2>Included meanings</h2><p>${interfaceCopy("downloads.meaningNote", "Every entry in this edition has a chosen teaching meaning. Open any word’s details to check source notes and version changes.")}</p>`}${isCurrent() ? `<p><a href="${esc(state.curriculum.site_manifest_path || state.curriculum.site_manifest_url || './site-manifest.json')}">Site file manifest</a> · <a href="./downloads/manifest.json">Curriculum &amp; deck manifest</a></p>` : ''}<h2>${interfaceCopy("downloads.included", "What’s in the download")}</h2><p>${inclusion}</p><h2>${interfaceCopy("downloads.import", "How to import into Anki")}</h2><ol>${importSteps}</ol><p>${interfaceCopy("downloads.progressDetails", "English glosses are teaching aids; source-language senses stay linked to each word. Progress in this browser stays local and does not sync with Anki.")}</p></div>`;
}
function about() {
  const v2Count = state.v2Dict?.summary?.concepts || 3201;
  const countLabel = interfaceNumber(v2Count);
  const auditInfo = dictionaryAuditParams();
  const mediaVer = v2MediaVersion();
  const stats = previewStats();
  const frequency = frequencyPreview();
  const editionDescKey = auditInfo.recheck
    ? (auditInfo.hasSequence ? "about.v2EditionDescWithInitial" : "about.v2EditionDesc")
    : "about.v2EditionDescFresh";
  const editionDescFallback = auditInfo.recheck
    ? (auditInfo.hasSequence
        ? `Skandisk v2 ({count} concepts; {sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; Round {round} same-sample sequence after fixes: {sequence} — residual issues in that sample only, not fresh validation) is the current release across this site. Both å æ ø and å ä ö spellings are equally accepted everywhere. Legacy 0.4 preview and upgrade decks remain available under Downloads for earlier Anki users.`
        : `Skandisk v2 ({count} concepts; {sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; passed Round {round} independent same-sample blind recheck at {errors}/{rows} = {auditPct}%) is the current release across this site. Both å æ ø and å ä ö spellings are equally accepted everywhere. Legacy 0.4 preview and upgrade decks remain available under Downloads for earlier Anki users.`)
    : `Skandisk v2 ({count} concepts; {sharedPct}% shared across Swedish, Danish, and Norwegian; 0% missing inflections or IPA; passed Round {round} independent blind review at {errors}/{rows} = {auditPct}%) is the current release across this site. Both å æ ø and å ä ö spellings are equally accepted everywhere. Legacy 0.4 preview and upgrade decks remain available under Downloads for earlier Anki users.`;
  const summaryLinkKey = auditInfo.recheck
    ? (auditInfo.hasSequence ? "about.v2SummaryLinkWithInitial" : "about.v2SummaryLink")
    : "about.v2SummaryLinkFresh";
  const summaryLinkFallback = auditInfo.recheck
    ? (auditInfo.hasSequence
        ? "Skandisk v2 build & Round {round} same-sample recheck summary ({sequence})"
        : "Skandisk v2 build & Round {round} same-sample recheck summary")
    : "Skandisk v2 build & Round {round} blind review summary";
  const editionDescParams = auditInfo.recheck && auditInfo.hasSequence
    ? {count: countLabel, sharedPct: auditInfo.sharedPct, round: auditInfo.round, sequence: auditInfo.sequence}
    : {count: countLabel, sharedPct: auditInfo.sharedPct, round: auditInfo.round, errors: auditInfo.errors, rows: auditInfo.rows, auditPct: auditInfo.auditPct};
  const summaryLinkParams = auditInfo.recheck && auditInfo.hasSequence
    ? {round: auditInfo.round, sequence: auditInfo.sequence}
    : {round: auditInfo.round};
  const editionDescription = state.v2Dict
    ? `<p>${interfaceCopy(editionDescKey, editionDescFallback, editionDescParams)}</p>`
    : successorEdition() ? `<p>${esc(editionLabel())} is an early preview built from Swedish, Danish, and Norwegian dictionary data. Meanings, examples, and audio are still evolving.</p>` : frequency ? `<p>This is a <strong>local learner preview</strong> with ${frequency.total_entries.toLocaleString('en')} entries. Its ${stats.packageNotes}-card add-on updates ${stats.updated} existing entries and adds ${stats.added} new drafts on top of the 1,960-entry preview.</p>` : state.curriculum?.recommended_meaning_preview ? `<p>This is a <strong>local meaning preview</strong>. It keeps ${stats.retained} earlier preview entries and adds ${stats.added + stats.updated} reviewed meaning updates (${stats.updated} updates to existing entries and ${stats.added} new entries). The ${stats.packageNotes}-card Anki deck is an add-on to Learner Edition 0.2.</p>` : state.curriculum?.context_preview ? '<p>This is a <strong>local context preview</strong>. It keeps Learner Edition 0.2 meanings, entry IDs, study order, and word audio while adding linked example sentences. Unreleased drafts appear on the separate development page.</p>' : isCurrent() ? '<p>This is <strong>Learner Edition 0.2</strong>: a versioned set of meanings, grammar rules, and draft word audio building on the earlier v1.0 preview.</p>' : `<p>${interfaceCopy("about.historicalDescription", "This is the historical v1.0 preview. Its lessons follow v1.0 grammar. Newer editions may change meanings, spellings, grammar, and pronunciation.")}</p>`;
  const pronunciationNote = state.v2Dict || successorEdition() ? interfaceCopy("about.provisionalValidation", "Proposed pronunciations and TTS audio are automated drafts and have not yet been validated by native listeners.") : frequency ? 'This add-on introduces no new IPA or audio and leaves existing sound records unchanged.' : state.curriculum?.recommended_meaning_preview ? `${stats.citationTargets} base-word IPA targets are drafted; other forms remain open and no new audio is included.` : state.curriculum?.context_preview ? 'This preview reuses base-word audio only, with no new sentence audio or native voice clips.' : interfaceCopy("about.nativeClips", "The twelve source-language voice clips are separate from the Skandisk pronunciation drafts.");
  const progressNote = state.curriculum?.recommended_meaning_preview || state.curriculum?.context_preview ? 'On the same origin, this preview shares your Learner Edition 0.2 browser progress. Progress does not transfer automatically between different hosts.' : 'Each edition stores its browser progress separately.';
  const manifestUrl = successorEdition() ? successorDownloads().manifest : state.curriculum.site_manifest_path || state.curriculum.site_manifest_url || './site-manifest.json';
  const attributionUrl = successorEdition() ? successorDownloads().attribution : './downloads/SOURCE_ATTRIBUTION.md';
  const attributionLink = attributionUrl ? `<li><a href="${esc(attributionUrl)}">${interfaceCopy("about.attribution", "Source attribution")}</a></li>` : '';
  main.innerHTML = `${heading('About', 'About Skandisk', state.v2Dict ? `Skandisk v2 (${countLabel} concepts)` : editionLabel(), "about")}<div class="prose"><h2>${interfaceCopy("home.edition", "About this edition")}</h2>${editionDescription}<p>${interfaceCopy("about.skandiskForms", "The lessons cover the grammar and forms in this edition, and every word links back to its source dictionaries.")}</p><p>${interfaceCopy("about.checks", "Automated checks keep the build and dictionary links in sync. Meanings, IPA, and TTS audio are experimental, automated drafts — they have not yet been validated by native listeners, and no comprehension or teaching-effectiveness measurements have been made.")}</p><h2>${interfaceCopy("about.evidence", "Meanings & grammar")}</h2><p>${interfaceCopy("about.meaningDescription", "English definitions and example sentences are here to help you learn. Each word links back to the Swedish, Danish, and Norwegian dictionary entries it came from, including places where the sources disagree.")}</p><h2>${interfaceCopy("about.sounds", "Pronunciation & audio")}</h2><p>${interfaceCopy("about.ipaDescription", "Audio clips are generated from the exact v2 IPA using Piper text-to-speech (Norwegian Talesyntese medium). Rhythm and intonation come from the speech engine.")} ${pronunciationNote}</p><h2>${interfaceCopy("about.progress", "Study order & local progress")}</h2><p>${interfaceCopy("about.studySequence", "The wordlist puts high-frequency everyday vocabulary first — this sequence is an automated starting point, not a tested optimal order. Browser progress stays separate from Anki.")}</p><p>${storageNote()} ${interfaceCopy("about.localOnly", "No account needed. Everything stays in your browser.")}${state.curriculum?.recommended_meaning_preview || state.curriculum?.context_preview ? " " + progressNote : ""}</p><button class="reset-button" id="reset-progress">${interfaceCopy("about.reset", "Reset local progress")}</button><p id="reset-status" class="storage-note" role="status"></p><h2>${interfaceCopy("about.sources", "Sources & manifests")}</h2><p>${interfaceCopy("about.v2SourcesIntro", "Skandisk v2 dictionary files, Anki deck, Piper audio manifest, and audit receipts are published under downloads/v2/ alongside legacy 0.4 upgrade archives.")}</p><ul><li><a href="${esc(assetUrl('./downloads/v2/README.txt', mediaVer))}">${interfaceCopy("downloads.v2NotesTitle", "Skandisk v2 package notes")}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-summary.json', mediaVer))}">${interfaceCopy(summaryLinkKey, summaryLinkFallback, summaryLinkParams)}</a></li><li><a href="${esc(assetUrl('./downloads/v2/skandisk-v2-audio-manifest.json', mediaVer))}">${interfaceCopy("about.v2AudioManifestLink", `Skandisk v2 Piper audio manifest (${countLabel} clips)`)}</a></li><li><a href="${esc(packageUrl('readme'))}">${interfaceCopy("about.legacyNotesLink", "Legacy 0.4 package notes")}</a></li><li><a href="${esc(isCurrent() ? manifestUrl : './downloads/manifest.json')}">${isCurrent() ? interfaceCopy("about.siteManifestLink", "Site file manifest") : interfaceCopy("about.manifestLink", "Edition & file manifest")}</a></li>${attributionLink}<li><a href="${esc(assetUrl('./data/v2-dictionary.json', mediaVer))}" download>${interfaceCopy("about.v2DictJsonLink", "Skandisk v2 dictionary (JSON)")}</a></li><li><a href="https://github.com/0cwa/skandisk/blob/main/PROJECT_STATE.md" target="_blank" rel="noopener noreferrer">${interfaceCopy("about.githubLink", "Project state on GitHub")}</a></li></ul></div>`;
  document.querySelector('#reset-progress').addEventListener('click', () => { state.completed=[]; state.learned=[]; state.quizAnswers={}; progressMigrationComplete = true; saveProgress(); document.querySelector('#reset-status').textContent=interfaceMessage("about.resetDone", "Local progress cleared.").text; });
}
function route({focus = true} = {}) {
  main.querySelectorAll('audio').forEach(a => a.pause());
  const hash = location.hash.slice(1);
  const pathRoute = window.UscanLocalization?.readShareRoute(location.href, document.documentElement.dataset.shareRoutes);
  const [view,id] = (hash && hash !== 'main' ? hash : pathRoute || '').split('/');
  learnerLocale?.syncShareRoute([view, id].filter(Boolean).join('/'));
  const previousAnswer = !focus ? main.querySelector('[data-answer].correct, [data-answer].incorrect')?.dataset.answer : undefined;
  if (focus && dialog.open) dialog.close();
  document.querySelectorAll('.site-header nav a').forEach(a => { const active = a.hash === '#' + (view || 'start'); if (active) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current'); });
  if (view === 'learn') grammarRoute(id, previousAnswer); else if (view === 'words') wordlist(); else if (view === 'pronunciation') pronunciation(); else if (view === 'downloads') downloads(); else if (view === 'about') about(); else overview();
  learnerLocale?.apply(main);
  if (dialog.open) openWord(dialog.dataset.entryId);
  const defaultTitles = {learn:'Grammar',words:'Wordlist',pronunciation:'Pronunciation',downloads:'Downloads',about:'About'};
  const navKeys = {learn:'grammar',words:'words',pronunciation:'pronunciation',downloads:'downloads',about:'about'};
  const title = Object.hasOwn(navKeys, view)
    ? learnerLocale?.message('nav.' + navKeys[view]).text || defaultTitles[view]
    : interfaceMessage('edition', 'Learning guide').text;
  document.title = `${title} · Skandisk`;
  if (focus) {
    window.scrollTo(0,0);
    main.focus({preventScroll:true});
  }
}
document.querySelector('#close-word').addEventListener('click', () => { dialog.querySelectorAll('audio').forEach(a => a.pause()); dialog.close(); });
dialog.addEventListener('close', () => {
  dialog.querySelectorAll('audio').forEach(a => a.pause());
  const returnId = dialog.dataset.returnFocusEntry;
  if (returnId) {
    delete dialog.dataset.returnFocusEntry;
    [...document.querySelectorAll('[data-open-word]')].find(button => button.dataset.openWord === returnId)?.focus();
  }
});
dialog.addEventListener('click', event => { if (event.target === dialog) { const rect = dialog.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close(); } });
window.addEventListener('hashchange', route);
document.addEventListener('uscan:localechange', refreshLearnerLocale);
window.UscanLocalization?.ready().then(controller => {
  learnerLocale = controller;
  return refreshLearnerLocale();
}).catch(() => { /* English remains available. */ });
async function loadJson(path) { const response = await fetch(path); if (!response.ok) throw new Error(`${path}: ${response.status}`); return response.json(); }
async function init() {
  const results = await Promise.allSettled([
    loadJson(assetUrl('./data/curriculum.json')),
    loadJson(assetUrl('./data/pronunciation.json')),
    loadJson(assetUrl('./data/v2-dictionary.json')),
    loadJson(assetUrl('./data/v2-pronunciation.json')),
  ]);
  if (results[0].status === 'fulfilled' && Array.isArray(results[0].value.entries)) {state.curriculum = results[0].value; state.curriculum.entries.sort((a,b) => Number(a.learning_sequence ?? a.sequence ?? Infinity)-Number(b.learning_sequence ?? b.sequence ?? Infinity));} else state.errors.push('curriculum');
  if (results[2].status === 'fulfilled' && Array.isArray(results[2].value.entries)) state.v2Dict = results[2].value;
  if (results[3].status === 'fulfilled' && Array.isArray(results[3].value.categories)) state.v2Pronunciation = results[3].value;
  if (successorEdition()) {
    const [manifest, phrases, comparisons] = await Promise.all([
      loadJson(assetUrl('./data/word-voices.json')).catch(() => null),
      loadJson(assetUrl('./data/phrase-voices.json')).catch(() => null),
      loadJson(assetUrl('./data/source-form-comparisons.json')).catch(() => null),
    ]);
    if (manifest?.schema === 'skandisk_word_voice_index_v1' && manifest.entries) wordVoiceClips = manifest.entries;
    if (phrases?.schema === 'skandisk_phrase_voice_index_v1' && phrases.entries) phraseVoiceClips = phrases.entries;
    if (comparisons?.schema === 'skandisk_source_form_comparisons_v1'
        && comparisons.edition_id === state.curriculum.edition_id && Array.isArray(comparisons.entries)) {
      sourceFormComparisons = comparisons.entries.filter(row => row
        && ['da', 'nb', 'sv'].includes(row.language) && row.slot === 'citation' && typeof row.form === 'string');
    }
  }
  const lessonData = await loadJson(assetUrl('./lessons-v2.json')).catch(() => null)
    || await loadJson(assetUrl(state.curriculum?.lessons_path || (isCurrent() ? './lessons-0.2.json' : './lessons.json'))).catch(() => null);
  if (lessonData) {state.lessonMeta = Array.isArray(lessonData) ? {} : lessonData; state.lessons = Array.isArray(lessonData) ? lessonData : lessonData.lessons || [];}
  if (results[1].status === 'fulfilled') {const data = results[1].value; state.pronunciationMeta = Array.isArray(data) ? {} : data; state.pronunciation = Array.isArray(data) ? data : data.examples || data.entries || [];}
  const lessonPronunciation = await loadJson(assetUrl('./lesson-pronunciation-index.json')).catch(() => null);
  if (lessonPronunciation?.schema === 'skandisk_lesson_pronunciation_index_v1'
      && lessonPronunciation.edition === state.lessonMeta.edition
      && Array.isArray(lessonPronunciation.examples)) {
    state.lessonPronunciationByExample = new Map(lessonPronunciation.examples.map(row =>
      [row.lesson_id + '\u001f' + row.example_text, row]));
  }
  state.pronunciationById = new Map(state.pronunciation.filter(p => p.scope === 'project_candidate').map(p => [p.candidate_id,p]));
  if (isCurrent() && state.curriculum?.pronunciation_guide_path) {
    state.articulationGuide = await loadJson(assetUrl(state.curriculum.pronunciation_guide_path)).catch(() => null);
  }
  await restoreProgress();
  state.completed = state.completed.filter(id => state.lessons.some(l => l.id === id));
  state.quizAnswers = Object.fromEntries(Object.entries(state.quizAnswers).filter(([id, answer]) => {
    const lesson = state.lessons.find(item => item.id === id);
    return lesson && Number.isInteger(answer) && answer >= 0 && answer < lesson.quiz.options.length;
  }));
  state.learned = state.learned.filter(id => entries().some(e => e.candidate_id === id));
  learnerReady = true;
  await refreshLearnerLocale({focus: true});
}
init().catch(() => { main.innerHTML = heading('Skandisk', 'Could not load the learning guide', 'Open this folder through a local web server and reload the page.'); });
