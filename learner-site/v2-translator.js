'use strict';

// Dependency-free browser/Node Skandisk v2 translator.
// Covers all 3,201 v2 concepts (3,226 source IDs; SV, DA, NB inflected forms + EN glosses) with
// lexical lookup and expanded Scandinavian controlled-clause translation.
// Outputs remain model_proposed drafts (`completeTranslation: false`).
(function (root) {
  const SCHEMA = 'skandisk_v2_translation_v1';
  const MAX_TEXT_LENGTH = 20000;
  const LANGUAGES = Object.freeze(['sv', 'da', 'nb', 'en']);
  const HORIZONTAL = /[\t \u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]+/uy;
  const WORD = /[\p{L}\p{M}\p{N}_]+(?:[-\u2010\u2011'\u2019][\p{L}\p{M}\p{N}_]+)*/uy;
  const URL_RE = /(?:(?:https?:\/\/|ftp:\/\/|www\.)[^\s<>"`]+|(?:[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}-]*[\p{L}\p{M}\p{N}])?\.)+[\p{L}\p{M}]{2,63}(?::\d+)?(?:[/?#][^\s<>"`]*)?)/iuy;
  const EMAIL_RE = /(?:mailto:)?[\p{L}\p{M}\p{N}.!#$%&'*+/=?^_`{|}~-]+@[\p{L}\p{N}](?:[\p{L}\p{M}\p{N}.-]*[\p{L}\p{M}\p{N}])?\.[\p{L}\p{M}\p{N}-]{2,}(?![\p{L}\p{M}\p{N}_])/iuy;
  const NUMBER_RE = /[+-]?\p{N}+(?:[.,:/-]\p{N}+)*(?:%|\u2030)?(?![\p{L}\p{M}\p{N}_])/uy;

  class V2TranslationError extends Error {
    constructor(code, message) {
      super(message);
      this.name = 'V2TranslationError';
      this.code = code;
    }
  }

  function toOrtho(text, ortho) {
    if (ortho !== 'a_o') return text;
    return String(text ?? '').replace(/æ/g, 'ä').replace(/ø/g, 'ö').replace(/Æ/g, 'Ä').replace(/Ø/g, 'Ö');
  }

  function matchCase(source, target, language) {
    if (!source || !target) return target;
    const upper = source.toLocaleUpperCase(language);
    const lower = source.toLocaleLowerCase(language);
    if (source.length > 1 && source === upper && source !== lower) {
      return target.toLocaleUpperCase('nb');
    }
    const first = source.charAt(0);
    if (first === first.toLocaleUpperCase(language) && first !== first.toLocaleLowerCase(language)) {
      return target.charAt(0).toLocaleUpperCase('nb') + target.slice(1);
    }
    return target;
  }

  function matchAt(pattern, text, position) {
    pattern.lastIndex = position;
    return pattern.exec(text)?.[0] || null;
  }

  function tokenize(text) {
    const tokens = [];
    let position = 0;
    const add = (raw, type, reason) => {
      tokens.push({ text: raw, start: position, end: position + raw.length, type, reason });
      position += raw.length;
    };
    while (position < text.length) {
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
      let raw = matchAt(EMAIL_RE, text, position);
      if (raw) { add(raw, 'protected', 'email'); continue; }
      raw = matchAt(URL_RE, text, position);
      if (raw) { add(raw, 'protected', 'url'); continue; }
      raw = matchAt(NUMBER_RE, text, position);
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

  function validateBundle(bundle) {
    if (!bundle || typeof bundle !== 'object' || bundle.schema !== SCHEMA) {
      throw new V2TranslationError('invalid_bundle', 'Unsupported Skandisk v2 translation bundle.');
    }
    if (!Array.isArray(bundle.concepts) || !bundle.maps || !bundle.grammar) {
      throw new V2TranslationError('invalid_bundle', 'Incomplete Skandisk v2 translation bundle.');
    }
    return bundle;
  }

  function createTranslator(rawBundle) {
    const bundle = validateBundle(rawBundle);
    const concepts = bundle.concepts;
    const maps = bundle.maps;
    const grammar = bundle.grammar;

    // Precompute max phrase length per language (up to 4 tokens).
    const maxPhraseWords = {};
    for (const lang of LANGUAGES) {
      let m = 1;
      for (const key of Object.keys(maps[lang] || {})) {
        const w = key.split(' ').length;
        if (w > m) m = w;
      }
      maxPhraseWords[lang] = Math.min(4, m);
    }

    function expandCandidate(row, lang, ortho, srcText) {
      const [target, pos, slot, cidx] = row;
      const concept = concepts[cidx];
      const outTarget = toOrtho(target, ortho);
      return {
        id: `v2_${lang}_${concept.id}_${slot}`,
        candidate_id: concept.id,
        intent_id: concept.id,
        source_language: lang,
        source_text: srcText,
        target_text: outTarget,
        pos,
        source_slot: slot,
        target_slot: slot,
        meaning: concept.m,
        ipa: concept.ipa,
        native_equivalents: concept.ne,
        label: concept.l,
        conflicts_count: concept.cf,
        evidence_class: 'model_proposed',
        source_kind: 'skandisk_v2_dictionary',
        origin: 'v2_release',
        target_evidence_class: 'model_proposed',
      };
    }

    function lookupLexical(lang, text, ortho) {
      const tokens = tokenize(text);
      const map = maps[lang] || {};
      const maxW = maxPhraseWords[lang] || 1;
      const segments = [];
      let i = 0;

      while (i < tokens.length) {
        const tok = tokens[i];
        if (tok.type !== 'word') {
          segments.push({
            status: 'preserved',
            sourceText: tok.text,
            targetText: tok.text,
            start: tok.start,
            end: tok.end,
            candidates: [],
          });
          i += 1;
          continue;
        }

        // Try longest multi-word phrase match (word [space word]*).
        let matched = null;
        let matchedEnd = i;
        let matchedRaw = tok.text;
        for (let words = maxW; words >= 1; words -= 1) {
          const endIdx = i + (words - 1) * 2;
          if (endIdx >= tokens.length) continue;
          let ok = true;
          const parts = [];
          for (let k = i; k <= endIdx; k += 1) {
            const expectedType = (k - i) % 2 === 0 ? 'word' : 'space';
            if (tokens[k].type !== expectedType) { ok = false; break; }
            if (expectedType === 'word') parts.push(tokens[k].text.normalize('NFC').toLocaleLowerCase(lang));
          }
          if (!ok) continue;
          const key = parts.join(' ');
          if (Object.prototype.hasOwnProperty.call(map, key)) {
            matched = map[key];
            matchedEnd = endIdx;
            matchedRaw = text.slice(tok.start, tokens[endIdx].end);
            break;
          }
        }

        if (!matched) {
          segments.push({
            status: 'unknown',
            sourceText: tok.text,
            targetText: tok.text,
            start: tok.start,
            end: tok.end,
            candidates: [],
          });
          i += 1;
          continue;
        }

        const cands = matched.map(row => expandCandidate(row, lang, ortho, matchedRaw));
        const uniqueTargets = [...new Set(cands.map(c => c.target_text))];
        if (uniqueTargets.length === 1) {
          const rendered = matchCase(matchedRaw, uniqueTargets[0], lang);
          segments.push({
            status: 'mapped',
            sourceText: matchedRaw,
            targetText: rendered,
            start: tok.start,
            end: tokens[matchedEnd].end,
            candidates: cands,
          });
        } else {
          segments.push({
            status: 'ambiguous',
            sourceText: matchedRaw,
            targetText: matchedRaw,
            start: tok.start,
            end: tokens[matchedEnd].end,
            candidates: cands,
          });
        }
        i = matchedEnd + 1;
      }

      const mappedCount = segments.filter(s => s.status === 'mapped').length;
      const unknownCount = segments.filter(s => s.status === 'unknown').length;
      const ambiguousCount = segments.filter(s => s.status === 'ambiguous').length;
      let status = 'empty';
      if (text.trim()) {
        if (mappedCount > 0 && unknownCount === 0 && ambiguousCount === 0) status = 'draft';
        else if (mappedCount > 0) status = 'partial';
        else if (ambiguousCount > 0) status = 'ambiguous';
        else status = 'unsupported';
      }

      return {
        mode: 'lexical_draft',
        completeTranslation: false,
        evidenceClass: 'model_proposed',
        status,
        text: segments.map(s => s.targetText).join(''),
        segments,
      };
    }

    // --- Controlled clause translation ---
    function splitSentences(text) {
      const tokens = tokenize(text);
      const chunks = [];
      let buf = [];
      for (const tok of tokens) {
        if (tok.type === 'separator' && tok.reason === 'line_break') {
          if (buf.length) { chunks.push({ kind: 'sentence', tokens: buf }); buf = []; }
          chunks.push({ kind: 'gap', tokens: [tok] });
          continue;
        }
        buf.push(tok);
        if (tok.type === 'separator' && /[.!?]/.test(tok.text)) {
          chunks.push({ kind: 'sentence', tokens: buf });
          buf = [];
        }
      }
      if (buf.length) chunks.push({ kind: 'sentence', tokens: buf });
      return chunks;
    }

    function lookupUnit(lang, rawText, ortho) {
      const key = rawText.normalize('NFC').toLocaleLowerCase(lang);
      const rows = maps[lang]?.[key];
      if (!rows) return [];
      return rows.map(r => expandCandidate(r, lang, ortho, rawText));
    }

    function groupClauseUnits(lang, wordTokens, ortho) {
      // Combine multi-word time phrases (i dag, i går, i morgon, i morgen, noen ganger, etc.)
      const timeMap = grammar.time_phrases[lang] || {};
      const units = [];
      let i = 0;
      while (i < wordTokens.length) {
        let matched = false;
        for (let len = 3; len >= 2; len -= 1) {
          if (i + len > wordTokens.length) continue;
          const phrase = wordTokens.slice(i, i + len).map(t => t.text.toLocaleLowerCase(lang)).join(' ');
          if (Object.prototype.hasOwnProperty.call(timeMap, phrase)) {
            const raw = wordTokens.slice(i, i + len).map(t => t.text).join(' ');
            const cands = lookupUnit(lang, raw, ortho);
            units.push({
              raw,
              lower: phrase,
              start: wordTokens[i].start,
              end: wordTokens[i + len - 1].end,
              cands,
              isTimePhrase: true,
              timeTarget: toOrtho(timeMap[phrase], ortho),
            });
            i += len;
            matched = true;
            break;
          }
        }
        if (matched) continue;
        const tok = wordTokens[i];
        const lower = tok.text.normalize('NFC').toLocaleLowerCase(lang);
        const cands = lookupUnit(lang, tok.text, ortho);
        units.push({
          raw: tok.text,
          lower,
          start: tok.start,
          end: tok.end,
          cands,
          isTimePhrase: Object.prototype.hasOwnProperty.call(timeMap, lower),
          timeTarget: Object.prototype.hasOwnProperty.call(timeMap, lower) ? toOrtho(timeMap[lower], ortho) : null,
        });
        i += 1;
      }
      return units;
    }

    function pickCandidate(unit, pred) {
      const matching = unit.cands.filter(pred);
      if (!matching.length) return null;
      const uniqueTargets = [...new Set(matching.map(c => c.target_text))];
      return { chosen: matching[0], ambiguous: uniqueTargets.length > 1, all: matching };
    }

    function isNegation(lang, unit) {
      return (grammar.negation[lang] || []).includes(unit.lower);
    }

    function isModal(lang, unit) {
      return Object.prototype.hasOwnProperty.call(grammar.modals[lang] || {}, unit.lower);
    }

    function isAux(lang, unit) {
      return Object.prototype.hasOwnProperty.call(grammar.auxiliaries[lang] || {}, unit.lower);
    }

    function isCopula(lang, unit) {
      return Object.prototype.hasOwnProperty.call(grammar.copulas[lang] || {}, unit.lower);
    }

    function isWhWord(lang, unit) {
      return Object.prototype.hasOwnProperty.call(grammar.wh_words[lang] || {}, unit.lower);
    }

    function isSubordinator(lang, unit) {
      return Object.prototype.hasOwnProperty.call(grammar.subordinators[lang] || {}, unit.lower);
    }

    function matchSubject(lang, units, idx, ortho) {
      if (idx >= units.length) return null;
      const u = units[idx];
      // Guard: Danish lowercase 'i' vs capital 'I' (pronoun) — reject Danish 'I' only if ambiguous?
      // Actually in controlled mode, Danish 'I' is 'ni' ONLY when capitalized 'I' and NOT preposition 'i'!
      if (lang === 'da' && u.lower === 'i' && u.raw !== 'I') return null;
      // 1. Subject pronoun (jeg, du, han, hun, vi, ni, de, dere, det, den)
      const pron = pickCandidate(u, c => c.pos === 'PD' && c.source_slot === 'subject');
      if (pron) {
        return {
          next: idx + 1,
          decisions: [{ slot: 'subject', unit: u, target: pron.chosen.target_text, cand: pron.chosen, all: u.cands }],
        };
      }
      // 2. Definite noun or bare mass/plural noun as subject (e.g. Huset, Boken, Tåget)
      const noun = pickCandidate(u, c => c.pos === 'N' && ['sg_def', 'pl_def', 'sg_ind', 'pl_ind'].includes(c.source_slot));
      if (noun && ['sg_def', 'pl_def', 'pl_ind'].includes(noun.chosen.source_slot)) {
        return {
          next: idx + 1,
          decisions: [{ slot: 'subject', unit: u, target: noun.chosen.target_text, cand: noun.chosen, all: u.cands }],
        };
      }
      // 3. Article/possessive + optional adj + noun (e.g. En bok, Min bil, Det store huset)
      return matchNounPhrase(lang, units, idx, 'subject', ortho);
    }

    function matchNounPhrase(lang, units, idx, slotName, ortho) {
      if (idx >= units.length) return null;
      const u0 = units[idx];

      // Object pronoun (for object slot only)
      if (slotName === 'object') {
        const objP = pickCandidate(u0, c => c.pos === 'PD' && (c.source_slot === 'object' || c.source_slot === 'reflexive'));
        if (objP) {
          return {
            next: idx + 1,
            isShortObjectPronoun: true,
            decisions: [{ slot: slotName, unit: u0, target: objP.chosen.target_text, cand: objP.chosen, all: u0.cands }],
          };
        }
      }

      // Determiner/possessive/numeral + [adj] + noun
      const det = pickCandidate(u0, c =>
        (c.pos === 'PD' && (c.source_slot.startsWith('article_') || c.source_slot.startsWith('possessive_') || c.source_slot === 'subject'))
        || c.pos === 'NUM');
      if (det && idx + 1 < units.length) {
        const u1 = units[idx + 1];
        const adj = pickCandidate(u1, c => c.pos === 'A');
        if (adj && idx + 2 < units.length) {
          const u2 = units[idx + 2];
          const n2 = pickCandidate(u2, c => c.pos === 'N');
          if (n2) {
            return {
              next: idx + 3,
              decisions: [
                { slot: slotName, unit: u0, target: det.chosen.target_text, cand: det.chosen, all: u0.cands },
                { slot: slotName, unit: u1, target: adj.chosen.target_text, cand: adj.chosen, all: u1.cands },
                { slot: slotName, unit: u2, target: n2.chosen.target_text, cand: n2.chosen, all: u2.cands },
              ],
            };
          }
        }
        const n1 = pickCandidate(u1, c => c.pos === 'N');
        if (n1) {
          return {
            next: idx + 2,
            decisions: [
              { slot: slotName, unit: u0, target: det.chosen.target_text, cand: det.chosen, all: u0.cands },
              { slot: slotName, unit: u1, target: n1.chosen.target_text, cand: n1.chosen, all: u1.cands },
            ],
          };
        }
      }

      // Bare noun (mass noun, plural, or definite noun: brød, kaffe, vatten, boken, husene)
      const bareN = pickCandidate(u0, c => c.pos === 'N');
      if (bareN) {
        return {
          next: idx + 1,
          decisions: [{ slot: slotName, unit: u0, target: bareN.chosen.target_text, cand: bareN.chosen, all: u0.cands }],
        };
      }
      return null;
    }

    function matchPrepPhrase(lang, units, idx, ortho) {
      if (idx + 1 >= units.length) return null;
      const prep = pickCandidate(units[idx], c => c.pos === 'PREP');
      if (!prep) return null;
      const np = matchNounPhrase(lang, units, idx + 1, 'object', ortho);
      if (!np) return null;
      return {
        next: np.next,
        decisions: [
          { slot: 'time', unit: units[idx], target: prep.chosen.target_text, cand: prep.chosen, all: units[idx].cands },
          ...np.decisions,
        ],
      };
    }

    function matchTimeOrPlace(lang, units, idx, ortho) {
      if (idx >= units.length) return null;
      const u = units[idx];
      if (u.isTimePhrase) {
        const cand = u.cands[0] || {
          id: `v2_${lang}_time_${u.lower}`, candidate_id: 'time_phrase', intent_id: null,
          source_language: lang, source_text: u.raw, target_text: u.timeTarget,
          pos: 'ADV', source_slot: 'time', target_slot: 'time', meaning: u.timeTarget,
          evidence_class: 'model_proposed', source_kind: 'skandisk_v2_grammar', origin: 'v2_grammar',
        };
        return {
          next: idx + 1,
          decisions: [{ slot: 'time', unit: u, target: u.timeTarget, cand, all: u.cands }],
        };
      }
      return matchPrepPhrase(lang, units, idx, ortho);
    }

    function matchFiniteVerb(lang, unit, ortho) {
      if (isModal(lang, unit)) {
        const target = toOrtho(grammar.modals[lang][unit.lower], ortho);
        const cand = unit.cands.find(c => c.pos === 'V') || unit.cands[0];
        return { kind: 'modal', target, cand };
      }
      if (isAux(lang, unit)) {
        const target = toOrtho(grammar.auxiliaries[lang][unit.lower], ortho);
        const cand = unit.cands.find(c => c.pos === 'V') || unit.cands[0];
        return { kind: 'aux', target, cand };
      }
      if (isCopula(lang, unit)) {
        const target = toOrtho(grammar.copulas[lang][unit.lower], ortho);
        const cand = unit.cands.find(c => c.pos === 'V') || unit.cands[0];
        return { kind: 'copula', target, cand };
      }
      const fin = pickCandidate(unit, c => c.pos === 'V' && (c.source_slot === 'present' || c.source_slot === 'past'));
      if (fin) {
        return { kind: 'main', tense: fin.chosen.source_slot, target: fin.chosen.target_text, cand: fin.chosen };
      }
      return null;
    }

    function matchTail(lang, units, idx, verbInfo, allowNegation, ortho) {
      let cur = idx;
      const decisions = [];

      // Optional short object pronoun before negation (main verb only: "Jeg ser dig ikke.")
      let sawObject = false;
      if (verbInfo.kind === 'main' && cur < units.length) {
        const objP = pickCandidate(units[cur], c => c.pos === 'PD' && (c.source_slot === 'object' || c.source_slot === 'reflexive'));
        if (objP && cur + 1 < units.length && isNegation(lang, units[cur + 1])) {
          decisions.push({ slot: 'object', unit: units[cur], target: objP.chosen.target_text, cand: objP.chosen, all: units[cur].cands });
          sawObject = true;
          cur += 1;
        }
      }

      // Optional negation
      if (allowNegation && cur < units.length && isNegation(lang, units[cur])) {
        const negCand = units[cur].cands.find(c => c.target_text === 'ikke') || units[cur].cands[0];
        decisions.push({ slot: 'negation', unit: units[cur], target: 'ikke', cand: negCand, all: units[cur].cands });
        cur += 1;
      }

      // Modal requires bare infinitive
      if (verbInfo.kind === 'modal') {
        if (cur >= units.length) return null;
        const inf = pickCandidate(units[cur], c => c.pos === 'V' && c.source_slot === 'infinitive');
        if (!inf) return null;
        decisions.push({ slot: 'predicate', unit: units[cur], target: inf.chosen.target_text, cand: inf.chosen, all: units[cur].cands });
        cur += 1;
      }

      // Auxiliary har/hadde requires supine (or can act as main verb "have" + object!)
      if (verbInfo.kind === 'aux') {
        const sup = cur < units.length ? pickCandidate(units[cur], c => c.pos === 'V' && (c.source_slot === 'supine' || c.source_slot === 'past_participle')) : null;
        if (sup) {
          decisions.push({ slot: 'predicate', unit: units[cur], target: sup.chosen.target_text, cand: sup.chosen, all: units[cur].cands });
          cur += 1;
        } else {
          // Treat har/hadde as possessive main verb ("Jag har en bok.")
          const np = matchNounPhrase(lang, units, cur, 'object', ortho);
          if (!np) return null;
          decisions.push(...np.decisions);
          cur = np.next;
          sawObject = true;
        }
      }

      // Copula takes predicate adjective, NP, or time/place adverb
      if (verbInfo.kind === 'copula') {
        if (cur < units.length) {
          const adj = pickCandidate(units[cur], c => c.pos === 'A');
          if (adj) {
            decisions.push({ slot: 'object', unit: units[cur], target: adj.chosen.target_text, cand: adj.chosen, all: units[cur].cands });
            cur += 1;
            sawObject = true;
          } else {
            const np = matchNounPhrase(lang, units, cur, 'object', ortho);
            if (np) {
              decisions.push(...np.decisions);
              cur = np.next;
              sawObject = true;
            }
          }
        }
      }

      // Optional object NP (if not already consumed)
      if (!sawObject && cur < units.length && !units[cur].isTimePhrase) {
        const ppCheck = matchPrepPhrase(lang, units, cur, ortho);
        if (!ppCheck) {
          const np = matchNounPhrase(lang, units, cur, 'object', ortho);
          if (np) {
            decisions.push(...np.decisions);
            cur = np.next;
            sawObject = true;
          }
        }
      }

      // Optional trailing time/place phrase(s) (up to 2)
      for (let t = 0; t < 2 && cur < units.length; t += 1) {
        const tp = matchTimeOrPlace(lang, units, cur, ortho);
        if (!tp) break;
        decisions.push(...tp.decisions);
        cur = tp.next;
      }

      if (cur !== units.length) return null;
      return decisions;
    }

    function tryControlledSentence(lang, sentTokens, rawSentence, ortho) {
      // Trim leading/trailing whitespace inside sentence chunk
      let first = 0;
      let last = sentTokens.length - 1;
      while (first <= last && sentTokens[first].type === 'space') first += 1;
      while (last >= first && sentTokens[last].type === 'space') last -= 1;
      if (first > last) return null;

      const leadSpace = sentTokens.slice(0, first).map(t => t.text).join('');
      const trailSpace = sentTokens.slice(last + 1).map(t => t.text).join('');
      const core = sentTokens.slice(first, last + 1);
      const sentenceStart = core[0].start;
      const sentenceEnd = core[core.length - 1].end;
      const sentenceText = core.map(t => t.text).join('');

      const fail = (reasonCode) => ({
        status: 'abstained',
        leadSpace,
        trailSpace,
        sourceText: sentenceText,
        targetText: sentenceText,
        sourceStart: sentenceStart,
        sourceEnd: sentenceEnd,
        reasonCodes: [reasonCode],
        ruleIds: [],
        evidenceClass: 'model_proposed',
        tense: null,
        frame: null,
        decisions: [],
      });

      if (core.some(t => t.type === 'protected')) return fail('protected_content');

      let punct = '';
      let body = core;
      const lastTok = core[core.length - 1];
      if (lastTok.type === 'separator') {
        if (!/^[.?!]$/.test(lastTok.text)) return fail('unsupported_punctuation');
        punct = lastTok.text;
        body = core.slice(0, -1);
      }
      if (!body.length) return fail('unsupported_clause_shape');
      if (body.some(t => t.type === 'separator')) return fail('unsupported_punctuation');

      const wordTokens = body.filter(t => t.type === 'word');
      if (wordTokens.length < 2) return fail('unsupported_clause_shape');

      const units = groupClauseUnits(lang, wordTokens, ortho);
      if (units.some(u => !u.cands.length && !u.isTimePhrase && !isModal(lang, u) && !isAux(lang, u) && !isCopula(lang, u) && !isWhWord(lang, u) && !isSubordinator(lang, u))) {
        return fail('unknown_source_word');
      }

      let ruleId = null;
      let frame = null;
      let decisions = null;

      // Pattern A: Subordinate clause (no terminal '?' or '!', starts with subordinator: "att jag inte har en bok")
      if (!punct && isSubordinator(lang, units[0])) {
        const subTarget = toOrtho(grammar.subordinators[lang][units[0].lower], ortho);
        const subCand = units[0].cands[0];
        const subj = matchSubject(lang, units, 1, ortho);
        if (subj && subj.next < units.length) {
          let cur = subj.next;
          const subDecs = [
            { slot: 'subordinator', unit: units[0], target: subTarget, cand: subCand, all: units[0].cands },
            ...subj.decisions,
          ];
          if (cur < units.length && isNegation(lang, units[cur])) {
            const negCand = units[cur].cands.find(c => c.target_text === 'ikke') || units[cur].cands[0];
            subDecs.push({ slot: 'negation', unit: units[cur], target: 'ikke', cand: negCand, all: units[cur].cands });
            cur += 1;
          }
          if (cur < units.length) {
            const v = matchFiniteVerb(lang, units[cur], ortho);
            if (v) {
              const tail = matchTail(lang, units, cur + 1, v, false, ortho);
              if (tail) {
                ruleId = 'subordinate_clause';
                frame = `v2_${v.kind}`;
                decisions = [...subDecs, { slot: 'predicate', unit: units[cur], target: v.target, cand: v.cand, all: units[cur].cands }, ...tail];
              }
            }
          }
        }
      }

      // Pattern B: Wh-question (ends with '?')
      if (!decisions && punct === '?' && isWhWord(lang, units[0])) {
        const whTarget = toOrtho(grammar.wh_words[lang][units[0].lower], ortho);
        const whCand = units[0].cands[0];
        const whDec = { slot: 'wh', unit: units[0], target: whTarget, cand: whCand, all: units[0].cands };
        if (units.length >= 2) {
          const v = matchFiniteVerb(lang, units[1], ortho);
          if (v) {
            // Try wh-as-subject ("Vem har en bok?") vs wh-fronted V2 ("Var bor du?")
            const subjAfterV = matchSubject(lang, units, 2, ortho);
            if (subjAfterV) {
              const tail = matchTail(lang, units, subjAfterV.next, v, true, ortho);
              if (tail) {
                ruleId = 'wh_question_v2';
                frame = `v2_${v.kind}`;
                decisions = [whDec, { slot: 'predicate', unit: units[1], target: v.target, cand: v.cand, all: units[1].cands }, ...subjAfterV.decisions, ...tail];
              }
            }
            if (!decisions && ['vem', 'hvem', 'vad', 'hvad', 'hva'].includes(units[0].lower)) {
              const tail = matchTail(lang, units, 2, v, true, ortho);
              if (tail) {
                ruleId = 'wh_question_subject';
                frame = `v2_${v.kind}`;
                decisions = [whDec, { slot: 'predicate', unit: units[1], target: v.target, cand: v.cand, all: units[1].cands }, ...tail];
              }
            }
          }
        }
      }

      // Pattern C: V1 Yes/No question (ends with '?')
      if (!decisions && punct === '?') {
        const v = matchFiniteVerb(lang, units[0], ortho);
        if (v) {
          const subj = matchSubject(lang, units, 1, ortho);
          if (subj) {
            const tail = matchTail(lang, units, subj.next, v, true, ortho);
            if (tail) {
              ruleId = 'yes_no_question_v1';
              frame = `v2_${v.kind}`;
              decisions = [{ slot: 'predicate', unit: units[0], target: v.target, cand: v.cand, all: units[0].cands }, ...subj.decisions, ...tail];
            }
          }
        }
      }

      // Pattern D: V2 Fronted Time/Place declarative (ends with '.' or no punct)
      if (!decisions && (punct === '.' || punct === '')) {
        const fronted = matchTimeOrPlace(lang, units, 0, ortho);
        if (fronted && fronted.next < units.length) {
          const v = matchFiniteVerb(lang, units[fronted.next], ortho);
          if (v) {
            const subj = matchSubject(lang, units, fronted.next + 1, ortho);
            if (subj) {
              const tail = matchTail(lang, units, subj.next, v, true, ortho);
              if (tail) {
                ruleId = 'fronted_v2_declarative';
                frame = `v2_${v.kind}`;
                decisions = [...fronted.decisions, { slot: 'predicate', unit: units[fronted.next], target: v.target, cand: v.cand, all: units[fronted.next].cands }, ...subj.decisions, ...tail];
              }
            }
          }
        }
      }

      // Pattern E: Standard SVO / Copula / Modal / Perfect declarative
      if (!decisions && (punct === '.' || punct === '')) {
        const subj = matchSubject(lang, units, 0, ortho);
        if (subj && subj.next < units.length) {
          const v = matchFiniteVerb(lang, units[subj.next], ortho);
          if (v) {
            const tail = matchTail(lang, units, subj.next + 1, v, true, ortho);
            if (tail) {
              ruleId = `declarative_${v.kind}`;
              frame = `v2_${v.kind}`;
              decisions = [...subj.decisions, { slot: 'predicate', unit: units[subj.next], target: v.target, cand: v.cand, all: units[subj.next].cands }, ...tail];
            }
          }
        }
      }

      if (!decisions) return fail('unsupported_clause_shape');

      // Render sentence preserving original capitalization on the first word (and capitalized words).
      const renderedParts = decisions.map((d, idx) => {
        const txt = idx === 0 ? matchCase(d.unit.raw, d.target, lang) : matchCase(d.unit.raw, d.target, lang);
        return txt;
      });
      const targetText = renderedParts.join(' ') + punct;

      return {
        status: 'draft',
        leadSpace,
        trailSpace,
        sourceText: sentenceText,
        targetText,
        sourceStart: sentenceStart,
        sourceEnd: sentenceEnd,
        reasonCodes: [],
        ruleIds: [ruleId],
        evidenceClass: 'model_proposed',
        tense: frame,
        frame,
        decisions: decisions.map(d => ({
          slot: d.slot,
          sourceText: d.unit.raw,
          targetText: matchCase(d.unit.raw, d.target, lang),
          selectedMappingId: d.cand?.id || `v2_${lang}_${d.slot}`,
          candidateId: d.cand?.candidate_id || null,
          sourceSlot: d.cand?.source_slot || d.slot,
          targetSlot: d.cand?.target_slot || d.slot,
          ruleIds: [ruleId],
          candidates: d.all || (d.cand ? [d.cand] : []),
        })),
      };
    }

    function translateControlled(lang, text, ortho) {
      if (lang === 'en') {
        throw new V2TranslationError('unsupported_language', 'Controlled sentence mode supports Swedish, Danish, and Norwegian Bokmål.');
      }
      const chunks = splitSentences(text);
      const sentences = [];
      const segments = [];
      let sentenceIdx = 0;

      for (const chunk of chunks) {
        if (chunk.kind === 'gap') {
          const raw = chunk.tokens.map(t => t.text).join('');
          segments.push({ status: 'preserved', sourceText: raw, targetText: raw, start: chunk.tokens[0].start, end: chunk.tokens[chunk.tokens.length - 1].end, candidates: [] });
          continue;
        }
        const raw = chunk.tokens.map(t => t.text).join('');
        const res = tryControlledSentence(lang, chunk.tokens, raw, ortho);
        if (!res) {
          segments.push({ status: 'preserved', sourceText: raw, targetText: raw, start: chunk.tokens[0].start, end: chunk.tokens[chunk.tokens.length - 1].end, candidates: [] });
          continue;
        }
        if (res.leadSpace) {
          segments.push({ status: 'preserved', sourceText: res.leadSpace, targetText: res.leadSpace, candidates: [] });
        }
        sentences.push(res);
        segments.push({
          status: res.status === 'draft' ? 'mapped' : 'unknown',
          sourceText: res.sourceText,
          targetText: res.targetText,
          sentenceIndex: sentenceIdx,
          candidates: [],
        });
        sentenceIdx += 1;
        if (res.trailSpace) {
          segments.push({ status: 'preserved', sourceText: res.trailSpace, targetText: res.trailSpace, candidates: [] });
        }
      }

      const drafted = sentences.filter(s => s.status === 'draft').length;
      const abstained = sentences.filter(s => s.status === 'abstained').length;
      let status = 'empty';
      if (sentences.length) {
        if (drafted > 0 && abstained === 0) status = 'draft';
        else if (drafted > 0) status = 'partial';
        else status = 'unsupported';
      }

      const lexicalSuggestions = abstained > 0 ? lookupLexical(lang, text, ortho) : null;
      return {
        mode: 'controlled_draft',
        completeTranslation: false,
        evidenceClass: 'model_proposed',
        status,
        text: segments.map(s => s.targetText).join(''),
        segments,
        sentences,
        counts: { draftSentences: drafted, abstainedSentences: abstained },
        lexicalSuggestions,
      };
    }

    function translate({ sourceLanguage, text, mode = 'lexical', orthography = 'ae_oe' }) {
      if (!LANGUAGES.includes(sourceLanguage)) {
        throw new V2TranslationError('unsupported_language', `Unsupported source language: ${sourceLanguage}`);
      }
      if (typeof text !== 'string') {
        throw new V2TranslationError('invalid_request', 'Input text must be a string.');
      }
      if (text.length > MAX_TEXT_LENGTH) {
        throw new V2TranslationError('input_too_long', `Input exceeds ${MAX_TEXT_LENGTH} characters.`);
      }
      if (!text.trim()) {
        return {
          mode: mode === 'controlled' ? 'controlled_draft' : 'lexical_draft',
          completeTranslation: false,
          evidenceClass: 'model_proposed',
          status: 'empty',
          text: '',
          segments: [],
          sentences: [],
          counts: { draftSentences: 0, abstainedSentences: 0 },
        };
      }
      if (mode === 'controlled') return translateControlled(sourceLanguage, text, orthography);
      return lookupLexical(sourceLanguage, text, orthography);
    }

    return { translate, bundle };
  }

  const api = Object.freeze({
    SCHEMA,
    MAX_TEXT_LENGTH,
    LANGUAGES,
    V2TranslationError,
    validateBundle,
    createTranslator,
  });

  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UscanV2Translation = api;
})(typeof globalThis !== 'undefined' ? globalThis : window);
