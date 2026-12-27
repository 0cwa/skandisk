import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {gunzipSync} from 'node:zlib';
import {expand, makeCatalog, normalized, spelling} from '../learner-site/practice/course.mjs';
import {probes, scenes} from '../learner-site/practice/scenes.mjs';
import {readings} from '../learner-site/practice/readings.mjs';

const site = new URL('../learner-site/', import.meta.url);
const json = path => JSON.parse(readFileSync(new URL(path, site)));
const catalog = makeCatalog(json('data/v2-dictionary.json'), json('practice/data/evidence.json'), json('lessons-v2.json').lessons);
const languages = ['en', 'sv', 'da', 'nb', 'project'];
const strings = value => typeof value === 'string' ? [value] : Object.values(value).flatMap(strings);
const words = text => ' ' + normalized(text).match(/\p{L}+/gu).join(' ') + ' ';

// Check who supplies each clue, the order of the details in the supported
// option, and the link between each model clause and its self-check.
// These are fixtures for the authored material only, never for learner input.
const situations = {
  invitation: {
    turns: [
      ['Maja', 'Har du {c_516cafb4bf} i dag', 'i parken', 'en {c_9b333fe90f}'],
      ['Nora', 'I dag {c_6b57213922.present} jeg', 'Kan jeg komme {c_6504782f8a}', 'kan bringe kake'],
      ['Maja', 'Ja! I morgen er jeg hjemme', 'hos mig {c_39ac1d80db}', 'har kaffe og kake', 'Har du te?'],
    ],
    supported: [/(?=.*(?:tomorrow|i morg[eo]n))(?=.*Maja)/iu, /^Te(a)? /u],
    role: 'Nora',
    checks: [
      ['jeg kommer i morgen', /tomorrow|i morg[eo]n/u],
      ['Jeg kan {c_fa6926a71b.infinitive} te', /\btea?\b/u],
    ],
  },
  cups: {
    turns: [
      ['Oskar', 'to {c_5fbe7d04cf.pl_ind} kaffe', 'vil ha kaffe med melk'],
      ['Silje', 'Nej', 'vil ha kaffe uten melk'],
      ['Lars', 'Te med melk'],
      ['Alva', 'Her er {c_5fbe7d04cf.pl_def}', 'den {c_229c7fff00.definite} koppen er det kaffe med melk',
        'den {c_e4b2e3965a.definite} koppen er det te uten melk', 'den {c_804f290ad1.definite} koppen er det kaffe uten melk'],
    ],
    supported: [/(?:red|r[öø]d).*(?:yellow|gul)/iu, /(?:milk|mjölk|mælk|melk).*(?:blue|blå)/u],
    role: 'Lars',
    checks: [
      ['Den blå {c_5fbe7d04cf.sg_def} er min', /blue|blå/u],
      ['Kan jeg {c_82cf1eeb68.infinitive} melk, takk?', /milk|mjölk|mælk|melk/u],
    ],
  },
  pickup: {
    turns: [
      ['Ida', 'Min søster Sara og jeg', 'Kan du hente {c_37695f611e.object}'],
      ['Emil', 'Jeg {c_f727516668.present} en rød bil', 'foran stationen'],
      ['Ida', 'Sara står ved den store døren', 'en rød bil {c_4610fae428} stationen', 'ser jeg {c_d9c26afeac.object} ikke'],
      ['Emil', 'Nu er min bil {c_5405c257ce} stationen', 'venter ved hotellet', 'Kan {c_d5ff0da277.subject} gå til mig sammen?'],
    ],
    supported: [/Ida.*(?:front|framför|foran).*Emil.*(?:behind|bak|bag)/u, /^(?:Join|Hämta|Hente) Sara .*hotel/u],
    role: 'Ida',
    checks: [
      ['Jeg {c_ef92c930a2.present} Sara', /Sara/u],
      ['Vi {c_92e6d37ea9.present} til hotellet sammen', /hotel.*(?:together|tillsammans|sammen)/u],
    ],
  },
  library: {
    turns: [
      ['Ester', 'I går {c_f083974af5.past} jeg to bøker', 'en liten bok om {c_433fdc9e9c.pl_ind}',
        'finner jeg bare boken om Oslo', 'den {c_8f0c8ecb30.definite} boken'],
      ['Amir', 'Jeg {c_e8c3eb6054.past} en liten bok, men den var min', 'om en hund', 'Din bok om tog var på bordet ved vinduet'],
      ['Signe', 'Efter lunch {c_e7c94a5a11.past} jeg en liten bok på bordet ved vinduet',
        'Jeg {c_fcef7fce82.past} at den var din, Amir', 'Jeg {c_a166dea470.past} den i den blå vesken'],
      ['Ester', 'Min veske er rød', 'Hvem har den blå vesken?'],
      ['Amir', 'Den er min', 'to {c_8f0c8ecb30.plural} {c_c0d386cfa2.pl_ind} i min veske', 'til biblioteket i morgen'],
    ],
    supported: [/(?:his own|sin egen).*Signe.*(?:another|annan|anden|annen)/u, /Ester.*Oslo.*Amir.*(?:train|tåg|tog)/u],
    role: 'Ester',
    checks: [
      ['jeg kommer til biblioteket i morgen', /library tomorrow|biblioteket i morg[eo]n/u],
      ['Kan du bringe boken om tog?', /Amir.*(?:train|tåg|tog)/u],
      ['Jeg bringer boken om Oslo', /Oslo/u],
    ],
  },
};

function fields(record, text, lists, nested = []) {
  assert.deepEqual(Object.keys(record).sort(), [...text, ...lists, ...nested].sort());
  for (const key of text) assert.equal(typeof record[key], 'string', key);
  for (const key of lists) assert.ok(Array.isArray(record[key]), key);
}

function includesForm(line, pattern) {
  assert.ok(expand(catalog, pattern).some(form => line.includes(form)), pattern + ' in ' + line);
}

test('the public module serves four increasingly long conversations with one turn per paragraph', () => {
  assert.deepEqual(Object.keys(readings), Object.keys(situations));
  let previous = 0;
  for (const [slug, reading] of Object.entries(readings)) {
    fields(reading, ['model'], ['paragraphs'], languages);
    const {turns, checks} = situations[slug];
    assert.equal(reading.paragraphs.length, turns.length);
    let length = 0;
    for (const [i, [speaker, ...facts]] of turns.entries()) {
      const line = reading.paragraphs[i];
      assert.equal(line.split(' — ').length, 2);
      assert.equal(line.split(' — ')[0], speaker);
      length += line.match(/\p{L}+/gu).length - 1;
      for (const fact of facts) includesForm(line, fact);
    }
    assert.ok(length > previous, slug);
    previous = length;
    for (const [clause] of checks) includesForm(reading.model, clause);
  }
});

for (const lang of languages) {
  test(lang + ' supplies complete questions, quoted evidence, a single supported option and a matching rubric', () => {
    for (const [slug, reading] of Object.entries(readings)) {
      const copy = reading[lang], {role, supported, checks} = situations[slug];
      fields(copy, ['title', 'lead', 'reply'], ['questions', 'criteria']);
      assert.ok(copy.reply.includes(role), copy.reply);
      assert.equal(copy.criteria.length, checks.length);
      for (const [i, criterion] of copy.criteria.entries()) {
        assert.ok(criterion.startsWith(lang === 'en' ? 'I ' : lang === 'sv' ? 'Jag ' : 'Jeg '), criterion);
        assert.match(criterion, checks[i][1]);
      }
      assert.equal(copy.questions.length, supported.length);
      for (const [i, {prompt, options, why, cue}] of copy.questions.entries()) {
        fields(copy.questions[i], ['prompt', 'why', 'cue'], ['options']);
        assert.match(prompt, /\?$/u);
        assert.notEqual(cue, why);
        assert.match(why, /«[^»]+»/u);
        assert.ok(!words(cue).includes(words(options[0])), cue);
        for (const set of ['ae_oe', 'a_o']) {
          const show = text => lang === 'project' ? spelling(text, set) : text;
          const displayed = options.map(show);
          assert.equal(new Set(displayed.map(text => normalized(text, false))).size, 3);
          assert.deepEqual(displayed.map(text => supported[i].test(text)), [true, false, false], prompt);
          for (const [, quote] of show(why + ' ' + cue).matchAll(/«([^»]+)»/gu)) {
            assert.ok(reading.paragraphs.some(line => spelling(line, set).toLowerCase().includes(quote.toLowerCase())), quote);
          }
        }
      }
      if (lang !== 'en') {
        const english = new Set(strings(reading.en));
        for (const text of strings(copy)) assert.ok(!english.has(text), 'Untranslated ' + text);
      }
    }
  });
}

test('Skandisk uses checked release forms shared with the site and round-trips both spellings', () => {
  const file = new URL('downloads/v2/skandisk-v2-dictionary.jsonl.gz', site);
  const forms = new Set();
  for (const line of gunzipSync(readFileSync(file)).toString().trim().split('\n')) {
    const row = JSON.parse(line), entry = catalog.entries.get(row.id);
    if (entry.screen.hold || row.label === 'check') continue;
    const live = new Set(entry.af.flatMap(a => [a.f, ...Object.values(a.sl)]));
    for (const a of row.accepted_forms) {
      for (const form of [a.form, ...Object.values(a.morphology.slots)]) {
        if (live.has(form)) forms.add(form);
      }
    }
  }
  for (const [slug, {paragraphs, model, project}] of Object.entries(readings)) {
    const names = new Set(situations[slug].turns.map(([name]) => name));
    if (slug === 'pickup') names.add('Sara');
    if (slug === 'pickup' || slug === 'library') names.add('Oslo');
    for (const line of strings([paragraphs, model, project])) {
      assert.doesNotMatch(line, /[äö]/iu);
      assert.equal(normalized(spelling(line, 'a_o')), normalized(line));
      for (const word of line.match(/\p{L}+/gu)) {
        assert.ok(names.has(word) || forms.has(word.toLowerCase()), word + ' in ' + line);
      }
    }
  }
});

test('all fields are plain text and keep assessment contexts and transfer answers out of practice', () => {
  const reserved = [
    ...Object.values(probes).flatMap(p => [...p.reading, ...p.choices.flat(), ...p.transfer.flat()]),
    ...Object.values(scenes).flatMap(s => [s.reading, ...expand(catalog, s.transfer), ...expand(catalog, s.challenge)]),
  ].map(words);
  for (const text of strings(readings)) {
    assert.ok(text && text.trim() === text && text === text.normalize('NFC'));
    assert.doesNotMatch(text.replace(/«[^«»]+»/gu, ''), /[«»]/u);
    assert.doesNotMatch(text, /[<>{}\n\r�]|undefined|___|c_[a-f0-9]{10}/u);
    const content = words(text);
    for (const sample of reserved) assert.ok(!content.includes(sample), sample + ' in ' + text);
  }
});
