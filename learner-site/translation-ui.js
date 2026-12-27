'use strict';

(function () {
  const form = document.querySelector('#translation-form');
  if (!form) return;
  const source = document.querySelector('#source-language');
  const mode = document.querySelector('#translation-mode');
  const orthoSelect = document.querySelector('#translation-orthography');
  const input = document.querySelector('#source-text');
  const submit = document.querySelector('#translate-submit');
  const output = document.querySelector('#translation-output');
  const status = document.querySelector('#translation-status');
  const summary = document.querySelector('#translation-summary');
  const evidence = document.querySelector('#translation-evidence');
  const evidenceList = document.querySelector('#evidence-list');
  const moreEvidence = document.querySelector('#more-evidence');
  const matches = document.querySelector('#word-matches');
  const matchRows = document.querySelector('#word-match-rows');
  const moreMatches = document.querySelector('#more-word-matches');
  const copyButton = document.querySelector('#copy-output');
  const copyStatus = document.querySelector('#copy-status');
  const MAX = window.UscanV2Translation?.MAX_TEXT_LENGTH || window.UscanTranslation?.MAX_TEXT_LENGTH || 20000;
  const EVIDENCE_PAGE_SIZE = 60;
  let translator = null;
  let examples = {
    sv: 'I dag läser jag boken.',
    da: 'I går sov jeg ikke.',
    nb: 'Jeg ser dere ikke i dag.',
    en: 'bread, car, breakfast',
  };
  let currentResult = null;
  let resultSource = source.value;
  let evidenceLimit = EVIDENCE_PAGE_SIZE;
  let matchLimit = EVIDENCE_PAGE_SIZE;
  let stateKey = 'status.loading';
  let copyKey = null;
  let loadFailed = false;
  let controller = null;
  let loadedConcepts = null;
  let translationTimer;
  let composing = false;
  const formLanguages = ['sv', 'da', 'nb'];
  const REASONS = Object.freeze({
    grammar_contract_unavailable: 'reason.grammarContract', protected_content: 'reason.protected',
    unsupported_punctuation: 'reason.punctuation', unsupported_clause_shape: 'reason.shape',
    unknown_source_word: 'reason.unknown', ambiguous_clause_analysis: 'reason.ambiguity',
    unsupported_predicate: 'reason.predicate',
  });

  const emergencyEnglish = {
    'status.loading': 'Loading translation data…',
    'status.ready': 'Pick a source language and enter text to start.',
    'status.changed': 'Updating the translation…',
    'error.bundle': 'Could not load the translation data. Reload the page to try again — your text is still in the box.',
    'error.request': 'Could not process this text. Check the selected language and character limit.',
    'error.tooLong': 'Text is too long. Use at most {max} characters.',
    'error.unsupported': 'Choose English, Swedish, Danish, or Norwegian Bokmål.',
    'source.limit': 'Up to {max} characters. English supports word lookup.',
    'result.empty': 'Enter some text first',
    'result.draft': 'Word suggestions ready',
    'result.partial': 'Partial draft — some words were not matched',
    'result.ambiguous': 'Needs review — multiple possible meanings',
    'result.unsupported': 'No matching words found',
    'result.summary': 'Matched words: {mapped}. Unmatched or ambiguous: {unresolved}.',
    'result.mapped': 'Suggested match',
    'result.unknown': 'Not in dictionary — left unchanged',
    'result.ambiguousSpan': 'Multiple meanings — left unchanged',
    'result.preserved': 'Kept as written',
    'evidence.meaning': 'Meaning',
    'evidence.entry': 'Entry ID',
    'evidence.intent': 'Meaning ID',
    'evidence.pos': 'Part of speech',
    'evidence.sourceSlot': 'Source form',
    'evidence.targetSlot': 'Target form',
    'evidence.provenance': 'Source records & hashes',
    'evidence.machine': 'Automated match',
    'evidence.none': 'No match found for this word.',
    'evidence.count': 'Showing {shown} of {total} items.',
    'copy.success': 'Copied.',
    'copy.failure': 'Could not copy automatically. Select the text and copy it manually.',
    'target.heading': 'Word lookup',
    'target.warning': 'Looks up words, inflected forms, and phrases in the Skandisk v2 dictionary without sentence grammar. Unknown or ambiguous words stay as typed.',
    'result.legend': 'Highlighted words were either unmatched or had more than one meaning. Check the breakdown below for options.',
    'evidence.description': "Dictionary matches don't read sentence context, so check other meanings below if a word looks off.",
    'controlled.heading': 'Sentence result',
    'controlled.warning': 'Experimental Skandisk v2 draft: handles common Scandinavian clause patterns (SVO, V2, yes/no and wh-questions, negation, modals, and perfect tense). Unsupported sentences stay untouched.',
    'controlled.draft': 'Matched supported sentence patterns',
    'controlled.partial': 'Partial draft — some sentences were left unchanged',
    'controlled.unsupported': 'No sentence matched a supported pattern',
    'controlled.summary': 'Drafted sentences: {drafted}. Left unchanged: {abstained}.',
    'controlled.sentenceDraft': 'Matched a supported pattern',
    'controlled.sentenceAbstained': 'Left unchanged',
    'controlled.legend': 'Highlighted sentences were skipped. See the breakdown below for why.',
    'controlled.evidenceDescription': 'Shows how each part of the sentence matched, plus other dictionary matches.',
    'controlled.evidenceCount': 'Showing {shown} of {total} sentences.',
    'evidence.contextDecisions': 'Matched parts',
    'evidence.selected': 'Used in this sentence',
    'evidence.alternatives': 'Other dictionary matches',
    'evidence.clauseDetails': 'Rule & technical details',
    'reason.grammarContract': 'The sentence rules are missing from this data file.',
    'reason.protected': 'This sentence contains a link, number, email, or code, so it was left untouched.',
    'reason.punctuation': 'This punctuation or sentence type is not supported in sentence mode.',
    'reason.shape': 'This word order or clause shape is not supported in sentence mode.',
    'reason.unknown': 'At least one word in this sentence is not in the supported vocabulary yet.',
    'reason.ambiguity': 'More than one grammar reading is possible, so this sentence was skipped.',
    'reason.predicate': 'This verb or sentence pattern is not supported in sentence mode yet.',
    'reason.fallback': 'This sentence does not match a supported rule.',
    'slot.subject': 'Subject', 'slot.predicate': 'Verb', 'slot.negation': 'Negation',
    'slot.time': 'Time phrase', 'slot.object': 'Object', 'slot.wh': 'Question word',
    'slot.subordinator': 'Subordinator', 'slot.fallback': 'Grammar role',
  };

  function translation(key, params = {}) {
    if (controller) {
      try { return controller.message(key, params); } catch { /* fall back to emergencyEnglish */ }
    }
    let fallbackText = emergencyEnglish[key] || '';
    if (key === 'target.warning' && loadedConcepts) {
      fallbackText = `Looks up words, inflected forms, and phrases in the ${number(loadedConcepts)}-concept Skandisk v2 dictionary without sentence grammar. Unknown or ambiguous words stay as typed.`;
    }
    return {
      text: fallbackText.replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g, (_, name) => String(params[name])),
      lang: 'en', fallback: true, status: 'source',
    };
  }

  function label(element, key, params = {}) {
    const value = translation(key, params);
    element.textContent = value.text;
    element.lang = value.lang;
    element.dataset.translationFallback = String(value.fallback);
    return element;
  }

  function node(tag, text, lang) {
    const element = document.createElement(tag);
    if (text !== undefined && text !== null) element.textContent = String(text);
    if (lang) element.lang = lang;
    return element;
  }

  function number(value) {
    const locale = window.UscanLocalization?.definitions?.[controller?.locale]?.formatLocale || 'en';
    return Number(value).toLocaleString(locale);
  }

  function segmentLabel(segment) {
    return ({mapped: 'result.mapped', ambiguous: 'result.ambiguousSpan', unknown: 'result.unknown', preserved: 'result.preserved'})[segment.status] || 'result.unknown';
  }

  function showStatus(key) {
    stateKey = key;
    status.dataset.state = key.startsWith('error.') ? 'error' : key.split('.')[1];
    status.dataset.mode = mode.value === 'controlled' ? 'controlled_draft' : 'lexical_draft';
    label(status, key, key === 'error.tooLong' ? {max: number(MAX)} : {});
  }

  function candidateDetails(candidate, selected = false) {
    const item = node('li');
    item.dataset.selected = String(selected);
    const title = node('h3', candidate.target_text, 'x-skandisk');
    const badge = label(node('p'), 'evidence.machine');
    badge.className = 'evidence-tag';
    item.append(title, badge);
    if (selected) item.append(label(node('p'), 'evidence.selected'));
    if (candidate.meaning) {
      item.append(label(node('strong'), 'evidence.meaning'), node('p', candidate.meaning, 'en'));
    }
    if (candidate.ipa) {
      item.append(node('p', `/${candidate.ipa}/`, 'en'));
    }
    const metadata = node('dl');
    for (const [key, value] of [
      ['evidence.entry', candidate.candidate_id],
      ['evidence.pos', candidate.pos],
      ['evidence.sourceSlot', candidate.source_slot],
      ['evidence.targetSlot', candidate.target_slot],
    ]) {
      if (value !== null && value !== undefined && value !== '') {
        metadata.append(label(node('dt'), key), node('dd', value, 'en'));
      }
    }
    item.append(metadata);
    const provenance = node('details');
    provenance.append(label(node('summary'), 'evidence.provenance'));
    const records = {
      mapping_id: candidate.id,
      concept_id: candidate.candidate_id,
      evidence_class: candidate.evidence_class,
      source_kind: candidate.source_kind,
      label: candidate.label,
      native_equivalents: candidate.native_equivalents,
      conflicts_count: candidate.conflicts_count,
    };
    provenance.append(node('pre', JSON.stringify(records, null, 2), 'en'));
    item.append(provenance);
    return item;
  }

  function renderMode() {
    const controlled = mode.value === 'controlled';
    label(document.querySelector('#target-heading'), controlled ? 'controlled.heading' : 'target.heading');
    label(document.querySelector('#translation-warning'), controlled ? 'controlled.warning' : 'target.warning');
    label(document.querySelector('#translation-legend'), controlled ? 'controlled.legend' : 'result.legend');
    label(document.querySelector('#evidence-description'), controlled ? 'controlled.evidenceDescription' : 'evidence.description');
    document.querySelector('[data-i18n="controlled.scope"]').hidden = !controlled;
    const example = document.querySelector('#translation-example');
    example.textContent = examples[source.value] || '';
    example.lang = source.value;
    document.querySelector('#use-example').disabled = !examples[source.value];
    example.parentElement.hidden = !examples[source.value];
  }

  function renderSentenceEvidence() {
    const sentences = currentResult.sentences || [];
    evidence.hidden = sentences.length === 0;
    for (const sentence of sentences.slice(0, evidenceLimit)) {
      const item = node('li');
      item.dataset.sentenceStatus = sentence.status;
      const heading = node('h3');
      heading.append(node('span', sentence.sourceText, resultSource));
      if (sentence.status === 'draft') heading.append(node('span', ' → '), node('span', sentence.targetText, 'x-skandisk'));
      item.append(heading, label(node('p'), sentence.status === 'draft' ? 'controlled.sentenceDraft' : 'controlled.sentenceAbstained'));
      const reasons = node('ul');
      reasons.className = 'sentence-reasons';
      for (const code of sentence.reasonCodes || []) {
        const reason = label(node('li'), REASONS[code] || 'reason.fallback');
        reason.dataset.reasonCode = code;
        reasons.append(reason);
      }
      if ((sentence.reasonCodes || []).length) item.append(reasons);
      if ((sentence.decisions || []).length) {
        item.append(label(node('h4'), 'evidence.contextDecisions'));
        const decisions = node('ul');
        decisions.className = 'context-decisions';
        for (const decision of sentence.decisions) {
          const choice = node('li');
          choice.className = 'context-decision';
          choice.dataset.slot = decision.slot;
          choice.dataset.selectedMappingId = decision.selectedMappingId;
          const slotKey = ({
            subject: 'slot.subject', predicate: 'slot.predicate', verb: 'slot.predicate',
            negation: 'slot.negation', time: 'slot.time', temporal: 'slot.time',
            object: 'slot.object', wh: 'slot.wh', subordinator: 'slot.subordinator',
          })[decision.slot] || 'slot.fallback';
          const choiceText = node('p');
          choiceText.append(label(node('strong'), slotKey), node('span', ': '),
            node('span', decision.sourceText, resultSource), node('span', ' → '), node('span', decision.targetText, 'x-skandisk'));
          choice.append(choiceText);
          if (decision.candidates?.length) {
            const details = node('details');
            details.append(label(node('summary'), 'evidence.alternatives'));
            const alternatives = node('ul');
            alternatives.className = 'candidate-list';
            for (const candidate of decision.candidates) {
              alternatives.append(candidateDetails(candidate, candidate.id === decision.selectedMappingId));
            }
            details.append(alternatives);
            choice.append(details);
          }
          decisions.append(choice);
        }
        item.append(decisions);
      }
      const technical = node('details');
      technical.append(label(node('summary'), 'evidence.clauseDetails'));
      technical.append(node('pre', JSON.stringify({
        sourceStart: sentence.sourceStart, sourceEnd: sentence.sourceEnd,
        reasonCodes: sentence.reasonCodes, ruleIds: sentence.ruleIds,
        evidenceClass: sentence.evidenceClass, frame: sentence.frame,
        decisions: (sentence.decisions || []).map(({slot, selectedMappingId, candidateId, sourceSlot, targetSlot, ruleIds}) =>
          ({slot, selectedMappingId, candidateId, sourceSlot, targetSlot, ruleIds})),
      }, null, 2), 'en'));
      item.append(technical);
      evidenceList.append(item);
    }
    label(document.querySelector('#evidence-count'), 'controlled.evidenceCount',
      {shown: number(Math.min(evidenceLimit, sentences.length)), total: number(sentences.length)});
    moreEvidence.hidden = evidenceLimit >= sentences.length;
    const lexical = currentResult.lexicalSuggestions;
    const container = document.querySelector('#lexical-suggestions');
    const lexicalOutput = document.querySelector('#lexical-suggestions-output');
    lexicalOutput.replaceChildren();
    container.hidden = !lexical?.text;
    if (lexical?.text) {
      for (const segment of lexical.segments) {
        const span = node('span', segment.targetText, segment.status === 'mapped' ? 'x-skandisk' : resultSource);
        span.className = 'translation-span-' + segment.status;
        lexicalOutput.append(span);
      }
    }
  }

  function renderEvidence() {
    evidenceList.replaceChildren();
    document.querySelector('#lexical-suggestions').hidden = true;
    document.querySelector('#lexical-suggestions-output').replaceChildren();
    if (!currentResult) { evidence.hidden = true; return; }
    if (currentResult.mode === 'controlled_draft') { renderSentenceEvidence(); return; }
    const spans = currentResult.segments.filter(segment => segment.status !== 'preserved');
    evidence.hidden = spans.length === 0;
    for (const segment of spans.slice(0, evidenceLimit)) {
      const item = node('li');
      const heading = node('h3');
      heading.append(node('span', segment.sourceText, resultSource));
      if (segment.status === 'mapped') {
        heading.append(node('span', ' → '), node('span', segment.targetText, 'x-skandisk'));
      }
      item.append(heading, label(node('p'), segmentLabel(segment)));
      if (segment.candidates.length) {
        const candidates = node('ul');
        candidates.className = 'candidate-list';
        segment.candidates.forEach(candidate => candidates.append(candidateDetails(candidate)));
        item.append(candidates);
      } else {
        item.append(label(node('p'), 'evidence.none'));
      }
      evidenceList.append(item);
    }
    label(document.querySelector('#evidence-count'), 'evidence.count',
      {shown: number(Math.min(evidenceLimit, spans.length)), total: number(spans.length)});
    moreEvidence.hidden = evidenceLimit >= spans.length;
  }

  function renderMatches() {
    matchRows.replaceChildren();
    const lexical = currentResult?.lexicalSuggestions || currentResult;
    const seen = new Set();
    let more = false;
    const addCandidateRow = (sourceText, candidate) => {
      const key = [sourceText.toLocaleLowerCase(resultSource), candidate.id].join('\0');
      if (seen.has(key)) return;
      seen.add(key);
      if (matchRows.childElementCount >= matchLimit) { more = true; return; }
      const row = node('tr');
      const inputCell = node('th', sourceText, resultSource);
      inputCell.scope = 'row';
      row.append(inputCell, node('td', candidate.target_text, 'x-skandisk'));
      const ne = candidate.native_equivalents || {};
      for (const language of formLanguages) {
        row.append(node('td', (ne[language] || []).join(' / ') || '—', language));
      }
      row.append(node('td', candidate.meaning || '—', 'en'));
      matchRows.append(row);
    };

    if (currentResult?.mode === 'controlled_draft') {
      for (const sentence of currentResult.sentences || []) {
        for (const decision of sentence.decisions || []) {
          const chosen = (decision.candidates || []).find(c => c.id === decision.selectedMappingId) || decision.candidates?.[0];
          if (chosen) addCandidateRow(decision.sourceText, chosen);
          if (more) break;
        }
        if (more) break;
      }
    }
    if (!more && lexical?.segments) {
      for (const segment of lexical.segments) {
        for (const candidate of segment.candidates || []) {
          addCandidateRow(segment.sourceText, candidate);
          if (more) break;
        }
        if (more) break;
      }
    }
    matches.hidden = !matchRows.childElementCount;
    moreMatches.hidden = !more;
  }

  function renderResult() {
    renderMode();
    output.replaceChildren();
    output.dataset.mode = currentResult?.mode || (mode.value === 'controlled' ? 'controlled_draft' : 'lexical_draft');
    summary.hidden = !currentResult || currentResult.status === 'empty';
    const hasResultText = Boolean(currentResult?.text && currentResult.status !== 'empty');
    output.hidden = !hasResultText;
    copyButton.disabled = !hasResultText;
    document.querySelector('#translation-legend').hidden = !hasResultText;
    if (currentResult) {
      if (currentResult.segments.map(segment => segment.targetText).join('') !== currentResult.text) {
        throw new Error('Output partition mismatch');
      }
      for (const segment of currentResult.segments) {
        const span = node('span', segment.targetText, segment.status === 'mapped' ? 'x-skandisk' : resultSource);
        span.className = 'translation-span-' + segment.status;
        if (currentResult.mode === 'controlled_draft' && Number.isInteger(segment.sentenceIndex)) {
          span.dataset.sentenceIndex = String(segment.sentenceIndex);
          span.title = translation(segment.status === 'mapped' ? 'controlled.sentenceDraft' : 'controlled.sentenceAbstained').text;
        } else span.title = translation(segmentLabel(segment)).text;
        output.append(span);
      }
      if (currentResult.mode === 'controlled_draft') {
        label(summary, 'controlled.summary', {
          drafted: number(currentResult.sentences.filter(sentence => sentence.status === 'draft').length),
          abstained: number(currentResult.sentences.filter(sentence => sentence.status === 'abstained').length),
        });
      } else {
        const mapped = currentResult.segments.filter(segment => segment.status === 'mapped').length;
        const unresolved = currentResult.segments.filter(segment => ['unknown', 'ambiguous'].includes(segment.status)).length;
        label(summary, 'result.summary', {mapped: number(mapped), unresolved: number(unresolved)});
      }
    }
    renderEvidence();
    renderMatches();
    if (copyKey) label(copyStatus, copyKey);
    else copyStatus.textContent = '';
    showStatus(stateKey);
  }

  function clearResult(nextStatus) {
    clearTimeout(translationTimer);
    currentResult = null;
    copyKey = null;
    evidenceLimit = EVIDENCE_PAGE_SIZE;
    matchLimit = EVIDENCE_PAGE_SIZE;
    stateKey = nextStatus;
    renderResult();
    form.dispatchEvent(new Event('uscan:translationreset'));
  }

  input.maxLength = MAX;
  status.removeAttribute('data-i18n');
  function scheduleDraft() {
    if (!composing && translator && input.value.trim()) {
      translationTimer = setTimeout(translateCurrent, 200);
    }
  }
  function onInputChanged() {
    clearResult(loadFailed ? 'error.bundle' : !translator ? 'status.loading'
      : input.value.trim() ? 'status.changed' : 'status.ready');
    scheduleDraft();
  }
  mode.addEventListener('change', () => onInputChanged());
  orthoSelect?.addEventListener('change', () => {
    controller?.setPracticeSpelling?.(orthoSelect.value);
    if (input.value.trim() && translator) translateCurrent();
  });
  source.addEventListener('change', () => {
    input.lang = source.value;
    mode.querySelector('[value="controlled"]').disabled = source.value === 'en';
    if (source.value === 'en') mode.value = 'lexical';
    onInputChanged();
  });
  input.addEventListener('input', onInputChanged);
  input.addEventListener('compositionstart', () => {
    composing = true;
    clearTimeout(translationTimer);
  });
  input.addEventListener('compositionend', () => {
    composing = false;
    onInputChanged();
  });
  document.querySelector('#clear-input').addEventListener('click', () => {
    input.value = '';
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.ready' : 'status.loading');
    input.focus();
  });
  document.querySelector('#use-example').addEventListener('click', () => {
    if (!examples[source.value]) return;
    input.value = examples[source.value];
    onInputChanged();
    input.focus();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    translateCurrent();
  });
  function translateCurrent() {
    clearTimeout(translationTimer);
    if (composing) return;
    if (!translator) { showStatus('error.bundle'); return; }
    try {
      const orthography = orthoSelect?.value === 'a_o' ? 'a_o' : 'ae_oe';
      const request = {sourceLanguage: source.value, text: input.value, orthography};
      const selectedMode = mode.value;
      const result = translator.translate({...request, mode: selectedMode});
      const expectedMode = mode.value === 'controlled' ? 'controlled_draft' : 'lexical_draft';
      if (result.mode !== expectedMode || result.completeTranslation !== false) {
        throw new Error('Unsupported result contract');
      }
      currentResult = result;
      resultSource = source.value;
      stateKey = (result.mode === 'controlled_draft' && result.status !== 'empty' ? 'controlled.' : 'result.') + result.status;
      evidenceLimit = EVIDENCE_PAGE_SIZE;
      matchLimit = EVIDENCE_PAGE_SIZE;
      copyKey = null;
      renderResult();
      form.dispatchEvent(new CustomEvent('uscan:translation', {detail: {
        request,
        controlled: () => selectedMode === 'controlled' ? result : translator.translate({...request, mode: 'controlled'}),
      }}));
    } catch (error) {
      const key = error.code === 'input_too_long' ? 'error.tooLong'
        : error.code === 'unsupported_language' ? 'error.unsupported' : 'error.request';
      clearResult(key);
    }
  }
  moreEvidence.addEventListener('click', () => {
    evidenceLimit += EVIDENCE_PAGE_SIZE;
    renderEvidence();
  });
  moreMatches.addEventListener('click', () => {
    matchLimit += EVIDENCE_PAGE_SIZE;
    renderMatches();
  });
  copyButton.addEventListener('click', async () => {
    if (!currentResult) return;
    const copiedResult = currentResult;
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(copiedResult.text);
      if (currentResult !== copiedResult) return;
      copyKey = 'copy.success';
    } catch {
      if (currentResult !== copiedResult) return;
      copyKey = 'copy.failure';
    }
    label(copyStatus, copyKey);
  });
  document.addEventListener('uscan:localechange', () => {
    label(document.querySelector('#input-limit'), 'source.limit', {max: number(MAX)});
    renderResult();
  });

  async function initialize() {
    async function loadJson(path) {
      const ver = document.documentElement?.dataset?.assetVersion || '';
      const url = window.UscanLocalization?.assetUrl ? window.UscanLocalization.assetUrl(path, ver) : path;
      const response = await fetch(url);
      if (!response.ok) throw new Error('Translation data unavailable');
      return response.json();
    }
    window.UscanLocalization?.ready().then(value => {
      controller = value;
      label(document.querySelector('#input-limit'), 'source.limit', {max: number(MAX)});
      renderResult();
    }).catch(() => { /* The English labels remain available. */ });
    renderMode();
    label(document.querySelector('#input-limit'), 'source.limit', {max: number(MAX)});
    try {
      const bundle = await loadJson('./data/v2-translation.json');
      loadedConcepts = bundle?.stats?.concepts || bundle?.concepts?.length || null;
      translator = window.UscanV2Translation.createTranslator(bundle);
      source.querySelector('[value="en"]').disabled = false;
      renderMode();
      submit.disabled = false;
      showStatus('status.ready');
      scheduleDraft();
    } catch {
      loadFailed = true;
      submit.disabled = true;
      showStatus('error.bundle');
    }
  }
  initialize().catch(() => { loadFailed = true; showStatus('error.bundle'); });
})();
