import {audience, htmlLang, languages, meaning, nextGoal, normalized, notices, spelling, variants, wordTask, readingDeck, teachingText} from './course.mjs';
import {DAY, activeSeconds, milestone, nextProbe, plan, probeGoals, probeSkills, probeWindow,
  rounds, skills, strong, studySummary} from './schedule.mjs';
import {scenes} from './scenes.mjs';

export const esc = text => String(text ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
export const fill = (text, args) => text.replace(/\{(\w+)\}/g, (_, key) => esc(args[key]));
export const button = (action, text, style = 'secondary') =>
  '<button type="button" class="' + style + '" data-do="' + action + '">' + text + '</button>';
export const link = (to, text, style = 'text') =>
  '<a class="' + style + '" href="#' + to + '">' + text + '</a>';

const paths = {
  today: 'M12 3v2m0 14v2M3 12h2m14 0h2M5.5 5.5 7 7m10 10 1.5 1.5M5.5 18.5 7 17M17 7l1.5-1.5M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
  course: 'M12 6Q6 3 2 5v14q4-2 10 1 6-3 10-1V5q-4-2-10 1v14',
  words: 'M7 3h14v14H7zM3 7v14h14M11 8h6m-6 4h4',
  progress: 'M4 20V12m8 8V4m8 16V9',
  settings: 'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0ZM18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z',
  play: 'M4 9h4l5-4v14l-5-4H4zM16 8q4 4 0 8m3-11q7 7 0 14',
  arrow: 'M4 12h16m-7-7 7 7-7 7', tick: 'm4 12 5 5L20 6',
  hello: 'M3 4h18v13H9l-5 4v-4H3zM7 10h10',
  cafe: 'M3 7h14v7q0 5-7 5t-7-5zm14 2h2a3 3 0 0 1 0 6h-2M7 2v2m5-2v2',
  note: 'M2 5h20v14H2zm0 0 10 8L22 5',
};
export const icon = key => '<svg width="21" height="21" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' + paths[key] + '"/></svg>';
const options = (values, active) => Object.entries(values).map(([value, name]) =>
  '<option value="' + esc(value) + '"' + (values === languages ? ' lang="' + htmlLang(value) + '"' : '')
    + (String(active) === value ? ' selected' : '') + '>' + esc(name) + '</option>').join('');
const choices = values => Object.fromEntries(values.map(v => [v, v]));
const tag = text => '<span class="tag">' + text + '</span>';
const note = text => '<p class="muted">' + text + '</p>';
const overline = text => '<p class="eyebrow">' + text + '</p>';
export const stats = items => '<dl class="stats">' + items.map(([name, value]) =>
  '<div><dt>' + name + '</dt><dd>' + value + '</dd></div>').join('') + '</dl>';
function table(labels, rows) {
  const cells = (row, type) => row.map(item => '<' + type + '>' + item + '</' + type + '>').join('');
  return '<div class="scroll"><table><thead><tr>' + cells(labels, 'th') + '</tr></thead><tbody>'
    + rows.map(row => '<tr>' + cells(row, 'td') + '</tr>').join('') + '</tbody></table></div>';
}

export function views(data, locale, p, now = Date.now()) {
  const {ui: u, lang, order, course} = locale;
  const guideQuery = '?lang=' + lang + '&amp;ortho=' + p.prefs.spelling;
  const format = lang === 'project' ? 'nb' : lang;
  const date = ts => new Date(ts).toLocaleString(format, {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'});
  const number = n => n.toLocaleString(format, {maximumFractionDigits: 2});
  const sk = value => '<span lang="x-skandisk">' + esc(spelling(value, p.prefs.spelling)) + '</span>';
  const display = text => teachingText(text, lang, p.prefs.spelling);
  const topic = id => locale.topics.get(scenes[id].lesson);
  const title = (kicker, headline, text = '') => overline(kicker) + '<h1>' + headline + '</h1>' + (text ? note(text) : '');
  function recommendations(at) {
    const review = plan(p, at, ({skill, id, step}) => data.entries.has(id)
      ? wordTask(data, locale, data.entries.get(id), skill)
      : Object.hasOwn(course, id) && (step !== 'extra' || course[id].extra));
    const upcoming = nextGoal(p, order, review.fresh);
    const extension = order.find(id => variants(p, id, at).length);
    return {review, upcoming, extension};
  }
  const {review, upcoming, extension} = recommendations(now);
  const pending = nextProbe(p, now);
  const extend = id => link('extend/' + id, u.hard + ' · ' + display(course[id].title) + icon('arrow'), 'primary');
  const go = id => link('go/' + id, (p.goals[id]?.resume ? u.resume : u.start) + icon('arrow'), 'primary');
  const select = (name, label, values, active) =>
    '<label>' + label + '<select id="' + name + '" name="' + name + '">' + options(values, active) + '</select></label>';

  function header(view) {
    const current = ({read: 'course', go: 'course', extend: 'course', hear: 'course', sounds: 'course', word: 'words', check: 'progress', placement: 'course'})[view] || view;
    return '<div class="bar"><a href="#today" class="brand"><img src="../media/skandisk-emblem.svg" width="38" height="38" alt="">Skandisk</a>'
      + '<nav aria-label="' + u.navigation + '">' + ['today', 'course', 'words', 'progress', 'settings'].map(tab =>
        '<a href="#' + tab + '"' + (tab === current ? ' aria-current="page"' : '') + '>' + icon(tab) + u[tab] + '</a>').join('')
      + '</nav><span class="locale">' + link('settings', languages[lang]) + '</span></div>';
  }

  function footer(offline, saved) {
    return '<div class="bar"><a href="../' + guideQuery + '">' + u.guide + ' ↗</a>'
      + '<span role="status" id="save-state">' + u[saved] + '</span><span role="status" id="offline">' + u[offline] + '</span>'
      + '<a href="../' + guideQuery + '#about">' + u.sources + ' ↗</a></div>';
  }

  function grammar(id) {
    const lesson = topic(id);
    return '<details class="grammar"><summary>' + u.grammar + ' · ' + esc(lesson.title) + '</summary><ul>'
      + lesson.rules.map(rule => '<li>' + esc(display(rule)) + '</li>').join('')
      + '</ul><a href="../' + guideQuery + '#learn/' + scenes[id].lesson + '">' + u.guide + ' ↗</a></details>';
  }

  function goals(group) {
    return '<ol class="topics">' + group.map(id => {
      const status = p.goals[id];
      const label = status?.completed ? u.done : status?.advanced ? u.checked
        : status?.resume ? u.resume : p.history.includes(scenes[id].lesson) ? u.oldLesson : '';
      const number = String(order.indexOf(id) + 1).padStart(2, '0');
      return '<li><a href="#go/' + id + '"><span class="marker">' + (status?.completed ? icon('tick') : number)
        + '</span><div><strong>' + display(course[id].title) + '</strong><small>' + esc(topic(id).title)
        + (label ? ' · ' + label : '') + '</small></div>' + icon('arrow') + '</a></li>';
    }).join('') + '</ol>';
  }

  function reminder() {
    return pending ? '<div class="banner">' + u.checks + ' · ' + display(course[pending.goal].title)
      + link('check', u.checkNow, 'secondary') + '</div>' : '';
  }

  function today() {
    const introduction = !Object.keys(p.days).length && review.fresh > 0;
    const session = review.queue.length > 0;
    const resting = !session && !upcoming && !extension && !review.fresh;
    const mainTitle = session ? fill(u.dueCount, {count: review.due}) : resting ? u.today
      : extension ? display(course[extension].title) : upcoming ? display(course[upcoming].title) : u.dictionary;
    const intro = session ? u.summary : resting ? (review.due ? u.limit : u.rest)
      : extension ? u.challenge : upcoming ? display(course[upcoming].hook) : u.noReview;
    const action = session ? link('review', u.reviewDue + icon('arrow'), 'primary')
      : resting ? link('progress', u.progress, 'primary') : extension ? link('extend/' + extension, u.hard, 'primary')
      : upcoming ? go(upcoming) : link('words', u.dictionary, 'primary');
    const history = p.history.length ? note(fill(u.oldCount, {count: p.history.length})) : '';
    return reminder() + '<section class="hero"><div>'
      + title(introduction ? u.welcome : session ? u.review : resting ? u.schedule : u.next, mainTitle, intro)
      + '<div class="actions">' + action + (introduction ? link('placement', u.placeCta)
        : session && review.weak ? link('repair', u.repair) : '') + '</div>'
      + '</div><img src="./harbour.svg" alt="" width="540" height="372"></section>'
      + (!introduction ? '<section class="pace">' + stats([[u.todayNew, review.day.fresh], [u.due, review.due],
        [u.nextReview, review.next ? date(review.next) : '—']])
        + (session && extension ? extend(extension) : '') + '</section>' : '')
      + '<section class="section"><div class="row"><h2>' + (introduction ? u.firstGoals : u.pathTitle) + '</h2>'
      + link('course', u.viewPath + icon('arrow')) + '</div>' + history
      + (review.fresh ? goals(introduction ? probeGoals : order.slice(Math.max(0, order.indexOf(upcoming)),
        Math.max(0, order.indexOf(upcoming)) + 3)) : '')
      + '</section>' + (introduction ? '' : '<aside class="row minor"><strong>' + u.place + '</strong>' + link('placement', u.placeCta) + '</aside>');
  }

  function reading(id) {
    return Object.hasOwn(data.readings, id) && readingDeck(data.readings[id], lang, p.prefs.spelling);
  }

  function library() {
    return link('course', '← ' + u.course) + title(u.practiceOnly, u.readReply, u.readLead)
      + '<ol class="topics">' + Object.keys(data.readings).map(id => {
        const item = reading(id);
        return '<li><a href="#read/' + id + '"><span class="marker">' + icon('course')
          + '</span><div><strong>' + esc(item.title) + '</strong><small>' + esc(item.lead)
          + '</small></div>' + icon('arrow') + '</a></li>';
      }).join('') + '</ol>';
  }

  function path() {
    const groups = [0, 3, 7, 11, 16, order.length];
    return title(u.course, u.pathTitle, u.pathLead) + '<div class="actions">' + link('placement', u.placeCta + icon('arrow'))
      + link('read', icon('course') + u.readReply) + link('sounds', icon('play') + u.pronunciation) + link('hear/cafe', icon('play') + u.hearCafe) + '</div>'
      + (p.history.length ? note(fill(u.oldCount, {count: p.history.length})) : '')
      + u.stages.map((label, index) => '<section class="section"><h2>' + label + '</h2>'
        + goals(order.slice(groups[index], groups[index + 1])) + '</section>').join('');
  }

  function listed(entry) {
    const text = meaning(entry, lang, locale.vocabulary).join(' · ');
    if (!text) return '/' + esc(entry.af[0].ipa) + '/';
    return lang === 'project' ? sk(text) : esc(text);
  }

  function list(filter) {
    const term = normalized(filter.term);
    const matches = [...data.entries.values()].filter(entry => (!term || entry.search.includes(term)
      || (lang === 'project' && normalized(locale.vocabulary[entry.id]?.meaning || '').includes(term))) &&
      (!filter.band || entry.b === Number(filter.band)) &&
      (filter.focus !== 'risk' || notices(entry, lang).length > 0) &&
      (filter.focus !== 'glossed' || locale.vocabulary?.[entry.id]) &&
      (filter.focus !== 'studying' || skills.some(skill => p.cards[skill + '/' + entry.id])));
    const pages = Math.ceil(matches.length / 20);
    const offset = (filter.page - 1) * 20;
    return matches.length ? '<div class="row"><span data-count>' + fill(u.match, {count: number(matches.length)}) + '</span>'
      + tag(fill(u.pages, {n: filter.page, max: pages})) + '</div><ul class="entries">'
      + matches.slice(offset, offset + 20).map(e => '<li>' + link('word/' + e.id,
        '<strong>' + sk(e.f) + '</strong><span>' + listed(e) + '</span>' + tag(u.pos[e.p]) + icon('arrow'), 'entry') + '</li>').join('')
      + '</ul><div class="row">' + (filter.page > 1 ? button('prev', u.earlier) : '')
      + (filter.page < pages ? button('more', u.later) : '') + '</div>' : note(u.none);
  }

  function words(filter) {
    // The conflict feed addresses speakers of the four source languages.
    // In immersion, offer the authored examples as a useful starting set.
    const group = lang === 'project' ? {glossed: u.glossed} : {risk: u.risk};
    return title(u.words, u.dictionary, u.dictionaryLead)
      + (review.fresh ? link('new', u.wordSession + icon('arrow'), 'primary') : note(review.due ? u.backlog : u.rest))
      + '<form id="filters"><label>' + u.search + '<input type="search" id="search" maxlength="80" autocomplete="off" placeholder="'
      + u.searchTip + '" value="' + esc(filter.term) + '"></label>'
      + select('band', u.band, {'': u.all, '1': '1', '2': '2', '3': '3', '4': '4'}, filter.band)
      + select('focus', u.select, {any: u.any, ...group, studying: u.studying}, filter.focus)
      + '</form><div class="sr-only" id="search-status" role="status"></div><div id="results" tabindex="-1">' + list(filter) + '</div>';
  }

  function player(entry, dictation = false) {
    const text = dictation ? u.listenNow : fill(u.hearClip, {word: spelling(entry.f, p.prefs.spelling)});
    return '<div class="player" data-audio="' + entry.id + '"><div class="actions">'
      + button('play', icon('play') + text) + button('slow', u.slow, 'text') + '</div>'
      + '<small>' + u.synthetic + '</small><p class="audio-error" role="status"></p></div>';
  }

  function phrases() {
    return '<div class="player"><div class="actions">' + button('play', icon('play') + u.playLines)
      + button('slow', u.slow, 'text') + '<button type="button" class="text" data-do="stop" hidden>' + u.stop + '</button>'
      + '</div><small>' + u.phraseLabel + '</small><small class="line-status" role="status"></small>'
      + '<p class="audio-error" role="alert"></p></div>';
  }

  function warning(entry) {
    const messages = notices(entry, lang).map(n => {
      const trigger = spelling(n.trigger, p.prefs.spelling);
      const same = normalized(trigger) === normalized(n.word);
      const specific = locale.contrasts?.[entry.id + '.' + n.type];
      const generic = same && locale.contrasts?.[n.type];
      return fill(specific || generic || u[n.type], {trigger, where: u.localNames[n.where], word: n.word});
    });
    return [...new Set(messages)].map(text => '<p class="notice">' + text + '</p>').join('');
  }

  function word(entry) {
    const buttons = [...skills, 'form'].filter(s => (s !== 'listen' || p.prefs.sound)
      && wordTask(data, locale, entry, s)).map(s => link('train/' + entry.id + '/' + s,
      u[{read: 'readWord', listen: 'dictateWord', write: 'writeWord', form: 'form'}[s]], 'secondary'));
    return link('words', '← ' + u.backWords) + '<section class="panel">' + title(u.pos[entry.p], sk(entry.f), listed(entry))
      + player(entry) + '<div class="actions">' + buttons.join('') + '</div>'
      + (!wordTask(data, locale, entry, 'read') || !wordTask(data, locale, entry, 'write') ? note(u.manual) : '')
      + warning(entry) + '</section><h2>' + u.forms + '</h2>'
      + entry.af.map(af => '<details><summary>' + sk(af.f) + ' · /' + esc(af.ipa) + '/</summary>'
        + table([u.form, u.words], Object.entries(af.sl).map(([slot, value]) => [u.slots[slot], sk(value)])) + '</details>').join('')
      + '<p><a href="../dictionary.html' + guideQuery + (lang === 'project' ? '' : '&amp;speaker=' + audience(lang))
      + '&amp;id=' + entry.id + '">'
      + u.inspect + ' ↗</a></p>';
  }

  function planned() {
    if (review.queue.length) return link('review', u.reviewDue, 'primary');
    if (extension) return extend(extension);
    if (upcoming) return link('go/' + upcoming, u.startNext, 'primary');
    return link('course', u.allTopics, 'primary');
  }

  return {u, lang, sk, date, number, title, player, phrases, listed, warning, header, footer,
    grammar, today, path, library, reading, words, list, word, planned, select, reminder, review, pending, upcoming, recommendations, extend};
}

export function progressPage(v, p, locale, now) {
  const {u, lang, date, number} = v;
  const cards = Object.values(p.cards);
  const days = Object.entries(p.days).sort(([a], [b]) => b.localeCompare(a));
  const minutes = activeSeconds(p) / 60;
  const totals = (key, stat) => days.reduce((sum, [, d]) => sum + d[key][stat], 0);
  const summary = v.title(u.progress, u.learning) + v.reminder()
    + stats([[u.days, days.length], [u.minutes, number(minutes)], [u.cards, cards.length], [u.stable, cards.filter(c => strong(c, now)).length]])
    + (days.length ? note(u.timeHelp) + note(u.stableNote) + table([u.results, u.attempts, u.independent, u.assisted], skills.map(key =>
      [u[key], totals(key, 'attempts'), totals(key, 'correct'), totals(key, 'helped')])) : note(u.noProgress))
    + note(fill(u.oldCount, {count: p.history.length})) + v.planned();
  const recent = days.length ? '<section class="section"><h2>' + u.lastDays + '</h2>'
    + table([u.day, u.minutes, u.independent, u.self], days.slice(0, 7).map(([day, d]) =>
      [day, number(d.seconds / 60), skills.reduce((n, k) => n + d[k].correct, 0) + ' / '
        + skills.reduce((n, k) => n + d[k].attempts, 0), d.self])) + '</section>' : '';
  const intro = '<section class="section"><h2>' + u.checks + '</h2>' + note(u.optLead);
  if (!p.study) {
    return summary + recent + intro + '<details><summary>' + u.optIn + '</summary>' + note(u.optDetails)
      + v.select('exposure', u.exposure, {none: u.exposureNone, some: u.exposureSome, often: u.exposureOften}, 'none')
      + button('enable', u.enable, 'primary') + '</details></section>';
  }
  const study = studySummary(p, now);
  const labels = {0: u.base, 7: u.week, 30: u.month};
  const correct = study.slice(1).flatMap(d => d.counts).reduce((sum, c) => sum + c.correct, 0);
  const elapsed = (activeSeconds(p) - p.study.seconds) / 60;
  const delays = probeGoals.map(goal => {
    const windows = rounds.map(round => ({...probeWindow(p, goal, round, now), round}));
    const passed = milestone(p, goal);
    return '<details><summary>' + locale.course[goal].title + ' · ' + (passed ? fill(u.milestoneTime,
      {minutes: number(passed.elapsed / 60), days: number((passed.at - p.study.started) / DAY)}) : u.pending)
      + '</summary>' + windows.map(check => {
        const {due, done, round} = check;
        const actual = done.length && round ? number((done.at(-1).at - due) / DAY + round) : '—';
        return '<h3>' + labels[round] + '</h3>' + note((due ? date(due) : '—')
          + ' · ' + done.length + ' / 4 · ' + u.elapsed + ' ' + actual);
      }).join('') + '</details>';
  }).join('');
  return summary + recent + intro + (v.pending ? '' : note(u.completeChecks))
    + note(u.measureNote) + study.map(({round, counts}) => '<h3>' + labels[round] + '</h3>'
      + table([u.results, u.eligible, u.answered, u.independent, u.assisted, u.late, u.skipped],
        counts.map((c, i) => [u[probeSkills[i]], c.eligible, c.answered, c.correct, c.helped, c.late, c.skipped]))).join('')
    + note(u.measureRate + ' · ' + (elapsed && study[1].counts[0].eligible ? number(correct / elapsed) : '—'))
    + '<h3>' + u.milestone + '</h3>' + note(u.milestoneHelp) + delays + '</section>';
}

export function preview(v, value) {
  const {u} = v;
  return '<section class="notice" id="preview" tabindex="-1"><h3>' + u.preview + '</h3>'
    + stats([[u.days, Object.keys(value.days).length], [u.cards, Object.keys(value.cards).length],
      [u.instruction, languages[value.prefs.lang]]]) + note(u.restoreWarning)
    + '<div class="actions">' + button('restore', u.restore, 'primary') + button('cancel', u.cancel) + '</div></section>';
}

export function settingsPage(v, p, storageAvailable) {
  const {u, select} = v;
  const pref = p.prefs;
  return v.title(u.settings, u.settingsTitle)
    + '<form id="preferences"><section class="panel"><div class="fields">'
    + select('lang', u.instruction, languages, pref.lang)
    + select('spelling', u.alphabet, {ae_oe: 'å æ ø', a_o: 'å ä ö'}, pref.spelling) + '</div>' + note(u.equal)
    + '<label class="check"><input type="checkbox" name="sound"' + (pref.sound ? ' checked' : '') + '>' + u.sound + '</label></section>'
    + '<section class="panel"><h2>' + u.schedule + '</h2>'
    + select('retention', u.retention, {80: '80%', 85: '85%', 90: '90%', 95: '95%'}, pref.retention) + note(u.targetHelp)
    + '<div class="fields">' + select('reviews', u.workload, choices([5, 10, 20, 40, 80]), pref.reviews)
    + select('fresh', u.fresh, choices([0, 3, 5, 10, 20]), pref.fresh) + '</div>' + note(u.workloadHelp) + '</section></form>'
    + '<section class="panel"><h2>' + u.backup + '</h2>' + note(u.backupNote)
    + '<div class="actions">' + button('export', u.download, 'primary')
    + (storageAvailable ? button('import', u.import) + '<input hidden type="file" id="backup" accept="application/json,.json">'
      + '<div id="previous" hidden>' + button('backup', u.before) + '</div>' : '') + '</div><div id="restore" role="status"></div></section>'
    + '<section class="panel"><h2>' + u.install + '</h2>' + note(u.installBody)
    + button('cache', u.cacheAudio) + '<p id="cache-status" role="status"></p></section>'
    + '<section><h2>' + u.about + '</h2>' + note(u.disclaimer) + '</section>';
}
