import {DAY, defaultPrefs, newProgress, probeGoals, probeSkills, rounds, skills} from './schedule.mjs';

export const lessonKeys = [
  'uscan-skandisk-successor-preview-0.4-anki-0.1-learning-v1',
  'uscan-historical-v1-learning-v1',
];
export const stages = ['read', 'build', 'listen', 'write', 'self', 'transfer'];
export const placements = probeGoals.flatMap(id => skills.map(skill => ({id, skill})));
export const limitBytes = 16 * 1024 * 1024;

export function previousLessons(progress, lessons, read) {
  const valid = new Set(lessons.map(lesson => lesson.id));
  const history = new Set(progress.history);
  for (const key of lessonKeys) {
    try {
      const legacy = JSON.parse(read(key) || '{}');
      if (Array.isArray(legacy.completed)) {
        for (const id of legacy.completed) if (valid.has(id)) history.add(id);
      }
      // Respect completed migrations, including an explicit undo in the guide.
      if (legacy.migrationComplete) break;
    } catch { /* Legacy storage may be blocked or corrupt. Never write it. */ }
  }
  progress.history = [...history];
}

// Backups have an intentionally small vocabulary. Validate before previewing,
// canonicalize retired concept IDs and reject unknown versions or extra fields.
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const count = n => Number.isSafeInteger(n) && n >= 0;
const time = n => count(n) && n <= 8_640_000_000_000_000;
const bool = n => typeof n === 'boolean';
const between = (n, min, max) => Number.isFinite(n) && min <= n && n <= max;
const fields = (value, names) => object(value) &&
  Object.keys(value).length === names.length && names.every(k => Object.hasOwn(value, k));
function requireValid(value) {
  if (!value) throw new TypeError('Invalid practice backup');
}

function checkCard(c) {
  requireValid(fields(c, ['due', 'stability', 'difficulty', 'elapsed_days', 'scheduled_days',
    'reps', 'lapses', 'learning_steps', 'state', 'last_review', 'streak', 'lastWin', 'helped']));
  requireValid(time(c.due) && time(c.last_review) && c.due >= c.last_review &&
    (c.streak === 0 ? c.lastWin === null : time(c.lastWin) && c.lastWin <= c.last_review) &&
    between(c.stability, 0.001, 36500) && between(c.difficulty, 1, 10) &&
    [1, 2, 3].includes(c.state) && [0, 1].includes(c.learning_steps) &&
    [c.elapsed_days, c.scheduled_days, c.reps, c.lapses, c.streak, c.helped].every(count) &&
    c.reps > 0 && c.lapses <= c.reps && c.streak + c.helped <= c.reps);
}

function checkStudy(study) {
  if (study === null) return;
  requireValid(fields(study, ['started', 'seconds', 'exposure', 'observations']) &&
    time(study.started) && count(study.seconds) && ['none', 'some', 'often'].includes(study.exposure)
    && object(study.observations));
  for (const [goal, data] of Object.entries(study.observations)) {
    requireValid(probeGoals.includes(goal) && object(data));
    for (const [day, answers] of Object.entries(data)) {
      requireValid(rounds.map(String).includes(day) && Array.isArray(answers) &&
        answers.length <= probeSkills.length && (!Number(day) || data[0]?.length === probeSkills.length));
      let earliest = Number(day) ? data[0].at(-1).at + Number(day) * DAY : study.started;
      for (const answer of answers) {
        requireValid(fields(answer, ['at', 'correct', 'helped', 'skipped', 'seconds', 'elapsed', 'lastReview']) &&
          time(answer.at) && answer.at >= earliest && [answer.correct, answer.helped, answer.skipped].every(bool) &&
          count(answer.seconds) && count(answer.elapsed) &&
          (answer.lastReview === null || time(answer.lastReview)));
        earliest = answer.at;
      }
    }
  }
}

export function validatedPrefs(prefs, catalog) {
  requireValid(fields(prefs, Object.keys(defaultPrefs)) && catalog.languages.includes(prefs.lang)
    && ['ae_oe', 'a_o'].includes(prefs.spelling) && bool(prefs.sound)
    && [80, 85, 90, 95].includes(prefs.retention)
    && [5, 10, 20, 40, 80].includes(prefs.reviews) && [0, 3, 5, 10, 20].includes(prefs.fresh));
  return prefs;
}

export function validated(value, catalog) {
  const fresh = newProgress();
  requireValid(fields(value, Object.keys(fresh)) && value.schema === fresh.schema);
  validatedPrefs(value.prefs, catalog);
  requireValid(Array.isArray(value.history) && new Set(value.history).size === value.history.length &&
    value.history.length <= catalog.lessons.length &&
    value.history.every(id => catalog.lessons.some(lesson => lesson.id === id)));
  requireValid(value.placement === null || (Array.isArray(value.placement) &&
    value.placement.length <= placements.length && value.placement.every(result =>
      ['correct', 'miss', 'helped', 'skipped'].includes(result))));
  requireValid(object(value.goals) && object(value.days) && object(value.cards));
  for (const [id, status] of Object.entries(value.goals)) {
    requireValid(Object.hasOwn(catalog.scenes, id) && fields(status, ['completed', 'resume', 'rounds', 'advanced'])
      && (status.completed === null || time(status.completed)) && bool(status.advanced)
      && count(status.rounds) && (status.resume === null || status.resume === 'extra' || stages.includes(status.resume)));
  }
  for (const [date, day] of Object.entries(value.days)) {
    requireValid(/^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(Date.parse(date)) &&
      new Date(date).toISOString().slice(0, 10) === date &&
      fields(day, ['seconds', 'fresh', 'reviews', 'guided', 'self', ...skills]) &&
      [day.seconds, day.fresh, day.reviews, day.guided, day.self].every(count));
    for (const skill of skills) {
      const stat = day[skill];
      requireValid(fields(stat, ['attempts', 'correct', 'helped']) &&
        [stat.attempts, stat.correct, stat.helped].every(count) &&
        stat.correct + stat.helped <= stat.attempts);
    }
  }
  const cards = {};
  for (const [key, card] of Object.entries(value.cards)) {
    const [skill, id, ...extra] = key.split('/');
    const canonical = Object.hasOwn(catalog.aliases, id) ? catalog.aliases[id] : id;
    const scene = Object.hasOwn(catalog.scenes, canonical);
    // A word can disappear before its replacement alias ships. Keep its
    // schedule for a later release without invalidating the entire record.
    const word = catalog.entries.has(canonical) || /^c_[0-9a-f]{10}$/.test(canonical);
    requireValid(skills.includes(skill) && (word || scene));
    if (extra.length) {
      const [step, lang] = extra;
      requireValid(scene && (
        extra.length === 1 && (skill === 'read' && step === 'review'
          || skill === 'write' && ['transfer', 'challenge'].includes(step))
        || extra.length === 2 && skill === 'write' && step === 'extra' && catalog.languages.includes(lang)));
    }
    checkCard(card);
    const target = [skill, canonical, ...extra].join('/');
    // Do not add two copies of the same review history.
    if (!cards[target] || cards[target].last_review < card.last_review) cards[target] = card;
  }
  checkStudy(value.study);
  return {...value, cards};
}

// IndexedDB keeps all 3 x 3,201 schedules off the synchronous Web Storage path.
// A read and compare inside the write transaction prevents stale-tab overwrites.
export async function storage(catalog) {
  const db = await new Promise((resolve, reject) => {
    const request = indexedDB.open('skandisk-practice', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('progress');
    request.onerror = request.onblocked = () => reject(new Error('Cannot open progress'));
    request.onsuccess = () => resolve(request.result);
  });
  const read = key => new Promise((resolve, reject) => {
    const request = db.transaction('progress').objectStore('progress').get(key);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  const current = await read('current');
  // Identify this connection's commits even if reload wins the race with
  // oncomplete. This metadata never enters the learner's exported progress.
  const writer = crypto.getRandomValues(new Uint32Array(4)).join('-');
  const openedWriter = current?.writer;
  let revision = current?.revision ?? 0;
  let live = current ? validated(current.data, catalog) : newProgress();
  let queue = Promise.resolve();
  let replacing = false;
  function save(progress, restoring = false) {
    if (replacing) return Promise.reject(new Error('Restore in progress'));
    const snapshot = structuredClone(progress);
    // The latest attempted edit may still be unsaved. Include it in the
    // undo copy even after a failed ordinary save or an aborted replacement.
    const before = restoring ? structuredClone(live) : null;
    if (restoring) replacing = true;
    else live = progress;
    queue = queue.catch(() => {}).then(() => new Promise((resolve, reject) => {
      const tx = db.transaction('progress', 'readwrite');
      const store = tx.objectStore('progress');
      const request = store.get('current');
      request.onsuccess = () => {
        if ((request.result?.revision ?? 0) !== revision) return tx.abort();
        if (restoring) store.put(before, 'before-restore');
        store.put({revision: revision + 1, writer, data: snapshot}, 'current');
      };
      tx.oncomplete = () => {
        revision++;
        if (restoring) live = progress;
        resolve(before);
      };
      tx.onabort = () => reject(new Error('Progress write failed'));
    }));
    if (restoring) queue = queue.finally(() => { replacing = false; });
    return queue;
  }
  return {
    existing: !!current,
    writer, openedWriter,
    get revision() { return revision; },
    get progress() { return live; },
    save, previous: () => read('before-restore'),
  };
}
