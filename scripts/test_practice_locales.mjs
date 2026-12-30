// A language pack can be tested independently before enabling the locale.
// PRACTICE_LANG=sv node --test scripts/test_practice_locales.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {views} from '../learner-site/practice/views.mjs';
import {combine} from '../learner-site/practice/locale.mjs';
import {languages, makeCatalog, sceneTask, probeTask, routeSteps, switchCourse, wordTask,
  judge, spelling, notices, normalized, soundTasks, phraseTasks, readingDeck, teachingText} from '../learner-site/practice/course.mjs';
import {readings} from '../learner-site/practice/readings.mjs';
import {probes} from '../learner-site/practice/scenes.mjs';
import {newProgress, probeGoals, rounds, record} from '../learner-site/practice/schedule.mjs';
import {stages, validated} from '../learner-site/practice/progress.mjs';
import {ui as englishUI} from '../learner-site/practice/locales/ui.en.mjs';
import * as english from '../learner-site/practice/locales/route.en.mjs';

const site = new URL('../learner-site/', import.meta.url);
const json = path => JSON.parse(readFileSync(new URL(path, site)));
const labels = json('locales/catalog.json');
const {lessons} = json('lessons-v2.json');
const data = makeCatalog(json('data/v2-dictionary.json'), json('practice/data/evidence.json'), lessons);
const audio = new Map(json('downloads/v2/skandisk-v2-audio-manifest.json').entries.map(clip => [clip.id, clip]));
const selected = process.env.PRACTICE_LANG ? [process.env.PRACTICE_LANG] : Object.keys(languages);
const courses = [];
const keys = object => Object.keys(object).sort();
const slots = text => [...text.matchAll(/\{[a-zA-Z]+\}/g)].map(m => m[0]).sort();

function copy(reference, target, key, lang) {
  if (typeof reference === 'string') {
    assert.ok(typeof target === 'string' && target.trim().length, key);
    assert.deepEqual(slots(target), slots(reference), key);
    if (lang !== 'en' && /[a-z]{3,} [a-z]{3,}/i.test(reference) && !key.includes('.read.') && !key.includes('.review.')) {
      assert.notEqual(target, reference, 'Untranslated instruction at ' + key);
    }
    return;
  }
  assert.ok(target && typeof target === 'object', key);
  for (const [k, item] of Object.entries(reference)) {
    if (['extra', 'steps', 'errors', 'transferErrors', 'challengeErrors', 'targetOptions'].includes(k) && key.startsWith('course.')) continue;
    copy(item, target[k], key + '.' + k, lang);
  }
}

test('example spelling keeps IPA, explicit contrasts and source-language prose intact', () => {
  const convert = text => teachingText(text, 'project', 'a_o');
  assert.equal(convert('Køre /ˈkjøː.rə/ har lang ø.'), 'Köre /ˈkjøː.rə/ har lang ö.');
  assert.equal(convert('Tør har ø eller ö. Prøv tør eller tör.'), 'Tör har ø eller ö. Pröv tør eller tör.');
  assert.equal(convert('Køre og köre. Skriv bøker eller böker.'), 'Køre og köre. Skriv bøker eller böker.');
  assert.equal(convert('Bøkerne er de to du ser.'), 'Bökerne er de to du ser.');
  assert.equal(teachingText('Skriv bøger og æble.', 'da', 'a_o'), 'Skriv bøger og æble.');
});

test('a removed word keeps its schedule and lesson history until a replacement alias arrives', () => {
  const locale = combine('en', english, englishUI, labels, lessons);
  const now = Date.UTC(2026, 9, 1);
  const id = 'c_0123456789', replacement = 'c_42d75ab7ef';
  const p = newProgress();
  p.goals.hello = {completed: now, rounds: 1, advanced: false, resume: null};
  const card = record(p, {id, skill: 'listen', correct: true, helped: false, seconds: 1}, now);
  const saved = validated(JSON.parse(JSON.stringify(p)), data);
  assert.deepEqual(saved, p);
  const paused = views(data, locale, saved, card.due);
  assert.equal(paused.review.due, 0);
  assert.equal(paused.review.next, null);
  assert.throws(() => validated({...p, cards: {['listen/' + id]: {...card, reps: -1}}}, data));
  assert.throws(() => validated({...p, cards: {['write/' + id + '/transfer']: card}}, data));

  const updated = {...data, aliases: {...data.aliases, [id]: replacement}};
  const restored = validated(saved, updated);
  assert.deepEqual(restored.cards, {['listen/' + replacement]: card});
  assert.deepEqual(views(updated, locale, restored, card.due).review.queue.map(item => item.id), [replacement]);
});

for (const lang of selected) {
  assert.ok(Object.hasOwn(labels.locales, lang));
  const {ui} = await import('../learner-site/practice/locales/ui.' + lang + '.mjs');
  const route = await import('../learner-site/practice/locales/route.' + lang + '.mjs');
  const locale = combine(lang, route, ui, labels, lessons, lang === 'en' ? null : json('locales/lessons/skandisk-v2/' + lang + '.json'));
  courses.push(locale);
  test(lang + ' keeps the paused tile exercise after an earlier writing success', () => {
    for (const id of route.order) {
      const p = newProgress();
      const sequence = routeSteps(p, id, locale);
      record(p, {skill: 'write', id, correct: true, helped: false, seconds: 5}, Date.UTC(2026, 9, 1));
      for (const resume of sequence) {
        p.goals[id] = {resume, advanced: false, completed: null, rounds: 0};
        assert.deepEqual(routeSteps(p, id, locale), sequence, id + ' paused before ' + resume);
      }
      p.goals[id].resume = null;
      assert.ok(!routeSteps(p, id, locale).includes('build'));
    }
  });
  test(lang + ' contains all interface strings, course material and private check prompts', () => {
    copy(englishUI, ui, 'ui', lang);
    copy(english.course, route.course, 'course', lang);
    copy(english.checks, route.checks, 'checks', lang);
    assert.deepEqual(keys(route.course), keys(data.scenes));
    assert.deepEqual([...route.order].sort(), keys(data.scenes));
    for (const lesson of lessons) assert.ok(locale.topics.get(lesson.id)?.title);
    const passive = locale.topics.get('passive-wordbuilding').rules.join(' ');
    assert.ok(passive.includes(data.entries.get('c_8066de0a9a').af[0].sl.passive_present));
    assert.ok(!passive.includes('gjøres'));
    if (lang !== 'en') assert.notDeepEqual(route.order, english.order);
  });
  test(lang + ' supplies route-specific teaching and accepts either orthography', () => {
    let extra = 0;
    for (const id of route.order) {
      const c = route.course[id];
      const sequence = routeSteps(newProgress(), id, locale);
      assert.deepEqual([...sequence].sort(), [...stages, ...c.extra ? ['extra'] : []].sort());
      assert.equal(c.lines.length, data.scenes[id].dialogue.length);
      for (const step of [...sequence, 'review', 'challenge']) {
        const task = sceneTask(data, locale, id, step);
        assert.ok(task.question && task.memory && task.cue, id + ' ' + step);
        if (task.kind === 'choice') {
          assert.equal(new Set(task.options).size, task.options.length);
          assert.ok(task.reason);
        }
        if (task.kind === 'self') continue;
        assert.ok(task.answers.length);
        for (const answer of task.answers) {
          assert.ok(judge(task, answer).correct, id + ' ' + answer);
          assert.equal(judge(task, answer).error, undefined, id + ' ' + answer);
          assert.ok(judge(task, spelling(answer, 'a_o')).correct, id + ' ' + answer);
        }
        const corrections = {write: c.errors, extra: c.extra?.errors, transfer: c.transferErrors, challenge: c.challengeErrors};
        assert.deepEqual(task.errors, corrections[step]);
        if (step === 'extra') {
          extra++;
          assert.ok(task.passage[0] && Object.keys(task.errors || {}).length > 0);
        }
        for (const [wrong, feedback] of Object.entries(task.errors || {})) {
          const result = judge(task, wrong);
          assert.equal(result.correct, false, id + ' ' + step + ' ' + wrong);
          assert.equal(result.error, feedback, id + ' ' + step + ' ' + wrong);
        }
      }
    }
    assert.ok(extra > 0, 'Include at least one contextual exercise addressing a speaker-specific difficulty.');
    if (lang === 'sv') {
      const object = sceneTask(data, locale, 'people', 'extra');
      assert.deepEqual(object.answers.sort(), ['os', 'oss']);
      assert.equal(judge(object, 'vi').correct, false);
      assert.match(judge(sceneTask(data, locale, 'ask', 'transfer'), 'När kommer ni?').error, /hvor och sätt bor före ni/);
      assert.match(judge(sceneTask(data, locale, 'ask', 'challenge'), 'När kommer ni?').error, /Spara kommer ni/);
    } else if (lang === 'da') {
      assert.match(judge(sceneTask(data, locale, 'morning', 'transfer'), 'Jeg spiser frokost').error, /Behold jeg spiser/);
      assert.match(judge(sceneTask(data, locale, 'morning', 'challenge'), 'Jeg spiser frokost').error, /sæt spiser foran jeg/);
      assert.match(judge(sceneTask(data, locale, 'compare', 'challenge'), 'En bedre bog').error, /et hus/);
    }
    for (const goal of probeGoals) for (const round of rounds) for (let i = 0; i < 4; i++) {
      const task = probeTask(data, locale, goal, round, i);
      assert.ok(task.question && task.answers.length);
    }
  });
  if (lang === 'nb') test('Bokmål distinguishes nu and both verb and noun readings of rekke', () => {
    const examples = [
      ['ask', 'extra', ['nu'], ['nå', 'når']],
      ['pass', 'write', ['rakte', 'langet'], ['rakk', 'sendte']],
      ['pass', 'extra', ['rukket'], ['rakt', 'rakk']],
      ['pass', 'transfer', ['Kaffen rakk til alle.'], ['Kaffen rakte til alle.']],
      ['pass', 'challenge', ['Hun har rakt mig saltet.', 'Hun har langet mig saltet.'], ['Hun har rukket mig saltet.']],
      ['row', 'extra', ['rad', 'rekke'], ['serie']],
      ['row', 'write', ['serie', 'rekke'], ['rad']],
      ['row', 'transfer', ['En rad stoler.', 'En rekke stoler.'], ['En serie stoler.']],
      ['row', 'challenge', ['Vi leser om en rekke hendelser.', 'Vi leser om en serie begivenheder.'],
        ['Vi leser om en rad hendelser.']],
    ];
    for (const [id, step, accepted, rejected] of examples) {
      const task = sceneTask(data, locale, id, step);
      for (const value of accepted) assert.ok(judge(task, value).correct, value);
      for (const value of rejected) {
        const result = judge(task, value);
        assert.equal(result.correct, false, value);
        assert.ok(result.error, value);
      }
    }
  });

  test(lang + ' describes distinct listener and speaker risks once, including identical spellings', () => {
    const p = newProgress();
    p.prefs.lang = lang;
    const {warning} = views(data, locale, p, Date.UTC(2026, 6, 1));
    for (const [key, text] of Object.entries(locale.contrasts || {})) {
      if (!key.includes('.')) continue;
      const [id, type] = key.split('.');
      const entry = data.entries.get(id);
      assert.ok(notices(entry, lang).some(role => role.type === type), key);
      assert.ok(warning(entry).includes(text), key);
    }
    for (const entry of data.entries.values()) {
      const roles = notices(entry, lang);
      for (const mode of ['ae_oe', 'a_o']) {
        p.prefs.spelling = mode;
        const html = warning(entry);
        const messages = html.split('<p class="notice">').slice(1);
        assert.equal(!!messages.length, !!roles.length, entry.id);
        assert.equal(messages.length, new Set(messages).size, entry.id);
        assert.doesNotMatch(html, /undefined|[{].+[}]/);
        for (const n of roles) {
          if (!['speaker', 'listener'].includes(n.type) || normalized(n.trigger) !== normalized(n.word)) continue;
          const redundant = locale.ui[n.type].replace('{trigger}', spelling(n.trigger, mode))
            .replace('{word}', n.word).replace('{where}', locale.ui.localNames[n.where]);
          assert.ok(!html.includes(redundant), entry.id);
        }
      }
    }
    if (lang === 'nb') {
      assert.match(warning(data.entries.get('c_d5ff0da277')), /dansk lytter.*tallet 9/);
      assert.match(warning(data.entries.get('c_417e17843b')), /svensk lytter.*landsby/);
      assert.equal(warning(data.entries.get('c_7c17e00d2e')).match(/class="notice"/g).length, 2);
    }
  });

  test(lang + ' generates supported word practice directly from the screened feed', t => {
    const counts = {read: 0, write: 0, listen: 0, form: 0};
    const prompts = Object.fromEntries(keys(counts).map(skill => [skill, new Set()]));
    const practice = Object.fromEntries(keys(counts).map(skill => [skill, new Set()]));
    const heads = new Set(), signals = new Set();
    const now = Date.UTC(2026, 6, 1);
    for (const entry of data.entries.values()) {
      const p = newProgress();
      p.prefs.lang = lang;
      for (const role of notices(entry, lang)) assert.ok(locale.ui.localNames[role.where], role.where);
      for (const skill of keys(counts)) {
        const task = wordTask(data, locale, entry, skill);
        if (skill === 'read' || skill === 'write') {
          const eligible = lang === 'project' ? !!route.vocabulary[entry.id] : !!entry.screen[skill][lang].length;
          assert.equal(!!task, eligible, entry.id);
        }
        if (!task) continue;
        counts[skill]++;
        assert.ok(task.answers.length && task.question && !task.question.includes('undefined'));
        if (skill === 'listen') {
          const clip = audio.get(entry.id);
          assert.equal(task.audio.id, entry.id);
          assert.equal(clip.form, entry.f);
          assert.equal(clip.ipa, entry.af[0].ipa);
          heads.add(normalized(clip.form));
          signals.add(clip.ipa.replaceAll('.', ''));
        } else if (skill === 'write') assert.deepEqual(task.answers, entry.af.map(af => af.f));
        const possible = skill === 'form' ? 20
          : skill === 'listen' || lang === 'project' ? 1 : entry.screen[skill][lang].length;
        for (let turn = 0; turn < possible; turn++) {
          const generated = wordTask(data, locale, entry, skill, turn);
          assert.ok(generated.answers.every(answer => judge(generated, answer).correct));
          assert.ok(generated.native || generated.answers.every(answer => judge(generated, spelling(answer, 'a_o')).correct));
          if (skill === 'listen') prompts.listen.add(audio.get(entry.id).sha256);
          else {
            const text = generated.nativePrompt || generated.passage.join(' ');
            prompts[skill].add(generated.question + '\n' + normalized(text, !generated.nativePrompt));
          }
        }
        // Exercise one real transition per eligible concept and direction.
        // Direct word practice counts as supported. Forms are never scheduled.
        const first = judge(task, task.answers[0]);
        record(p, {...task, ...first, helped: true, seconds: 1}, now);
        if (skill === 'form') {
          assert.equal(task.skill, 'guided');
          assert.equal(Object.values(p.days)[0].guided, 1);
          assert.equal(p.cards['form/' + entry.id], undefined);
        } else {
          const card = p.cards[skill + '/' + entry.id];
          assert.equal(card.streak, 0);
          assert.equal(card.helped, 1);
        }
        practice[skill].add(entry.id);
        if (skill === 'read' && lang === 'project') {
          const item = route.vocabulary[entry.id];
          assert.ok(item.meaning && item.gap.split('___').length === 2, entry.id);
          assert.notEqual(normalized(item.meaning), normalized(entry.f));
          assert.notEqual(normalized(item.meaning), normalized(route.vocabulary[item.contrast].meaning));
          assert.deepEqual(task.answers, [item.meaning]);
          assert.ok(judge(task, spelling(item.meaning, 'a_o')).correct);
        } else if (skill === 'read') {
          const native = lang === 'en' ? [entry.m] : entry.screen.native[lang];
          assert.ok(task.answers.every(word => native.includes(word)));
        }
      }
    }
    assert.equal(counts.listen, 3201);
    assert.ok(counts.form > 2000);
    if (lang === 'project') {
      assert.ok(counts.read > 0);
      assert.equal(counts.read, keys(route.vocabulary).length);
      assert.equal(counts.write, counts.read);
    } else assert.ok(counts.read > 1000 && counts.write > 1000);
    const sizes = fields => Object.fromEntries(keys(fields).map(skill => [skill, fields[skill].size]));
    assert.deepEqual(sizes(practice), counts);
    t.diagnostic(JSON.stringify({lang, eligible: counts, practiced: sizes(practice),
      prompts: sizes(prompts), recordingHeads: heads.size, ipaInputs: signals.size}));
  });

  test(lang + ' keeps reading comprehension guided and replies private', () => {
    for (const story of Object.values(readings)) for (const mode of ['a_o', 'ae_oe']) {
      const {tasks, title} = readingDeck(story, lang, mode);
      assert.ok(title);
      const p = newProgress();
      const reply = tasks.at(-1);
      assert.equal(reply.kind, 'self');
      assert.equal(reply.skill, 'self');
      assert.equal(reply.answers, undefined);
      assert.deepEqual(reply.passage, story.paragraphs);
      for (const task of tasks.slice(0, -1)) {
        assert.equal(task.skill, 'guided');
        assert.equal(task.kind, 'choice');
        assert.ok(task.cue && task.reason);
        assert.deepEqual(task.passage, story.paragraphs);
        for (const [i, option] of task.options.entries()) {
          const label = task.targetOptions ? spelling(option, mode) : option;
          const answer = judge(task, label);
          assert.equal(answer.correct, i === 0, label);
          record(p, {...answer, skill: task.skill, seconds: 1}, Date.UTC(2026, 6, 1));
        }
      }
      assert.deepEqual(p.cards, {});
      assert.equal(p.study, null);
    }
  });

  test(lang + ' contrasts distinct primary clips and uses each phrase’s own transcript', () => {
    const reserved = new Set(Object.values(probes).map(probe => probe.audio));
    assert.ok(route.soundPairs.length);
    for (const [index, random] of [[0, 0], [1, 0.99]]) {
      for (const task of soundTasks(data, locale, () => random)) {
        assert.ok(task.question && task.memory);
        assert.equal(task.skill, 'guided');
        assert.equal(task.pair.length, 2);
        const [first, second] = task.pair;
        assert.notEqual(first.af[0].ipa, second.af[0].ipa);
        assert.ok(!reserved.has(first.id) && !reserved.has(second.id));
        assert.equal(task.audio.id, task.pair[index].id);
        assert.ok(judge(task, spelling(task.audio.f, 'a_o')).correct);
        assert.ok(!judge(task, task.pair[1 - index].f).correct);
      }
    }
    const manifest = json('practice/audio/manifest.json');
    for (const id of route.order) {
      const tasks = phraseTasks(manifest, locale, id);
      assert.equal(tasks.length, id === 'cafe' ? 2 : 1);
      assert.ok(tasks.every(t => t.skill === 'guided' && !t.passage && !t.audio));
      const line = tasks.at(-1);
      assert.deepEqual(line.answers, [manifest.clips[id].text]);
      assert.ok(judge(line, spelling(line.answers[0], 'a_o')).correct);
      if (id === 'cafe') {
        assert.deepEqual(tasks[0].phrases.map(t => t.text), data.scenes.cafe.dialogue);
        assert.equal(tasks[0].answers[0], route.course.cafe.read[1]);
        assert.equal(tasks[0].reason, route.course.cafe.why[0]);
      }
    }
  });

  test(lang + ' models the pattern without revealing the full transfer answer', () => {
    const words = text => ' ' + normalized(text).replace(/[^\p{L}]+/gu, ' ').trim() + ' ';
    for (const goal of probeGoals) for (const round of rounds) {
      const {question, answers} = probeTask(data, locale, goal, round, 3);
      for (const answer of answers) assert.ok(!words(question).includes(words(answer)),
        goal + ' day ' + round + ' prompt already gives ' + answer);
    }
    for (const [id, scene] of Object.entries(data.scenes)) {
      const {transfer, challenge, ...before} = route.course[id];
      const sources = {...before, dialogue: scene.dialogue, tiles: scene.build, model: scene.model, reading: scene.reading};
      for (const step of ['write', ...before.extra ? ['extra'] : []]) {
        const task = sceneTask(data, locale, id, step);
        sources[step + 'Solved'] = task.answers.map(value => task.passage[0].replace('___', value));
      }
      for (const step of ['transfer', 'challenge']) {
        const {answers} = sceneTask(data, locale, id, step);
        for (const [key, source] of Object.entries(sources)) {
          for (const answer of answers) assert.ok(!words(JSON.stringify(source)).includes(words(answer)),
            id + ' ' + key + ' already gives ' + answer);
        }
      }
    }
  });
}

test('switching courses restarts only paused positions in every language pair and sound mode', () => {
  for (const from of courses) for (const to of courses) for (const sound of [true, false]) {
    // Include a language-specific extra, completed topics and a repeat round.
    for (let position = 0; position <= stages.length + 1; position++) {
      const p = newProgress();
      p.prefs.lang = from.lang;
      p.prefs.sound = sound;
      const now = Date.UTC(2026, 9, 1);
      record(p, {skill: 'read', id: 'morning', correct: true, helped: false, seconds: 5}, now);
      for (const id of from.order) {
        const resume = routeSteps(p, id, from)[position] ?? null;
        const rounds = !resume || position % 2 ? 1 : 0;
        p.goals[id] = {resume, rounds, advanced: false, completed: rounds ? now : null};
      }
      const expected = structuredClone(p);
      expected.prefs.lang = to.lang;
      if (from.lang !== to.lang) {
        for (const [id, goal] of Object.entries(expected.goals)) {
          const order = to.course[id].steps || stages;
          if (goal.resume) goal.resume = order[0];
        }
      }
      switchCourse(p, to);
      assert.deepEqual(p, expected, [from.lang, to.lang, sound, position].join(' '));
    }
  }
});
