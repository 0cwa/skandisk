#!/usr/bin/env node
'use strict';

// SITE_DIR=/path/to/packaged/site QA_OUTPUT=/path/to/scratch
// PLAYWRIGHT_MODULE=/path/to/playwright node scripts/browser_practice.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const http = require('node:http');
const path = require('node:path');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const site = path.resolve(process.env.SITE_DIR || 'work/translation-browser-skandisk');
const output = process.env.QA_OUTPUT;
const headers = {html: 'text/html', js: 'text/javascript', mjs: 'text/javascript',
  png: 'image/png', svg: 'image/svg+xml', webmanifest: 'application/manifest+json',
  css: 'text/css', mp3: 'audio/mpeg', json: 'application/json'};
const requests = [];
let revision = 'old';
const server = http.createServer(async (req, res) => {
  try {
    assert.equal(req.method, 'GET');
    const {pathname} = new URL(req.url, 'http://localhost');
    let relative = decodeURIComponent(pathname);
    if (relative.endsWith('/')) relative += 'index.html';
    const file = path.resolve(site, '.' + relative);
    assert.ok(file.startsWith(site + path.sep));
    requests.push(req.url);
    let bytes = await fs.readFile(file);
    if (relative === '/data/v2-dictionary.json' && revision === 'mixed') {
      bytes = JSON.stringify({...JSON.parse(bytes), source_commit: 'previous-release'});
    }
    if (relative === '/practice/app.mjs' && revision === 'empty-script') bytes = '';
    if (relative === '/practice/index.html' && revision === 'empty-page') bytes = '';
    if (relative === '/practice/index.html' && revision === 'empty-body') {
      bytes = bytes.toString().replace(/<body>.*<\/body>/s, '<body></body>');
    }
    if (relative === '/practice/index.html' && revision === 'old') {
      bytes = bytes.toString().replace('<body>', '<body data-package="prior">');
    }
    if (relative === '/practice/precache.js' && revision !== 'current') {
      bytes = bytes.toString().replace(/self.courseRevision = ".+?";/, 'self.courseRevision = "' + revision + '";')
        + (revision === 'broken' ? '\nself.courseAssets.push("./not-yet-published.json");' : '');
    }
    const plain = revision === 'plain-script' && relative === '/practice/app.mjs';
    res.writeHead(200, {'Content-Type': plain ? 'text/plain' : headers[path.extname(file).slice(1)] || 'application/octet-stream',
      'Cache-Control': 'no-store'}).end(bytes);
  } catch { res.writeHead(404).end(); }
});

const errors = [], external = [];
let browser, origin, context, page, checks = 0;
async function screenshot(name) {
  if (output) await page.screenshot({path: path.join(output, name + '.png'), fullPage: true});
}
function monitor(client) {
  client.on('pageerror', e => errors.push(e.message));
  client.on('request', req => {
    if (/^https?:/.test(req.url()) && (new URL(req.url()).origin !== origin || req.method() !== 'GET')) external.push(req.url());
  });
  client.setDefaultTimeout(7500);
}
async function check(name, run) {
  await run();
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('ok', ++checks, name);
}
const by = (role, name) => page.getByRole(role, {name, exact: true});
const click = name => by('button', name).click();
const action = key => page.locator('[data-do="' + key + '"]').click();
const text = () => page.locator('main').innerText();
const wait = name => page.getByText(name, {exact: true}).first().waitFor();
const go = async route => {
  const current = new URL(page.url());
  if (current.origin === origin && current.pathname === '/practice/' && current.searchParams.get('lang') === 'en') {
    await page.evaluate(route => { location.hash = route; }, route);
  } else await page.goto(origin + '/practice/?lang=en#' + route);
  await page.waitForFunction(() => !!document.querySelector('main h1'));
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
};
const fits = async () => {
  const size = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  assert.ok(size[0] <= size[1] + 1, 'Viewport overflow ' + size);
  const clipped = await page.locator('a,button,input:not([type=checkbox],[type=file]),select,summary').evaluateAll(nodes =>
    nodes.filter(e => {
      const {height, width} = e.getBoundingClientRect();
      return height > 0 && Math.min(height, width) < 43;
    })
      .map(e => e.textContent.trim().slice(0, 40)));
  assert.deepEqual(clipped, []);
};
async function optionsFit(selector) {
  const controls = page.locator(selector);
  await controls.first().waitFor();
  // A native select can clip its text without changing its scrollWidth.
  const clipped = await controls.evaluateAll(nodes => nodes.flatMap(select => {
    const style = getComputedStyle(select);
    const canvas = document.createElement('canvas').getContext('2d');
    canvas.font = style.font;
    const width = select.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 20;
    return [...select.options].map(option => option.text).filter(text => canvas.measureText(text).width > width);
  }));
  assert.deepEqual(clipped, []);
}
const enter = async value => {
  await page.locator('#response').fill(value);
  await page.locator('#answer [type="submit"]').click();
};
async function tiles(sentence) {
  for (const word of sentence.split(' ')) await page.locator('.tokens').getByRole('button', {name: word, exact: true}).first().click();
  await click('Check answer');
}
async function listen(word) {
  await action('play');
  await page.waitForFunction(() => {
    const a = document.querySelector('#audio');
    return a.readyState >= 2 && a.currentTime > .04 && a.duration > .1;
  });
  await enter(word);
  await wait('That fits.');
}
async function exportFile() {
  const event = page.waitForEvent('download');
  await action('export');
  const download = await event;
  return JSON.parse(await fs.readFile(await download.path(), 'utf8'));
}

async function main() {
  if (output) await fs.mkdir(output, {recursive: true});
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  origin = 'http://127.0.0.1:' + server.address().port;
  browser = await chromium.launch({headless: true, executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH,
    args: ['--mute-audio', '--disable-background-networking']});
  context = await browser.newContext({viewport: {width: 375, height: 812}, reducedMotion: 'reduce', acceptDownloads: true});
  await context.clock.setFixedTime(new Date(2026, 2, 28, 12, 0));
  page = await context.newPage();
  monitor(page);

  await check('the established learner guide opens a scoped, localized course and shares lesson history', async () => {
    await page.goto(origin + '/?lang=en#learn/first-words');
    await by('heading', 'Start with people').waitFor();
    await page.locator('#complete-lesson').click();
    const key = 'uscan-skandisk-successor-preview-0.4-anki-0.1-learning-v1';
    assert.ok((await page.evaluate(k => JSON.parse(localStorage.getItem(k)), key)).completed.includes('first-words'));
    await page.locator('nav [data-locale-href="./practice/"]').click();
    await page.locator('#main h1').waitFor();
    assert.equal(new URL(page.url()).pathname, '/practice/');
    assert.equal(new URL(page.url()).searchParams.get('lang'), 'en');
    assert.match(await text(), /1 of 14 grammar lessons/);
    await fits();
    await screenshot('home-phone');
    await wait('Ready offline');
    const client = await context.newCDPSession(page);
    const {manifest, errors} = await client.send('Page.getAppManifest');
    assert.deepEqual(errors, []);
    for (const key of ['id', 'scope', 'startUrl']) assert.equal(manifest[key], origin + '/practice/');
    await client.detach();
  });
  await check('prior exposure removes just the guided exercise', async () => {
    await by('link', 'Start practising').click();
    await wait('Who speaks first?');
    assert.match(await text(), /already seen/);
    await screenshot('dialogue-phone');
    await click('Liv');
    await wait('That fits.');
    await action('next');
    await listen('hej');
    await action('next');
    await enter('jeg');
    await action('next');
    await enter('Hej! Jeg heter Zoë-Li');
    await wait('Example');
    await action('next');
    await enter('Jeg heter Mia');
    await action('next');
    await wait('Session complete');
    assert.ok(!(await text()).includes('Zoë'));
  });
  await check('a café order includes correction, tile building, real sound and independent transfer', async () => {
    await by('link', 'Order at a café').click();
    await click('The coffee');
    await wait('Try this pattern again.');
    assert.match(await text(), /milk/i);
    assert.equal(await page.evaluate(() => document.activeElement.tagName), 'H1');
    assert.match(await page.title(), /Try this pattern again/);
    await action('next');
    await click('Check answer');
    await wait('Use all the words, or reveal the answer.');
    await tiles('te med melk takk');
    await action('next');
    await click('Check answer');
    await wait('Play the word before checking.');
    await listen('kaffe');
    assert.ok(requests.some(req => req.endsWith('skandisk-v2-c_e50b00c360.mp3')));
    await action('next');
    await action('hint');
    await enter('melk');
    await wait('You got there with help.');
    await action('next');
    await enter('Te med melk, takk.');
    await action('next');
    await enter('Vann, takk.');
    await wait('That fits.');
    await action('next');
    await wait('Session complete');
  });
  await check('a message with verb second, visible focus and keyboard-only input', async () => {
    await context.setOffline(true);
    await by('link', 'Send a short message').click();
    await wait('When will the visitor arrive?');
    await by('button', 'Tomorrow').focus();
    await page.keyboard.press('Enter');
    await action('next');
    await tiles('i morgen kommer jeg');
    await action('next');
    await listen('i morgen');
    await action('next');
    await page.locator('#response').fill('kommer');
    await page.keyboard.press('Enter');
    await wait('That fits.');
    await action('next');
    await enter('I dag er jeg hjemme. Jeg kommer i morgen.');
    await action('next');
    await enter('I dag kommer jeg.');
    await action('next');
    await wait('Session complete');
    await fits();
    await context.setOffline(false);
  });
  await advanced();
}

main().catch(async error => {
  process.exitCode = 1;
  console.error(error, errors, external);
  if (page && !page.isClosed()) {
    console.error((await page.locator('body').innerText()).slice(0, 1500));
    await screenshot('failed');
  }
}).finally(async () => {
  await browser?.close();
  server.close();
});

async function advanced() {
  const update = async () => page.evaluate(async () => {
    const registration = await navigator.serviceWorker.getRegistration();
    await registration.update();
    const worker = registration.installing || registration.waiting;
    if (!worker) return 'redundant';
    if (worker.state === 'installing') {
      await new Promise(resolve => worker.addEventListener('statechange', resolve, {once: true}));
    }
    return worker.state;
  });
  const shellNames = () => page.evaluate(async () => (await caches.keys()).filter(k => k.startsWith('skandisk-practice-shell-')));
  const seed = async value => page.locator('#backup').setInputFiles({
    name: 'practice.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(value)),
  });
  const start = new Date(2026, 2, 28, 12, 0).getTime();
  const day = 86400000;
  const setTime = offset => context.clock.setFixedTime(new Date(start + offset));
  await check('incomplete updates leave the last course available offline until a complete update arrives', async () => {
    assert.ok((await shellNames()).includes('skandisk-practice-shell-old'));
    for (const version of ['broken', 'mixed', 'empty-script', 'empty-page', 'empty-body', 'plain-script']) {
      revision = version;
      assert.equal(await update(), 'redundant', version);
      assert.deepEqual(await shellNames(), ['skandisk-practice-shell-old']);
    }
    const before = await page.evaluate(async () => ({
      controller: navigator.serviceWorker.controller?.scriptURL,
      index: !!(await caches.match('/practice/index.html')),
      current: location.href,
    }));
    assert.ok(before.controller && before.index, JSON.stringify(before));
    await context.setOffline(true);
    await page.reload();
    await wait('Who will arrive today?');
    assert.equal(await page.locator('body').getAttribute('data-package'), 'prior');
    await wait('Ready offline');
    await go('settings');
    await page.locator('#lang').selectOption('sv');
    await wait('Sparat i den här webbläsaren');
    const saved = await exportFile();
    assert.equal(saved.goals.note.rounds, 1);
    assert.equal(saved.prefs.lang, 'sv');
    await context.setOffline(false);
    revision = 'current';
    assert.equal(await update(), 'installed');
    await page.goto(origin + '/?lang=en#learn/first-words');
    const activation = Date.now();
    let shells = await shellNames();
    while (shells.length > 1 && Date.now() - activation < 7500) {
      await new Promise(resolve => setTimeout(resolve, 50));
      shells = await shellNames();
    }
    assert.equal(shells.length, 1, JSON.stringify(shells));
    assert.ok(!shells[0].endsWith('-old'));
    await context.setOffline(true);
    await page.goto(origin + '/practice/#settings');
    await wait('Sparat i den här webbläsaren');
    assert.deepEqual(await exportFile(), saved);
    await context.setOffline(false);
  });
  await check('offline restart on a deep link retains progress, alias identity and downloaded audio', async () => {
    await page.close();
    await context.setOffline(true);
    page = await context.newPage();
    monitor(page);
    await go('word/c_d56f9ad94d');
    assert.equal(await page.locator('body').getAttribute('data-package'), null);
    assert.match(await text(), /omtale/);
    assert.match(await text(), /nevne/);
    await go('word/c_125a7a241f');
    assert.match(await text(), /atter/);
    assert.match(await text(), /igen/);
    await action('play');
    await page.waitForFunction(() => document.querySelector('#audio').currentTime > .05);
    await go('settings');
    const p = await exportFile();
    assert.deepEqual(Object.keys(p.goals), ['hello', 'cafe', 'note']);
    assert.equal(p.cards['read/cafe'].streak, 0);
    assert.equal(p.cards['write/cafe'].helped, 1);
    assert.ok(!JSON.stringify(p).includes('Zoë'));
    await context.setOffline(false);
  });
  await check('desktop, phone zoom, search and spelling keep the same target', async () => {
    await page.setViewportSize({width: 1280, height: 900});
    await go('today');
    await fits();
    await screenshot('today');
    await go('settings');
    await page.locator('#spelling').selectOption('a_o');
    await page.locator('#retention').selectOption('95');
    await page.locator('#reviews').selectOption('5');
    await fits();
    await screenshot('settings');
    await go('words');
    await page.locator('#search').fill('no-such-item');
    assert.match(await page.locator('#search-status').innerText(), /No matches/);
    await page.locator('#search').fill('bøker');
    await wait('bok');
    await page.locator('.entry').first().click();
    await page.getByText('bok · /ˈbuːk/').click();
    await wait('böker');
    await page.setViewportSize({width: 320, height: 800});
    await fits();
    await go('course');
    await fits();
    await page.addStyleTag({content: ':root {font-size:200%}'});
    await fits();
    await page.reload();
    await page.setViewportSize({width: 1280, height: 900});
  });
  await check('transient write failure is visible, retry persists, and import previews before changing anything', async () => {
    await go('settings');
    await page.evaluate(() => {
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function(...args) {
        const result = put.call(this, ...args);
        IDBObjectStore.prototype.put = put;
        this.transaction.abort();
        return result;
      };
    });
    await page.locator('#fresh').selectOption('10');
    await by('button', 'Try saving again').waitFor();
    await action('retry');
    await wait('Saved in this browser');
    await page.reload();
    assert.equal(await page.locator('#fresh').inputValue(), '10');
    const backup = await exportFile();
    await seed({...backup, schema: 'future'});
    await page.locator('#restore').getByText(/incomplete/).waitFor();
    assert.deepEqual(await exportFile(), backup);
    backup.cards['write/c_125a7a241f'] = backup.cards['write/hello'];
    backup.cards['write/c_0123456789'] = backup.cards['write/hello'];
    backup.prefs.retention = 85;
    await seed(backup);
    await wait('Check the backup');
    assert.equal(await page.locator('#retention').inputValue(), '95');
    await action('restore');
    await wait('Backup restored.');
    await page.reload();
    await wait('Saved in this browser');
    assert.equal(await page.locator('#retention').inputValue(), '85');
    const imported = await exportFile();
    assert.deepEqual(imported.cards['write/c_0123456789'], backup.cards['write/hello']);
    assert.ok(imported.cards['write/c_42d75ab7ef']);
    assert.ok(!Object.hasOwn(imported.cards, 'write/c_125a7a241f'));
    const event = page.waitForEvent('download');
    await action('backup');
    const original = JSON.parse(await fs.readFile(await (await event).path(), 'utf8'));
    assert.equal(original.prefs.retention, 95);
    await seed(original);
    await wait('Check the backup');
    await action('restore');
    await wait('Backup restored.');
    assert.deepEqual(await exportFile(), original);
  });
  await check('short repair, a late return and double submission preserve the review limit', async () => {
    await setTime(2 * 60000);
    await go('repair');
    await wait('Which drink needs milk?');
    await click('The tea');
    await action('next');
    await page.locator('#response').fill('melk');
    await page.locator('#answer').evaluate(form => { form.requestSubmit(); form.requestSubmit(); });
    await wait('That fits.');
    await action('next');
    await wait('Session complete');
    await go('settings');
    assert.equal(Object.values((await exportFile()).days)[0].reviews, 2);
    await setTime(3 * day);
    await go('today');
    await by('link', 'Review now').waitFor();
    await by('link', 'Review now').click();
    await wait('Step 1 of 5');
    await action('reveal');
    await wait('Try this pattern again.');
  });
  await check('placement needs an independent answer in all three skills', async () => {
    await setTime(4 * day);
    await go('placement');
    await action('begin');
    for (const [option, audio, written] of [['Lea', 'hej', 'Vi er Liv og Bo.'], ['Liv', 'kaffe', 'Vann'],
      ['Per', 'i morgen', 'I morgen kommer vi.']]) {
      await click(option);
      await action('next');
      await listen(audio);
      await action('next');
      await enter(written);
      await action('next');
    }
    await wait('Starting point checked');
    assert.match(await text(), /2 of 3 topics/);
    await go('settings');
    const p = await exportFile();
    assert.equal(p.goals.cafe.advanced, false);
    assert.ok(p.goals.hello.advanced && p.goals.note.advanced);
  });
  await delayed();
  await extraExercises();
  await listeningLab();
  await exactRepair();
  await spellingLinks();
  await check('a reload just after answering keeps the new attempt', async () => {
    await go('settings');
    const count = p => Object.values(p.days).reduce((sum, day) => sum + day.guided, 0);
    const before = count(await exportFile());
    await go('hear/hello');
    await action('hint');
    await page.locator('#response').fill('Hej og velkommen!');
    await Promise.all([page.waitForNavigation(), page.evaluate(() => {
      document.querySelector('#answer').requestSubmit();
      location.reload();
    })]);
    await wait('Write the sentence as you hear it.');
    await go('settings');
    assert.equal(count(await exportFile()), before + 1);
  });
  await languageJourneys();
}

async function spellingLinks() {
  await check('guide, dictionary and direct practice links preserve language and chosen spelling independently', async () => {
    await page.goto(origin + '/practice/?lang=en-GB&ortho=a_o#word/c_f727516668');
    await wait('köre');
    const prefs = () => Object.fromEntries(new URL(page.url()).searchParams);
    assert.deepEqual(prefs(), {lang: 'en', ortho: 'a_o'});
    await page.locator('main a[href*="dictionary.html"]').click();
    await page.locator('#v2-ortho-ao[aria-pressed=true]').waitFor();
    assert.deepEqual(prefs(), {lang: 'en', ortho: 'a_o', speaker: 'en', id: 'c_f727516668'});
    await page.keyboard.press('Escape');
    await page.locator('#v2-ortho-ae').click();
    const practice = page.locator('nav [data-locale-href="./practice/"]');
    await practice.click();
    await page.locator('main h1').waitFor();
    assert.deepEqual(prefs(), {lang: 'en', ortho: 'ae_oe'});
    await go('settings');
    await page.locator('#spelling').selectOption('a_o');
    await wait('Saved in this browser');
    await by('link', 'Learning guide ↗').click();
    await practice.click();
    await page.locator('main h1').waitFor();
    assert.deepEqual(prefs(), {lang: 'en', ortho: 'a_o'});
  });
}

async function exactRepair() {
  await context.close();
  context = await browser.newContext({reducedMotion: 'reduce', acceptDownloads: true});
  const start = new Date(2026, 3, 5, 12).getTime();
  await context.clock.setFixedTime(new Date(start));
  page = await context.newPage();
  monitor(page);
  await check('a later correct sentence leaves the missed plural ready to repair after restart', async () => {
    await go('go/time');
    await click('One hour');
    await action('next');
    await tiles('jeg har en time');
    await action('next');
    await enter('tid');
    await action('next');
    await action('pass');
    await enter('tider');
    await wait('Try this pattern again.');
    await action('next');
    await enter('Jeg har tid.');
    await action('next');
    await context.clock.setFixedTime(new Date(start + 72000));
    await enter('Jeg venter en time.');
    await wait('That fits.');
    await action('next');
    await go('today');
    await wait('Saved in this browser');
    await page.reload();
    await by('link', 'Practise missed items').click();
    await wait('Vi har to ___.');
    await enter('timer');
    await wait('That fits.');
    await action('next');
    await wait('Session complete');
    await go('settings');
    const saved = await exportFile();
    assert.equal(saved.cards['write/time/extra/en'].streak, 1);
    assert.equal(saved.cards['write/time'].reps, 1);
    assert.equal(saved.cards['write/time/transfer'].reps, 1);
  });
  await check('a zero new-topic limit keeps manual study and offers fresh examples after spaced recall', async () => {
    await page.locator('#fresh').selectOption('0');
    await go('today');
    assert.match(await text(), /reached today’s new-topic goal/);
    assert.equal(await page.locator('main [href^="#go/"]').count(), 0);
    await by('link', 'All topics').click();
    await page.locator('[href="#go/hello"]').waitFor();
    await context.clock.setFixedTime(new Date(start + 7 * 86400000));
    await go('today');
    await by('link', 'Review now').click();
    await wait('Step 1 of 4');
    const prompts = new Set();
    for (let i = 0; i < 4; i++) {
      const question = await page.locator('main h1').innerText();
      prompts.add(question);
      if (question.includes('friend free')) await click('One hour');
      else if (question.includes('general word')) await enter('tid');
      else if (question.includes('hours')) await enter('timer');
      else await enter('Jeg venter en time.');
      await wait('That fits.');
      assert.match(await page.locator('.feedback .eyebrow').innerText(), /review/i);
      await action('next');
    }
    assert.equal(prompts.size, 4);
    await page.locator('main [href="#extend/time"]').waitFor();
    await go('today');
    await by('link', 'Try it with less help').click();
    await wait('Say “We have time”. Leave the length open.');
    await enter('Vi har tid.');
    await wait('That fits.');
    assert.match(await page.locator('.feedback .eyebrow').innerText(), /new situation/i);
    await action('next');
    await click('Two hours');
    await wait('That fits.');
    await action('next');
    await wait('Session complete');
    await go('settings');
    const saved = await exportFile();
    assert.equal(saved.cards['write/time/challenge'].reps, 1);
    assert.equal(saved.cards['write/time/transfer'].reps, 2);
    assert.equal(saved.cards['read/time/review'].reps, 1);
    assert.equal(Object.values(saved.days).at(-1).fresh, 0);
  });
}

async function delayed() {
  const start = new Date(2026, 2, 28, 12).getTime() + 5 * 86400000;
  async function completeFirst(question, name, answer, audio, transfer) {
    await enter(answer);
    await action('play');
    await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
    await enter(audio);
    await wait(question);
    await click(name);
    await enter(transfer);
    await wait('Private check complete');
    await page.locator('main a[href="#progress"]').click();
    await wait('What you’ve practised');
  }
  await check('opt-in baseline and fresh 7-day and 30-day checks retain first attempts', async () => {
    await context.clock.setFixedTime(new Date(start));
    await go('progress');
    await page.getByText('Set up private checks', {exact: true}).click();
    await action('enable');
    await action('begin');
    await completeFirst('Who is speaking?', 'Ina', 'jeg', 'du', 'Jeg heter Noa.');
    for (const answers of [['Who wants coffee?', 'Ina', 'melk', 'te', 'Te og vann, takk.'],
      ['Who arrives tomorrow?', 'Kim', 'i morgen', 'i dag', 'I dag kommer Kim.']]) {
      await go('check');
      await action('begin');
      await completeFirst(...answers);
    }
    await context.clock.setFixedTime(new Date(start + 7 * 86400000));
    await go('check');
    await action('begin');
    await completeFirst('Who is speaking?', 'Tim', 'jeg', 'du', 'Jeg heter Sol.');
    await context.clock.setFixedTime(new Date(start + 30 * 86400000));
    await go('check');
    await action('begin');
    await page.locator('#helped').check();
    await enter('jeg');
    await action('pass');
    await click('Pia');
    await enter('Jeg er Jon.');
    await wait('Private check complete');
    await go('progress');
    await fits();
    await screenshot('progress');
    await go('settings');
    const observations = (await exportFile()).study.observations.hello;
    assert.equal(observations[0].length, 4);
    assert.ok(observations[7].every(answer => answer.correct && !answer.helped));
    assert.equal(observations[30][0].helped, true);
    assert.equal(observations[30][1].skipped, true);
  });
}

async function extraExercises() {
  await check('English learners practise two contrastive questions with specific error feedback', async () => {
    await go('go/ask');
    await click('Hvor bor du?');
    await action('next');
    await action('reveal');
    await action('next');
    await wait('Ask “Where do you live?” Fill the gap with a single verb.');
    await enter('gör');
    assert.match(await text(), /Leave out the English helper/);
    await go('go/time');
    await click('One hour');
    await action('next');
    await tiles('jeg har en time');
    await action('next');
    await enter('tid');
    await action('next');
    await action('pass');
    await wait('A friend asks exactly how long you can stay. Add the word for “hours”.');
    await enter('time');
    assert.match(await text(), /Add r for more than one/);
  });
}

async function listeningLab() {
  const snapshot = async () => { await go('settings'); return exportFile(); };
  const playing = () => page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
  const completed = () => page.waitForFunction(() =>
    document.querySelector('#audio').ended && document.querySelector('[data-do="stop"]').hidden, null, {timeout: 20000});
  const before = await snapshot();
  await context.setOffline(true);
  await page.setViewportSize({width: 350, height: 800});
  await check('a listening choice compares both real clips without awarding a scheduled word', async () => {
    await go('course');
    await by('link', 'Pronunciation').click();
    await wait('tid');
    await wait('time');
    const id = await page.locator('.player').getAttribute('data-audio');
    const correct = id === 'c_516cafb4bf' ? 'tid' : 'time';
    await click(correct);
    await wait('Play the word before checking.');
    await action('play');
    await playing();
    await click(correct);
    await wait('That fits.');
    assert.match(await text(), /Hold .*tea/);
    for (const word of ['tid', 'time']) {
      await click('Hear ' + word);
      await playing();
    }
    await fits();
    await screenshot('compare-audio');
    await action('next');
    await action('repeat');
    await wait('tid');
  });
  await check('the four café turns play offline and the transcript stays hidden until requested or answered', async () => {
    await go('course');
    await by('link', 'Hear a café order').click();
    await wait('Which drink needs milk?');
    assert.doesNotMatch(await text(), /Te med melk/);
    await action('play');
    await playing();
    await action('stop');
    assert.ok(await page.locator('#audio').evaluate(audio => audio.paused));
    await action('play');
    await wait('Line 4 of 4');
    await completed();
    assert.doesNotMatch(await text(), /Te med melk/);
    await click('The tea');
    await wait('That fits.');
    await wait('Te med melk, takk.');
    await wait('And you?');
    await action('next');
    await action('slow');
    await completed();
    await enter('te med melk takk');
    await wait('That fits.');
    await action('next');
    assert.doesNotMatch(await text(), /0 \/ 0/);
    await go('hear/hello');
    await action('hint');
    await wait('Hej og velkommen!');
    await action('hint');
    assert.doesNotMatch(await text(), /Hej og velkommen!/);
    await enter('Hej og velkommen.');
    await wait('You got there with help.');
    const after = await snapshot();
    assert.deepEqual(after.cards, before.cards);
    assert.deepEqual(after.study, before.study);
    assert.equal(Object.values(after.days).at(-1).guided, Object.values(before.days).at(-1).guided + 4);
  });
  await context.setOffline(false);
}

async function backupJourneys(fresh) {
  const load = async () => {
    await fresh({serviceWorkers: 'block'});
    await go('settings');
    await wait('Saved in this browser');
  };
  // Keep a real reader ahead of the write until the document unloads.
  const holdWrites = () => page.evaluate(() => new Promise((resolve, reject) => {
    const request = indexedDB.open('skandisk-practice');
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const store = request.result.transaction('progress').objectStore('progress');
      const end = performance.now() + 5000;
      const read = () => { if (performance.now() < end) store.get('held').onsuccess = read; };
      read();
      resolve();
    };
  }));
  await check('offline lesson completion survives a course switch and reload before saving finishes', async () => {
    await fresh({});
    await go('today');
    await wait('Ready offline');
    await page.close();
    await context.setOffline(true);
    page = await context.newPage();
    monitor(page);
    await go('go/hello');
    await click('Liv');
    await action('next');
    await tiles('jeg er liv');
    await action('next');
    await action('pass');
    await enter('jeg');
    await action('next');
    await enter('Hej! Jeg heter Ada.');
    await action('next');
    await wait('Saved in this browser');
    await holdWrites();
    await enter('Jeg heter Mia');
    await action('next');
    await wait('Session complete');
    await go('settings');
    await page.locator('#lang').selectOption('sv');
    await wait('Sparar…');
    await page.reload();
    await wait('Sparat i den här webbläsaren');
    await page.goto(origin + '/practice/#progress');
    await wait('Uppgifter att repetera');
    const progress = await text();
    assert.match(progress, /Uppgifter att repetera\s+3\b/i);
    assert.match(progress, /Skrivövning\s+2\s+2\s+0/i);
    await page.goto(origin + '/practice/#course');
    assert.match(await page.locator('a[href="#go/hello"] small').innerText(), /Genomfört/);
  });
  await check('a pending private check keeps its recorded day after the clock moves back across midnight', async () => {
    await fresh({timezoneId: 'UTC'});
    await go('progress');
    await wait('Ready offline');
    await context.setOffline(true);
    // Playwright's clock also hides the navigation timing entry used to recognize reloads.
    const setNow = time => { Date.now = () => time; };
    await page.evaluate(setNow, Date.parse('2026-03-27T23:50:00Z'));
    await page.getByText('Set up private checks', {exact: true}).click();
    await action('enable');
    await action('begin');
    await page.evaluate(setNow, Date.parse('2026-03-28T00:05:00Z'));
    await enter('jeg');
    await action('pass');
    await wait('Saved in this browser');
    const corrected = Date.parse('2026-03-27T23:55:00Z');
    await page.evaluate(setNow, corrected);
    await page.addInitScript(setNow, corrected);
    await holdWrites();
    await click('Ina');
    await wait('Saving…');
    await page.reload();
    await wait('Saved in this browser');
    await go('progress');
    assert.match(await text(), /Reading\s+1\s+1\s+0/);
    await page.goto(origin + '/practice/#settings');
    await wait('Saved in this browser');
    const {days} = await exportFile();
    assert.deepEqual(days['2026-03-28'].read, {attempts: 1, correct: 1, helped: 0});
  });
  await check('immediate reload retains settings while the database write is still waiting', async () => {
    await load();
    await holdWrites();
    await page.locator('#lang').selectOption('sv');
    await page.locator('#spelling').selectOption('a_o');
    await page.locator('[name=sound]').uncheck();
    await page.locator('#reviews').selectOption('40');
    await wait('Sparar…');
    await page.reload();
    await wait('Sparat i den här webbläsaren');
    await page.goto(origin + '/practice/#settings');
    assert.equal(await page.locator('#lang').inputValue(), 'sv');
    assert.equal(await page.locator('#spelling').inputValue(), 'a_o');
    assert.equal(await page.locator('[name=sound]').isChecked(), false);
    assert.equal(await page.locator('#reviews').inputValue(), '40');
  });
  await check('a committed write with a late callback does not discard the next settings change', async () => {
    await load();
    await page.evaluate(() => {
      // Let IndexedDB commit, but keep the app waiting for the notification.
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function(value, key) {
        const request = put.call(this, value, key);
        if (key === 'current') {
          IDBObjectStore.prototype.put = put;
          this.transaction.oncomplete = () => { window.committed = true; };
        }
        return request;
      };
    });
    await page.locator('[name=sound]').uncheck();
    await page.waitForFunction(() => window.committed);
    await page.locator('#reviews').selectOption('40');
    await page.locator('#spelling').selectOption('a_o');
    await wait('Saving…');
    await page.reload();
    await wait('Saved in this browser');
    assert.equal(await page.locator('[name=sound]').isChecked(), false);
    assert.equal(await page.locator('#reviews').inputValue(), '40');
    assert.equal(await page.locator('#spelling').inputValue(), 'a_o');
  });
  await check('a failed language load leaves the pending settings available for Reload', async () => {
    await load();
    await holdWrites();
    await page.locator('[name=sound]').uncheck();
    await page.route('**/practice/locales/route.en.mjs', route => route.abort(), {times: 1});
    await page.reload();
    await by('link', 'Reload').click();
    await wait('Saved in this browser');
    assert.equal(await page.locator('[name=sound]').isChecked(), false);
  });
  await check('leaving Settings for Words keeps a pending preference through reload', async () => {
    await load();
    await holdWrites();
    await page.locator('[name=sound]').uncheck();
    await page.locator('nav a[href="#words"]').click();
    await page.locator('#filters').waitFor();
    await wait('Saving…');
    await page.reload();
    await wait('Saved in this browser');
    await page.locator('nav a[href="#settings"]').click();
    assert.equal(await page.locator('[name=sound]').isChecked(), false);
  });
  await check('an interrupted settings change cannot overwrite a newer tab on reload', async () => {
    await load();
    await page.locator('#reviews').selectOption('40');
    await wait('Saved in this browser');
    // Exactly one new revision, like the delayed callback above, but from another tab.
    const newer = await context.newPage();
    monitor(newer);
    await newer.goto(origin + '/practice/?lang=sv#settings');
    await newer.getByText('Sparat i den här webbläsaren', {exact: true}).waitFor();
    await newer.close();
    await holdWrites();
    await page.locator('[name=sound]').uncheck();
    await page.locator('#reviews').selectOption('20');
    await wait('Saving…');
    await page.route('**/practice/locales/route.sv.mjs', route => route.abort(), {times: 1});
    await page.reload();
    await by('link', 'Ladda om').click();
    await wait('Sparat i den här webbläsaren');
    assert.equal(await page.locator('[name=sound]').isChecked(), true);
    assert.equal(await page.locator('#reviews').inputValue(), '40');
  });
  await check('a failed optional undo read preserves current progress while importing guide history', async () => {
    await load();
    await page.locator('#reviews').selectOption('40');
    await wait('Saved in this browser');
    await page.addInitScript(() => {
      localStorage.setItem('uscan-historical-v1-learning-v1', JSON.stringify({completed: ['first-words']}));
      const get = IDBObjectStore.prototype.get;
      IDBObjectStore.prototype.get = function(key) {
        if (key === 'before-restore') throw new Error('test failure reading undo copy');
        return get.call(this, key);
      };
    });
    await page.reload();
    await wait('Saved in this browser');
    assert.equal(await page.locator('#reviews').inputValue(), '40');
    await page.reload();
    const saved = await exportFile();
    assert.equal(saved.prefs.reviews, 40);
    assert.deepEqual(saved.history, ['first-words']);
  });
  await check('failed replacement and retry preserve the unsaved live version and freeze controls until commit', async () => {
    await load();
    await page.setViewportSize({width: 375, height: 700});
    const backup = await exportFile();
    backup.prefs.fresh = 3;
    backup.prefs.lang = 'sv';
    const failWrite = () => page.evaluate(() => {
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function(value, key) {
        const request = put.call(this, value, key);
        if (key === 'current') {
          IDBObjectStore.prototype.put = put;
          this.transaction.abort();
        }
        return request;
      };
    });
    const prepare = async () => {
      await page.locator('#backup').setInputFiles({
        name: 'practice.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(backup)),
      });
      await wait('Check the backup');
    };
    await failWrite();
    await page.locator('#fresh').selectOption('10');
    await by('button', 'Try saving again').waitFor();
    await prepare();
    await failWrite();
    const result = await page.locator('#restore').elementHandle();
    const restore = page.locator('#preview [data-do=restore]');
    await restore.focus();
    assert.ok(await page.evaluate(() => scrollY > 0));
    await restore.press('Enter');
    await wait('Could not restore the backup. Your current progress is unchanged.');
    assert.ok(await result.evaluate(node => {
      const {top, bottom} = node.getBoundingClientRect();
      return node.isConnected && node.getAttribute('role') === 'status' &&
        top >= 0 && bottom <= innerHeight && document.activeElement.dataset.do === 'restore';
    }));
    if (output) await page.screenshot({path: path.join(output, 'restore-failure.png')});
    assert.equal(await page.locator('#fresh').inputValue(), '10');
    assert.ok(await page.locator('#previous').isHidden());
    const requests = '**/locales/lessons/skandisk-v2/sv.json';
    const release = Promise.withResolvers();
    await page.route(requests, async route => { await release.promise; await route.continue(); }, {times: 1});
    await Promise.all([page.waitForRequest(requests), action('restore')]);
    assert.ok(await page.locator('#fresh').evaluate(input => !!input.closest('[inert]') || input.disabled));
    release.resolve();
    await page.locator('#previous').waitFor();
    assert.equal(await page.locator('#fresh').inputValue(), '3');
    await page.reload();
    const download = page.waitForEvent('download');
    await action('backup');
    const previous = JSON.parse(await fs.readFile(await (await download).path(), 'utf8'));
    assert.equal(previous.prefs.fresh, 10);
    assert.equal(previous.prefs.lang, 'en');
    assert.deepEqual(await exportFile(), backup);
  });
  await check('a replacement excludes concurrent ordinary writes and stale writers from other tabs', async () => {
    await load();
    const result = await page.evaluate(async () => {
      const {storage} = await import('./progress.mjs');
      const catalog = {languages: ['en'], lessons: [], aliases: {}, entries: new Map(), scenes: {}};
      const handle = await storage(catalog), stale = await storage(catalog);
      const version = fresh => ({...handle.progress, prefs: {...handle.progress.prefs, fresh}});
      const pending = [handle.save(version(10)), handle.save(version(3), true), handle.save(version(20))];
      const attempts = await Promise.allSettled(pending);
      attempts.push(...await Promise.allSettled([stale.save(version(5), true), stale.save(version(0))]));
      const next = await storage(catalog);
      return [attempts.map(item => item.status), next.progress.prefs.fresh, (await next.previous()).prefs.fresh];
    });
    assert.deepEqual(result, [['fulfilled', 'fulfilled', 'rejected', 'rejected', 'rejected'], 3, 10]);
  });
}

async function pausedTopic(fresh) {
  const danishPrompt = 'Klokken er tolv. Dine danske kolleger går til frokost. Skriv navnet på det måltid I skal spise.';
  async function pauseBreakfast() {
    await fresh({serviceWorkers: 'block'});
    await page.goto(origin + '/practice/?lang=da#go/morning');
    await click('Morgenmaden');
    await action('next');
    await wait(danishPrompt);
    await page.locator('.exercise a[href="#today"]').click();
    await page.locator('nav a[href="#settings"]').click();
    await wait('Gemt i denne browser');
    const saved = await exportFile();
    assert.equal(saved.goals.morning.resume, 'extra');
    assert.ok(saved.cards['read/morning']);
    return saved;
  }
  async function resumeBreakfast() {
    await page.locator('nav a[href="#today"]').click();
    await page.locator('.hero a[href="#go/morning"]').click();
    await page.locator('#answer').waitFor();
  }
  await check('a locale link from a Danish-only extra keeps all the English core tasks', async () => {
    await pauseBreakfast();
    await page.goto(origin + '/practice/?lang=en#settings');
    await wait('Saved in this browser');
    await resumeBreakfast();
    assert.equal(await page.locator('main h1').innerText(), 'How many meals do the first two speakers refer to?');
    await click('One. Both mean breakfast.');
    await action('next');
    await tiles('vi spiser morgenmad');
    await action('next');
    await listen('morgenmad');
    await action('next');
    await enter('frukost');
    await wait('That fits.');
  });
  await check('a shared extra cannot skip earlier tasks in Bokmål, and restoring Danish keeps its own position', async () => {
    const before = await pauseBreakfast();
    await page.locator('#lang').selectOption('nb');
    await wait('Lagret i denne nettleseren');
    const after = await exportFile();
    await resumeBreakfast();
    assert.equal(await page.locator('main h1').innerText(), 'Snakker de om samme måltid i de to første replikkene?');
    const expected = structuredClone(before);
    expected.prefs.lang = 'nb';
    expected.goals.morning.resume = 'read';
    assert.deepEqual(after, expected);
    await click('Ja, begge mener frokost');
    await action('next');
    for (const word of ['vi', 'spiser', 'morgenmad']) await click(word);
    await click('Sjekk svaret');
    await action('next');
    await action('play');
    await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
    await enter('morgenmad');
    await wait('Det stemmer!');
    await action('next');
    await wait('Dere tar en kopp te til lunsj midt på dagen. Fyll inn navnet på måltidet på Skandisk.');
    await page.locator('nav a[href="#settings"]').click();
    await page.locator('#backup').setInputFiles({
      name: 'practice.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(before)),
    });
    await action('restore');
    await wait('Sikkerhedskopien er gendannet.');
    assert.deepEqual(await exportFile(), before);
    await page.locator('#spelling').selectOption('a_o');
    await wait('Gemt i denne browser');
    await page.reload();
    await resumeBreakfast();
    await wait(danishPrompt);
  });
  await check('Bokmål numbers uses the sound setting at resume, even after a muted course switch', async () => {
    for (const [atSwitch, atResume] of [[false, true], [false, false], [true, false], [true, true]]) {
      await fresh({serviceWorkers: 'block'});
      await page.goto(origin + '/practice/?lang=sv#go/numbers');
      await click('Nio');
      await action('next');
      await page.locator('#tiles').waitFor();
      await page.locator('nav a[href="#settings"]').click();
      const sound = page.locator('[name=sound]');
      await sound.setChecked(atSwitch);
      await page.locator('#lang').selectOption('nb');
      await wait('Lagret i denne nettleseren');
      await sound.setChecked(atResume);
      await wait('Lagret i denne nettleseren');
      await page.reload();
      await page.locator('nav a[href="#today"]').click();
      await page.locator('.hero a[href="#go/numbers"]').click();
      await page.locator('#answer').waitFor();
      assert.equal(await page.locator('.meter').innerText(), atResume ? 'Trinn 1 av 7' : 'Trinn 1 av 6');
      assert.equal(await page.locator('#answer .player').count(), Number(atResume));
      if (atResume) {
        await action('play');
        await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
        await enter('nio');
        await wait('Det stemmer!');
        await action('next');
      }
      await wait('Hvor mange er det i gruppen som svarer?');
    }
  });
  await check('a spelling-only change preserves both the Swedish extra and the later tiles', async () => {
    await fresh({serviceWorkers: 'block'});
    await page.goto(origin + '/practice/?lang=sv#go/ask');
    await click('I morgon.');
    await action('next');
    await enter('når');
    await action('next');
    const prompt = 'Liv svarar med namnet på en stad. Fyll i frågeordet för svenska «var».';
    await wait(prompt);
    await page.locator('nav a[href="#settings"]').click();
    await page.locator('#spelling').selectOption('a_o');
    await page.locator('nav a[href="#today"]').click();
    await page.locator('.hero a[href="#go/ask"]').click();
    await wait(prompt);
    await enter('hvor');
    await action('next');
    await wait('Fråga en person «Var bor du?»');
    await page.locator('#tiles').waitFor();
  });
  await check('a Swedish writing success keeps the paused tiles, then respects disabled sound', async () => {
    await fresh({serviceWorkers: 'block'});
    await page.goto(origin + '/practice/?lang=sv#go/note');
    await click('Nästa dag');
    await action('next');
    await enter('kommer');
    await action('next');
    await page.locator('#tiles').waitFor();
    const prompt = await page.locator('main h1').innerText();
    await page.locator('.exercise a[href="#today"]').click();
    await page.locator('.hero a[href="#go/note"]').click();
    await wait(prompt);
    await page.reload();
    await page.locator('#tiles').waitFor();
    const sentence = await page.locator('.sentence').elementHandle();
    assert.equal(await sentence.getAttribute('aria-live'), 'polite');
    assert.equal(await sentence.getAttribute('aria-atomic'), 'true');
    await page.locator('.tokens').getByRole('button', {name: 'i', exact: true}).press('Enter');
    assert.equal(await sentence.innerText(), 'i');
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Enter');
    assert.equal(await sentence.innerText(), '');
    assert.ok(await sentence.evaluate(node => node.isConnected));
    for (const word of ['i', 'morgen', 'kommer', 'jeg']) {
      await page.locator('.tokens').getByRole('button', {name: word, exact: true}).press('Enter');
    }
    assert.ok(await sentence.evaluate(node => node.isConnected));
    await page.keyboard.press('Enter');
    await action('next');
    await page.locator('#answer .player').waitFor();
    await page.locator('nav a[href="#settings"]').click();
    await page.locator('[name=sound]').uncheck();
    await page.locator('nav a[href="#today"]').click();
    await page.locator('.hero a[href="#go/note"]').click();
    await page.locator('textarea#response').waitFor();
  });
}

async function delayedLanguage(fresh) {
  const hold = async lang => {
    const url = '**/locales/lessons/skandisk-v2/' + lang + '.json';
    const release = Promise.withResolvers();
    await page.route(url, async route => { await release.promise; await route.continue(); }, {times: 1});
    await Promise.all([page.waitForRequest(url), page.locator('#lang').selectOption(lang)]);
    return async () => {
      const response = page.waitForResponse(url);
      release.resolve();
      await (await response).finished();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    };
  };
  await check('a slow instruction language and spelling persist together, and later choices win', async () => {
    await fresh({serviceWorkers: 'block'});
    await go('settings');
    const swedish = await hold('sv');
    await page.locator('#spelling').selectOption('a_o');
    await swedish();
    await wait('Sparat i den här webbläsaren');
    await page.goto(origin + '/practice/#settings');
    assert.equal(await page.locator('#lang').inputValue(), 'sv');
    assert.equal(await page.locator('#spelling').inputValue(), 'a_o');
    const danish = await hold('da');
    await page.locator('#lang').selectOption('en');
    await wait('Saved in this browser');
    await danish();
    assert.equal((await exportFile()).prefs.lang, 'en');
    const norwegian = await hold('nb');
    await page.locator('nav a[href="#words"]').click();
    await page.locator('#filters').waitFor();
    await norwegian();
    assert.equal(await page.locator('html').getAttribute('lang'), 'en');
  });
  await check('pending language data cannot overwrite the language in a restored backup', async () => {
    await fresh({serviceWorkers: 'block'});
    await go('settings');
    const backup = await exportFile();
    backup.prefs.fresh = 3;
    const swedish = await hold('sv');
    await page.locator('#backup').setInputFiles({
      name: 'practice.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(backup)),
    });
    await action('restore');
    await wait('Backup restored.');
    await swedish();
    assert.deepEqual(await exportFile(), backup);
  });
}

// Exercise the compiled language modules at real entry points. The English
// journeys above use independently specified answers. Here we also verify
// every registered route against the questions and keys its author supplied.
async function languageJourneys() {
  const {pathToFileURL} = require('node:url');
  const courseModule = file => import(pathToFileURL(path.join(site, 'practice', file + '.mjs')));
  const {languages, makeCatalog, routeSteps, sceneTask, spelling, htmlLang, wordTask, teachingText} = await courseModule('course');
  const {newProgress, probeGoals} = await courseModule('schedule');
  const read = async file => JSON.parse(await fs.readFile(path.join(site, file)));
  const {combine} = await courseModule('locale');
  const labels = await read('locales/catalog.json');
  const data = makeCatalog(await read('data/v2-dictionary.json'), await read('practice/data/evidence.json'),
    (await read('lessons-v2.json')).lessons);

  const {readings} = await courseModule('readings');

  async function exchange(lang, ui, sk, phone, prior) {
    await visit('course');
    await by('link', ui.readReply).click();
    await wait(ui.readLead);
    await fits();
    const ids = Object.keys(readings);
    const id = ids[(Object.keys(languages).indexOf(lang) + Number(phone)) % ids.length];
    const story = readings[id], copy = story[lang];
    const local = text => lang === 'project' ? sk(text) : text;
    assert.equal(await page.locator('.topics a[href^="#read/"]').count(), ids.length);
    await page.locator('a[href="#read/' + id + '"]').click();
    const thread = async () => {
      const lines = await page.locator('.thread p').allTextContents();
      assert.deepEqual(lines, story.paragraphs.map(sk));
    };
    for (const [i, question] of copy.questions.entries()) {
      await wait(local(question.prompt));
      await thread();
      assert.ok(!(await text()).includes(sk(story.model)));
      if (!i) {
        await action('hint');
        await wait(local(question.cue));
        if (lang === 'en' || lang === 'project') {
          const skip = page.locator('#skip');
          assert.equal(await skip.evaluate(el => getComputedStyle(el).pointerEvents), 'none');
          await screenshot('read-' + id + (phone ? '-phone' : '-desktop') + (lang === 'en' ? '' : '-' + lang));
          await skip.focus();
          assert.equal(await skip.evaluate(el => getComputedStyle(el).clipPath), 'none');
          await skip.press('Enter');
          assert.equal(await page.evaluate(() => document.activeElement.tagName), 'H1');
        }
      }
      await click(local(question.options[i === 0 ? 1 : 0]));
      await wait(local(question.why));
      await thread();
      assert.ok(!(await text()).includes(sk(story.model)));
      await action('next');
    }
    await wait(local(copy.reply));
    await thread();
    const draft = 'Private-' + lang + ' <test> &\n2';
    await enter(draft);
    await wait(ui.selfNote);
    await wait(sk(story.model));
    await thread();
    for (const criterion of copy.criteria) await wait(local(criterion));
    await fits();
    await action('revise');
    await page.locator('#response').waitFor();
    assert.equal(await page.locator('#response').inputValue(), draft);
    assert.deepEqual(await page.locator('.rubric li').allTextContents(), copy.criteria.map(local));
    assert.ok(!(await text()).includes(sk(story.model)));
    await enter(draft + '!');
    await action('next');
    await wait(ui.readDone);
    assert.doesNotMatch(await text(), /Private-|0 \/ 0/);
    await visit('settings');
    const after = await exportFile();
    assert.deepEqual(after.cards, prior.cards);
    assert.deepEqual(after.study, prior.study);
    assert.ok(!JSON.stringify(after).includes('Private-'));
  }

  async function visit(name) {
    await page.evaluate(hash => { location.hash = hash; }, name);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  }
  async function fresh(options) {
    await context.close();
    context = await browser.newContext({reducedMotion: 'reduce', acceptDownloads: true, ...options});
    page = await context.newPage();
    monitor(page);
  }

  await backupJourneys(fresh);
  await pausedTopic(fresh);
  await delayedLanguage(fresh);
  if (languages.sv) await check('the historical guide retains Swedish, completed lessons, learned words and quiz history', async () => {
    await fresh({});
    const records = {
      'uscan-ui-locale-v1': 'sv',
      'uscan-historical-v1-learning-v1': JSON.stringify({
        completed: ['first-words', 'spelling'],
        learned: ['pronoun.1sg.subject:jeg', 'pronoun.2sg.subject:du'],
        quizAnswers: {'first-words': 0, spelling: 1},
      }),
    };
    await page.addInitScript(records => {
      if (!sessionStorage.getItem('seeded')) {
        for (const [k,v] of Object.entries(records)) localStorage.setItem(k, v);
        sessionStorage.setItem('seeded', '1');
      }
    }, records);
    await page.goto(origin + '/practice/#settings');
    const {ui} = await courseModule('locales/ui.sv');
    await wait(ui.settingsTitle);
    const saved = await exportFile();
    assert.deepEqual(saved.history, ['first-words', 'spelling']);
    assert.deepEqual(saved.cards, {});
    await page.locator('#lang').selectOption('en');
    await wait('Saved in this browser');
    await page.goto(origin + '/practice/#go/hello');
    await wait('Who speaks first?');
    assert.match(await text(), /already seen/);
    await click('Liv');
    await action('next');
    await action('pass');
    await enter('jeg');
    await wait('Saved in this browser');
    assert.deepEqual(await page.evaluate(records =>
      Object.fromEntries(Object.keys(records).map(k => [k, localStorage.getItem(k)])), records), records);
  });

  for (const lang of Object.keys(languages)) {
    const {ui} = await courseModule('locales/ui.' + lang);
    const locale = combine(lang, await courseModule('locales/route.' + lang), ui, labels, data.lessons,
      lang === 'en' ? null : await read('locales/lessons/skandisk-v2/' + lang + '.json'));
    for (const width of [375, 1200]) {
      const mode = width === 375 ? 'a_o' : 'ae_oe';
      const sk = value => spelling(value, mode);
      const example = value => teachingText(value, lang, mode);
      const phone = width === 375;
      await check(lang + ' · three goals, language-specific correction, perception, reading and offline recovery at ' + width + 'px', async () => {
        await fresh({viewport: {width, height: 850}, hasTouch: phone});
        await page.goto(origin + '/?lang=' + lang + '&ortho=' + mode);
        const entry = page.locator('nav [data-locale-href="./practice/"][href*="ortho=' + mode + '"]');
        await page.waitForFunction(lang => document.documentElement.lang === lang, htmlLang(lang));
        await entry.click();
        await wait(ui.offlineReady);
        const title = () => page.locator('main h1').innerText();
        assert.equal(await title(), example(locale.course[locale.order[0]].title));
        assert.equal(await page.locator('html').getAttribute('lang'), htmlLang(lang));
        assert.ok((await page.locator('meta[name=description]').getAttribute('content')).startsWith(ui.title));
        assert.equal(await page.locator('nav').getAttribute('aria-label'), ui.navigation);
        assert.equal(await page.locator('#skip').textContent(), ui.skip);
        for (const status of ['#save-state', '#offline']) assert.equal(await page.locator(status).getAttribute('role'), 'status');
        assert.equal(new URL(page.url()).searchParams.get('ortho'), mode);
        await fits();
        if (phone) {
          const wrapped = await page.locator('nav a').evaluateAll(nodes => nodes.filter(node => {
            const range = document.createRange();
            range.selectNodeContents(node.lastChild);
            return range.getClientRects().length > 1;
          }).map(node => node.textContent));
          assert.deepEqual(wrapped, []);
        }
        await screenshot(lang + '-welcome-' + width);
        const start = by('link', ui.start);
        if (phone) await start.tap(); else await start.press('Enter');
        await page.locator('#answer').waitFor();
        const p = newProgress();
        for (const id of [...probeGoals, 'ask']) {
          if (!page.url().endsWith('#go/' + id)) await visit('go/' + id);
          const steps = routeSteps(p, id, locale);
          if (id === 'ask') assert.ok(steps.includes('extra'));
          for (const step of steps) {
            const task = sceneTask(data, locale, id, step);
            assert.equal(await title(), example(task.question), lang + ' ' + id + ' ' + step);
            const wrongQuestion = lang === 'sv' && id === 'ask' && step === 'transfer';
            if (task.kind === 'choice') {
              const choice = task.targetOptions ? sk(task.answers[0]) : task.answers[0];
              if (['en', 'da', 'nb'].includes(lang) && id === 'ask') {
                assert.equal(await by('button', choice).locator('span').getAttribute('lang'), 'x-skandisk');
              }
              await click(choice);
            } else if (task.kind === 'build') {
              for (const word of task.tokens) await page.locator('.tokens').getByRole('button', {name: sk(word), exact: true}).first().click();
              await click(ui.check);
            } else if (task.kind === 'self') {
              await enter('Private-' + lang);
            } else if (wrongQuestion) {
              await enter('När kommer ni?');
              await wait('Du frågar var de bor. Börja med hvor och sätt bor före ni.');
              assert.doesNotMatch(await text(), /Spara kommer ni/);
            } else if (step === 'extra' && id === 'ask') {
              const [wrong, feedback] = Object.entries(task.errors)[0];
              await enter(sk(wrong));
              await wait(example(feedback));
              assert.equal(await title(), ui.again);
              await fits();
              await screenshot(lang + '-correction-' + width);
            } else {
              if (task.audio) {
                assert.equal(await page.locator('.player').getAttribute('data-audio'), task.audio.id);
                await action('play');
                await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
              }
              await enter(sk(task.answers[0]));
            }
            if (step === 'self') {
              await wait(ui.model);
              assert.ok((await text()).includes(ui.selfNote));
            } else if (!wrongQuestion && (step !== 'extra' || id !== 'ask')) await wait(ui.correct);
            assert.equal(await page.evaluate(() => document.activeElement.tagName), 'H1');
            await action('next');
          }
          await wait(ui.stepDone);
        }
        await visit('course');
        await fits();
        await by('link', ui.pronunciation).click();
        await wait(example(locale.soundPairs[0].prompt));
        const clip = await page.locator('.player').getAttribute('data-audio');
        assert.ok(locale.soundPairs[0].ids.includes(clip));
        await action('play');
        await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
        await click(sk(data.entries.get(clip).f));
        await wait(example(locale.soundPairs[0].tip));
        await fits();
        if (lang === 'project') {
          await visit('go/home');
          await wait(sk('Hvor mange bøker har den som svarer?'));
          await click('2');
          await action('next');
          await enter('et');
          await action('next');
          await action('reveal');
          await action('next');
          await wait(sk('Jeg ser to bøker. Jeg vil lese ___.'));
          await enter('boken');
          await wait(sk('Boken er bare en. Du vil lese begge, så skriv bøkerne.'));
          assert.ok((await text()).includes(sk('Bøkerne er de to du ser.')));
          await visit('go/sound');
          await action('play');
          await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
          await enter('køre');
          assert.ok((await text()).includes(sk('Køre') + ' /ˈkjøː.rə/'));
        }
        if (lang === 'nb') {
          for (const [id, expected] of [['c_417e17843b', /svensk lytter.*landsby/],
            ['c_d5ff0da277', /dansk lytter.*tallet 9/], ['c_7c17e00d2e', /På bokmål sier du «å lese»/]]) {
            await visit('word/' + id);
            const messages = await page.locator('.notice').allInnerTexts();
            assert.match(messages.join(' '), expected);
            assert.equal(messages.length, new Set(messages).size);
          }
        }
        const directions = ['read', 'listen', 'write', 'form'];
        const word = [...data.entries.values()].find(e => directions.every(s => wordTask(data, locale, e, s)));
        assert.ok(word);
        for (const skill of directions) {
          await visit('word/' + word.id);
          const href = '#train/' + word.id + '/' + skill;
          await page.locator('a[href="' + href + '"]').click();
          await page.locator('form#answer').waitFor();
          const prompt = await title();
          const candidates = Array.from({length: 20}, (_, turn) => wordTask(data, locale, word, skill, turn));
          const task = candidates.find(item => example(item.question) === prompt);
          assert.ok(task, prompt);
          assert.doesNotMatch(await text(), /undefined|\[object Object\]/);
          if (task.audio) {
            assert.equal(await page.locator('.player').getAttribute('data-audio'), word.id);
            await action('play');
            await page.waitForFunction(() => document.querySelector('#audio').currentTime > .04);
          }
          if (task.kind === 'choice') await click(sk(task.answers[0]));
          else {
            const head = skill === 'form' && await page.locator('.passage').innerText();
            const match = head ? candidates.find(item => example(item.question) === prompt && sk(item.passage[0]) === head) : task;
            assert.ok(match, head);
            await enter(match.native ? match.answers[0] : sk(match.answers[0]));
          }
          await wait(ui.rightHelp);
          await fits();
        }
        await visit('settings');
        assert.equal(await title(), ui.settingsTitle);
        assert.equal(await page.locator('#lang').inputValue(), lang);
        await fits();
        const prior = await exportFile();
        assert.ok(prior.cards['write/ask/extra/' + lang]);
        for (const skill of ['read', 'listen', 'write']) {
          const result = prior.cards[skill + '/' + word.id];
          assert.equal(result.streak, 0);
          assert.equal(result.helped, 1);
        }
        assert.equal(prior.cards['form/' + word.id], undefined);
        assert.ok(!JSON.stringify(prior).includes('Private-'));
        const other = Object.keys(languages).find(code => code !== lang);
        if (other) {
          await page.locator('#lang').selectOption(other);
          await wait((await courseModule('locales/ui.' + other)).ui.settingsTitle);
          await page.locator('#lang').selectOption(lang);
          await wait(ui.settingsTitle);
          assert.equal(await page.locator('#spelling').inputValue(), mode);
          assert.deepEqual((await exportFile()).cards, prior.cards);
        }
        await wait(ui.saved);
        await context.setOffline(true);
        await page.reload();
        await wait(ui.settingsTitle);
        await wait(ui.offlineReady);
        await exchange(lang, ui, sk, phone, prior);
        await visit('hear/cafe');
        await action('hint');
        await wait(example(locale.course.cafe.lines[1]));
        await click(lang === 'project' ? sk(locale.course.cafe.read[1]) : locale.course.cafe.read[1]);
        await wait(ui.rightHelp);
        await visit('progress');
        await fits();
        if (phone) {
          await page.setViewportSize({width: 320, height: 800});
          await page.locator('details:has(#exposure) summary').click();
          await optionsFit('#exposure');
        }
        await visit('words');
        for (const edge of phone ? [320, 511, 574, 651] : [1440]) {
          await page.setViewportSize({width: edge, height: 850});
          await optionsFit('#filters select');
        }
        await page.setViewportSize({width, height: 850});
        if (lang === 'project') {
          const focus = page.locator('#focus');
          assert.equal(await focus.locator('option[value=risk]').count(), 0);
          await focus.selectOption({label: ui.glossed});
          const count = Object.keys(locale.vocabulary).length;
          assert.equal(await page.locator('#search-status').textContent(), ui.match.replace('{count}', count));
          await fits();
          const otherWord = [...data.entries.values()].find(e => !locale.vocabulary[e.id]
            && wordTask(data, locale, e, 'form'));
          await page.locator('#search').fill(otherWord.id);
          assert.equal(await page.locator('#search-status').textContent(), ui.none);
          await focus.selectOption('any');
          await page.locator('.entry').click();
          await wait(ui.manual);
          for (const direction of directions) {
            const links = await page.locator('a[href="#train/' + otherWord.id + '/' + direction + '"]').count();
            assert.equal(links, Number(['form', 'listen'].includes(direction)));
          }
          await visit('words');
        }
        await page.locator('#search').fill('qzxqzzx');
        assert.equal(await page.locator('#search-status').textContent(), ui.none);
        await fits();
        for (const name of ['course', 'today', 'settings']) {
          await visit(name);
          assert.doesNotMatch(await text(), /undefined|\[object Object\]/);
          if (phone && name === 'course') await page.addStyleTag({content: ':root {font-size:200%}'});
          await fits();
        }
        if (phone) {
          await page.locator('[name=sound]').uncheck();
          await visit('placement');
          await wait(ui.noAudioPlace);
          await action('begin');
          for (const goal of probeGoals) {
            const review = sceneTask(data, locale, goal, 'review');
            await click(review.targetOptions ? sk(review.answers[0]) : review.answers[0]);
            await action('next');
            await enter(sk(sceneTask(data, locale, goal, 'challenge').answers[0]));
            await action('next');
          }
          await wait(ui.placeResult);
          await visit('settings');
          const silent = await exportFile();
          assert.deepEqual(silent.placement, probeGoals.flatMap(() => ['correct', 'skipped', 'correct']));
          assert.ok(probeGoals.every(goal => !silent.goals[goal].advanced));
          await page.locator('[name=sound]').check();
        }
        await visit('go/news');
        await action('reveal');
        const panel = page.locator('details.grammar');
        await panel.locator('summary').click();
        assert.ok((await panel.innerText()).includes(example('gøres')));
        assert.doesNotMatch(await panel.innerText(), /gjøres/);
        await context.setOffline(false);
        await panel.locator('a').click();
        await page.locator('.rule-list').waitFor();
        assert.match(await page.locator('.rule-list').innerText(), /gøres/);
        assert.doesNotMatch(await page.locator('.rule-list').innerText(), /gjøres/);
      });
    }
    await check(lang + ' · localized data-load failure and storage warning', async () => {
      await fresh({serviceWorkers: 'block'});
      const path = origin + '/practice/?lang=' + lang;
      await page.route('**/practice/data/evidence.json', route => route.abort());
      await page.goto(path);
      await wait(ui.failure);
      assert.equal(await page.locator('html').getAttribute('lang'), htmlLang(lang));
      await page.unroute('**/practice/data/evidence.json');
      await page.addInitScript(() => { indexedDB.open = () => { throw new Error('test'); }; });
      await by('link', ui.reload).click();
      await wait(ui.transient);
      await page.locator('#storage [data-do=export]').waitFor();
    });
  }
}
