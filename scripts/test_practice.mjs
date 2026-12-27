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
