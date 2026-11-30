'use strict';

// Dependency-free browser/Node translation assistance. API:
// validateBundle(bundle) returns an immutable, structurally validated snapshot;
// createTranslator(bundle, {englishVocabulary}).translate({sourceLanguage: 'sv'|'da'|'nb'|'en', text,
//   mode: 'lexical'|'controlled'}) (omitting mode preserves lexical behavior)
// and translate(request, bundle) return plain text and auditable source spans.
// Offsets are UTF-16 offsets into the ORIGINAL input, including decomposed text.
// Lexical lookup does not disambiguate meaning or validate sentence grammar.
// Controlled mode checks only explicitly licensed clause frames, returning
// whole-clause abstentions and grammar traces. Every output remains a draft.
// No new forms, senses or morphology are inferred.
(function (root) {
  const SCHEMA = 'uscan_translation_bundle_0_1';
  const MAX_TEXT_LENGTH = 20000;
  const MAX_BUNDLE_LENGTH = 10000000;
  const MAX_MAPPINGS = 100000;
  const LANGUAGES = Object.freeze(['sv', 'da', 'nb']);
  const CLAUSE_SCHEMA = 'uscan_controlled_clauses_0_1';
  const CLAUSE_RULES = Object.freeze(['declarative_present_intransitive',
    'question_present_intransitive', 'temporal_v2_present_intransitive',
    'declarative_past_intransitive', 'question_past_intransitive', 'temporal_v2_past_intransitive',
    ...['present', 'past'].flatMap(tense => ['declarative', 'question', 'temporal_v2'].map(pattern => `${pattern}_${tense}_bread_object`))]);
  const SUBJECT_ROLE = /^pronoun\.(?:1sg|2sg|3sg_masc|3sg_fem|1pl|2pl|3pl)\.subject$/;
  const OBJECT_ROLE = /^pronoun\.(?:1sg|2sg|3sg_masc|3sg_fem|1pl|2pl|3pl)\.object$/;
  const HASH = /^[a-f0-9]{64}$/;
  const HORIZONTAL = /[\t \u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+/uy;
  const WORD = /[\p{L}\p{M}\p{N}_]+(?:[-\u2010\u2011'\u2019][\p{L}\p{M}\p{N}_]+)*/uy;
  const URL = /(?:(?:https?:\/\/|ftp:\/\/|www\.)[^\s<>"`]+|(?:[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}-]*[\p{L}\p{M}\p{N}])?\.)+[\p{L}\p{M}]{2,63}(?::\d+)?(?:[/?#][^\s<>"`]*)?)/iuy;
  const EMAIL = /(?:mailto:)?[\p{L}\p{M}\p{N}.!#$%&'*+/=?^_`{|}~-]+@[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}.-]*[\p{L}\p{M}\p{N}])?\.[\p{L}\p{M}\p{N}-]{2,}(?![\p{L}\p{M}\p{N}_])/iuy;
  const NUMBER = /[+-]?\p{N}+(?:[.,:/-]\p{N}+)*(?:%|\u2030)?(?![\p{L}\p{M}\p{N}_])/uy;
  const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
  const record = value => value !== null && typeof value === 'object' && !Array.isArray(value);

  class TranslationError extends Error {
    constructor(code, message) {
      super(message);
      this.name = 'TranslationError';
      this.code = code;
    }
  }
  function require(condition, message, code = 'invalid_bundle') {
    if (!condition) throw new TranslationError(code, message);
  }
  function nonempty(value, max = 1024) {
    return typeof value === 'string' && value.trim().length > 0 && value.length <= max;
  }
  function freeze(value) {
    if (value && typeof value === 'object' && !Object.isFrozen(value)) {
      Object.values(value).forEach(freeze);
      Object.freeze(value);
    }
    return value;
  }
  const normalize = (value, language) => value.normalize('NFC').toLocaleLowerCase(language);
  function matchAt(pattern, text, position) {
    pattern.lastIndex = position;
    return pattern.exec(text)?.[0] || null;
  }

  function tokenize(text) {
    const tokens = [];
    let position = 0;
    const add = (raw, type, reason) => {
      tokens.push({text: raw, start: position, end: position + raw.length, type, reason});
      position += raw.length;
    };
    while (position < text.length) {
      // Unclosed code spans are protected as well; no content inside is searched.
      if (text[position] === '`' || text.startsWith('~~~', position)) {
        const marker = text[position];
        let width = 1;
        while (text[position + width] === marker) width += 1;
        const fence = marker.repeat(width);
        const close = text.indexOf(fence, position + width);
        const newline = text.slice(position + width).search(/[\r\n\u2028\u2029]/);
        const lineEnd = newline < 0 ? text.length : position + width + newline;
        const end = width >= 3 ? (close < 0 ? text.length : close + width)
          : (close >= 0 && close < lineEnd ? close + width : lineEnd);
        add(text.slice(position, end), 'protected', 'code');
        continue;
      }
      let raw = matchAt(EMAIL, text, position);
      if (raw) { add(raw, 'protected', 'email'); continue; }
      raw = matchAt(URL, text, position);
      if (raw) { add(raw, 'protected', 'url'); continue; }
      raw = matchAt(NUMBER, text, position);
      if (raw) { add(raw, 'protected', 'number'); continue; }
      raw = matchAt(HORIZONTAL, text, position);
      if (raw) { add(raw, 'space', 'whitespace'); continue; }
      raw = matchAt(WORD, text, position);
      if (raw) { add(raw, 'word', null); continue; }
      raw = String.fromCodePoint(text.codePointAt(position));
      add(raw, 'separator', /[\r\n\u2028\u2029]/u.test(raw) ? 'line_break' : 'punctuation');
    }
    return tokens;
  }

  function sourceWords(source) {
    const tokens = tokenize(source);
    require(tokens.length > 0 && tokens[0].type === 'word' && tokens.at(-1).type === 'word',
      'A mapping must start and end with a word.');
    require(tokens.every((token, index) => token.type === (index % 2 === 0 ? 'word' : 'space')),
      'Mapping source text must contain words separated by horizontal whitespace.');
    require(tokens.filter(token => token.type === 'word').length <= 32, 'Mapping phrase is too long.');
    return tokens.filter(token => token.type === 'word').map(token => token.text);
  }

  function boundInput(ref, hashes) {
    return record(ref) && nonempty(ref.path, 512) && own(hashes, ref.path)
      && ref.sha256 === hashes[ref.path];
  }

  function validateClauses(contract, mappings, hashes) {
    require(record(contract) && contract.schema === CLAUSE_SCHEMA
      && contract.evidence_class === 'model_proposed', 'Unsupported controlled-clause contract.');
    require(Array.isArray(contract.grammar_input_refs) && contract.grammar_input_refs.length > 0
      && contract.grammar_input_refs.every(ref => boundInput(ref, hashes)), 'Controlled grammar input binding mismatch.');
    require(Array.isArray(contract.patterns) && contract.patterns.length > 0
      && new Set(contract.patterns).size === contract.patterns.length
      && contract.patterns.every(id => CLAUSE_RULES.includes(id)), 'Unsupported controlled-clause pattern.');
    require(Array.isArray(contract.predicates) && contract.predicates.length <= 1000,
      'Controlled predicates must be a bounded array.');
    const byId = new Map(mappings.map(mapping => [mapping.id, mapping]));
    const identities = new Set();
    const licensedIds = new Set();
    for (const predicate of contract.predicates) {
      require(record(predicate) && nonempty(predicate.candidate_id, 256) && (predicate.intent_id === null || nonempty(predicate.intent_id, 256))
        && LANGUAGES.includes(predicate.source_language), 'Invalid controlled predicate identity.');
      require(['present', 'past'].includes(predicate.source_slot) && predicate.target_slot === predicate.source_slot
        && ['intransitive_no_complement', 'selected_bread_object'].includes(predicate.frame) && predicate.origin === 'existing_selected_intent_scope',
      'Controlled predicate must declare a selected intransitive tense slot.');
      const identity = [predicate.candidate_id, predicate.source_language, predicate.source_slot].join('|');
      require(!identities.has(identity), 'Duplicate controlled predicate declaration.');
      identities.add(identity);
      require(boundInput(predicate.scope_input_ref, hashes) && Array.isArray(predicate.input_refs)
        && predicate.input_refs.length > 0 && predicate.input_refs.every(ref => boundInput(ref, hashes)),
      'Controlled predicate source binding mismatch.');
      if (own(predicate, 'frame_evidence_class')) require(predicate.frame_evidence_class === 'model_proposed',
        'Controlled frames remain model_proposed.');
      if (own(predicate, 'scope_record_sha256')) require(typeof predicate.scope_record_sha256 === 'string'
        && HASH.test(predicate.scope_record_sha256), 'Invalid controlled scope record SHA-256.');
      require(Array.isArray(predicate.mapping_ids) && predicate.mapping_ids.length > 0
        && new Set(predicate.mapping_ids).size === predicate.mapping_ids.length, 'Controlled finite mapping IDs are required.');
      for (const id of predicate.mapping_ids) {
        const mapping = byId.get(id);
        require(mapping && !licensedIds.has(id) && mapping.candidate_id === predicate.candidate_id
          && mapping.intent_id === predicate.intent_id && mapping.source_language === predicate.source_language
          && mapping.pos === 'VERB' && mapping.source_slot === predicate.source_slot
          && mapping.target_slot === predicate.target_slot, 'Controlled finite mapping binding mismatch.');
        if (predicate.frame === 'selected_bread_object') require(mapping.source_refs.length > 0
          && mapping.source_refs.every(ref => ref.source_sense_id === 'bmdef:56144:2')
          && mapping.source_text === (predicate.source_slot === 'present' ? 'spiser' : 'spiste')
          && mapping.target_text === mapping.source_text, 'Controlled eating sense binding mismatch.');
        licensedIds.add(id);
      }
      if (predicate.frame === 'selected_bread_object') {
        require(predicate.candidate_id === 'usl02_core_eat' && predicate.source_language === 'nb'
          && Array.isArray(predicate.object_mapping_ids) && predicate.object_mapping_ids.length === 1,
        'Invalid bounded object frame.');
        const object = byId.get(predicate.object_mapping_ids[0]);
        require(object && object.candidate_id === 'usl02_core_bread' && object.source_language === 'nb'
          && object.pos === 'NOUN' && object.source_slot === 'citation' && object.target_slot === 'citation'
          && object.source_text === 'brød' && object.target_text === 'brød'
          && object.source_refs.length > 0 && object.source_refs.every(ref => ref.source_sense_id === 'bmdef:7884:2'),
        'Controlled object binding mismatch.');
      }
      require(Array.isArray(predicate.temporal_mapping_ids)
        && new Set(predicate.temporal_mapping_ids).size === predicate.temporal_mapping_ids.length,
      'Controlled predicate temporal licenses must be an array.');
      for (const id of predicate.temporal_mapping_ids) {
        const mapping = byId.get(id);
        require(mapping && mapping.source_language === predicate.source_language && mapping.pos === 'FUNCTION'
          && mapping.kind === 'phrase' && mapping.source_slot === 'invariant_expression'
          && mapping.target_slot === 'invariant_expression', 'Controlled temporal mapping binding mismatch.');
      }
    }
  }

  function validateBundle(bundle) {
    require(record(bundle), 'A translation bundle object is required.');
    require(bundle.schema === SCHEMA && bundle.version === '0.1' && bundle.target_id === 'project',
      'Unsupported translation bundle schema, version or target.');
    require(record(bundle.input_hashes) && Object.keys(bundle.input_hashes).length > 0,
      'Translation input hashes are required.');
    for (const [path, hash] of Object.entries(bundle.input_hashes)) {
      require(nonempty(path, 512) && !path.startsWith('/') && !path.includes('\\')
        && !path.split('/').some(part => part === '.' || part === '..' || part === ''),
      'Translation input paths must be relative repository paths.');
      require(typeof hash === 'string' && HASH.test(hash), 'Invalid translation input SHA-256.');
    }
    require(Array.isArray(bundle.mappings) && bundle.mappings.length <= MAX_MAPPINGS,
      'Translation mappings must be a bounded array.');
    const ids = new Set();
    for (const row of bundle.mappings) {
      require(record(row), 'Invalid translation mapping.');
      require(nonempty(row.id, 256) && !ids.has(row.id), 'Mapping IDs must be unique and nonempty.');
      ids.add(row.id);
      require(LANGUAGES.includes(row.source_language), 'Unsupported mapping source language.');
      require(nonempty(row.source_text) && row.source_text === row.source_text.trim(), 'Invalid source text.');
      require(nonempty(row.target_text) && row.target_text === row.target_text.trim()
        && !/[\r\n\u0000]/u.test(row.target_text), 'Invalid target text.');
      sourceWords(row.source_text);
      require(nonempty(row.candidate_id, 256) && (row.intent_id === null || nonempty(row.intent_id, 256)),
        'Candidate and nullable intent identities are required.');
      require(nonempty(row.pos, 64) && nonempty(row.source_slot, 128) && nonempty(row.target_slot, 128),
        'POS and source/target slots are required.');
      require(row.source_slot === row.target_slot, 'Source and target grammatical slots must agree.');
      require(row.evidence_class === 'model_proposed', 'Translation mappings remain model_proposed.');
      require(['lexical_candidate', 'phrase'].includes(row.kind), 'Unsupported mapping kind.');
      require(nonempty(row.meaning, 10000), 'A scoped meaning is required.');
      require(Array.isArray(row.source_refs) && row.source_refs.length <= 100
        && row.source_refs.every(record), 'Source references must be an array of objects.');
      for (const ref of row.source_refs) {
        if (own(ref, 'source_sha256')) require(typeof ref.source_sha256 === 'string' && HASH.test(ref.source_sha256),
          'Invalid native source SHA-256.');
      }
      require(boundInput(row.input_ref, bundle.input_hashes), 'Mapping/input hash binding mismatch.');
    }
    if (own(bundle, 'controlled_clauses')) validateClauses(bundle.controlled_clauses, bundle.mappings, bundle.input_hashes);
    let serialized;
    try { serialized = JSON.stringify(bundle); }
    catch (_) { throw new TranslationError('invalid_bundle', 'Translation bundle must be JSON data.'); }
    require(serialized.length <= MAX_BUNDLE_LENGTH, 'Translation bundle exceeds the size limit.');
    return freeze(JSON.parse(serialized));
  }

  function caseTarget(source, target, language) {
    const letters = source.match(/\p{L}/gu) || [];
    if (!letters.length) return target;
    if (source === source.toLocaleUpperCase(language) && source !== source.toLocaleLowerCase(language)) {
      return target.toLocaleUpperCase(language);
    }
    const first = Array.from(source)[0];
    if (first === first.toLocaleUpperCase(language) && first !== first.toLocaleLowerCase(language)
      && source.slice(first.length) === source.slice(first.length).toLocaleLowerCase(language)) {
      const targetFirst = Array.from(target)[0];
      return targetFirst.toLocaleUpperCase(language) + target.slice(targetFirst.length);
    }
    return target;
  }

  function indexEnglish(entries) {
    require(Array.isArray(entries) && entries.length > 0 && entries.length <= MAX_MAPPINGS,
      'An English vocabulary must contain a bounded list of entries.');
    const index = new Map();
    for (const entry of entries) {
      require(record(entry) && ['candidate_id', 'form', 'pos', 'english_gloss'].every(key => nonempty(entry[key])),
        'Invalid English vocabulary entry.');
      const aliases = new Set(entry.english_gloss.split(/\s+(?:\/)\s+|;\s*/u)
        .map(part => part.replace(/\s*\([^()]*\)\s*$/u, '').trim().replace(/\s+/gu, ' '))
        .flatMap(part => entry.pos === 'VERB' && part.startsWith('to ') ? [part, part.slice(3)] : [part])
        .map(part => normalize(part, 'en')));
      for (const alias of aliases) {
        const tokens = tokenize(alias);
        if (!tokens.length || tokens.length % 2 === 0 || tokens.length > 63
            || !tokens.every((token, i) => token.type === (i % 2 === 0 ? 'word' : 'space'))) continue;
        const row = Object.freeze({
          id: 'english:' + entry.candidate_id,
          candidate_id: entry.candidate_id,
          target_text: entry.form,
          pos: entry.pos,
          meaning: entry.english_gloss,
          evidence_class: 'model_proposed',
          origin: 'learner_english_gloss',
        });
        const first = tokens[0].text;
        if (!index.has(first)) index.set(first, []);
        index.get(first).push({row, words: (tokens.length + 1) / 2, key: alias});
      }
    }
    return index;
  }

  function createTranslator(bundle, {englishVocabulary} = {}) {
    const snapshot = validateBundle(bundle);
    const indexes = new Map(LANGUAGES.map(language => [language, new Map()]));
    for (const row of snapshot.mappings) {
      const words = sourceWords(row.source_text);
      const first = normalize(words[0], row.source_language);
      const index = indexes.get(row.source_language);
      if (!index.has(first)) index.set(first, []);
      index.get(first).push({row, words: words.length, key: normalize(row.source_text, row.source_language)});
    }
    if (englishVocabulary !== undefined) indexes.set('en', indexEnglish(englishVocabulary));
    for (const index of indexes.values()) for (const choices of index.values()) {
      choices.sort((a, b) => b.words - a.words || (a.row.id < b.row.id ? -1 : a.row.id > b.row.id ? 1 : 0));
    }
    function lexicalTranslate(request) {
      require(record(request) && typeof request.text === 'string', 'Supply text and an explicit source language.', 'invalid_request');
      require(indexes.has(request.sourceLanguage), 'Choose an available source language.', 'unsupported_language');
      require(request.sourceLanguage !== 'en' || request.mode !== 'controlled',
        'English supports word lookup only.', 'invalid_request');
      require(request.text.length <= MAX_TEXT_LENGTH, 'Input exceeds the 20,000-character limit.', 'input_too_long');
      const text = request.text;
      const language = request.sourceLanguage;
      const tokens = tokenize(text);
      const index = indexes.get(language);
      const segments = [];
      let position = 0;
      let matchedWords = 0;
      while (position < tokens.length) {
        const token = tokens[position];
        if (token.type !== 'word') {
          segments.push({sourceStart: token.start, sourceEnd: token.end, sourceText: token.text,
            targetText: token.text, status: 'preserved', reason: token.reason, candidates: []});
          position += 1;
          continue;
        }
        const available = index.get(normalize(token.text, language)) || [];
        let longest = 0;
        let end = position;
        const candidates = [];
        for (const choice of available) {
          if (choice.words < longest) break;
          const last = position + (choice.words - 1) * 2;
          if (last >= tokens.length) continue;
          const phrase = tokens.slice(position, last + 1);
          if (!phrase.every((part, i) => part.type === (i % 2 === 0 ? 'word' : 'space'))) continue;
          // Match exact horizontal whitespace. No phrase can jump punctuation,
          // a line break, a protected span, or an unrecognized compound boundary.
          const original = text.slice(token.start, tokens[last].end);
          const key = normalize(language === 'en' ? original.replace(/\s+/gu, ' ') : original, language);
          if (key !== choice.key) continue;
          longest = choice.words;
          end = last;
          candidates.push(choice.row);
        }
        if (!candidates.length) {
          segments.push({sourceStart: token.start, sourceEnd: token.end, sourceText: token.text,
            targetText: token.text, status: 'unknown', reason: 'no_supported_mapping', candidates: []});
          position += 1;
          continue;
        }
        const original = text.slice(token.start, tokens[end].end);
        const ambiguous = candidates.length > 1;
        segments.push({sourceStart: token.start, sourceEnd: tokens[end].end, sourceText: original,
          targetText: ambiguous ? original : language === 'en' ? candidates[0].target_text
            : caseTarget(original, candidates[0].target_text, language),
          status: ambiguous ? 'ambiguous' : 'mapped',
          reason: ambiguous ? 'multiple_candidate_meanings_or_analyses' : 'lexical_match_requires_context',
          candidates});
        if (!ambiguous) matchedWords += longest;
        position = end + 1;
      }
      const counts = {mapped: 0, ambiguous: 0, unknown: 0, preserved: 0};
      segments.forEach(segment => { counts[segment.status] += 1; });
      const status = !text.trim() ? 'empty' : counts.ambiguous ? 'ambiguous'
        : counts.mapped ? (counts.unknown ? 'partial' : 'draft') : 'unsupported';
      return {
        schema: 'uscan_translation_result_0_1', sourceLanguage: language, targetLanguage: 'project',
        bundleVersion: snapshot.version, inputHashes: snapshot.input_hashes,
        status, mode: 'lexical_draft', evidenceClass: 'model_proposed', completeTranslation: false,
        sourceText: text, text: segments.map(segment => segment.targetText).join(''), segments,
        unresolvedSpans: segments.filter(segment => ['unknown', 'ambiguous'].includes(segment.status)),
        counts: {...counts, sourceWords: tokens.filter(token => token.type === 'word').length,
          matchedSourceWords: matchedWords},
      };
    }

    const clauseContract = snapshot.controlled_clauses || null;
    const predicateByMapping = new Map();
    if (clauseContract) for (const predicate of clauseContract.predicates) {
      for (const id of predicate.mapping_ids) predicateByMapping.set(id, predicate);
    }

    function sentenceRanges(text, language) {
      // Delimiters are considered only outside protected tokens. Short unknown
      // forms before a period may be abbreviations, so retain the whole block
      // to the end instead of guessing a new clause boundary. A line break
      // never detaches an unfinished clause from its negation or subordinator;
      // an internal line break causes the whole clause to abstain below.
      const tokens = tokenize(text);
      const ranges = [];
      let start = 0;
      let uncertainPeriod = false;
      const whitespace = token => token.type === 'space' || token.reason === 'line_break';
      const append = end => {
        let left = start;
        let right = end;
        while (left < right && whitespace(tokens[left])) left += 1;
        while (right > left && whitespace(tokens[right - 1])) right -= 1;
        if (left < right) ranges.push({start: tokens[left].start, end: tokens[right - 1].end});
        start = end;
        uncertainPeriod = false;
      };
      for (let i = 0; i < tokens.length; i += 1) {
        const token = tokens[i];
        if (token.type !== 'separator' || !['.', '?', '!'].includes(token.text)) continue;
        const next = tokens[i + 1];
        const boundary = !next || next.type === 'space' || next.reason === 'line_break';
        if (!boundary) {
          if (token.text === '.' && next?.type === 'word') uncertainPeriod = true;
          continue;
        }
        if (token.text === '.' && next) {
          const previous = tokens[i - 1];
          const key = previous?.type === 'word' ? normalize(previous.text, language) : null;
          const known = key && (indexes.get(language).get(key) || []).some(choice => choice.words === 1 && choice.key === key);
          if (previous?.type === 'protected' || (previous?.type === 'word' && previous.text.length <= 4 && !known)) {
            uncertainPeriod = true;
          }
        }
        if (!uncertainPeriod) append(i + 1);
      }
      append(tokens.length);
      return ranges;
    }

    function role(mapping, expression) {
      return mapping.pos === 'FUNCTION' && mapping.origin === 'function_role_declaration'
        && mapping.source_kind === 'project_declaration' && mapping.role_id === mapping.source_slot
        && mapping.source_slot === mapping.target_slot && expression.test(mapping.role_id);
    }

    function analyzeSentence(source, segments, sourceStart, sourceEnd, language) {
      const base = {sourceStart, sourceEnd, sourceText: source.slice(sourceStart, sourceEnd),
        targetText: source.slice(sourceStart, sourceEnd), status: 'abstained', reasonCodes: [], ruleIds: [], decisions: []};
      const abstain = code => ({...base, reasonCodes: [code]});
      if (!clauseContract) return abstain('grammar_contract_unavailable');
      if (segments.some(segment => ['code', 'url', 'email', 'number'].includes(segment.reason))) return abstain('protected_content');
      const nonspace = segments.filter(segment => segment.reason !== 'whitespace');
      let punctuation = '';
      const last = nonspace.at(-1);
      if (last?.reason === 'punctuation' && ['.', '?', '!'].includes(last.sourceText)) {
        punctuation = last.sourceText;
        nonspace.pop();
      }
      if (nonspace.some(segment => segment.status === 'preserved')) return abstain('unsupported_punctuation');
      if (nonspace.some(segment => !segment.candidates.length)) return abstain('unknown_source_word');
      if (nonspace.length < 2 || nonspace.length > 5) return abstain('unsupported_clause_shape');

      const analyses = [];
      let ambiguous = false;
      for (const ruleId of clauseContract.patterns) {
        const question = ruleId.startsWith('question_');
        const temporal = ruleId.startsWith('temporal_');
        const tense = ruleId.includes('_past_') ? 'past' : 'present';
        if (question ? punctuation !== '?' : punctuation === '?') continue;
        const minimum = temporal ? 3 : 2;
        if (nonspace.length < minimum) continue;
        const positions = temporal ? {temporal: 0, predicate: 1, subject: 2}
          : question ? {predicate: 0, subject: 1} : {subject: 0, predicate: 1};
        const subject = nonspace[positions.subject];
        const subjects = subject.candidates.filter(mapping => role(mapping, SUBJECT_ROLE));
        if (!subjects.length) continue;
        if (subjects.length !== 1 || subject.candidates.some(mapping => !role(mapping, SUBJECT_ROLE) && !role(mapping, OBJECT_ROLE))) {
          ambiguous = true;
          continue;
        }
        const verb = nonspace[positions.predicate];
        const finite = verb.candidates.filter(mapping => {
          const predicate = predicateByMapping.get(mapping.id);
          return predicate?.source_language === language && predicate.source_slot === tense;
        });
        if (!finite.length) continue;
        if (finite.length !== 1 || verb.candidates.length !== 1) { ambiguous = true; continue; }
        const predicate = predicateByMapping.get(finite[0].id);
        const objectFrame = predicate.frame === 'selected_bread_object';
        if (objectFrame !== ruleId.endsWith('_bread_object')) continue;
        const requiredLength = minimum + (objectFrame ? 1 : 0);
        if (nonspace.length !== requiredLength && nonspace.length !== requiredLength + 1) continue;
        if (nonspace.length === requiredLength + 1) positions.negation = minimum;
        if (objectFrame) positions.object = nonspace.length - 1;
        const selected = {subject: subjects[0], predicate: finite[0]};
        if (objectFrame) {
          const object = nonspace[positions.object];
          const choices = object.candidates.filter(mapping => predicate.object_mapping_ids.includes(mapping.id));
          if (!choices.length) continue;
          if (choices.length !== 1 || object.candidates.length !== 1) { ambiguous = true; continue; }
          selected.object = choices[0];
        }
        if (own(positions, 'negation')) {
          const negation = nonspace[positions.negation];
          const choices = negation.candidates.filter(mapping => role(mapping, /^negation$/));
          if (!choices.length) continue;
          if (choices.length !== 1 || negation.candidates.length !== 1) { ambiguous = true; continue; }
          selected.negation = choices[0];
        }
        if (temporal) {
          const expression = nonspace[positions.temporal];
          const choices = expression.candidates.filter(mapping => predicate.temporal_mapping_ids.includes(mapping.id));
          if (!choices.length) continue;
          if (choices.length !== 1 || expression.candidates.length !== 1) { ambiguous = true; continue; }
          selected.temporal = choices[0];
        }
        const decisions = Object.entries(positions).map(([slot, position]) => {
          const segment = nonspace[position];
          const mapping = selected[slot];
          return {slot, sourceStart: segment.sourceStart, sourceEnd: segment.sourceEnd, sourceText: segment.sourceText,
            targetText: caseTarget(segment.sourceText, mapping.target_text, language), selectedMappingId: mapping.id,
            candidateId: mapping.candidate_id, sourceSlot: mapping.source_slot, targetSlot: mapping.target_slot,
            evidenceClass: 'model_proposed', candidates: segment.candidates,
            alternativeMappingIds: segment.candidates.filter(candidate => candidate.id !== mapping.id).map(candidate => candidate.id),
            ruleIds: [ruleId]};
        }).sort((a, b) => a.sourceStart - b.sourceStart);
        analyses.push({ruleId, decisions, predicate});
      }
      if (analyses.length > 1) return abstain('ambiguous_clause_analysis');
      if (!analyses.length) {
        if (ambiguous) return abstain('ambiguous_clause_analysis');
        const verbs = nonspace.flatMap(segment => segment.candidates).filter(mapping => mapping.pos === 'VERB');
        if (verbs.length && !verbs.some(mapping => predicateByMapping.has(mapping.id))) return abstain('unsupported_predicate');
        return abstain('unsupported_clause_shape');
      }
      const analysis = analyses[0];
      let cursor = sourceStart;
      const output = [];
      for (const decision of analysis.decisions) {
        output.push(source.slice(cursor, decision.sourceStart), decision.targetText);
        cursor = decision.sourceEnd;
      }
      output.push(source.slice(cursor, sourceEnd));
      return {...base, targetText: output.join(''), status: 'draft', reasonCodes: [],
        ruleIds: [analysis.ruleId], decisions: analysis.decisions,
        grammarInputRefs: clauseContract.grammar_input_refs,
        predicateInputRefs: analysis.predicate.input_refs, predicateScopeInputRef: analysis.predicate.scope_input_ref,
        predicateScopeRecordSha256: analysis.predicate.scope_record_sha256 || null,
        tense: analysis.predicate.source_slot, frame: analysis.predicate.frame,
        evidenceClass: 'model_proposed'};
    }

    function controlledTranslate(request, lexical) {
      const text = request.text;
      const sentences = [];
      const segments = [];
      let sourceCursor = 0;
      let lexicalCursor = 0;
      const preserve = end => {
        if (end > sourceCursor) {
          const sourceText = text.slice(sourceCursor, end);
          segments.push({sourceStart: sourceCursor, sourceEnd: end, sourceText, targetText: sourceText,
            status: 'preserved', reason: 'whitespace', candidates: []});
          sourceCursor = end;
        }
      };
      for (const range of sentenceRanges(text, request.sourceLanguage)) {
        preserve(range.start);
        while (lexicalCursor < lexical.segments.length && lexical.segments[lexicalCursor].sourceEnd <= range.start) lexicalCursor += 1;
        const clauseSegments = [];
        while (lexicalCursor < lexical.segments.length && lexical.segments[lexicalCursor].sourceStart < range.end) {
          clauseSegments.push(lexical.segments[lexicalCursor]);
          lexicalCursor += 1;
        }
        const sentence = analyzeSentence(text, clauseSegments, range.start, range.end, request.sourceLanguage);
        const sentenceIndex = sentences.length;
        sentences.push(sentence);
        segments.push({sourceStart: range.start, sourceEnd: range.end, sourceText: sentence.sourceText,
          targetText: sentence.targetText, status: sentence.status === 'draft' ? 'mapped' : 'unknown',
          reason: sentence.status === 'draft' ? 'controlled_clause_matched' : 'controlled_clause_abstained',
          candidates: sentence.decisions.map(decision => decision.candidates.find(mapping => mapping.id === decision.selectedMappingId)),
          sentenceIndex});
        sourceCursor = range.end;
      }
      preserve(text.length);
      const matched = sentences.filter(sentence => sentence.status === 'draft').length;
      const withheld = sentences.length - matched;
      const status = !text.trim() ? 'empty' : matched ? (withheld ? 'partial' : 'draft') : 'unsupported';
      return {schema: 'uscan_translation_result_0_1', sourceLanguage: request.sourceLanguage, targetLanguage: 'project',
        bundleVersion: snapshot.version, inputHashes: snapshot.input_hashes,
        mode: 'controlled_draft', status, evidenceClass: 'model_proposed', completeTranslation: false,
        sourceText: text, text: segments.map(segment => segment.targetText).join(''), sentences, segments,
        unresolvedSpans: segments.filter(segment => segment.status === 'unknown'),
        counts: {draftSentences: matched, abstainedSentences: withheld, preservedSegments: segments.length - sentences.length},
        lexicalSuggestions: lexical};
    }

    function translate(request) {
      require(record(request) && (request.mode === undefined || ['lexical', 'controlled'].includes(request.mode)),
        'Choose lexical or controlled translation mode.', 'invalid_request');
      const lexical = lexicalTranslate(request);
      return request.mode === 'controlled' ? controlledTranslate(request, lexical) : lexical;
    }
    return Object.freeze({translate, version: snapshot.version, targetId: 'project'});
  }

  const api = Object.freeze({SCHEMA, CLAUSE_SCHEMA, CLAUSE_RULES, MAX_TEXT_LENGTH, LANGUAGES, TranslationError,
    validateBundle, createTranslator, translate: (request, bundle) => createTranslator(bundle).translate(request)});
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanTranslation = api;
})(globalThis);
