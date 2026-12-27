import {scenes, probes} from './scenes.mjs';
import {stages, placements} from './progress.mjs';
import {rounds, skills, strong} from './schedule.mjs';

export const languages = {en: 'English', sv: 'Svenska', da: 'Dansk', nb: 'Norsk (bokmål)', project: 'Skandisk'};
export const htmlLang = lang => lang === 'project' ? 'x-skandisk' : lang;
export const audience = lang => lang === 'nb' ? 'no' : lang;
export const spelling = (text, set) => set === 'a_o'
  ? text.replaceAll('æ', 'ä').replaceAll('ø', 'ö').replaceAll('Æ', 'Ä').replaceAll('Ø', 'Ö')
  : text;
export const normalized = (text, project = true) => {
  const clean = text.normalize('NFC').trim().toLowerCase().replace(/\s+/gu, ' ')
    .replace(/[.!?]+$/u, '').replace(/,\s+/gu, ' ').replaceAll('’', "'");
  return project ? clean.replaceAll('ä', 'æ').replaceAll('ö', 'ø') : clean;
};
// The spelling preference applies to Skandisk examples, never to IPA,
// a deliberate pair of spelling variants or a learner's typed answer.
export function teachingText(value, lang, set) {
  if (lang !== 'project' || set !== 'a_o') return value;
  return value.replace(/\/[^/\n]+\/|\[[^\]\n]+\]|\p{L}*[æøÆØ]\p{L}* (?:og|eller) \p{L}*[äöÄÖ]\p{L}*|[æøÆØ]/gu,
    token => {
      if (token.startsWith('/') || token.startsWith('[')) return token;
      const [first, , other] = token.split(' ');
      return other && normalized(first) === normalized(other) ? token : spelling(token, set);
    });
}

export const clip = entry => '../media/v2/skandisk-v2-' + entry.id + '.mp3';

export function makeCatalog(dictionary, evidence, lessons) {
  if (dictionary.source_commit !== evidence.source_commit ||
      dictionary.entries.length !== Object.keys(evidence.entries).length) throw new Error('Release mismatch');
  const entries = new Map(), sounds = new Map(), paradigms = new Map();
  for (const entry of dictionary.entries) {
    const screen = evidence.entries[entry.id];
    if (!screen || entry.f !== entry.af[0].f) throw new Error('Missing head');
    const words = [entry.id, ...entry.al || [], entry.m, ...Object.values(entry.ne).flat(),
      ...entry.af.flatMap(a => [a.f, ...Object.values(a.sl)])];
    const search = normalized(words.join('\n'));
    entries.set(entry.id, {...entry, screen, search});
    for (const af of entry.af) {
      const head = normalized(af.f);
      if (!paradigms.has(head)) paradigms.set(head, []);
      paradigms.get(head).push(af.sl);
      // Syllable dots are stripped in the actual Piper input.
      const key = af.ipa.replaceAll('.', '');
      if (!sounds.has(key)) sounds.set(key, new Set());
      sounds.get(key).add(af.f);
    }
  }
  return {entries, sounds, paradigms, scenes, lessons, languages: Object.keys(languages), aliases: dictionary.aliases};
}

export function expand(catalog, expression) {
  const answers = [expression].flat().flatMap(line => {
    const match = /\{(c_[a-f0-9]+)(?:\.([a-z_]+))?(?::([^}]+))?\}/.exec(line);
    if (!match) return [line];
    const [tag, id, slot, lemma] = match;
    const forms = catalog.entries.get(id)?.af.filter(a => !lemma || a.f === lemma) || [];
    const words = forms.map(a => slot ? a.sl[slot] : a.f).filter(Boolean);
    if (!words.length) throw new Error('Unknown answer ' + tag);
    return words.flatMap(word => expand(catalog, line.replace(tag, word)));
  });
  return [...new Set(answers)];
}

export function judge(task, input) {
  const normalize = value => normalized(value, !task.native);
  const answer = normalize(input);
  const correct = task.answers.some(value => normalize(value) === answer);
  const error = !correct && task.errors && Object.hasOwn(task.errors, answer) ? task.errors[answer] : undefined;
  return {correct, other: !correct && !!task.open, error};
}

function listening(catalog, concept, ui, scene = null) {
  const audio = catalog.entries.get(concept);
  const ipa = audio.af[0].ipa;
  const alternatives = catalog.sounds.get(ipa.replaceAll('.', ''));
  return {
    kind: 'type', skill: 'listen', audio, question: ui.dictate, answers: [...new Set([audio.f, ...alternatives])],
    cue: ui.firstLetter.replace('{letter}', audio.f[0]), memory: scene?.sound || '/' + ipa + '/',
  };
}

function choice(copy, passage) {
  const [question, ...options] = copy;
  return {kind: 'choice', question, options, answers: [options[0]], passage};
}

// Restrict the comparison to these two recordings. An isolated word can
// have unrelated homophones (e.g. tid and ti), so do not award recall.
export function soundTasks(catalog, locale, random = Math.random) {
  return locale.soundPairs.map(({ids, prompt, tip}) => {
    const pair = ids.map(id => catalog.entries.get(id));
    const audio = pair[Math.floor(random() * pair.length)];
    return {kind: 'choice', step: 'listen', skill: 'guided', pair, audio, question: prompt,
      options: pair.map(entry => entry.f), answers: [audio.f], cue: tip, memory: tip};
  });
}

export function phraseTasks(manifest, locale, id) {
  if (!Object.hasOwn(manifest.clips, id)) return [];
  const {ui, course} = locale;
  const clip = manifest.clips[id];
  // Most scene recordings use a fresh example. Only a recording's own
  // transcript is a supported answer to its dictation.
  const tasks = [{kind: 'type', step: 'listen', skill: 'guided', id, phrases: [clip],
    question: ui.phrasePrompt, answers: [clip.text], cue: ui.phraseHelp,
    memory: '/' + clip.words.map(word => word.ipa).join(' ') + '/'}];
  if (id === 'cafe') {
    tasks.unshift({...choice(course.cafe.read), step: 'listen', skill: 'guided', id,
      intro: ui.phraseIntro, phrases: manifest.cafeTurns, cue: course.cafe.cue, targetOptions: locale.lang === 'project',
      lines: course.cafe.lines, reason: course.cafe.why[0]});
  }
  return tasks;
}

// A longer conversation has guided comprehension and one private reply.
// Neither the choices nor the open response create a scheduled card.
export function readingDeck(story, lang, orthography) {
  const {title, lead, questions, reply, criteria} = story[lang];
  const local = text => teachingText(text, lang, orthography);
  const shared = {passage: story.paragraphs, intro: local(lead)};
  const tasks = questions.map(({prompt, options, why, cue}) => ({
    ...shared, ...choice([local(prompt), ...options], story.paragraphs), step: 'read',
    skill: 'guided', targetOptions: lang === 'project', native: lang !== 'project',
    reason: local(why), cue: local(cue),
  }));
  tasks.push({...shared, kind: 'self', skill: 'self', question: local(reply),
    model: story.model, criteria: criteria.map(local)});
  return {title: local(title), lead: local(lead), tasks};
}

export function sceneTask(catalog, locale, id, step) {
  const s = scenes[id], c = locale.course[id];
  const base = {id, step, cue: c.cue, memory: c.memory, skill: 'write', kind: 'type'};
  switch (step) {
    case 'read': return {...base, reason: c.why[0], skill: 'read', targetOptions: c.targetOptions || locale.lang === 'project',
      ...choice(c.read, s.dialogue), lines: c.lines};
    case 'review': return {...base, reason: c.why[1], skill: 'read', targetOptions: locale.lang === 'project',
      ...choice(c.review, [s.reading])};
    case 'listen': return {...base, ...listening(catalog, s.audio, locale.ui, c)};
    case 'build': return {...base, kind: 'build', skill: 'guided', question: c.build,
      answers: [s.build], tokens: s.build.replace(/[,.!?]/gu, '').toLowerCase().split(' ')};
    case 'write': return {...base, question: c.gap, passage: [s.gap], answers: expand(catalog, s.answer), errors: c.errors};
    case 'extra': {
      const {question, passage, answers, cue, memory, errors} = c.extra;
      return {...base, question, passage: [passage], answers: expand(catalog, answers), cue, memory, errors};
    }
    case 'self': return {...base, kind: 'self', skill: 'self', question: c.open, criteria: c.criteria, model: s.model};
    case 'transfer':
    case 'challenge': return {...base, question: c[step], answers: expand(catalog, s[step]), errors: c[step + 'Errors']};
    default: throw new Error('Unknown scene step');
  }
}

export const canonicalStep = step => ({review: 'read', challenge: 'transfer'})[step] || step;

export function courseOrder(id, locale) {
  const c = locale?.course[id];
  return c?.steps || (c?.extra ? [...stages.slice(0, 4), 'extra', ...stages.slice(4)] : stages);
}

export function switchCourse(p, locale) {
  // A step name only identifies a position within its original course.
  // Compare with the saved language so startup links and restored records
  // follow the same rule as Settings, including older backups.
  if (p.prefs.lang === locale.lang) return;
  for (const [id, goal] of Object.entries(p.goals)) {
    // Apply the sound preference when opening the topic. It can still change.
    if (goal.resume) goal.resume = courseOrder(id, locale)[0];
  }
  p.prefs.lang = locale.lang;
}

export function routeSteps(p, id, locale) {
  const status = p.goals[id];
  const prior = p.history.includes(scenes[id].lesson);
  const steps = courseOrder(id, locale).filter(step => {
    if (step === 'listen') return p.prefs.sound;
    // A correct gap can fade tiles on a later visit. Keep them through a
    // first conversation even if a language-specific task comes in between.
    if (step === 'build') {
      if (status?.resume === step) return true;
      const firstRound = status?.resume && !status.rounds;
      return !status?.advanced && !prior && (firstRound || !p.cards['write/' + id]?.streak);
    }
    return true;
  });
  return steps.map(step => {
    if (step === 'read' && status?.rounds) return 'review';
    if (step === 'transfer' && status?.rounds) return 'challenge';
    return step;
  });
}

export function nextGoal(p, order, fresh = 1) {
  const resume = order.find(id => p.goals[id]?.resume);
  if (resume || !fresh) return resume || null;
  return order.find(id => !p.goals[id]?.completed && !p.goals[id]?.advanced)
    || order.find(id => !p.goals[id]?.completed) || null;
}

// Offer a second example only when the corresponding skill is steady.
// The variant has its own schedule and never replaces an unresolved task.
export function variants(p, id, now) {
  const steps = [];
  if (!p.goals[id]?.completed) return steps;
  for (const [skill, prior, next] of [['write', '/transfer', 'challenge'], ['read', '', 'review']]) {
    const key = skill + '/' + id;
    if (strong(p.cards[key + prior], now) && !p.cards[key + '/' + next]) steps.push(next);
  }
  return steps;
}

export function placementTask(catalog, locale, index) {
  const {id, skill} = placements[index];
  return sceneTask(catalog, locale, id, {read: 'review', listen: 'listen', write: 'challenge'}[skill]);
}

export function place(p, outcome) {
  p.placement.push(outcome);
  const index = p.placement.length - 1;
  if (index % skills.length !== skills.length - 1) return;
  const {id} = placements[index];
  const goal = p.goals[id] ??= {completed: null, rounds: 0, resume: null, advanced: false};
  goal.advanced = p.placement.slice(-skills.length).every(value => value === 'correct');
}

export function probeTask(catalog, locale, goal, round, index) {
  const data = probes[goal], copy = locale.checks[goal], r = rounds.indexOf(round);
  const base = {id: goal, kind: 'type', skill: 'write', memory: locale.course[goal].memory,
    cue: locale.course[goal].cue};
  switch (index) {
    case 0: return {...base, question: copy.recall, answers: [data.answer]};
    case 1: return {...base, ...listening(catalog, data.audio, locale.ui)};
    case 2: return {...base, skill: 'read', ...choice([copy.read[r], ...data.choices[r]], [data.reading[r]])};
    case 3: return {...base, question: copy.transfer[r] + ' ' + copy.limit, answers: [data.transfer[r]].flat()};
    default: throw new Error('Unknown probe');
  }
}

export function notices(entry, lang) {
  const code = audience(lang);
  return (entry.screen.roles[code] || []).map(role => ({
    ...role,
    type: role.scope !== 'accepted' ? 'avoid' : role.where === 'all' ? 'context'
      : role.where === code ? 'listener' : 'speaker',
  }));
}

export function meaning(entry, lang, vocabulary) {
  if (lang === 'project') return vocabulary?.[entry.id] ? [vocabulary[entry.id].meaning] : [];
  if (lang === 'en') return [entry.m];
  return entry.ne[lang] || [];
}

function formFor(catalog, entry, turn) {
  const forms = [];
  for (const af of entry.af) {
    const siblings = catalog.paradigms.get(normalized(af.f));
    for (const [slot, value] of Object.entries(af.sl)) {
      if (value === af.f || slot.startsWith('gen_') || slot.startsWith('passive_')) continue;
      if (siblings.some(sl => sl[slot] && normalized(sl[slot]) !== normalized(value))) continue;
      forms.push({head: af.f, slot, value});
    }
  }
  return forms[turn % forms.length];
}

// An open translation cannot be invalidated by an incomplete dictionary.
// Exact attested responses can be credited. An unmatched response is sent
// to the learner for comparison and marked as practice with support.
export function wordTask(catalog, locale, entry, skill, turn = 0) {
  const {ui, lang} = locale;
  const {screen, af, id} = entry;
  const base = {id, kind: 'type', skill, cue: ui.firstLetter.replace('{letter}', entry.f[0]),
    memory: af.map(a => a.f + ' /' + a.ipa + '/').join(' · ')};
  if (skill === 'listen') return {...base, ...listening(catalog, id, ui)};
  if (screen.hold || entry.l === 'check') return null;
  if (skill === 'form') {
    const form = formFor(catalog, entry, turn);
    if (!form) return null;
    const {head, slot, value} = form;
    return {...base, skill: 'guided', form: slot, passage: [head],
      question: ui.transform.replace('{slot}', ui.slots[slot]),
      answers: [value], cue: ui.firstLetter.replace('{letter}', value[0])};
  }
  if (lang === 'project') {
    const example = locale.vocabulary[id];
    if (!example) return null;
    const {meaning, gap, contrast} = example;
    const memory = gap.replace('___', entry.f);
    if (skill === 'read') {
      return {...base, ...choice([ui.recallMeaning, meaning, locale.vocabulary[contrast].meaning], [entry.f]),
        targetOptions: true, cue: gap, memory};
    }
    if (skill === 'write') {
      return {...base, open: true, question: ui.recallHead.replace('{pos}', ui.pos[entry.p]),
        passage: [meaning, gap], answers: af.map(a => a.f), memory};
    }
  }
  if (skill === 'read' && screen.read[lang]?.length) {
    const heads = screen.read[lang];
    const answers = lang === 'en' ? [entry.m] : screen.native[lang];
    return {...base, native: true, open: true, question: ui.recallMeaning,
      passage: [heads[turn % heads.length]], answers,
      cue: ui.firstLetter.replace('{letter}', answers[0][0])};
  }
  if (skill === 'write' && screen.write[lang]?.length) {
    const prompts = screen.write[lang];
    return {...base, open: true, question: ui.recallHead.replace('{pos}', ui.pos[entry.p]),
      nativePrompt: prompts[turn % prompts.length], answers: af.map(a => a.f)};
  }
  return null;
}

export function reviewTask(catalog, locale, item) {
  const {id, skill, card} = item;
  if (catalog.entries.has(id)) return wordTask(catalog, locale, catalog.entries.get(id), skill, card.reps);
  return sceneTask(catalog, locale, id, item.step || skill);
}

export function wordPlan(catalog, locale, p, count) {
  const visited = new Set(Object.keys(p.cards).map(k => k.split('/')[1]));
  const pool = [...catalog.entries.values()].filter(e => !visited.has(e.id)
    && (wordTask(catalog, locale, e, 'read') || wordTask(catalog, locale, e, 'write')));
  const priority = entry => entry.b * 10
    - Number(entry.l === 'learn:' + audience(locale.lang)) * 3
    - Number(notices(entry, locale.lang).some(n => n.type === 'listener')) * 2;
  pool.sort((a, b) => priority(a) - priority(b) || a.r - b.r);
  // No Skandisk translation of an isolated Skandisk headword. After the
  // contextual vocabulary, continue with perception and safe inflection.
  if (locale.lang === 'project' && p.prefs.sound && pool.length < count) {
    for (const entry of catalog.entries.values()) {
      if (!visited.has(entry.id) && !locale.vocabulary[entry.id]) pool.push(entry);
      if (pool.length >= count) break;
    }
  }
  const selected = pool.slice(0, Math.min(3, count));
  const tasks = [];
  for (const skill of ['read', 'listen', 'write', 'form']) {
    if (skill === 'listen' && !p.prefs.sound) continue;
    for (const entry of selected) {
      if (skill === 'form' && (locale.lang !== 'project' || locale.vocabulary[entry.id])) continue;
      const task = wordTask(catalog, locale, entry, skill);
      if (task) tasks.push(task);
    }
  }
  return tasks;
}
