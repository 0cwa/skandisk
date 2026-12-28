import {sceneTask, placementTask, probeTask, place, courseOrder, routeSteps, canonicalStep, wordTask,
  wordPlan, reviewTask, judge, phraseTasks, soundTasks, variants, teachingText} from './course.mjs';
import {playPhrases, silence} from './offline.mjs';
import {cardKey, localDay, observe, record, probeSkills} from './schedule.mjs';
import {placements} from './progress.mjs';
import {scenes} from './scenes.mjs';
import {button, esc, fill, icon, link, stats} from './views.mjs';

export function shuffle(items) {
  const values = items.slice();
  for (let i = values.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [values[i], values[j]] = [values[j], values[i]];
  }
  return values;
}

// Count visible time up to 30 seconds after each interaction. This is a
// conservative proxy for active practice. Background time never accrues.
function stopwatch() {
  let total = 0, last = performance.now(), visible = !document.hidden;
  function touch() {
    const now = performance.now();
    if (visible) total += Math.min(30000, now - last);
    last = now;
    visible = !document.hidden;
    return Math.round(total / 1000);
  }
  return touch;
}

function contents(data, locale, p, view, kind, id, skill) {
  const {u, review, pending} = view;
  switch (kind) {
    case 'read': return view.reading(id);
    case 'extend': return Object.hasOwn(scenes, id)
      && {title: locale.course[id].title, tasks: variants(p, id, Date.now()).map(step => sceneTask(data, locale, id, step))};
    case 'sounds': return {title: u.pronunciation, tasks: soundTasks(data, locale)};
    case 'hear': return Object.hasOwn(scenes, id)
      && {title: locale.course[id].title, tasks: phraseTasks(data.phrases, locale, id)};
    case 'go': {
      if (!Object.hasOwn(scenes, id)) return null;
      const steps = routeSteps(p, id, locale);
      const resume = p.goals[id]?.resume;
      let index = steps.findIndex(step => canonicalStep(step) === resume);
      if (resume === 'listen' && !p.prefs.sound) {
        // Continue after listening if sound was disabled during a pause.
        const order = courseOrder(id, locale);
        index = steps.findIndex(step => order.indexOf(canonicalStep(step)) > order.indexOf(resume));
      }
      return {title: locale.course[id].title, tasks: steps.map(step => sceneTask(data, locale, id, step)),
        index: Math.max(0, index)};
    }
    case 'train': {
      const entry = data.entries.get(id);
      if (!entry || !['read', 'listen', 'write', 'form'].includes(skill)) return null;
      const task = wordTask(data, locale, entry, skill, Math.floor(Math.random() * 20));
      return task && {title: u.dictionary, tasks: [task]};
    }
    case 'new': return {title: u.wordSession, tasks: wordPlan(data, locale, p, review.fresh)};
    case 'review':
    case 'repair': {
      const items = review.queue.filter(item => kind !== 'repair' || !item.card.streak);
      return {title: u[kind], tasks: items.map(item => reviewTask(data, locale, item))};
    }
    case 'placement': return {title: u.placeTitle,
      tasks: placements.map((_, i) => placementTask(data, locale, i)), index: p.placement?.length || 0};
    case 'check': return pending && {title: locale.course[pending.goal].title, index: pending.done.length,
      tasks: probeSkills.map((_, i) => probeTask(data, locale, pending.goal, pending.round, i))};
    default: return null;
  }
}

export function session({data, locale, p, root, view, save, play, kind, id, skill, focus}) {
  const {u, sk} = view;
  const deck = contents(data, locale, p, view, kind, id, skill);
  const assessment = kind === 'check', diagnostic = kind === 'placement';
  if (!deck?.tasks.length) {
    root.innerHTML = '<section class="panel"><h1>' + (kind === 'new' ? u.noNew : assessment ? u.completeChecks
      : ['review', 'repair', 'extend'].includes(kind) ? u.noReview : u.notFound) + '</h1>' + link('today', u.today) + '</section>';
    return null;
  }
  const {tasks} = deck;
  const note = value => esc(teachingText(value, locale.lang, p.prefs.spelling));
  const title = note(deck.title);
  let index = deck.index || 0;
  let task, played, settled = false, hint = false, tokens = [], choiceOrder = [], touch = null;
  const results = [];
  const wordIntro = kind === 'new' || kind === 'train';
  const reading = kind === 'read';
  const practiceAudio = kind === 'hear' || kind === 'sounds';
  const pause = link(kind === 'train' ? 'word/' + id : reading ? 'read' : practiceAudio ? 'course' : 'today', u.exit);
  const key = () => task.step || task.skill;
  const taskName = () => key() === 'review' ? u.read : u[key()];
  const audioStep = () => !!(task?.audio || task?.phrases);
  const panel = html => { silence(); root.innerHTML = '<article class="exercise">' + html + '</article>'; focus(); };
  const error = message => { root.querySelector('#answer-error').textContent = message; };

  function showStart() {
    if (kind === 'new') {
      const entries = [...new Set(tasks.map(t => t.id))].map(k => data.entries.get(k));
      panel(view.title(u.words, u.learnWords, u.studyThese)
        + entries.map(e => '<section class="panel"><h2>' + sk(e.f) + '</h2><p>' + view.listed(e) + '</p>'
          + (p.prefs.sound ? view.player(e) : '') + view.warning(e) + '</section>').join('')
        + button('begin', u.continue + icon('arrow'), 'primary'));
    } else if (diagnostic && (!p.placement || index === tasks.length)) {
      panel(view.title(u.course, u.placeTitle, u.placeIntro) + (!p.prefs.sound ? '<p>' + u.noAudioPlace + '</p>' : '')
        + button('begin', p.placement ? u.placeRetry : u.placeCta, 'primary'));
    } else if (assessment && !index) {
      panel(view.title(u.checks, title, u.checkIntro) + button('begin', u.checkNow, 'primary'));
    } else show();
  }

  function passage(translate = false) {
    const lines = task.phrases && translate ? task.phrases.map(line => line.text) : task.passage;
    if (!lines) return '';
    if (reading) return '<div class="thread">' + lines.map(line => {
      const dash = line.indexOf(' — ');
      return '<p>' + (dash < 0 ? sk(line) : '<strong>' + sk(line.slice(0, dash)) + '</strong> '
        + sk(line.slice(dash + 1))) + '</p>';
    }).join('') + '</div>';
    return '<div class="passage">' + lines.map((line, i) =>
      '<p>' + sk(line) + (translate && task.lines ? '<small>' + note(task.lines[i]) + '</small>' : '') + '</p>').join('') + '</div>';
  }

  function models() {
    if (reading) return '';
    if (task.phrases) {
      const links = task.kind === 'type' ? '<div class="actions">' + task.phrases[0].words.map(word =>
        link('word/' + word.id, sk(word.form))).join('') + '</div>' : '';
      return view.phrases() + links;
    }
    if (task.pair) return task.pair.map(entry => view.player(entry)).join('');
    if (task.audio) return view.player(task.audio);
    const memory = data.entries.has(task.id)
      ? '<span lang="x-skandisk">' + esc(teachingText(task.memory, 'project', p.prefs.spelling)) + '</span>'
      : note(task.reason ? task.cue : task.memory);
    return '<p class="memory">' + memory + '</p>';
  }

  function controls() {
    if (task.kind === 'choice') {
      choiceOrder = shuffle(task.options);
      return '<div class="choices">' + choiceOrder.map((option, i) =>
        button('choose-' + i, task.pair || task.targetOptions ? sk(option) : esc(option))).join('') + '</div>';
    }
    const label = task.native ? u.yourAnswer : u.writeHere;
    const inputLang = task.native ? locale.lang : 'x-skandisk';
    const letters = p.prefs.spelling === 'a_o' ? ['å', 'ä', 'ö'] : ['å', 'æ', 'ø'];
    const entry = '<label for="response">' + label + '</label>'
      + (task.kind === 'self' ? '<textarea id="response" rows="3" autocomplete="off" maxlength="800" lang="x-skandisk" spellcheck="false"></textarea>'
        : '<input type="text" id="response" autocapitalize="off" autocomplete="off" autocorrect="off" spellcheck="false" maxlength="180" lang="' + inputLang + '">')
      + (task.native ? '' : '<div class="letters" role="group" aria-label="' + u.letters + '">'
        + letters.map((letter, i) => button('letter-' + i, letter)).join('') + '</div>');
    if (task.kind === 'build') {
      choiceOrder = shuffle(task.tokens);
      if (choiceOrder.join(' ') === task.tokens.join(' ')) choiceOrder.push(choiceOrder.shift());
      return '<p class="muted">' + u.tap + '</p><div id="tiles">'
        + '<div role="group" aria-live="polite" aria-atomic="true" aria-label="' + u.answerRow + '" class="sentence"></div>'
        + '<div role="group" aria-label="' + u.available + '" class="tokens"></div></div>';
    }
    return entry + (task.kind === 'self' ? '<p class="muted">' + u.private + '</p>' : '');
  }

  function renderTiles() {
    const tiles = root.querySelector('#tiles');
    error('');
    const active = tokens.map((token, i) => button('remove-' + i, sk(choiceOrder[token]))).join('');
    const available = choiceOrder.map((token, i) => tokens.includes(i) ? '' : button('add-' + i, sk(token))).join('');
    tiles.querySelector('.sentence').innerHTML = active;
    tiles.querySelector('.tokens').innerHTML = available;
  }

  function show(draft) {
    if (index >= tasks.length) return finish();
    task = tasks[index];
    settled = false;
    played = false;
    hint = false;
    tokens = [];
    if (diagnostic && audioStep() && !p.prefs.sound) {
      touch = stopwatch();
      return answer('', false, true);
    }
    const step = fill(u.step, {now: index + 1, total: tasks.length});
    const old = kind === 'go' && index === 0 && p.history.includes(scenes[id].lesson);
    const needsSubmit = task.kind !== 'choice';
    panel('<div class="row"><strong>' + title + '</strong>' + pause + '</div>'
      + '<div class="meter"><progress value="' + (index + 1) + '" max="' + tasks.length + '" aria-label="' + step + '"></progress>' + step + '</div>'
      + '<form id="answer" class="panel"><p class="eyebrow">' + taskName() + '</p><h1>' + note(task.question) + '</h1>'
      + (old ? '<p class="muted">' + u.oldNote + '</p>' : '')
      + (task.intro ? '<p>' + note(task.intro) + '</p>' : '') + passage() + (task.nativePrompt ? '<p class="passage">' + esc(task.nativePrompt) + '</p>' : '')
      + (draft !== undefined ? '<ul class="rubric">' + task.criteria.map(c => '<li>' + note(c) + '</li>').join('') + '</ul>' : '')
      + (task.phrases ? view.phrases() : task.audio ? view.player(task.audio, true) : '')
      + (assessment ? '<label class="check"><input type="checkbox" id="helped">' + u.assistedPass + '</label>' : '')
      + controls() + '<p id="answer-error" role="alert"></p>'
      + '<div class="actions">' + (needsSubmit ? '<button class="primary" type="submit">'
        + (task.kind === 'self' ? u.compare : u.check) + icon('arrow') + '</button>' : '')
      + (assessment ? button('pass', u.pass) : task.kind === 'self' ? ''
        : button('hint', task.phrases ? u.transcript : u.showCue, 'text') + button('reveal', u.showAnswer, 'text'))
      + (audioStep() && !assessment ? button('pass', u.listenSkip, 'text') : '') + '</div>'
      + '<div id="hint" role="status"></div></form>');
    if (draft !== undefined) {
      const field = root.querySelector('#response');
      field.value = draft;
      field.focus();
      field.setSelectionRange(draft.length, draft.length);
    }
    if (task.kind === 'build') renderTiles();
    root.querySelector('#answer').onsubmit = event => {
      event.preventDefault();
      if (needsSubmit) answer();
    };
    root.querySelector('#answer').oninput = () => error('');
    touch = stopwatch();
  }

  function progress(result) {
    const now = Date.now();
    let recordedAt = now;
    const event = {...result, seconds: touch(), skill: task.skill, id: task.id, step: task.step,
      diagnostic, review: kind === 'review' || kind === 'repair'};
    // Placement can choose a different key once record() has seeded a card.
    const key = !assessment && cardKey(p, event);
    touch = null;
    if (assessment) {
      const {goal, round} = view.pending;
      if (!observe(p, goal, round, index, event, now)) {
        panel('<h1>' + u.completeChecks + '</h1>' + link('progress', u.progress));
        return false;
      }
      // A clock correction can put this answer on a later day than the clock shows.
      recordedAt = p.study.observations[goal][round][index].at;
    } else {
      record(p, event, now);
      if (diagnostic) place(p, result.skipped ? 'skipped' : result.helped ? 'helped' : result.correct ? 'correct' : 'miss');
      if (kind === 'go') {
        const goal = p.goals[id] ??= {completed: null, rounds: 0, advanced: false, resume: null};
        goal.resume = canonicalStep(tasks[index + 1]?.step) || null;
        if (!goal.resume) { goal.completed = now; goal.rounds++; }
      }
    }
    results.push({...result, task});
    save(localDay(recordedAt), key);
    return true;
  }

  function answer(value, reveal = false, skipped = false) {
    if (settled || !task) return;
    if (audioStep() && !played && !skipped && !reveal && !(task.phrases && hint))
      return error(task.phrases ? u.phraseHelp : u.listenFirst);
    const input = value ?? (task.kind === 'build' ? tokens.map(i => choiceOrder[i]).join(' ')
      : root.querySelector('#response')?.value.trim() || '');
    if (task.kind === 'build' && !reveal && tokens.length < choiceOrder.length) return error(u.emptyTiles);
    if (!input && !reveal && !skipped && task.kind !== 'self') return error(u.empty);
    settled = true;
    const self = task.kind === 'self';
    const outcome = reveal || skipped || self ? {correct: false} : judge(task, input);
    const helped = !!(hint || reveal || wordIntro || root.querySelector('#helped')?.checked || outcome.other);
    const repeat = !!p.cards[cardKey(p, task)];
    const result = {...outcome, helped, skipped, repeat, guided: self || task.skill === 'guided'};
    if (!progress(result)) return;
    if (assessment || skipped) return next();
    const label = self ? u.model : outcome.other ? u.other : outcome.correct ? helped ? u.rightHelp : u.correct : u.again;
    const response = input ? '<p class="muted">' + u.yourAnswer + ' · ' + (inSourceLanguage(task) ? esc(input)
      : ['choice', 'build'].includes(task.kind) ? sk(input) : '<span id="draft" lang="x-skandisk">' + esc(input) + '</span>') + '</p>' : '';
    const comparison = self ? '<p class="example">' + sk(task.model) + '</p>' + response + '<p>' + u.selfNote + '</p>'
      + task.criteria.map(c => '<label class="check"><input type="checkbox">' + note(c) + '</label>').join('')
      : (task.lines ? passage(true) : '') + '<div id="expected"><small>' + (task.open ? u.solution : u.expected)
        + '</small><p class="example">' + solutions(task) + '</p></div>'
        + (!outcome.correct ? response : '') + (outcome.other ? '<p>' + u.unbounded + '</p>' : '')
        + '<p>' + note(outcome.error || task.reason || (audioStep() ? task.memory : task.cue)) + '</p>'
        + models()
        + (!result.guided && (helped || !outcome.correct) ? '<small>' + u.retryNote + '</small>' : '');
    const context = repeat ? u.review : ['transfer', 'challenge'].includes(task.step) ? u.transfer : '';
    panel('<section class="panel feedback"><p class="eyebrow">' + u.feedback + (context ? ' · ' + context : '') + '</p><h1'
      + (self ? '' : ' aria-describedby="expected"') + '>' + label + '</h1>'
      + comparison + '<div class="actions">' + (reading && self ? button('revise', u.revise) : '') + button('next', (self ? u.selfDone : u.continue) + icon('arrow'), 'primary') + '</div>'
      + (reading ? passage() : '') + '</section>'
      + (scenes[task.id] ? view.grammar(task.id) : ''));
  }

  function inSourceLanguage(item) {
    return item.native || (item.kind === 'choice' && !item.pair && !item.targetOptions);
  }

  function solutions(item) {
    return item.answers.map(a => inSourceLanguage(item) ? esc(a) : sk(a)).join(' · ');
  }

  function next() {
    if (!settled) return;
    index++;
    show();
  }

  function finish() {
    task = null;
    touch = null;
    if (reading) {
      panel(view.title(title, u.stepDone, u.readDone) + '<div class="actions">'
        + link('read', u.readReply, 'primary') + button('repeat', u.repeat) + link('course', u.course) + '</div>');
      return;
    }
    const scored = results.filter(r => !r.guided && !r.skipped);
    const correct = scored.filter(r => !r.helped && r.correct).length;
    const helped = scored.filter(r => r.helped).length;
    const status = assessment ? u.checkDone : diagnostic ? u.placeResult : u.stepDone;
    const placed = Object.values(p.goals).filter(g => g.advanced).length;
    const summary = practiceAudio ? '<p>' + u.guidedDone + '</p>' : assessment
      ? tasks.map(t => '<div class="result"><p>' + note(t.question) + '</p><strong>' + solutions(t) + '</strong></div>').join('')
      : stats([[u.independent, correct + ' / ' + scored.length], [u.sessionHelp, helped], [u.missed, scored.length - correct - helped]])
        + '<p>' + (diagnostic ? fill(u.placeResultBody, {count: placed}) : u.summary) + '</p>';
    const {upcoming, extension, review} = view.recommendations(Date.now());
    const onward = extension ? view.extend(extension)
      : upcoming ? link('go/' + upcoming, locale.course[upcoming].title + icon('arrow'), 'primary')
      : review.fresh ? link('words', u.dictionary, 'primary') : link('course', u.allTopics, 'primary');
    const more = kind === 'go' && p.prefs.sound ? link('hear/' + id, icon('play') + (id === 'cafe' ? u.hearCafe : u.hearLine))
      + (id === 'sound' ? link('sounds', u.pronunciation) : '') : '';
    const topic = kind === 'hear' ? id : 'sound';
    panel(view.title(title, status) + '<section class="panel">' + summary + '</section><h2>' + u.nextAction
      + '</h2><div class="actions">' + (assessment ? link('progress', u.progress, 'primary')
        : practiceAudio ? link('go/' + topic, locale.course[topic].title, 'primary')
          + button('repeat', u.repeat) + link('course', u.course)
        : onward + more + link('today', u.today) + link('progress', u.progress)) + '</div>');
  }

  async function action(name, target) {
    touch?.();
    const [key, raw] = name.split('-');
    const n = Number(raw);
    if (key === 'revise' && reading && settled && task?.kind === 'self') {
      // Retain only the current screen's draft. No reply is persisted.
      show(root.querySelector('#draft')?.textContent || '');
    } else if (key === 'repeat' && !task && (practiceAudio || reading)) {
      index = results.length = 0;
      if (kind === 'sounds') tasks.splice(0, tasks.length, ...soundTasks(data, locale));
      show();
    } else if (key === 'stop') {
      silence();
      target.hidden = true;
      target.closest('.player').querySelector('.line-status').textContent = '';
    } else if (key === 'play' || key === 'slow') {
      const player = target.closest('.player');
      const currentTask = task;
      const complete = task?.phrases ? await playPhrases(task.phrases, key === 'slow', player, u)
        : await play(data.entries.get(player.dataset.audio), key === 'slow', player);
      if (complete && currentTask === task && !settled && task) {
        played = true;
        error('');
      }
    } else if (key === 'begin') {
      if (diagnostic) { p.placement = []; index = 0; save(); }
      show();
    } else if (key === 'next') next();
    else if (!settled && task) {
      if (key === 'hint') {
        hint = true;
        const output = root.querySelector('#hint');
        error('');
        if (task.phrases) {
          target.textContent = output.hasChildNodes() ? u.transcript : u.hideTranscript;
          output.innerHTML = output.hasChildNodes() ? '' : passage(true);
        } else output.innerHTML = '<p class="notice">' + note(task.cue) + (reading ? '' : '<small>' + u.supportNote + '</small>') + '</p>';
      } else if (key === 'choose') answer(choiceOrder[n]);
      else if (key === 'reveal') answer('', true);
      else if (key === 'pass') answer('', false, true);
      else if (key === 'letter') {
        const field = root.querySelector('#response');
        error('');
        field.setRangeText(target.textContent, field.selectionStart, field.selectionEnd, 'end');
        field.focus();
      } else if (key === 'add' || key === 'remove') {
        if (key === 'add') tokens.push(n);
        else tokens.splice(n, 1);
        renderTiles();
        root.querySelector('#tiles .tokens button, #answer [type="submit"]').focus();
      }
    }
  }

  showStart();
  return {action, interact: () => touch?.()};
}
