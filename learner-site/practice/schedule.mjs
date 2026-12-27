// Scheduling uses UTC instants. Only the daily workload resets at local midnight.
import {createEmptyCard, fsrs, Rating, State} from './vendor/ts-fsrs.mjs';

export const DAY = 86_400_000;
export const skills = ['read', 'listen', 'write'];
export const defaultPrefs = {
  lang: 'en', spelling: 'ae_oe', retention: 90, reviews: 20, fresh: 5, sound: true,
};

export function newProgress() {
  return {
    schema: 'skandisk-practice-v1', prefs: {...defaultPrefs}, cards: {}, goals: {},
    days: {}, history: [], study: null, placement: null,
  };
}

export function localDay(timestamp) {
  const d = new Date(timestamp);
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'),
    String(d.getDate()).padStart(2, '0')].join('-');
}

function emptyDay() {
  return {
    seconds: 0, fresh: 0, reviews: 0, guided: 0, self: 0,
    ...Object.fromEntries(skills.map(skill => [skill, {attempts: 0, correct: 0, helped: 0}])),
  };
}

export const activeSeconds = p => Object.values(p.days).reduce((sum, d) => sum + d.seconds, 0);

// The original two-part keys remain the primary reading, dictation and gap.
// Distinct writing and reading targets need their own schedules. A success
// with tid must not clear a missed timer, even after the timer card is due.
export function cardKey(p, event) {
  const {skill, id, step} = event;
  const base = skill + '/' + id;
  if (step === 'extra') return base + '/extra/' + p.prefs.lang;
  if (!['review', 'transfer', 'challenge'].includes(step)) return base;
  const target = base + '/' + step;
  // A clean diagnostic seeds a follow-up on the alternate example. Never
  // repurpose an existing schedule or a prompt answered with assistance.
  if (event.diagnostic && event.correct && !event.helped && !p.cards[target]) {
    const other = step === 'challenge' ? base + '/transfer' : base;
    if (!p.cards[other]) return other;
  }
  return target;
}

export function record(p, event, now) {
  const {skill, id, correct, helped} = event;
  const key = cardKey(p, event);
  const old = p.cards[key];
  if (!event.probe && old?.last_review >= now) return old;
  const day = p.days[localDay(now)] ??= emptyDay();
  day.seconds += event.seconds;
  if (event.skipped) return;
  if (skill === 'guided' || skill === 'self') {
    day[skill]++;
    return;
  }
  const stat = day[skill];
  const clean = correct && !helped;
  stat.attempts++;
  if (clean) stat.correct++;
  if (helped) stat.helped++;
  // Parallel assessments must not push an ordinary card out of review.
  if (event.probe) return;

  // Replaying the same success before the due time is practice only.
  if (old && clean && old.due > now) return old;
  if (event.review) day.reviews++;
  if (!old && !Object.keys(p.cards).some(k => k.split('/')[1] === id)) day.fresh++;
  const scheduler = fsrs({
    request_retention: p.prefs.retention / 100, enable_fuzz: false,
    learning_steps: ['1m', '6m'], relearning_steps: ['2m'],
  });
  const result = scheduler.next(old || createEmptyCard(now), now, clean ? Rating.Good : Rating.Again).card;
  const lastWin = old?.lastWin ?? null;
  const spaced = lastWin === null || now - lastWin >= DAY;
  const card = {
    ...result, due: +result.due, last_review: +result.last_review,
    streak: clean ? (old?.streak ?? 0) + Number(spaced) : 0,
    lastWin: clean ? (spaced ? now : lastWin) : null,
    helped: (old?.helped ?? 0) + Number(!!helped),
  };
  p.cards[key] = card;
  return card;
}

export function strong(card, now) {
  return !!card && card.state === State.Review && card.streak >= 2 && card.due > now;
}

export function plan(p, now, eligible = () => true) {
  const day = p.days[localDay(now)] || emptyDay();
  const remaining = Math.max(0, p.prefs.reviews - day.reviews);
  const items = Object.entries(p.cards).map(([key, card]) => {
    const [skill, id, step, lang] = key.split('/');
    return {skill, id, step, lang, card};
  }).filter(item => (!item.lang || item.lang === p.prefs.lang)
    && (item.skill !== 'listen' || p.prefs.sound) && eligible(item));
  const due = items.filter(item => item.card.due <= now)
    .sort((a, b) => Number(a.card.streak > 0) - Number(b.card.streak > 0)
      || a.card.due - b.card.due);
  const pending = due.slice();
  const queue = [];
  while (pending.length && queue.length < Math.min(remaining, 8)) {
    const previous = queue.at(-1);
    // Separate siblings and vary the kind of recall, with a deterministic fallback.
    let index = pending.findIndex(item => item.id !== previous?.id && item.skill !== previous?.skill);
    if (index < 0) index = pending.findIndex(item => item.id !== previous?.id);
    queue.push(...pending.splice(Math.max(0, index), 1));
  }
  const future = items.map(item => item.card.due).filter(d => d > now);
  return {
    day, queue, due: due.length, weak: due.filter(item => !item.card.streak).length,
    next: future.length ? Math.min(...future) : null,
    fresh: due.length > remaining ? 0 : Math.max(0, p.prefs.fresh - day.fresh),
  };
}

// A private, optional series of parallel tasks. A first response is immutable.
// No answer text, recordings, events from another site or device identifiers.
export const probeGoals = ['hello', 'cafe', 'note'];
export const probeSkills = ['recall', 'listen', 'read', 'transfer'];
export const rounds = [0, 7, 30];

export function startStudy(p, exposure, now) {
  if (p.study) return;
  p.study = {started: now, seconds: activeSeconds(p), exposure, observations: {}};
}

export function probeWindow(p, goal, round, now) {
  const baseline = p.study?.observations[goal]?.[0] || [];
  const done = p.study?.observations[goal]?.[round] || [];
  const anchor = baseline.length === probeSkills.length ? baseline.at(-1).at : null;
  const due = round === 0 ? p.study?.started : anchor && anchor + round * DAY;
  // Late observations are retained with actual elapsed time but never pooled
  // with the target 24-hour observation window.
  return {due, done, open: due != null && now >= due && done.length < probeSkills.length,
    late: round > 0 && due != null && now >= due + DAY};
}

export function nextProbe(p, now) {
  if (!p.study) return null;
  // Give an on-time test priority over catching up a lapsed test.
  for (const late of [false, true]) {
    for (const round of [30, 7, 0]) {
      for (const goal of probeGoals) {
        const window = probeWindow(p, goal, round, now);
        if (window.open && window.late === late) return {goal, round, ...window};
      }
    }
  }
  return null;
}

export function observe(p, goal, round, index, result, now) {
  const window = probeWindow(p, goal, round, now);
  if (!window.open || index !== window.done.length) return false;
  // A manual clock correction between questions must not corrupt the saved round.
  now = Math.max(now, window.done.at(-1)?.at ?? window.due);
  const skill = probeSkills[index];
  const channel = {recall: 'write', transfer: 'write', listen: 'listen', read: 'read'}[skill];
  record(p, {...result, skill: channel, probe: true}, now);
  const byGoal = p.study.observations[goal] ??= {};
  const answers = byGoal[round] ??= [];
  const prefix = channel + '/' + goal;
  const lastReview = Object.entries(p.cards).reduce((latest, [key, card]) =>
    key === prefix || key.startsWith(prefix + '/') ? Math.max(latest ?? 0, card.last_review) : latest, null);
  answers.push({
    at: now, correct: result.correct, helped: result.helped, skipped: !!result.skipped,
    seconds: result.seconds, elapsed: activeSeconds(p) - p.study.seconds,
    lastReview,
  });
  return true;
}

export function studySummary(p, now) {
  if (!p.study) return [];
  return rounds.map(round => {
    const counts = probeSkills.map(() => ({eligible: 0, answered: 0, correct: 0, helped: 0, late: 0, skipped: 0}));
    for (const goal of probeGoals) {
      const {due, done} = probeWindow(p, goal, round, now);
      if (due == null || due > now) continue;
      counts.forEach((c, i) => {
        c.eligible++;
        const answer = done[i];
        if (!answer || answer.at < due || answer.at > now) return;
        if (answer.skipped) { c.skipped++; return; }
        if (round && answer.at >= due + DAY) { c.late++; return; }
        c.answered++;
        if (answer.helped) c.helped++;
        else if (answer.correct) c.correct++;
      });
    }
    return {round, counts};
  });
}

export function milestone(p, goal) {
  const samples = p.study?.observations[goal] || {};
  // An on-time month check can precede a late week check.
  const good = rounds.map(round => samples[round]).filter(sample =>
    sample?.length === probeSkills.length &&
    sample.every(item => item.correct && !item.helped && !item.skipped))
    .sort((a, b) => a.at(-1).at - b.at(-1).at);
  return good.find(sample => sample[0].at - good[0].at(-1).at >= DAY)?.at(-1) || null;
}
