'use strict';

(function () {
  const form = document.querySelector('#translation-form');
  if (!form) return;
  const source = document.querySelector('#source-language');
  const mode = document.querySelector('#translation-mode');
  const input = document.querySelector('#source-text');
  const submit = document.querySelector('#translate-submit');
  const output = document.querySelector('#translation-output');
  const status = document.querySelector('#translation-status');
  const summary = document.querySelector('#translation-summary');
  const evidence = document.querySelector('#translation-evidence');
  const evidenceList = document.querySelector('#evidence-list');
  const moreEvidence = document.querySelector('#more-evidence');
  const copyButton = document.querySelector('#copy-output');
  const copyStatus = document.querySelector('#copy-status');
  const MAX = window.UscanTranslation?.MAX_TEXT_LENGTH || 20000;
  const EVIDENCE_PAGE_SIZE = 60;
  let translator = null;
  let examples = {};
  let currentResult = null;
  let resultSource = source.value;
  let evidenceLimit = EVIDENCE_PAGE_SIZE;
  let stateKey = 'status.loading';
  let copyKey = null;
  let loadFailed = false;
  let controller = null;
  const REASONS = Object.freeze({
    grammar_contract_unavailable: 'reason.grammarContract', protected_content: 'reason.protected',
    unsupported_punctuation: 'reason.punctuation', unsupported_clause_shape: 'reason.shape',
    unknown_source_word: 'reason.unknown', ambiguous_clause_analysis: 'reason.ambiguity',
    unsupported_predicate: 'reason.predicate',
  });

  // A failed catalog fetch must not turn a usable English page into a blank
  // interface. Static labels already exist in HTML; these are its dynamic peers.
  const emergencyEnglish = {
    'status.loading': 'Loading translation data…',
    'status.ready': 'Choose a source language and enter text to begin.',
    'status.changed': 'The input changed. Create a new draft to see the current result.',
    'error.bundle': 'Translation data could not be loaded or validated. Reload the page to try again. Your input is still available.',
    'error.request': 'This request could not be processed. Check the source language and text length.',
    'error.tooLong': 'The input is too long. Use at most {max} characters.',
    'error.unsupported': 'Choose Swedish, Danish, or Norwegian Bokmål. Other source languages are not supported.',
    'source.limit': 'Up to {max} characters. Choose the source language explicitly; Nynorsk is not supported in this version.',
    'result.empty': 'No text entered',
    'result.draft': 'Draft suggestions available',
    'result.partial': 'Partial draft — review unresolved text',
    'result.ambiguous': 'Alternative meanings need review',
    'result.unsupported': 'No supported replacement found',
    'result.summary': 'Suggested replacements: {mapped}. Unresolved spans: {unresolved}.',
    'result.mapped': 'Proposed mapping',
    'result.unknown': 'Unsupported — kept unchanged',
    'result.ambiguousSpan': 'Ambiguous — kept unchanged',
    'result.preserved': 'Preserved text',
    'evidence.meaning': 'Meaning scope',
    'evidence.entry': 'Entry ID',
    'evidence.intent': 'Intent ID',
    'evidence.pos': 'Part of speech',
    'evidence.sourceSlot': 'Source form slot',
    'evidence.targetSlot': 'Target form slot',
    'evidence.provenance': 'Source records and hashes',
    'evidence.machine': 'Machine-proposed mapping',
    'evidence.none': 'No candidate is available for this span.',
    'evidence.count': 'Showing {shown} of {total} text spans.',
    'copy.success': 'Draft copied. Review unresolved text before use.',
    'copy.failure': 'Copying is unavailable. Select and copy the draft manually.',
    'target.heading': 'Lexical draft',
    'target.warning': 'This is a lexical drafting tool. A matched word does not establish the intended sense, sentence grammar, or a complete translation. Unresolved text stays unchanged.',
    'result.legend': 'Highlighted spans need review. See the choices below for meanings and provenance.',
    'evidence.description': 'Mappings are machine-proposed and tied to versioned source records. An alternative shown here has not been selected from sentence context. Meaning descriptions below are in English.',
    'controlled.heading': 'Controlled sentence draft',
    'controlled.warning': 'Only explicitly supported clause patterns are rewritten. Other sentences stay wholly unchanged. A matched pattern is a machine draft, not a claim of complete translation or general understanding.',
    'controlled.draft': 'Drafted within supported clause patterns',
    'controlled.partial': 'Partial sentence draft — review unchanged sentences',
    'controlled.unsupported': 'No sentence matched a supported pattern',
    'controlled.summary': 'Drafted sentences: {drafted}. Sentences left unchanged: {abstained}.',
    'controlled.sentenceDraft': 'Matched a supported clause pattern',
    'controlled.sentenceAbstained': 'Sentence left unchanged',
    'controlled.legend': 'Highlighted sentences were left unchanged. Sentence checks explain the matched pattern or why the tool abstained.',
    'controlled.evidenceDescription': 'These checks select grammatical roles and existing forms within a small set of patterns. They do not establish general sense disambiguation. Lexical evidence and alternatives remain attached to each choice.',
    'controlled.evidenceCount': 'Showing {shown} of {total} sentences.',
    'evidence.contextDecisions': 'Context choices',
    'evidence.selected': 'Selected for this clause pattern',
    'evidence.alternatives': 'Retained lexical alternatives',
    'evidence.clauseDetails': 'Pattern rules and decision details',
    'reason.grammarContract': 'The required grammar rules are unavailable in this data version.',
    'reason.protected': 'This sentence contains protected content, such as a link or code.',
    'reason.punctuation': 'The punctuation or sentence type is outside the supported patterns.',
    'reason.shape': 'The word order or clause structure is outside the supported patterns.',
    'reason.unknown': 'At least one source word has no supported analysis.',
    'reason.ambiguity': 'More than one clause analysis remains possible.',
    'reason.predicate': 'This verb or argument pattern is not licensed for sentence transfer.',
    'reason.fallback': 'This sentence is outside the supported transfer rules.',
    'slot.subject': 'Subject', 'slot.predicate': 'Verb', 'slot.negation': 'Negation',
    'slot.time': 'Time expression', 'slot.object': 'Object', 'slot.fallback': 'Grammatical role',
  };

  function translation(key, params = {}) {
    if (controller) return controller.message(key, params);
    return {text: (emergencyEnglish[key] || '').replace(/\{([A-Za-z][A-Za-z0-9_]*)\}/g, (_, name) => String(params[name])),
      lang: 'en', fallback: true, status: 'source'};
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
    const metadata = node('dl');
    for (const [key, value] of [
      ['evidence.entry', candidate.candidate_id],
      ['evidence.intent', candidate.intent_id],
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
    const records = {mapping_id: candidate.id, evidence_class: candidate.evidence_class,
      source_kind: candidate.source_kind, origin: candidate.origin,
      target_evidence_class: candidate.target_evidence_class,
      source_refs: candidate.source_refs, input_ref: candidate.input_ref};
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
    const example = document.querySelector('#translation-example');
    example.textContent = examples[source.value] || '';
    example.lang = source.value;
    document.querySelector('#use-example').disabled = !examples[source.value];
    example.parentElement.hidden = !examples[source.value];
  }

  function renderSentenceEvidence() {
    const sentences = currentResult.sentences;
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
      for (const code of sentence.reasonCodes) {
        const reason = label(node('li'), REASONS[code] || 'reason.fallback');
        reason.dataset.reasonCode = code;
        reasons.append(reason);
      }
      if (sentence.reasonCodes.length) item.append(reasons);
      if (sentence.decisions.length) {
        item.append(label(node('h4'), 'evidence.contextDecisions'));
        const decisions = node('ul');
        decisions.className = 'context-decisions';
        for (const decision of sentence.decisions) {
          const choice = node('li');
          choice.className = 'context-decision';
          choice.dataset.slot = decision.slot;
          choice.dataset.selectedMappingId = decision.selectedMappingId;
          const slotKey = ({subject:'slot.subject', predicate:'slot.predicate', verb:'slot.predicate',
            negation:'slot.negation', time:'slot.time', temporal:'slot.time', object:'slot.object'})[decision.slot] || 'slot.fallback';
          const choiceText = node('p');
          choiceText.append(label(node('strong'), slotKey), node('span', ': '),
            node('span', decision.sourceText, resultSource), node('span', ' → '), node('span', decision.targetText, 'x-skandisk'));
          choice.append(choiceText);
          if (decision.candidates?.length) {
            const details = node('details');
            details.append(label(node('summary'), 'evidence.alternatives'));
            const alternatives = node('ul');
            alternatives.className = 'candidate-list';
            for (const candidate of decision.candidates) alternatives.append(candidateDetails(candidate, candidate.id === decision.selectedMappingId));
            details.append(alternatives);
            choice.append(details);
          }
          decisions.append(choice);
        }
        item.append(decisions);
      }
      const technical = node('details');
      technical.append(label(node('summary'), 'evidence.clauseDetails'));
      technical.append(node('pre', JSON.stringify({sourceStart: sentence.sourceStart, sourceEnd: sentence.sourceEnd,
        reasonCodes: sentence.reasonCodes, ruleIds: sentence.ruleIds,
        evidenceClass: sentence.evidenceClass, tense: sentence.tense, frame: sentence.frame,
        grammarInputRefs: sentence.grammarInputRefs, predicateInputRefs: sentence.predicateInputRefs,
        predicateScopeInputRef: sentence.predicateScopeInputRef,
        decisions: sentence.decisions.map(({slot, selectedMappingId, candidateId, sourceSlot, targetSlot, ruleIds}) =>
          ({slot, selectedMappingId, candidateId, sourceSlot, targetSlot, ruleIds}))}, null, 2), 'en'));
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
      if (currentResult.segments.map(segment => segment.targetText).join('') !== currentResult.text) throw new Error('Output partition mismatch');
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
    if (copyKey) label(copyStatus, copyKey);
    else copyStatus.textContent = '';
    showStatus(stateKey);
  }

  function clearResult(nextStatus) {
    currentResult = null;
    copyKey = null;
    evidenceLimit = EVIDENCE_PAGE_SIZE;
    stateKey = nextStatus;
    renderResult();
  }

  input.maxLength = MAX;
  status.removeAttribute('data-i18n'); // This status is dynamic after startup.
  mode.addEventListener('change', () => {
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.changed' : 'status.loading');
  });
  source.addEventListener('change', () => {
    input.lang = source.value;
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.changed' : 'status.loading');
  });
  input.addEventListener('input', () => {
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.changed' : 'status.loading');
  });
  document.querySelector('#clear-input').addEventListener('click', () => {
    input.value = '';
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.ready' : 'status.loading');
    input.focus();
  });
  document.querySelector('#use-example').addEventListener('click', () => {
    if (!examples[source.value]) return;
    input.value = examples[source.value];
    clearResult(loadFailed ? 'error.bundle' : translator ? 'status.changed' : 'status.loading');
    input.focus();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (!translator) { showStatus('error.bundle'); return; }
    try {
      const result = translator.translate({sourceLanguage: source.value, text: input.value, mode: mode.value});
      const expectedMode = mode.value === 'controlled' ? 'controlled_draft' : 'lexical_draft';
      if (result.mode !== expectedMode || result.completeTranslation !== false) throw new Error('Unsupported result contract');
      currentResult = result;
      resultSource = source.value;
      stateKey = (result.mode === 'controlled_draft' && result.status !== 'empty' ? 'controlled.' : 'result.') + result.status;
      evidenceLimit = EVIDENCE_PAGE_SIZE;
      copyKey = null;
      renderResult();
    } catch (error) {
      const key = error.code === 'input_too_long' ? 'error.tooLong'
        : error.code === 'unsupported_language' ? 'error.unsupported' : 'error.request';
      clearResult(key);
    }
  });
  moreEvidence.addEventListener('click', () => {
    evidenceLimit += EVIDENCE_PAGE_SIZE;
    renderEvidence();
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

  function discoverExamples(bundle, engine) {
    const found = {};
    const contract = bundle.controlled_clauses;
    if (!contract || !Array.isArray(contract.predicates) || !Array.isArray(bundle.mappings)) return found;
    const byId = new Map(bundle.mappings.map(mapping => [mapping.id, mapping]));
    // Reserve a share for each language so one cannot exhaust startup work.
    const MAX_CANDIDATES_PER_LANGUAGE = 100;
    for (const language of ['sv', 'da', 'nb']) {
      let attempted = 0;
      const subjects = bundle.mappings.filter(m => m.source_language === language &&
        m.origin === 'function_role_declaration' && /^pronoun\.(?:1sg|2sg|3sg_masc|3sg_fem|1pl|2pl|3pl)\.subject$/.test(m.role_id));
      const predicates = contract.predicates.filter(p => p.source_language === language);
      // Bound work even if a future validated bundle contains many mappings.
      outer: for (const predicate of predicates.slice(0, 100)) {
        const objectFrame = predicate.frame === 'selected_bread_object';
        const suffix = objectFrame ? 'bread_object' : predicate.frame === 'intransitive_no_complement' ? 'intransitive' : null;
        if (!suffix || !contract.patterns.includes(`declarative_${predicate.source_slot}_${suffix}`)) continue;
        const objects = objectFrame && Array.isArray(predicate.object_mapping_ids)
          ? predicate.object_mapping_ids.slice(0, 20).map(id => byId.get(id)).filter(Boolean) : objectFrame ? [] : [null];
        for (const id of predicate.mapping_ids.slice(0, 20)) {
          const verb = byId.get(id);
          if (!verb || typeof verb.source_text !== 'string') continue;
          for (const subject of subjects.slice(0, 30)) for (const object of objects) {
            if (attempted >= MAX_CANDIDATES_PER_LANGUAGE) break outer;
            attempted += 1;
            if (typeof subject.source_text !== 'string') continue;
            if (object && typeof object.source_text !== 'string') continue;
            const text = subject.source_text.charAt(0).toLocaleUpperCase(language) + subject.source_text.slice(1) + ' ' + verb.source_text + (object ? ' ' + object.source_text : '') + '.';
            try {
              const result = engine.translate({sourceLanguage: language, text, mode: 'controlled'});
              const sentence = result.sentences?.[0];
              if (result.sentences?.length === 1 && sentence.status === 'draft' &&
                  sentence.decisions.length === (object ? 3 : 2) &&
                  (!object || sentence.decisions.some(d => d.slot === 'object' && d.selectedMappingId === object.id)) &&
                  sentence.decisions.some(d => d.slot === 'subject' && d.selectedMappingId === subject.id) &&
                  sentence.decisions.some(d => d.slot === 'predicate' && d.selectedMappingId === id)) {
                found[language] = text;
                break outer;
              }
            } catch { /* A candidate that cannot be translated is not an example. */ }
          }
        }
      }
    }
    return found;
  }

  async function initialize() {
    const results = await Promise.allSettled([
      window.UscanLocalization ? window.UscanLocalization.ready() : Promise.reject(new Error('Localization unavailable')),
      fetch('./data/translation.json').then(response => {
        if (!response.ok) throw new Error('Translation data unavailable');
        return response.json();
      }),
    ]);
    if (results[0].status === 'fulfilled') controller = results[0].value;
    renderMode();
    label(document.querySelector('#input-limit'), 'source.limit', {max: number(MAX)});
    try {
      if (results[1].status !== 'fulfilled' || !window.UscanTranslation) throw new Error('Translation data unavailable');
      translator = window.UscanTranslation.createTranslator(results[1].value);
      examples = discoverExamples(results[1].value, translator);
      renderMode();
      submit.disabled = false;
      showStatus('status.ready');
    } catch {
      loadFailed = true;
      submit.disabled = true;
      showStatus('error.bundle');
    }
  }
  initialize().catch(() => { loadFailed = true; showStatus('error.bundle'); });
})();
