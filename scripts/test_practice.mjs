import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {DAY, localDay, newProgress, plan, record, strong, startStudy, observe, nextProbe,
  studySummary, milestone, probeSkills, probeGoals} from '../learner-site/practice/schedule.mjs';
import {validated, lessonKeys, previousLessons} from '../learner-site/practice/progress.mjs';

const site = new URL('../learner-site/', import.meta.url);
const json = path => JSON.parse(readFileSync(new URL(path, site)));
const dictionary = json('data/v2-dictionary.json');
const {lessons} = json('lessons-v2.json');
const catalog = {languages: ['en'], entries: new Map(dictionary.entries.map(e => [e.id, e])),
  aliases: dictionary.aliases, scenes: {hello: {}, cafe: {}, note: {}}, lessons};
const noon = Date.UTC(2026, 2, 28, 12);
const hit = {skill: 'write', id: 'hello', correct: true, helped: false, seconds: 16};

test('pinned FSRS-6 schedules a short first step, a spaced review and short repair', () => {
  const bundle = readFileSync(new URL('practice/vendor/ts-fsrs.mjs', site));
  assert.equal(createHash('sha256').update(bundle).digest('hex'),
    'ad4a4b3b7e259fcbf02764454c8f9db4ea3bf5aae2f473198129ecb7728f1a19');
  const p = newProgress();
  const first = record(p, hit, noon);
  assert.equal(first.due, noon + 360000);
  assert.equal(first.stability, 2.3065);
  assert.equal(record(p, hit, noon + 30000), first);
  const review = record(p, hit, first.due);
  assert.equal(review.due, first.due + 2 * DAY);
  assert.equal(strong(review, noon), false);
  const spaced = record(p, hit, review.due);
  assert.equal(strong(spaced, review.due), true);
  const forgotten = record(p, {...hit, correct: false}, spaced.due);
  assert.equal(forgotten.state, 3);
  assert.equal(forgotten.due, spaced.due + 120000);
  assert.equal(forgotten.lapses, 1);
  assert.equal(strong(forgotten, spaced.due), false);
  assert.deepEqual(validated(JSON.parse(JSON.stringify(p)), catalog), p);
});

test('scaffolds never schedule writing, cues and missed sessions keep skills separate', () => {
  const p = newProgress();
  for (const skill of ['self', 'guided']) record(p, {...hit, skill}, noon);
  assert.deepEqual(p.cards, {});
  const assisted = record(p, {...hit, helped: true}, noon);
  assert.equal(assisted.due, noon + 60000);
  assert.equal(assisted.streak, 0);
  record(p, {...hit, skill: 'read'}, noon);
  record(p, {...hit, skill: 'listen'}, noon);
  assert.equal(plan(p, noon + 120000).weak, 1);
  assert.equal(plan(p, noon + 180 * DAY).due, 3);
  assert.equal(plan(p, noon + 180 * DAY).queue[0].skill, 'write');
  assert.equal(p.cards['listen/hello'].streak, 1);
  p.prefs.sound = false;
  assert.equal(plan(p, noon + 180 * DAY).due, 2);
  assert.ok(record(p, hit, noon + 180 * DAY).elapsed_days >= 180);
  assert.equal(plan(p, noon).day.write.correct, 0);
});

test('local workload rolls over at midnight through DST while elapsed review times stay absolute', () => {
  const initialZone = process.env.TZ;
  try {
    for (const zone of ['Europe/Stockholm', 'America/Los_Angeles', 'Pacific/Kiritimati']) {
      process.env.TZ = zone;
      const evening = +new Date(2026, 2, 28, 23, 58);
      assert.equal(localDay(evening), '2026-03-28');
      const p = newProgress();
      p.prefs.reviews = 5;
      for (let i = 0; i < 10; i++) record(p, {...hit, id: 'item' + i, skill: ['read', 'listen'][i%2]}, evening);
      assert.equal(plan(p, evening).fresh, 0);
      assert.equal(plan(p, evening + 4 * 60000).due, 0);
      const due = plan(p, evening + 6 * 60000);
      assert.equal(localDay(evening + 6 * 60000), '2026-03-29');
      assert.equal(due.queue.length, 5);
      assert.equal(due.fresh, 0);
      assert.notEqual(due.queue[0].skill, due.queue[1].skill);
      for (const {id, skill} of due.queue) record(p, {...hit, id, skill, review: true}, evening + 6 * 60000);
      assert.equal(plan(p, evening + 7 * 60000).queue.length, 0);
      assert.equal(plan(p, evening + DAY + 3 * 60000).queue.length, 5);
    }
  } finally {
    if (initialZone) process.env.TZ = initialZone;
    else delete process.env.TZ;
  }
});

test('higher requested retention shortens the spaced interval', () => {
  const intervals = [80, 95].map(retention => {
    const p = newProgress();
    p.prefs.retention = retention;
    const c = record(p, hit, noon);
    return record(p, hit, c.due).scheduled_days;
  });
  assert.ok(intervals[0] > intervals[1]);
});

test('old lesson keys retain prior exposure only and respect a completed migration', () => {
  const p = newProgress();
  const ids = lessons.map(l => l.id);
  assert.equal(ids.length, 14);
  const old = {
    'uscan-historical-v1-learning-v1': JSON.stringify({completed: ['first-words', 'retired']}),
    'uscan-skandisk-successor-preview-0.4-anki-0.1-learning-v1': JSON.stringify({
      completed: ids.slice(1), migrationComplete: true, learned: ['pronoun.1sg.subject:jeg']}),
  };
  previousLessons(p, lessons, key => old[key]);
  assert.deepEqual(p.history, ids.slice(1));
  assert.deepEqual(p.cards, {});
  previousLessons(p, lessons, key => key === lessonKeys[0] ? '{' : old[key]);
  assert.equal(p.history.length, 14);
  assert.deepEqual(validated(p, catalog), p);
});

test('restoring all 25 aliases keeps latest evidence once and rejects malformed backups', () => {
  const p = newProgress();
  assert.equal(Object.keys(dictionary.aliases).length, 25);
  for (const [retired, current] of Object.entries(dictionary.aliases)) {
    record(p, {...hit, id: retired}, noon);
    record(p, {...hit, id: current}, noon + DAY);
  }
  const clean = validated(p, catalog);
  assert.equal(Object.keys(clean.cards).length, 25);
  assert.equal(clean.cards['write/c_175ae376ca'].last_review, noon + DAY);
  assert.equal(clean.cards['write/c_42d75ab7ef'].reps, 1);
  for (const bad of [null, {}, {...p, schema: 'unknown'}, {...p, leaked: 'answer'},
    {...p, prefs: {...p.prefs, reviews: -1}}, {...p, cards: {'write/missing': Object.values(p.cards)[0]}},
    {...p, cards: {'write/hello': {...Object.values(p.cards)[0], stability: NaN}}}]) {
    assert.throws(() => validated(bad, catalog));
  }
});

test('opt-in first attempts separate holdouts, assistance, nonresponse, late reviews and elapsed time', () => {
  const p = newProgress();
  assert.equal(nextProbe(p, noon), null);
  startStudy(p, 'none', noon);
  for (const goal of probeGoals) {
    for (let i = 0; i < probeSkills.length; i++) {
      assert.equal(observe(p, goal, 0, i, hit, noon), true);
      assert.equal(observe(p, goal, 0, i, hit, noon), false);
    }
  }
  assert.equal(nextProbe(p, noon + 7 * DAY - 1), null);
  assert.equal(nextProbe(p, noon + 7 * DAY).round, 7);
  for (let i = 0; i < probeSkills.length; i++) observe(p, 'hello', 7, i, hit, noon + 7 * DAY);
  observe(p, 'cafe', 7, 0, {...hit, helped: true}, noon + 7 * DAY);
  observe(p, 'cafe', 7, 1, {...hit, skipped: true, correct: false}, noon + 7 * DAY);
  observe(p, 'note', 7, 0, hit, noon + 8 * DAY);
  const summary = studySummary(p, noon + 30 * DAY);
  assert.deepEqual(summary[1].counts[0], {eligible: 3, answered: 2, correct: 1, helped: 1, late: 1, skipped: 0});
  assert.equal(summary[1].counts[1].skipped, 1);
  assert.equal(summary[2].counts[0].eligible, 3);
  assert.equal(nextProbe(p, noon + 30 * DAY).round, 30);
  assert.equal(milestone(p, 'hello').elapsed, 16 * 16);
  assert.equal(milestone(p, 'note'), null);
  assert.deepEqual(p.cards, {});
  assert.deepEqual(validated(p, catalog), p);
});

test('a late week check can confirm an earlier month success without counting as on time', () => {
  for (const gap of [DAY - 1, DAY]) {
    const p = newProgress();
    startStudy(p, 'none', noon);
    for (const [round, at] of [[0, noon], [30, noon + 30 * DAY], [7, noon + 30 * DAY + gap]]) {
      probeSkills.forEach((_, i) => assert.ok(observe(p, 'hello', round, i, {...hit, correct: round !== 0}, at)));
    }
    assert.equal(milestone(p, 'hello'), gap < DAY ? null : p.study.observations.hello[7].at(-1));
    const [, week, month] = studySummary(p, noon + 31 * DAY);
    assert.ok(week.counts.every(c => c.correct === 0 && c.late === 1));
    assert.ok(month.counts.every(c => c.correct === 1 && c.late === 0));
  }
});

test('duplicate submissions, date rollover and damaged evidence cannot advance progress', () => {
  for (const correct of [true, false]) {
    const p = newProgress();
    const card = record(p, hit, noon);
    const review = {...hit, review: true, correct};
    record(p, review, card.due);
    record(p, review, card.due);
    assert.equal(plan(p, card.due).day.reviews, 1);
    assert.equal(p.cards['write/hello'].reps, 2);
    const day = plan(p, card.due).day;
    assert.throws(() => validated({...p, days: {'2026-02-31': day}}, catalog));
    assert.throws(() => validated({...p, history: ['first-words', 'first-words']}, catalog));
    assert.throws(() => validated({...p, cards: {'write/hello': {...p.cards['write/hello'], streak: 2, lastWin: null}}}, catalog));
    startStudy(p, 'some', noon);
    probeSkills.forEach((s, i) => observe(p, 'hello', 0, i, hit, noon));
    p.study.observations.hello[30] = p.study.observations.hello[0];
    assert.throws(() => validated(p, catalog));
    assert.equal(studySummary(p, noon + 30 * DAY)[2].counts[0].correct, 0);
  }
});

import * as route from '../learner-site/practice/locales/route.en.mjs';
import {ui} from '../learner-site/practice/locales/ui.en.mjs';
import {combine} from '../learner-site/practice/locale.mjs';
import {makeCatalog, expand, sceneTask, probeTask, placementTask, routeSteps, nextGoal, place,
  normalized, spelling, notices, judge, meaning, wordTask, wordPlan, reviewTask} from '../learner-site/practice/course.mjs';
import {scenes, probes} from '../learner-site/practice/scenes.mjs';
import {placements} from '../learner-site/practice/progress.mjs';

const locale = combine('en', route, ui, json('locales/catalog.json'), lessons);
const data = makeCatalog(dictionary, json('practice/data/evidence.json'), lessons);
const audio = new Map(json('downloads/v2/skandisk-v2-audio-manifest.json').entries.map(row => [row.id, row]));
const exercise = (id, step) => sceneTask(data, locale, id, step);

test('immersion uses contrasting definitions and contextual gaps, then continues with sound and forms', () => {
  const book = data.entries.get('c_c0d386cfa2'), house = data.entries.get('c_40fd751a2c');
  const vocabulary = {
    [book.id]: {meaning: 'Du leser den.', gap: 'Jeg leser en ___.', contrast: house.id},
    [house.id]: {meaning: 'Du bor i det.', gap: 'Jeg bor i et ___.', contrast: book.id},
  };
  const immersion = {...locale, lang: 'project', vocabulary};
  const read = wordTask(data, immersion, book, 'read');
  const write = wordTask(data, immersion, book, 'write');
  assert.ok(judge(read, 'Du leser den.').correct);
  assert.ok(!judge(read, 'Du bor i det.').correct);
  assert.deepEqual(write.passage, ['Du leser den.', 'Jeg leser en ___.']);
  assert.ok(judge(write, 'bok').correct);
  assert.equal(meaning(house, 'project', vocabulary)[0], 'Du bor i det.');
  const p = newProgress();
  for (const id of Object.keys(vocabulary)) record(p, {...hit, id}, noon);
  const remaining = wordPlan(data, immersion, p, 3);
  assert.equal(remaining.filter(t => t.audio).length, 3);
  for (const task of remaining) {
    assert.ok(task.audio || task.form);
    assert.deepEqual(meaning(data.entries.get(task.id), 'project', vocabulary), []);
  }
});

test('authored material covers the grammar and uses released forms, with held-out exam contexts', () => {
  assert.deepEqual(new Set(route.order), new Set(Object.keys(scenes)));
  assert.deepEqual(new Set(Object.values(scenes).map(s => s.lesson)), new Set(lessons.map(l => l.id)));
  const lexicon = new Set(dictionary.entries.flatMap(e => e.af.flatMap(a =>
    [a.f, ...Object.values(a.sl)].flatMap(word => normalized(word).split(' ')))));
  const names = new Set('Liv Bo Ada Mia Lea Per Anna Oslo Ina Tim Pia Leo Sol Noa Jon Kim'.toLowerCase().split(' '));
  // Definite superlatives are formed by adding e (lesson comparison).
  const licensed = new Set(['beste', 'største']);
  function checkText(words) {
    for (const line of words) {
      for (const token of normalized(line).match(/\p{L}+/gu) || []) {
        assert.ok(lexicon.has(token) || names.has(token) || licensed.has(token), line + ' · ' + token);
      }
    }
  }
  for (const [id, s] of Object.entries(scenes)) {
    assert.equal(s.dialogue.length, route.course[id].lines.length);
    checkText([...s.dialogue, s.reading, s.build, s.model, s.gap]);
    const tasks = ['read', 'review', 'build', 'listen', 'write', 'transfer', 'challenge'].map(step => exercise(id, step));
    for (const task of tasks) {
      assert.ok(task.question && task.memory && task.cue && task.answers.length, id);
      assert.ok(judge(task, task.answers[0]).correct);
      if (task.kind !== 'choice') checkText(task.answers);
      if (task.tokens) assert.ok(judge(task, task.tokens.join(' ')).correct);
    }
    assert.equal(audio.get(s.audio).form, exercise(id, 'listen').audio.f);
    assert.ok(exercise(id, 'self').criteria.length >= 2);
  }
  for (const goal of probeGoals) {
    for (const line of probes[goal].reading) {
      checkText([line]);
      assert.ok(!JSON.stringify(scenes).includes(line));
    }
    for (const round of [0, 7, 30]) {
      for (let i = 0; i < 4; i++) {
        const task = probeTask(data, locale, goal, round, i);
        assert.ok(task.question && task.answers.length);
        checkText(task.answers);
      }
    }
  }
});

test('grade explicit slots, contextual choices and Nordic variants, retaining meaningful accents', () => {
  assert.deepEqual(expand(data, '{c_50bd3f54b2.present}'), ['våger', 'tør']);
  assert.deepEqual(exercise('dare', 'transfer').answers, ['Jeg torde ikke.']);
  assert.deepEqual(exercise('dare', 'challenge').answers, ['Vi har ikke tort.']);
  assert.ok(judge(exercise('dare', 'write'), 'TO\u0308R').correct);
  assert.ok(!judge(exercise('dare', 'write'), 'tor').correct);
  assert.ok(!judge(exercise('ask', 'write'), 'hvor').correct);
  assert.ok(judge(exercise('ask', 'write'), 'Na\u030ar').correct);
  assert.ok(judge(exercise('home', 'transfer'), 'To böker og et hus').correct);
  assert.ok(!judge(exercise('home', 'write'), 'ett').correct);
  assert.deepEqual(exercise('morning', 'write').answers, ['morgenmad', 'frukost']);
  assert.ok(!judge(exercise('morning', 'write'), 'frokost').correct);
  assert.ok(judge(exercise('again', 'challenge'), 'Hun nevnte prisen igen').correct);
  assert.ok(judge(exercise('again', 'challenge'), 'Hun omtalte prisen atter').correct);
  assert.ok(judge(exercise('pass', 'write'), 'rakte').correct);
  assert.ok(!judge(exercise('pass', 'write'), 'rakk').correct);
  assert.ok(!judge(exercise('pass', 'write'), 'sendte').correct);
  assert.ok(judge(exercise('pass', 'transfer'), 'Kaffen rakk til alle.').correct);
  assert.deepEqual(exercise('row', 'write').answers, ['serie', 'rekke']);
  assert.deepEqual(exercise('row', 'transfer').answers, ['En rad stoler.', 'En rekke stoler.']);
  assert.ok(judge(exercise('vis', 'transfer'), 'Hun er klok').correct);
  assert.ok(!judge(exercise('vis', 'transfer'), 'Hun er viss').correct);
  assert.equal(spelling('Å æ ø', 'a_o'), 'Å ä ö');
  assert.equal(normalized('å ä ö', false), 'å ä ö');
  assert.equal(notices(data.entries.get('c_9b333fe90f'), 'en')[0].type, 'listener');
  assert.ok(notices(data.entries.get('c_d5ff0da277'), 'sv').some(note => note.type === 'speaker'));
});

test('diagnostic and recall change support without turning recognition into mastery', () => {
  const p = newProgress();
  p.placement = [];
  placements.forEach(({id, skill}, i) => {
    assert.equal(placementTask(data, locale, i).skill, skill);
    place(p, id === 'cafe' && skill === 'write' ? 'miss' : 'correct');
  });
  assert.equal(nextGoal(p, locale.order), 'cafe');
  assert.deepEqual(p.cards, {});
  assert.ok(routeSteps(p, 'cafe').includes('build'));
  assert.ok(!routeSteps(p, 'hello').includes('build'));
  p.history.push('simple-clauses');
  assert.ok(!routeSteps(p, 'cafe').includes('build'));
  const missed = record(p, {...hit, correct: false}, noon);
  assert.equal(reviewTask(data, locale, {id: 'hello', skill: 'write', card: missed}).step, 'write');
  record(p, hit, missed.due);
  assert.ok(!routeSteps(p, 'hello').includes('build'));
  p.goals.hello.rounds++;
  assert.ok(routeSteps(p, 'hello').includes('challenge'));
});

test('a later success does not erase the exact form missed in another part of a situation', () => {
  const p = newProgress();
  const attempt = (step, correct, seconds) =>
    record(p, {...hit, id: 'time', step, correct}, noon + seconds * 1000);
  attempt('write', true, 0);
  const miss = attempt('extra', false, 1);
  attempt('transfer', true, 73);
  const restored = validated(JSON.parse(JSON.stringify(p)), data);
  const review = plan(restored, noon + 74000);
  assert.equal(review.day.fresh, 1);
  assert.equal(review.weak, 1);
  assert.equal(review.queue[0].step, 'extra');
  const repair = reviewTask(data, locale, review.queue[0]);
  assert.deepEqual(repair.answers, ['timer']);
  assert.equal(judge(repair, 'tid').correct, false);
  restored.prefs.lang = 'sv';
  assert.equal(plan(restored, noon + 74000).due, 0);
  restored.prefs.lang = 'en';
  assert.equal(plan(restored, noon + 74000).due, 1);
  record(restored, {...hit, ...repair, review: true}, noon + 75000);
  assert.equal(restored.cards['write/time/extra/en'].streak, 1);
  assert.equal(restored.cards['write/time'].reps, 1);
  for (const key of ['write/time/extra', 'read/time/transfer', 'write/time/extra/unknown', 'write/c_9b333fe90f/extra/en']) {
    assert.throws(() => validated({...p, cards: {[key]: miss}}, data));
  }
});

test('placement repeats a missed prompt, but checks a different example after initial success', () => {
  for (const correct of [true, false]) {
    const p = newProgress();
    for (const index of [0, 2]) {
      const task = placementTask(data, locale, index);
      record(p, {...hit, ...task, correct, diagnostic: true}, noon);
    }
    record(p, {...hit, ...exercise('hello', 'write')}, noon + 72000);
    const queue = plan(validated(p, data), noon + 6 * 60000).queue;
    const steps = queue.map(item => reviewTask(data, locale, item).step);
    assert.deepEqual(steps, correct ? ['read', 'transfer'] : ['review', 'challenge']);
  }
});

test('English prompt counts are generated, distinct by direction and separate from rubrics', t => {
  const counts = {read: 0, write: 0, listen: 0, form: 0};
  for (const entry of data.entries.values()) {
    const clip = audio.get(entry.id);
    assert.equal(clip.form, entry.f);
    assert.equal(clip.ipa, entry.af[0].ipa);
    for (const skill of Object.keys(counts)) {
      const task = wordTask(data, locale, entry, skill);
      if (entry.screen.hold && skill !== 'listen') assert.equal(task, null);
      if (!task) continue;
      assert.ok(task.question && !task.question.includes('undefined'));
      assert.ok(task.answers.length && task.answers.every(a => judge(task, a).correct));
      if (skill === 'write') assert.deepEqual(task.answers, entry.af.map(af => af.f));
      if (skill === 'listen') assert.equal(task.answers[0], clip.form);
      if (skill === 'form') {
        for (const sl of data.paradigms.get(normalized(task.passage[0]))) {
          if (sl[task.form]) assert.equal(normalized(sl[task.form]), normalized(task.answers[0]));
        }
      }
      if (task.open) assert.equal(judge(task, 'unlisted alternative').other, true);
      counts[skill]++;
    }
  }
  t.diagnostic(JSON.stringify(counts));
  assert.equal(counts.read, 1397);
  assert.equal(counts.write, 1527);
  assert.equal(counts.listen, 3201);
  assert.ok(counts.form > 2000);
  assert.equal(wordPlan(data, locale, newProgress(), 1).filter(t => t.skill === 'listen').length, 1);
});

test('a clock correction between probe items does not invalidate a local save', () => {
  const p = newProgress();
  startStudy(p, 'none', noon);
  observe(p, 'hello', 0, 0, hit, noon + 5000);
  observe(p, 'hello', 0, 1, hit, noon + 4000);
  assert.deepEqual(validated(p, catalog), p);
});
