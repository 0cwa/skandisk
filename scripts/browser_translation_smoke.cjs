#!/usr/bin/env node
'use strict';

// Real browser acceptance checks for an already packaged development site.
// SITE_DIR=work/translation-site QA_OUTPUT=work/translation-browser \
// PLAYWRIGHT_MODULE=/absolute/path/node_modules/playwright node scripts/browser_translation_smoke.cjs
// Requires Playwright 1.57.0 and its Chromium binary; installs nothing itself.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const http = require('node:http');
const path = require('node:path');
const crypto = require('node:crypto');

const siteDir = path.resolve(process.env.SITE_DIR || 'work/translation-site');
const outputDir = path.resolve(process.env.QA_OUTPUT || 'work/translation-browser');
const reportPath = path.join(outputDir, 'report.json');
const playwrightModule = process.env.PLAYWRIGHT_MODULE || 'playwright';
const viewports = [{width: 375, height: 900}, {width: 1280, height: 1000}];
const report = {
  schema: 'uscan_translation_browser_smoke_v1',
  passed: false, started_at: new Date().toISOString(), completed_at: null,
  git_commit: process.env.GITHUB_SHA || null, node_version: process.version,
  playwright_version: null, browser_version: null, input_hashes: {}, checks: [],
  screenshots: [], errors: [], page_errors: [], external_requests: [],
};
let server;
let browser;
let origin;
let catalog;
let currentPage;

function sha256(bytes) { return crypto.createHash('sha256').update(bytes).digest('hex'); }
function errorText(error) { return error?.stack || String(error); }

async function check(viewport, name, action) {
  const start = Date.now();
  const result = {viewport, name, passed: false, duration_ms: null};
  report.checks.push(result);
  try {
    const details = await action();
    if (details !== undefined) result.details = details;
    result.passed = true;
  }
  catch (error) { result.error = errorText(error); throw error; }
  finally { result.duration_ms = Date.now() - start; }
}

function deferred() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return {promise, resolve};
}

async function waitDeferred(value) {
  let timer;
  try {
    return await Promise.race([value.promise, new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error('Expected request was not intercepted')), 15000);
    })]);
  } finally { clearTimeout(timer); }
}

async function startServer() {
  const actualRoot = await fs.realpath(siteDir);
  const mime = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
    '.txt': 'text/plain; charset=utf-8', '.md': 'text/plain; charset=utf-8',
    '.tsv': 'text/tab-separated-values; charset=utf-8', '.wav': 'audio/wav', '.mp3': 'audio/mpeg',
    '.svg': 'image/svg+xml', '.wasm': 'application/wasm'};
  server = http.createServer(async (request, response) => {
    if (!['GET', 'HEAD'].includes(request.method)) { response.writeHead(405); response.end(); return; }
    try {
      const url = new URL(request.url, 'http://127.0.0.1');
      const pathname = decodeURIComponent(url.pathname);
      if (pathname === '/favicon.ico') { response.writeHead(204); response.end(); return; }
      const target = path.resolve(actualRoot, '.' + (pathname === '/' ? '/index.html' : pathname));
      if (target !== actualRoot && !target.startsWith(actualRoot + path.sep)) throw new Error('Outside site');
      const real = await fs.realpath(target);
      if (!real.startsWith(actualRoot + path.sep)) throw new Error('Outside site');
      const stat = await fs.stat(real);
      if (!stat.isFile()) throw new Error('Not a file');
      response.writeHead(200, {'Content-Type': mime[path.extname(real)] || 'application/octet-stream',
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'});
      response.end(request.method === 'HEAD' ? undefined : await fs.readFile(real));
    } catch {
      response.writeHead(404, {'Content-Type': 'text/plain; charset=utf-8'});
      response.end('Not found');
    }
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  origin = 'http://127.0.0.1:' + server.address().port;
}

async function newContext(viewport) {
  const context = await browser.newContext({viewport, locale: 'en-US', reducedMotion: 'reduce',
    serviceWorkers: 'block'});
  const observed = {requests: [], resourceErrors: [], pageErrors: [], external: []};
  context.on('request', request => {
    const row = {method: request.method(), url: request.url(), body: request.postData()};
    observed.requests.push(row);
    const requestOrigin = new URL(request.url()).origin;
    if (requestOrigin !== origin) {
      observed.external.push(row);
      report.external_requests.push({viewport: viewport.width, ...row});
    }
  });
  context.on('page', page => {
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(20000);
    page.on('pageerror', error => {
      const row = {viewport: viewport.width, error: errorText(error)};
      observed.pageErrors.push(row);
      report.page_errors.push(row);
    });
    page.on('response', response => {
      if (response.status() >= 400) observed.resourceErrors.push({url: response.url(), status: response.status()});
    });
  });
  // Fail the report and prevent transmission if a regression introduces an
  // external service. Input is fixture text, never user data.
  await context.route('**/*', route => {
    if (new URL(route.request().url()).origin !== origin) return route.abort('blockedbyclient');
    return route.continue();
  });
  return {context, observed};
}

async function ready(page) {
  await page.waitForFunction(() => {
    const button = document.querySelector('#translate-submit');
    return button && !button.disabled;
  });
}

async function submit(page, sourceLanguage, input, expected, status, keyboard = false, mode = 'lexical') {
  await page.locator('#translation-mode').selectOption(mode);
  await page.locator('#source-language').selectOption(sourceLanguage);
  await page.locator('#source-text').fill(input);
  if (keyboard) {
    await page.locator('#source-text').focus();
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement.id), 'translate-submit');
    await page.keyboard.press('Enter');
  } else await page.locator('#translate-submit').click();
  await page.waitForFunction(expectedState => document.querySelector('#translation-status').dataset.state === expectedState, status);
  assert.equal(await page.locator('#translation-output').getAttribute('data-mode'), mode === 'controlled' ? 'controlled_draft' : 'lexical_draft');
  assert.equal(await page.locator('#translation-output').textContent(), expected);
  assert.equal(await page.locator('#source-text').inputValue(), input);
}

async function noOverflow(page) {
  const dimensions = await page.evaluate(() => ({width: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth, body: document.body.scrollWidth}));
  assert.ok(dimensions.scroll <= dimensions.width + 1 && dimensions.body <= dimensions.width + 1,
    'Horizontal overflow: ' + JSON.stringify(dimensions));
}

async function screenshot(page, name) {
  const filename = name + '.png';
  await page.screenshot({path: path.join(outputDir, filename), fullPage: true});
  report.screenshots.push(filename);
}

async function testMainViewport(viewport) {
  const {context, observed} = await newContext(viewport);
  const page = await context.newPage();
  currentPage = page;
  try {
    await page.goto(origin + '/translation.html?lang=en&mode=qa#translation-main', {waitUntil: 'domcontentloaded'});
    await ready(page);
    await check(viewport.width, 'english_word_lookup_and_match_table', async () => {
      assert.equal(await page.locator('#translation-mode').inputValue(), 'lexical');
      await page.waitForFunction(() => !document.querySelector('#source-language option[value="en"]').disabled);
      await page.locator('#source-language').selectOption('en');
      assert.equal(await page.locator('#translation-mode option[value="controlled"]').isDisabled(), true);
      await page.locator('#source-text').fill('bread, car, breakfast');
      await page.locator('#translate-submit').click();
      assert.equal(await page.locator('#translation-output').textContent(), 'brød, bil, morgenmad');
      const matchRows = await page.locator('#word-match-rows tr').evaluateAll(rows =>
        rows.map(row => Array.from(row.cells).map(cell => cell.textContent)));
      assert.equal(matchRows.length, 3);
      assert.deepEqual(matchRows.map(r => [r[0], r[1], r[5]]), [
        ['bread', 'brød', 'bread'],
        ['car', 'bil', 'car'],
        ['breakfast', 'morgenmad', 'breakfast'],
      ]);
      await page.locator('#source-text').fill('you');
      await page.locator('#translate-submit').click();
      assert.equal(await page.locator('#translation-output').textContent(), 'you');
      assert.ok(await page.locator('#word-match-rows tr').count() > 1);
      await page.locator('#source-language').selectOption('sv');
      assert.equal(await page.locator('#translation-mode option[value="controlled"]').isDisabled(), false);
      assert.equal(await page.locator('#word-matches').isHidden(), true);
      await noOverflow(page);
    });
    await check(viewport.width, 'live_rules_and_opt_in_hosted_model_share_the_input', async () => {
      const betaAssetRequests = () => observed.requests.filter(row =>
        /\/(?:data\/translation-beta-model(?:\.json|\/)|bergamot\/)/.test(new URL(row.url).pathname));
      assert.equal(await page.locator('#beta-enable').isChecked(), false);
      assert.equal(betaAssetRequests().length, 0);
      await page.locator('#translation-mode').selectOption('controlled');
      await page.locator('#source-text').fill('Hon somnar medan tåget skakar.');
      await page.waitForFunction(() => document.querySelector('#translation-output')?.textContent === 'Hon somnar medan tåget skakar.'
        && document.querySelector('#translation-status')?.dataset.state === 'unsupported');
      await page.waitForTimeout(350);
      assert.equal(betaAssetRequests().length, 0, 'model/WASM must not download before opt-in');
      assert.equal(await page.locator('#beta-result').isHidden(), true);
      assert.equal(await page.locator('#beta-candidate').isHidden(), true);
      assert.equal(await page.locator('#beta-candidate').getAttribute('open'), null);
      assert.match(await page.locator('#beta-status').textContent(), /off/i);

      await page.locator('#beta-enable').check();
      await page.locator('#beta-candidate').waitFor({state: 'visible'});
      assert.ok(betaAssetRequests().length > 0, 'opt-in must load local pilot assets');
      assert.equal(observed.external.length, 0);
      assert.equal(await page.locator('#translation-output').textContent(), 'Hon somnar medan tåget skakar.');
      assert.equal(await page.locator('#beta-output').textContent(), 'Hon somnar medan tåget skakar.');
      assert.equal(await page.locator('#beta-candidate').getAttribute('open'), null, 'pilot candidate must stay collapsed by default');
      assert.equal(await page.locator('#beta-candidate-text').isVisible(), false);
      await page.locator('#beta-candidate summary').click();
      await page.locator('#beta-candidate-text').waitFor({state: 'visible'});
      assert.ok((await page.locator('#beta-candidate-text').textContent()).trim());
      await page.locator('#clear-input').click();
      assert.equal(await page.locator('#beta-result').isHidden(), true);
      assert.equal(await page.locator('#beta-candidate').isHidden(), true);
      await page.locator('#beta-enable').uncheck();
      assert.equal(await page.locator('#beta-enable').isChecked(), false);
      await noOverflow(page);
    });
    await check(viewport.width, 'five_locales_accessible_selection_and_input_preservation', async () => {
      const input = 'sova köpa qzxwprivacyfixture';
      await page.locator('#source-language').selectOption('da');
      await page.locator('#source-text').fill(input);
      assert.deepEqual(await page.locator('[data-locale-selector] option').evaluateAll(options => options.map(option => option.value)),
        ['en', 'sv', 'da', 'nb', 'project']);
      for (const locale of ['en', 'sv', 'da', 'nb', 'project']) {
        await page.locator('[data-locale-selector]').selectOption(locale);
        assert.equal(await page.locator('html').getAttribute('lang'), locale === 'project' ? 'x-skandisk' : locale);
        assert.equal(await page.locator('#source-text').inputValue(), input);
        assert.equal(await page.locator('#source-text').getAttribute('lang'), 'da');
        assert.equal(await page.locator('#source-language').inputValue(), 'da');
        const url = new URL(page.url());
        assert.equal(url.searchParams.get('lang'), locale);
        assert.equal(url.searchParams.get('mode'), 'qa');
        assert.equal(url.hash, '#translation-main');
        const sourceMessages = catalog.locales[locale].messages;
        const label = (sourceMessages['locale.label'] || catalog.locales.en.messages['locale.label']).text;
        assert.equal(await page.getByRole('combobox', {name: label, exact: true}).count(), 1);
        const coverage = await page.evaluate(async () => (await window.UscanLocalization.ready()).coverage());
        assert.equal(coverage.available, Object.keys(sourceMessages).length);
        assert.equal(coverage.total, Object.keys(catalog.locales.en.messages).length);
        assert.equal(coverage.fallback, 0);
        assert.equal(coverage.fullSiteContent, false);
        assert.equal(await page.locator('[data-localization-status]').isVisible(), false);
        if (locale === 'project') {
          assert.equal(await page.locator('[data-i18n="page.heading"]').getAttribute('lang'), 'x-skandisk');
        }
      }
      await page.goto(origin + '/translation.html?lang=nn&mode=qa#translation-main', {waitUntil: 'domcontentloaded'});
      await ready(page);
      assert.equal(await page.locator('html').getAttribute('lang'), 'en');
      assert.equal(await page.locator('[data-locale-selector]').inputValue(), 'en');
      assert.equal(await page.locator('[data-locale-warning]').isVisible(), true);
    });
    await check(viewport.width, 'canonical_sv_da_nb_examples_and_keyboard_submit', async () => {
      await page.locator('[data-locale-selector]').selectOption('en');
      // Expected forms are independently stated language decisions, not values
      // computed by the runtime under test.
      await submit(page, 'sv', 'sova köpa', 'sove købe', 'draft', true);
      assert.equal(await page.locator('#translation-output .translation-span-mapped').count(), 2);
      assert.equal(await page.locator('#translation-output .translation-span-mapped[lang="x-skandisk"]').count(), 2);
      await submit(page, 'da', 'sover i dag', 'sover i dag', 'draft');
      assert.equal(await page.locator('#translation-output .translation-span-mapped').count(), 2);
      await submit(page, 'nb', 'sover i dag', 'sover i dag', 'draft');
      assert.equal(await page.locator('#translation-output .translation-span-mapped').count(), 2);
      assert.ok(await page.locator('#evidence-list .candidate-list li').count() >= 2);
      await submit(page, 'nb', 'dere', 'dere', 'ambiguous');
      assert.equal(await page.locator('#translation-output .translation-span-ambiguous').count(), 1);
      assert.deepEqual([...new Set(await page.locator('#evidence-list .candidate-list h3').allTextContents())].sort(), ['jer', 'ni']);
    });
    await check(viewport.width, 'controlled_present_and_past_negation_questions', async () => {
      const cases = [
        ['sv', 'Jag sover.', 'Jeg sover.'],
        ['sv', 'Jag sover inte.', 'Jeg sover ikke.'],
        ['sv', 'Sover jag?', 'Sover jeg?'],
        ['sv', 'Jag sov.', 'Jeg sov.'],
        ['sv', 'Jag sov inte.', 'Jeg sov ikke.'],
        ['sv', 'Sov jag inte?', 'Sov jeg ikke?'],
        ['da', 'Jeg sover.', 'Jeg sover.'],
        ['da', 'Jeg sover ikke.', 'Jeg sover ikke.'],
        ['da', 'Sover jeg?', 'Sover jeg?'],
        ['da', 'Jeg sov.', 'Jeg sov.'],
        ['da', 'Jeg sov ikke.', 'Jeg sov ikke.'],
        ['da', 'Sov jeg ikke?', 'Sov jeg ikke?'],
        ['nb', 'Jeg sover.', 'Jeg sover.'],
        ['nb', 'Jeg sover ikke.', 'Jeg sover ikke.'],
        ['nb', 'Sover jeg?', 'Sover jeg?'],
        ['da', 'I dag sover jeg ikke.', 'I dag sover jeg ikke.'],
        ['da', 'I går sov jeg ikke.', 'I går sov jeg ikke.'],
        ['da', 'I dag sov jeg.', 'I dag sov jeg.'],
        ['nb', 'I dag sover jeg ikke.', 'I dag sover jeg ikke.'],
        ['nb', 'I går sov jeg ikke.', 'I går sov jeg ikke.'],
      ];
      for (const [language, input, expected] of cases) {
        await submit(page, language, input, expected, 'draft', false, 'controlled');
        assert.equal(await page.locator('#evidence-list > [data-sentence-status="draft"]').count(), 1);
        assert.equal(await page.locator('#translation-output .translation-span-mapped').count(), 1);
        assert.ok(await page.locator('#evidence-list .context-decision').count() >= 2);
      }
      return {development_fixtures: cases.map(([language, input, expected]) => ({language, input, expected}))};
    });
    await check(viewport.width, 'controlled_contrastive_inputs_abstain_whole_sentence', async () => {
      // A source-bound finite lexical form is not itself a licensed clause frame.
      await submit(page, 'nb', 'Han kjører.', 'Han kører.', 'draft');
      await submit(page, 'nb', 'Jeg gjør.', 'Jeg gjør.', 'ambiguous');
      const cases = [
        ['sv', 'Jag sova.'], ['da', 'Jeg sove.'], ['nb', 'Jeg sove.'],
        ['sv', 'Jag inte sover.'], ['da', 'Jeg ikke sover.'], ['nb', 'Jeg ikke sover.'],
        ['sv', 'Jag qzxwunknown.'], ['da', 'Jeg qzxwunknown.'], ['nb', 'Jeg qzxwunknown.'],
        ['da', 'I dag jeg sover.'], ['nb', 'I dag jeg sover.'],
        ['sv', 'Jag sover och jag sover.'],
        ['sv', 'Jag inte sov.'], ['da', 'Jeg ikke sov.'],
        ['sv', 'Sov!'], ['da', 'Sov!'],
        ['sv', 'Er sover.'],
      ];
      for (const [language, input] of cases) {
        await submit(page, language, input, input, 'unsupported', false, 'controlled');
        assert.equal(await page.locator('#evidence-list > [data-sentence-status="abstained"]').count(), 1);
        assert.equal(await page.locator('#translation-output .translation-span-mapped').count(), 0);
        assert.ok(await page.locator('#evidence-list [data-reason-code]').count() >= 1);
        assert.equal(await page.locator('#translation-output .translation-span-unknown').getAttribute('lang'), language);
      }
      return {development_fixtures: cases.map(([language, input]) => ({language, input, expected: input}))};
    });
    await check(viewport.width, 'controlled_context_choices_and_mixed_sentence_boundaries', async () => {
      await submit(page, 'nb', 'Dere sover ikke.', 'Ni sover ikke.', 'draft', false, 'controlled');
      const subject = page.locator('#evidence-list .context-decision[data-slot="subject"]');
      assert.deepEqual([...new Set(await subject.locator('.candidate-list h3').allTextContents())].sort(), ['jer', 'ni']);
      assert.equal((await subject.locator('[data-selected="true"] h3').textContent()).toLowerCase(), 'ni');
      const input = 'Jag sov inte.\n  Jag sova.';
      const expected = 'Jeg sov ikke.\n  Jag sova.';
      await submit(page, 'sv', input, expected, 'partial', true, 'controlled');
      assert.deepEqual(await page.locator('#evidence-list > li').evaluateAll(rows => rows.map(row => row.dataset.sentenceStatus)), ['draft', 'abstained']);
      assert.equal(await page.locator('#translation-output .translation-span-unknown').textContent(), 'Jag sova.');
      assert.equal(await page.locator('#translation-output .translation-span-unknown').getAttribute('lang'), 'sv');
      assert.equal(await page.locator('#lexical-suggestions').getAttribute('hidden'), null);
      assert.ok((await page.locator('#lexical-suggestions-output').textContent()).includes('Jag sove.'));
      await page.locator('#translation-mode').selectOption('lexical');
      assert.equal(await page.locator('#source-text').inputValue(), input);
      await page.locator('#translation-output[data-mode="lexical_draft"]').waitFor();
      await page.locator('[data-locale-selector]').selectOption('project');
      assert.equal(await page.locator('#source-text').inputValue(), input);
      await submit(page, 'sv', input, expected, 'partial', false, 'controlled');
      assert.equal(await page.locator('#translation-summary').getAttribute('lang'), 'x-skandisk');
      assert.equal(await page.locator('#evidence-list [data-reason-code]').first().getAttribute('lang'), 'x-skandisk');
      await page.locator('[data-locale-selector]').selectOption('en');
    });
    await check(viewport.width, 'unknown_text_is_preserved_and_flagged', async () => {
      await submit(page, 'sv', 'qzxwunknown', 'qzxwunknown', 'unsupported');
      assert.equal(await page.locator('#translation-output .translation-span-unknown').count(), 1);
      assert.equal(await page.locator('#translation-output .translation-span-unknown').getAttribute('lang'), 'sv');
      assert.equal(await page.locator('#evidence-list > li').count(), 1);
      await page.locator('#source-text').fill('sova');
      await page.waitForFunction(() => document.querySelector('#translation-output').textContent === 'sove');
      assert.equal(await page.locator('#copy-output').isEnabled(), true);
    });
    await check(viewport.width, 'literal_markup_does_not_execute_or_create_dom', async () => {
      const payload = '<img src=x onerror="window.__translationXss=1">\n<script>window.__translationXss=2</script>';
      await submit(page, 'sv', payload, payload, 'unsupported');
      assert.equal(await page.locator('#translation-output img, #translation-output script, #evidence-list img, #evidence-list script').count(), 0);
      assert.equal(await page.evaluate(() => window.__translationXss), undefined);
      await submit(page, 'sv', payload, payload, 'unsupported', false, 'controlled');
      assert.equal(await page.locator('.translation-output img, .translation-output script, #evidence-list img, #evidence-list script').count(), 0);
      assert.equal(await page.evaluate(() => window.__translationXss), undefined);
      await noOverflow(page);
    });
    await check(viewport.width, 'input_is_not_persisted_or_transmitted', async () => {
      const secret = 'qzxwprivacyfixture';
      await submit(page, 'sv', secret, secret, 'unsupported');
      const storage = await page.evaluate(async () => ({
        local: Object.fromEntries(Object.keys(localStorage).map(key => [key, localStorage.getItem(key)])),
        session: Object.fromEntries(Object.keys(sessionStorage).map(key => [key, sessionStorage.getItem(key)])),
        databases: typeof indexedDB.databases === 'function' ? await indexedDB.databases() : [],
      }));
      const stored = JSON.stringify(storage);
      assert.ok(!stored.includes(secret));
      assert.ok(!stored.includes('__translationXss'));
      assert.equal(Object.keys(storage.session).length, 0);
      assert.equal(storage.databases.length, 0);
      assert.ok(Object.keys(storage.local).every(key => key === 'uscan-ui-locale-v1'));
      assert.ok(observed.requests.every(request => request.method === 'GET' && !request.body));
      assert.ok(!JSON.stringify(observed.requests).includes(secret));
      assert.equal(observed.external.length, 0);
    });
    await check(viewport.width, 'mobile_and_desktop_layout_and_screenshot', async () => {
      await page.locator('[data-locale-selector]').selectOption('sv');
      await submit(page, 'sv', 'sova köpa qzxwunknown', 'sove købe qzxwunknown', 'partial');
      await noOverflow(page);
      await screenshot(page, 'translation-' + viewport.width);
      await submit(page, 'sv', 'Jag sov inte.\n  Jag sova.', 'Jeg sov ikke.\n  Jag sova.', 'partial', false, 'controlled');
      await noOverflow(page);
      await screenshot(page, 'controlled-translation-' + viewport.width);
    });
    await check(viewport.width, 'skandisk_study_card_and_translation_destination', async () => {
      await page.goto(origin + '/translation.html?lang=en', {waitUntil: 'domcontentloaded'});
      await ready(page);
      assert.equal(await page.locator('.translation-input-panel .translation-target').textContent(), 'Into: Skandisk');
      assert.equal(await page.locator('#target-language').textContent(), 'Into: Skandisk');
      await submit(page, 'sv', 'sova', 'sove', 'draft');
      assert.equal(await page.locator('#translation-output [lang="x-skandisk"]').textContent(), 'sove');

      if (viewport.width === 375) await page.setViewportSize({...viewport, width: 320});
      await page.goto(origin + '/index.html?lang=en#start', {waitUntil: 'domcontentloaded'});
      const studyWord = page.locator('.study-card .word[lang="x-skandisk"]');
      await studyWord.waitFor({state: 'visible'});
      const studyLink = page.locator('.study-card a');
      for (const locale of ['en', 'sv', 'da', 'nb', 'project']) {
        await page.locator('[data-locale-selector]').selectOption(locale);
        await page.waitForFunction(expected => document.querySelector('.study-card a span')?.textContent === expected,
          catalog.locales[locale].messages['learner.home.sampleLesson'].text);
        assert.equal(await studyWord.textContent(), 'ni');
        assert.equal(await studyLink.getAttribute('href'), '#learn/first-words');
        await noOverflow(page);
      }
      await studyLink.press('Enter');
      const example = page.locator('.lesson-main .example-form[lang="x-skandisk"]')
        .filter({hasText: 'Ni er Anna og Lars.'});
      await example.waitFor({state: 'visible'});
      assert.equal(await example.textContent(), 'Ni er Anna og Lars.');
      await page.setViewportSize(viewport);
    });
    await check(viewport.width, 'selected_sove_source_forms', async () => {
      await page.goto(origin + '/index.html?lang=en#words', {waitUntil: 'domcontentloaded'});
      const search = page.locator('#word-search');
      await search.fill('usl02_core_sleep');
      await page.locator('[data-word="usl02_core_sleep"]').click();
      const dialog = page.locator('#word-dialog');
      assert.equal(await dialog.locator('#word-title[lang="x-skandisk"]').textContent(), 'sove');
      await dialog.locator('.entry-evidence > summary').click();
      const comparison = dialog.locator('.source-form-comparison');
      await comparison.locator('summary').click();
      assert.deepEqual(await comparison.locator('dd').evaluateAll(forms =>
        forms.map(form => [form.lang, form.textContent])), [['da', 'sove'], ['nb', 'sove'], ['sv', 'sova']]);
      assert.deepEqual(await comparison.locator('dd mark').allTextContents(), ['a']);
      await page.evaluate(async () => (await window.UscanLocalization.ready()).setLocale('sv'));
      await page.waitForFunction(expected => document.querySelector('.source-form-comparison summary')?.textContent === expected,
        catalog.locales.sv.messages['learner.words.compareSourceForms'].text);
      assert.equal(await comparison.evaluate(details => details.open), true);
      assert.equal(await dialog.locator('.entry-evidence').evaluate(details => details.open), true);
      await noOverflow(page);
      await page.locator('#close-word').click();
      await search.fill('pronoun.2pl.subject:ni');
      await page.locator('[data-word="pronoun.2pl.subject:ni"]').click();
      assert.equal(await dialog.locator('#word-title[lang="x-skandisk"]').textContent(), 'ni');
      assert.equal(await comparison.count(), 0);
    });
    await check(viewport.width, 'verbs_lesson_opens_sove_details_and_restores_focus_after_locale_change', async () => {
      await page.goto(origin + '/index.html?lang=en#learn/verbs-time', {waitUntil: 'domcontentloaded'});
      const action = page.locator('[data-open-word="usl02_core_sleep"]');
      await action.waitFor({state: 'visible'});
      assert.equal(await action.textContent(), catalog.locales.en.messages['learner.words.openVerbExample'].text);
      await action.press('Enter');
      const dialog = page.locator('#word-dialog');
      await dialog.waitFor({state: 'visible'});
      assert.equal(await dialog.locator('#word-title[lang="x-skandisk"]').textContent(), 'sove');
      const detail = await dialog.locator('#word-content').textContent();
      for (const form of ['sove', 'sover', 'sov']) assert.ok(detail.includes(form), `missing source or Skandisk form ${form}`);
      await page.evaluate(async () => (await window.UscanLocalization.ready()).setLocale('sv'));
      await page.waitForFunction(expected => document.querySelector('[data-open-word]')?.textContent.trim() === expected,
        catalog.locales.sv.messages['learner.words.openVerbExample'].text);
      await page.locator('#close-word').click();
      await page.waitForFunction(() => document.activeElement?.dataset.openWord === 'usl02_core_sleep');
    });
    await check(viewport.width, 'real_bror_comparison_is_available_in_word_detail', async () => {
      await page.goto(origin + '/index.html?lang=en#words', {waitUntil: 'domcontentloaded'});
      await page.locator('#word-search').fill('usc11_589733b980b64cdb87725ad9');
      await page.locator('[data-word="usc11_589733b980b64cdb87725ad9"]').click();
      const dialog = page.locator('#word-dialog');
      assert.equal(await dialog.locator('#word-title[lang="x-skandisk"]').textContent(), 'bror');
      await dialog.locator('.entry-evidence > summary').click();
      const comparison = dialog.locator('.source-form-comparison');
      assert.equal(await comparison.count(), 1);
      await comparison.locator('summary').click();
      assert.deepEqual(await comparison.locator('dd').evaluateAll(forms =>
        forms.map(form => [form.lang, form.textContent])), [['da', 'bror'], ['nb', 'bror'], ['sv', 'bror']]);
      assert.ok(await comparison.locator('dd').evaluateAll(forms => forms.every(form => form.dataset.witnessIds?.startsWith('translation_'))));
    });
    await check(viewport.width, 'learner_routes_use_the_selected_language', async () => {
      await page.goto(origin + '/index.html?lang=sv&mode=qa#words', {waitUntil: 'domcontentloaded'});
      await page.locator('#word-search').waitFor({state: 'visible'});
      await page.waitForFunction(() => document.querySelector('[data-locale-selector]').value === 'sv');
      assert.equal(await page.locator('main').getAttribute('lang'), 'en');
      assert.equal(await page.locator('#word-dialog').getAttribute('lang'), 'en');
      assert.ok((await page.locator('[data-legacy-fallback]').textContent()).trim());
      assert.equal(await page.locator('[data-localization-status]').isVisible(), false);
      const waitForText = (selector, text) => page.waitForFunction(
        ({selector, text}) => document.querySelector(selector)?.textContent.trim() === text, {selector, text});
      await waitForText('main h1', catalog.locales.sv.messages['learner.words.heading'].text);
      await page.locator('#word-search').fill('purchase');
      await page.locator('[data-locale-selector]').selectOption('da');
      await waitForText('main h1', catalog.locales.da.messages['learner.words.heading'].text);
      assert.equal(await page.locator('#word-search').inputValue(), 'purchase');
      assert.equal(await page.locator('#word-results tbody [lang="en"]').first().isVisible(), true);
      await page.locator('#word-results [data-word]').first().click();
      const entryTitle = await page.locator('#word-title').textContent();
      await page.locator('#word-dialog .entry-evidence summary').click();
      await page.evaluate(async () => (await window.UscanLocalization.ready()).setLocale('sv'));
      await waitForText('main h1', catalog.locales.sv.messages['learner.words.heading'].text);
      assert.equal(await page.locator('#word-dialog').isVisible(), true);
      assert.equal(await page.locator('#word-title').textContent(), entryTitle);
      assert.equal(await page.locator('#word-dialog .entry-evidence').evaluate(details => details.open), true);
      await page.locator('#close-word').click();
      await page.locator('[data-locale-selector]').selectOption('da');
      const url = new URL(page.url());
      assert.equal(url.hash, '#words');
      assert.equal(url.searchParams.get('lang'), 'da');
      assert.equal(url.searchParams.get('mode'), 'qa');
      const nav = page.locator('nav [data-locale-href="./translation.html"]');
      assert.equal(new URL(await nav.getAttribute('href')).searchParams.get('lang'), 'da');
      await noOverflow(page);
      await screenshot(page, 'localized-words-' + viewport.width);

      const expectPlayback = async audio => {
        const handle = await audio.elementHandle();
        await page.waitForFunction(element => element.currentTime > 0 && element.muted, handle, {timeout: 5000});
        await audio.evaluate(element => element.pause());
      };
      await page.locator('#word-search').fill('og');
      await page.locator('#word-results [data-word="coordination:og"]').click();
      const voiceComparison = page.locator('#word-dialog .word-voice-comparison');
      assert.deepEqual(await voiceComparison.locator('.word-voice-name').allTextContents(),
        ['swedish', 'danish', 'bokmal'].map(language => catalog.locales.da.messages['source.' + language].text));
      assert.ok((await page.locator('#word-dialog .ipa').textContent()).includes('/oːg/'));
      assert.ok(await voiceComparison.evaluate(node => node.scrollWidth <= node.clientWidth));
      for (const href of ['/media/word-voices/sv-', '/media/word-voices/da-', '/media/uscan-a1ab291893f5425db815.wav']) {
        const audio = voiceComparison.locator(`audio[src*="${href}"]`);
        await audio.evaluate(node => { node.muted = true; });
        await audio.locator('xpath=preceding-sibling::button').press('Enter');
        await expectPlayback(audio);
      }
      await page.locator('#close-word').click();
      await page.locator('#word-search').fill('vatn');
      await page.locator('#word-results [data-word="usl02_core_water"]').click();
      assert.equal(await page.locator('#word-dialog .word-voice-comparison').count(), 1);
      assert.equal(await page.locator('#word-dialog .bound-example audio').count(), 3);
      await page.locator('#close-word').click();
      const phraseIndex = JSON.parse(await fs.readFile(path.join(siteDir, 'data/phrase-voices.json'), 'utf8')).entries;
      const wordIndex = JSON.parse(await fs.readFile(path.join(siteDir, 'data/word-voices.json'), 'utf8')).entries;
      const voiceKeys = ['sv', 'da', 'no'];
      const sourcesFor = async (container) => container.locator('audio').evaluateAll(nodes =>
        nodes.map(node => '.' + new URL(node.src).pathname));
      const playVoice = async (audio) => {
        await audio.evaluate(node => { node.muted = true; });
        await audio.locator('xpath=preceding-sibling::button').press('Enter');
        await expectPlayback(audio);
      };
      const baseLesson = JSON.parse(await fs.readFile(path.join(siteDir, 'lessons-v2.json'), 'utf8')).lessons[0];
      await page.evaluate(id => { location.hash = 'learn/' + id; }, baseLesson.id);
      for (const locale of ['sv', 'da', 'nb']) {
        const localizedBundle = JSON.parse(await fs.readFile(path.join(siteDir, `locales/lessons/skandisk-v2/${locale}.json`), 'utf8'));
        const localized = localizedBundle.lessons[baseLesson.id];
        await page.locator('[data-locale-selector]').selectOption(locale);
        await waitForText('.lesson-main h1', localized.title);
        assert.deepEqual(await page.locator('.rule-list li').allTextContents(), localized.rules);
        assert.deepEqual(await page.locator('.lesson-main .example-form').allTextContents(), baseLesson.examples.map(example => example.form));
        const answer = page.locator('[data-answer="' + baseLesson.quiz.answer + '"]');
        if (locale === 'sv') await answer.click();
        assert.equal(await answer.evaluate(button => button.classList.contains('correct')), true);
        assert.ok((await page.locator('.quiz-feedback').textContent()).endsWith(localized.quiz.explanation));
      }
      await page.evaluate(() => { location.hash = 'learn/questions-negation'; });
      await page.locator('.lesson-main h1').waitFor({state: 'visible'});

      await noOverflow(page);
      await page.locator('[data-locale-selector]').selectOption('da');
      for (const [route, key] of [['pronunciation', 'sounds'], ['downloads', 'downloads'], ['about', 'about']]) {
        await page.evaluate(route => { location.hash = route; }, route);
        await waitForText('main h1', catalog.locales.da.messages['learner.' + key + '.heading'].text);
        if (route === 'pronunciation') {
          const comparisons = page.locator('section[aria-labelledby="native-references"]');
          assert.equal(await comparisons.locator('h2').textContent(), catalog.locales.da.messages['learner.sounds.native'].text);
          assert.equal(await comparisons.locator(':scope > p').textContent(), catalog.locales.da.messages['learner.sounds.nativeDetails'].text);
          await comparisons.locator('summary').click();
          const table = comparisons.getByRole('table');
          assert.deepEqual(await table.getByRole('columnheader').allTextContents(), [
            catalog.locales.da.messages['source.swedish'].text,
            catalog.locales.da.messages['source.danish'].text,
            catalog.locales.da.messages['source.bokmal'].text,
          ]);
          const rows = await table.locator('tbody tr').evaluateAll(rows => rows.map(row =>
            [...row.cells].map(cell => cell.querySelector('strong')?.textContent ?? null)));
          assert.deepEqual(rows, [
            ['dygn', 'døgn', 'døgn'],
            ['få', 'få', 'få'],
            ['rak', null, 'rett'],
            [null, 'indgang', 'inngang'],
            ['gångbana', null, null],
            [null, 'gå', null],
          ]);
          assert.ok(await table.evaluate(node => node.scrollWidth <= node.parentElement.clientWidth));
          const widths = await table.getByRole('columnheader').evaluateAll(cells =>
            cells.map(cell => cell.getBoundingClientRect().width));
          assert.ok(Math.max(...widths) - Math.min(...widths) <= 1);
          await noOverflow(page);
          const references = comparisons.locator('audio');
          assert.equal(await references.count(), 12);
          const piper = comparisons.locator('audio[src$="-piper-v1.wav"]');
          assert.equal(await piper.count(), 12);
          const danish = comparisons.locator('audio[src*="-da-"][src$="-piper-v1.wav"]');
          assert.equal(await danish.count(), 4);
          const listen = table.getByRole('button', {name: 'Lyt til døgn · Dansk', exact: true});
          if (viewport.width === 375) await page.setViewportSize({...viewport, width: 320});
          await danish.first().evaluate(audio => { audio.muted = true; audio.playbackRate = 0.25; });
          await listen.press('Enter');
          const playing = table.getByRole('button', {name: 'Lyt til døgn · Dansk', exact: true, pressed: true});
          await playing.waitFor();
          assert.equal(await playing.evaluate(button => getComputedStyle(button, '::before').borderInlineStartWidth), '2px');
          await page.keyboard.press('Tab');
          const nextButton = table.locator('tbody tr').first().getByRole('button').nth(2);
          assert.ok(await nextButton.evaluate(button => button === document.activeElement
            && getComputedStyle(button).outlineStyle !== 'none'));
          await page.waitForFunction(audio => audio.ended, await danish.first().elementHandle(), {timeout: 5000});
          await table.getByRole('button', {name: 'Lyt til døgn · Dansk', exact: true, pressed: false}).waitFor();
          await noOverflow(page);
          await page.setViewportSize(viewport);
        }
        if (route === 'downloads') {
          await waitForText('#skandisk-import-notice span', catalog.locales.da.messages['learner.downloads.update'].text);
          await waitForText('#skandisk-import-notice a', catalog.locales.da.messages['learner.downloads.importGuide'].text);
        }
      }
      await page.locator('[data-locale-selector]').selectOption('sv');
      await page.evaluate(() => { location.hash = 'downloads'; });
      await waitForText('main h1', catalog.locales.sv.messages['learner.downloads.heading'].text);
      const v2Deck = page.locator('.v2-download-card a[href*="skandisk-v2.apkg"]');
      assert.equal(await v2Deck.count(), 1);
      const deckCards = page.locator('.legacy-decks .download-card').filter({has: page.locator('a[href$=".apkg"]')});
      assert.deepEqual(await deckCards.locator('h2').allTextContents(), [
        catalog.locales.sv.messages['learner.downloads.freshDeck'].text,
        catalog.locales.sv.messages['learner.downloads.upgradeDeck'].text,
        catalog.locales.sv.messages['learner.downloads.frequencyUpgradeDeck'].text,
      ]);
      assert.deepEqual(await deckCards.locator(':scope > p').allTextContents(), [
        catalog.locales.sv.messages['learner.downloads.freshDeckDetails'].text,
        catalog.locales.sv.messages['learner.downloads.upgradeDeckDetails'].text,
        catalog.locales.sv.messages['learner.downloads.frequencyUpgradeDeckDetails'].text,
      ]);
      await noOverflow(page);
      await page.evaluate(() => { location.hash = 'about'; });
      await waitForText('main h1', catalog.locales.sv.messages['learner.about.heading'].text);
      const pronunciationText = await page.locator('.prose').textContent();
      const ipaDescription = catalog.locales.sv.messages['learner.about.ipaDescription'].text;
      assert.equal(pronunciationText.split(ipaDescription).length - 1, 1);
      assert.ok(pronunciationText.includes(catalog.locales.sv.messages['learner.about.provisionalValidation'].text));
      const svBaseLesson = JSON.parse(await fs.readFile(path.join(siteDir, 'locales/lessons/skandisk-v2/sv.json'), 'utf8')).lessons[baseLesson.id];
      await page.evaluate(id => { location.hash = 'learn/' + id; }, baseLesson.id);
      await waitForText('.lesson-main h1', svBaseLesson.title);
      const sourceIntro = page.locator('.lesson-source > span[lang="sv"]').first();
      assert.equal(await sourceIntro.textContent(), catalog.locales.sv.messages['learner.lesson.v2Source'].text);
      assert.equal(await page.locator('.lesson-source-names').textContent(), baseLesson.source.join(', '));
      assert.equal(await page.locator('.lesson-source-names').getAttribute('lang'), 'en');
      assert.equal(await page.locator('.lesson-source').getAttribute('lang'), null);
      assert.equal(await page.locator('.lesson-source > span[lang="sv"]').count(), 2);
      await page.locator('[data-locale-selector]').selectOption('da');
      await page.locator('nav [data-locale-href="./translation.html"][href*="lang=da"]').waitFor();
      await nav.click();
      await ready(page);
      assert.equal(new URL(page.url()).pathname, '/translation.da.html');
      assert.equal(new URL(page.url()).searchParams.get('lang'), 'da');
      const back = page.locator('a[data-locale-href="./index.html"]').first();
      assert.equal(new URL(await back.getAttribute('href')).searchParams.get('lang'), 'da');
    });
    await check(viewport.width, 'share_urls_restore_locale_and_route_with_visible_community_links', async () => {
      const matrix = 'https://link.sable.moe/#/%23skandisk%3Aworldethicaldataforum.org';
      const signal = 'https://signal.group/#CjQKICGMGu_AxuyjhJ1YlZSdOzc7raB5SyDjhheX-iyTV3_jEhCnAlpN9yuAZUtppQwJyreT';
      for (const [locale, language] of [['en', 'en'], ['sv', 'sv'], ['da', 'da'], ['nb', 'nb'], ['project', 'x-skandisk']]) {
        const suffix = locale === 'en' ? '' : '.' + locale;
        await page.goto(origin + '/learn-first-words' + suffix + '.html');
        await page.locator('.lesson-main h1').waitFor();
        assert.equal(await page.locator('html').getAttribute('lang'), language);
        assert.equal(new URL(page.url()).hash, '#learn/first-words');
        for (const kind of ['learner', 'translator']) {
          const invite = page.locator('.site-header .matrix-link');
          await invite.waitFor();
          assert.equal(await invite.getAttribute('href'), matrix);
          assert.equal(await invite.getAttribute('aria-label'), catalog.locales[locale].messages['site.matrix'].text);
          await invite.focus();
          assert.equal(await invite.evaluate(element => element === document.activeElement), true);
          const signalInvite = page.locator('.site-header .signal-link');
          assert.equal(await signalInvite.getAttribute('href'), signal);
          assert.equal(await signalInvite.getAttribute('aria-label'), catalog.locales[locale].messages['site.signal'].text);
          assert.equal(await page.locator('.site-footer .signal-link').getAttribute('href'), signal);
          assert.equal(await page.locator('.site-footer .signal-link').textContent(), catalog.locales[locale].messages['site.signal'].text);
          for (const box of await page.locator('.site-header nav a, .site-header .header-actions a')
            .evaluateAll(links => links.map(link => link.getBoundingClientRect().toJSON()))) {
            assert.ok(box.left >= 0 && box.right <= viewport.width && box.height >= 44);
          }
          await noOverflow(page);
          if (kind === 'learner') {
            await page.locator('nav [data-locale-href="./translation.html"]').click();
            await ready(page);
            assert.equal(new URL(page.url()).pathname, '/translation' + suffix + '.html');
          }
        }
      }
    });
    await check(viewport.width, 'skandisk_reading_covers_public_routes_and_lessons', async () => {
      await page.goto(origin + '/index.html?lang=x-skandisk#start', {waitUntil: 'domcontentloaded'});
      const strings = catalog.locales.project.messages;
      const projectLessons = JSON.parse(await fs.readFile(path.join(siteDir, 'locales/lessons/skandisk-v2/project.json'), 'utf8')).lessons;
      const projectPron = JSON.parse(await fs.readFile(path.join(siteDir, 'locales/v2-pronunciation/project.json'), 'utf8'));
      const {audit} = JSON.parse(await fs.readFile(path.join(siteDir, 'downloads/v2/skandisk-v2-summary.json'), 'utf8'));
      const bannedEnglishUi = [
        'Browse v2 Dictionary', 'Translate (v2)', 'Skandisk v2 live across the site',
        'Letter set', 'How Skandisk v2 sounds', 'Word audio (Skandisk v2)',
        'Recommended · Spaced repetition', 'Download v2 .apkg', 'Legacy 0.4 preview',
        'Browse the 33 Skandisk v2 IPA sounds', 'Open v2 Dictionary',
        'New — Skandisk v2 Dictionary', 'Site file manifest', 'v2 entry details',
        'Skandisk v2 build & Round', 'This lesson is shown in English.',
        'Experimental browser pilot (opt-in)', 'Skandisk spelling',
        'Skandisk v2 Dictionary', 'Speaker notes for', 'False friends & conflict notes only',
        'Frequency band', 'Forms, pronunciation & inflections', 'False friends & speaker notes',
        'Source dictionaries', 'Download v2 Anki deck',
      ];
      const assertZeroEnglishLeaks = async contextLabel => {
        assert.equal(await page.locator('html').getAttribute('lang'), 'x-skandisk', `${contextLabel}: html lang`);
        assert.equal(await page.locator('[data-translation-fallback="true"]').count(), 0, `${contextLabel}: fallback elements`);
        const bodyText = await page.locator('body').innerText();
        for (const phrase of bannedEnglishUi) {
          assert.ok(!bodyText.includes(phrase), `${contextLabel}: untranslated English phrase leaked: ${phrase}`);
        }
      };
      const waitForText = (selector, text) => page.waitForFunction(
        ({selector, text}) => document.querySelector(selector)?.textContent.trim() === text, {selector, text});
      for (const [route, key] of [['start', 'home'], ['words', 'words'], ['pronunciation', 'sounds'],
        ['downloads', 'downloads'], ['about', 'about']]) {
        await page.evaluate(route => { location.hash = route; }, route);
        await waitForText('main h1 [lang="x-skandisk"]', strings['learner.' + key + '.heading'].text);
        if (route === 'pronunciation') {
          await page.waitForFunction(expected => document.querySelector('.sound-guide')?.textContent.includes(expected),
            projectPron.claim_boundary);
          assert.ok((await page.locator('.sound-guide').textContent()).includes(projectPron.rules['soft-k'].title));
        }
        if (route === 'downloads' || route === 'about') {
          const text = await page.locator('main').innerText();
          assert.ok(text.includes(`${audit.error_rows}/${audit.rows}`), route + ': current audit sample');
          assert.ok(text.includes('runde ' + audit.round), route + ': current audit round');
        }
        await assertZeroEnglishLeaks('index#' + route);
        await noOverflow(page);
      }
      const base = JSON.parse(await fs.readFile(path.join(siteDir, 'lessons-v2.json'), 'utf8')).lessons;
      for (const lesson of base) {
        const expected = projectLessons[lesson.id];
        await page.evaluate(id => { location.hash = 'learn/' + id; }, lesson.id);
        await waitForText('.lesson-main h1', expected.title);
        assert.equal(await page.locator('.lesson-main').getAttribute('lang'), 'x-skandisk');
        const rules = [...expected.rules];
        if (lesson.id === 'passive-wordbuilding') {
          // The pinned project lesson uses the Bokmål spelling in its first rule.
          // Independently expect v2 c_8066de0a9a's passive in this one example.
          assert.ok(rules[0].includes('(leses, køres, gjøres)'));
          rules[0] = rules[0].replace('(leses, køres, gjøres)', '(leses, køres, gøres)');
        }
        assert.deepEqual(await page.locator('.rule-list li').allTextContents(), rules);
        assert.deepEqual(await page.locator('.example-form').allTextContents(),
          lesson.examples.map(example => example.form));
        assert.deepEqual(await page.locator('.example-translation').allTextContents(),
          expected.examples.map(example => example.translation));
        assert.deepEqual(await page.locator('[data-answer]').allTextContents(), expected.quiz.options);
        const answer = page.locator('[data-answer="' + lesson.quiz.answer + '"]');
        await answer.click();
        assert.ok((await page.locator('.quiz-feedback').textContent()).endsWith(expected.quiz.explanation));
        await assertZeroEnglishLeaks('lesson/' + lesson.id);
      }
      await screenshot(page, 'skandisk-lesson-' + viewport.width);

      await page.locator('nav [data-locale-href="./dictionary.html"]').click();
      await page.locator('#v2-search').waitFor({state: 'visible'});
      assert.equal(new URL(page.url()).pathname, '/dictionary.project.html');
      assert.equal(new URL(page.url()).searchParams.get('lang'), 'project');
      await waitForText('main h1[lang="x-skandisk"]', strings['v2dict.heading'].text);
      await assertZeroEnglishLeaks('dictionary.project.html');
      await page.locator('#v2-search').fill('köre');
      await page.locator('[data-v2-word="c_f727516668"]').click();
      await page.locator('#v2-dialog').waitFor({state: 'visible'});
      const modalText = await page.locator('#v2-dialog-content').textContent();
      assert.ok(modalText.includes(strings['v2dict.modalFormsHeading'].text));
      assert.ok(modalText.includes(strings['v2dict.modalAudioHeading'].text));
      assert.ok(modalText.includes(strings['v2dict.modalSourcesHeading'].text));
      assert.ok(modalText.includes(strings['v2dict.englishReferenceBadge'].text));
      await assertZeroEnglishLeaks('dictionary.project.html#modal');
      await page.locator('#v2-close').click();

      await page.locator('#v2-search').fill('gift');
      await page.locator('[data-v2-word="c_25d5d5bcac"]').click();
      await page.locator('#v2-dialog').waitFor({state: 'visible'});
      const giftMeta = await page.locator('#v2-dialog-content .v2-conflict-meta').allTextContents();
      assert.ok(giftMeta.length >= 2);
      assert.ok(giftMeta.some(txt => txt.includes(strings['v2dict.conflictKind.english_false_friend'].text)
        && txt.includes(strings['v2dict.conflictSeverity.high'].text)));
      assert.ok(giftMeta.some(txt => txt.includes(strings['v2dict.conflictKind.internal_homograph'].text)
        && txt.includes(strings['v2dict.conflictSeverity.low'].text)));
      assert.equal(await page.locator('#v2-dialog-content .v2-conflict-meta[lang="en"]').count(), 0);
      assert.ok((await page.locator('#v2-dialog-content').textContent()).includes(strings['v2dict.englishReferenceNotesHint'].text));
      await page.locator('#v2-close').click();
      await noOverflow(page);

      await page.locator('nav [data-locale-href="./translation.html"]').click();
      await ready(page);
      assert.equal(new URL(page.url()).pathname, '/translation.project.html');
      assert.equal(new URL(page.url()).searchParams.get('lang'), 'project');
      await waitForText('main h1[lang="x-skandisk"]', strings['page.heading'].text);
      assert.equal(await page.locator('#beta-title').textContent(), strings['beta.title'].text);
      assert.equal(await page.locator('#beta-status').textContent(), strings['beta.statusOff'].text);
      await assertZeroEnglishLeaks('translation.project.html');
      await noOverflow(page);
    });
    await check(viewport.width, 'v2_dictionary_page_search_orthography_and_conflicts', async () => {
      await page.goto(origin + '/dictionary.html?lang=en', {waitUntil: 'domcontentloaded'});
      const search = page.locator('#v2-search');
      await search.waitFor({state: 'visible'});
      const v2DictData = JSON.parse(await fs.readFile(path.join(siteDir, 'data/v2-dictionary.json'), 'utf8'));
      const expectedConcepts = Number(v2DictData.summary.concepts).toLocaleString('en');
      const statsText = await page.locator('.v2-stats').textContent();
      assert.ok(statsText.includes(expectedConcepts), `Expected .v2-stats to include ${expectedConcepts}: ${statsText}`);
      assert.ok(!/NaN/.test(statsText), `Unexpected NaN in .v2-stats: ${statsText}`);
      await noOverflow(page);

      await search.fill('köre');
      const koreBtn = page.locator('[data-v2-word="c_f727516668"]');
      await koreBtn.waitFor({state: 'visible'});
      assert.equal(await koreBtn.textContent(), 'køre');
      await page.locator('#v2-ortho-ao').click();
      assert.equal(await koreBtn.textContent(), 'köre');
      await koreBtn.click();
      const dialog = page.locator('#v2-dialog');
      await dialog.waitFor({state: 'visible'});
      assert.equal(await dialog.locator('#v2-word-title').textContent(), 'köre');
      assert.ok((await dialog.locator('#v2-dialog-content').textContent()).includes('/ˈkjøː.rə/'));
      const v2AudioSrc = await dialog.locator('#v2-dialog-content audio').getAttribute('src');
      assert.ok(v2AudioSrc.startsWith('./media/v2/skandisk-v2-c_f727516668.mp3'), `Unexpected v2 audio src: ${v2AudioSrc}`);
      const audioRes = await page.request.get(new URL(v2AudioSrc, origin).href);
      assert.equal(audioRes.status(), 200);
      await page.locator('#v2-close').click();
      await page.locator('#v2-ortho-ae').click();

      await page.locator('#v2-speaker').selectOption('en');
      await page.locator('#v2-conflicts-only').check();
      await search.fill('gift');
      const giftBtn = page.locator('[data-v2-word="c_25d5d5bcac"]');
      await giftBtn.waitFor({state: 'visible'});
      await giftBtn.click();
      assert.ok((await dialog.locator('#v2-dialog-content').textContent()).includes('English false friend'));
      await page.locator('#v2-close').click();
      await noOverflow(page);
    });
    await check(viewport.width, 'no_browser_exceptions_external_requests_or_missing_assets', async () => {
      assert.deepEqual(observed.pageErrors, []);
      assert.deepEqual(observed.external, []);
      assert.deepEqual(observed.resourceErrors, []);
    });
  } catch (error) {
    try { await screenshot(page, 'failure-main-' + viewport.width); } catch { /* retain original error */ }
    throw error;
  } finally {
    await context.close();
    currentPage = null;
  }
}

async function testProgressMigration(viewport) {
  const historical = JSON.parse(await fs.readFile(path.join(siteDir, 'lessons.json'), 'utf8')).lessons;
  const svLessons = JSON.parse(await fs.readFile(path.join(siteDir, 'locales/lessons/skandisk-v2/sv.json'), 'utf8')).lessons;
  const simpleClausesHeading = svLessons['simple-clauses'].title;
  const curriculum = JSON.parse(await fs.readFile(path.join(siteDir, 'data/curriculum.json'), 'utf8'));
  const legacyKey = curriculum.progress_migration_from[0];
  const currentKey = 'uscan-' + curriculum.edition_id + '-learning-v1';
  const legacyValue = JSON.stringify({
    completed: historical.map(lesson => lesson.id), learned: [],
    quizAnswers: {'first-words': 2, 'questions-negation': 1},
  });
  const {context} = await newContext(viewport);
  let lessonRequests = 0;
  await context.route(url => new URL(url).pathname.endsWith('/lessons.json'), async route => {
    lessonRequests += 1;
    if (lessonRequests === 1) await route.fulfill({status: 503, contentType: 'application/json', body: '{}'});
    else await route.continue();
  });
  await context.addInitScript(({key, value, expectedOrigin}) => {
    if (window.location.origin === expectedOrigin) localStorage.setItem(key, value);
  }, {key: legacyKey, value: legacyValue, expectedOrigin: origin});
  const page = await context.newPage();
  currentPage = page;
  try {
    await check(viewport.width, 'progress_migration_preserves_old_state_and_only_identical_quizzes', async () => {
      await page.goto(origin + '/index.html?lang=sv#learn/first-words', {waitUntil: 'domcontentloaded'});
      await page.locator('.lesson-main h1').waitFor({state: 'visible'});
      assert.equal(await page.evaluate(key => localStorage.getItem(key), currentKey), null,
        'failed source fetch must leave migration retryable');
      assert.equal(await page.evaluate(key => localStorage.getItem(key), legacyKey), legacyValue,
        'legacy progress stays recoverable');

      await page.evaluate(() => { location.hash = 'learn/simple-clauses'; });
      await page.waitForFunction(({hash, heading}) => location.hash === hash
        && document.querySelector('.lesson-main h1')?.textContent === heading,
      {hash: '#learn/simple-clauses', heading: simpleClausesHeading});
      await page.locator('[data-answer="0"]').click();
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.waitForFunction(({key, completed}) => {
        const value = JSON.parse(localStorage.getItem(key) || '{}');
        return value.migrationComplete === true && value.completed?.length === completed;
      }, {key: currentKey, completed: historical.length});
      const migrated = JSON.parse(await page.evaluate(key => localStorage.getItem(key), currentKey));
      assert.deepEqual(migrated.completed, historical.map(lesson => lesson.id));
      assert.deepEqual(migrated.quizAnswers, {'first-words': 2, 'simple-clauses': 0});
      assert.equal(await page.evaluate(key => localStorage.getItem(key), legacyKey), legacyValue,
        'migration must not consume or rewrite its source');
      assert.equal(lessonRequests, 2);

      await page.evaluate(() => { location.hash = 'about'; });
      await page.locator('#reset-progress').click();
      const reset = JSON.parse(await page.evaluate(key => localStorage.getItem(key), currentKey));
      assert.deepEqual(reset, {completed: [], learned: [], quizAnswers: {}, migrationComplete: true});
      await page.reload({waitUntil: 'domcontentloaded'});
      await page.locator('#reset-progress').waitFor({state: 'visible'});
      await page.waitForFunction(key => JSON.parse(localStorage.getItem(key) || '{}').migrationComplete === true,
        currentKey);
      const afterReload = JSON.parse(await page.evaluate(key => localStorage.getItem(key), currentKey));
      assert.deepEqual(afterReload, reset, 'reset progress is not restored from the untouched source key');
    });
  } finally {
    currentPage = null;
    await context.close();
  }
}

async function testProgressMigrationConcurrentWrite(viewport) {
  const historical = JSON.parse(await fs.readFile(path.join(siteDir, 'lessons.json'), 'utf8')).lessons;
  const curriculum = JSON.parse(await fs.readFile(path.join(siteDir, 'data/curriculum.json'), 'utf8'));
  const legacyKey = curriculum.progress_migration_from[0];
  const currentKey = 'uscan-' + curriculum.edition_id + '-learning-v1';
  const legacyCompleted = historical.map(lesson => lesson.id).filter(id => id !== 'spelling');
  const legacyValue = JSON.stringify({completed: legacyCompleted, learned: [],
    quizAnswers: {'first-words': 2, 'questions-negation': 1}});
  const {context} = await newContext(viewport);
  const requestStarted = deferred();
  const releaseRequest = deferred();
  let requests = 0;
  await context.route(url => new URL(url).pathname.endsWith('/lessons.json'), async route => {
    requests += 1;
    if (requests === 1) {
      requestStarted.resolve();
      await releaseRequest.promise;
    }
    await route.continue();
  });
  await context.addInitScript(({key, value, expectedOrigin}) => {
    if (window.location.origin === expectedOrigin) localStorage.setItem(key, value);
  }, {key: legacyKey, value: legacyValue, expectedOrigin: origin});
  const migratingPage = await context.newPage();
  currentPage = migratingPage;
  try {
    await check(viewport.width, 'progress_migration_merges_concurrent_tab_updates', async () => {
      await migratingPage.goto(origin + '/index.html?lang=sv#learn/first-words', {waitUntil: 'domcontentloaded'});
      await waitDeferred(requestStarted);
      const otherPage = await context.newPage();
      await otherPage.goto(origin + '/translation.html', {waitUntil: 'domcontentloaded'});
      const concurrentValue = JSON.stringify({completed: ['spelling'], learned: [],
        quizAnswers: {'simple-clauses': 2}});
      await otherPage.evaluate(({key, value}) => localStorage.setItem(key, value),
        {key: currentKey, value: concurrentValue});
      await otherPage.close();
      releaseRequest.resolve();
      await migratingPage.waitForFunction(({key, completed}) => {
        const value = JSON.parse(localStorage.getItem(key) || '{}');
        return value.completed?.length === completed;
      }, {key: currentKey, completed: legacyCompleted.length + 1});
      const migrated = JSON.parse(await migratingPage.evaluate(key => localStorage.getItem(key), currentKey));
      assert.deepEqual(migrated.completed, [...legacyCompleted, 'spelling']);
      assert.deepEqual(migrated.quizAnswers, {'first-words': 2, 'simple-clauses': 2});
      assert.equal(await migratingPage.evaluate(key => localStorage.getItem(key), legacyKey), legacyValue);
    });
  } finally {
    releaseRequest.resolve();
    currentPage = null;
    await context.close();
  }
}

async function testProgressMigrationConcurrentReset(viewport) {
  const historical = JSON.parse(await fs.readFile(path.join(siteDir, 'lessons.json'), 'utf8')).lessons;
  const curriculum = JSON.parse(await fs.readFile(path.join(siteDir, 'data/curriculum.json'), 'utf8'));
  const legacyKey = curriculum.progress_migration_from[0];
  const currentKey = 'uscan-' + curriculum.edition_id + '-learning-v1';
  const legacyValue = JSON.stringify({completed: historical.map(lesson => lesson.id), learned: [],
    quizAnswers: {'first-words': 2, 'questions-negation': 1}});
  const {context} = await newContext(viewport);
  const requestStarted = deferred();
  const releaseRequest = deferred();
  await context.route(url => new URL(url).pathname.endsWith('/lessons.json'), async route => {
    requestStarted.resolve();
    await releaseRequest.promise;
    await route.continue();
  });
  await context.addInitScript(({key, value, expectedOrigin}) => {
    if (window.location.origin === expectedOrigin) localStorage.setItem(key, value);
  }, {key: legacyKey, value: legacyValue, expectedOrigin: origin});
  const migratingPage = await context.newPage();
  currentPage = migratingPage;
  try {
    await check(viewport.width, 'progress_migration_obeys_concurrent_reset', async () => {
      await migratingPage.goto(origin + '/index.html?lang=sv&mode=qa#learn/first-words', {waitUntil: 'domcontentloaded'});
      await waitDeferred(requestStarted);
      const otherPage = await context.newPage();
      await otherPage.goto(origin + '/translation.html', {waitUntil: 'domcontentloaded'});
      const resetValue = JSON.stringify({completed: [], learned: [], quizAnswers: {}, migrationComplete: true});
      await otherPage.evaluate(({key, value}) => localStorage.setItem(key, value),
        {key: currentKey, value: resetValue});
      await otherPage.close();
      releaseRequest.resolve();
      await migratingPage.locator('.lesson-main h1').waitFor({state: 'visible'});
      await migratingPage.waitForFunction(key => {
        const value = JSON.parse(localStorage.getItem(key) || '{}');
        return value.migrationComplete === true && Array.isArray(value.completed)
          && value.completed.length === 0;
      }, currentKey);
      assert.equal(await migratingPage.evaluate(key => localStorage.getItem(key), currentKey), resetValue);
      assert.equal(await migratingPage.evaluate(key => localStorage.getItem(key), legacyKey), legacyValue);
    });
  } finally {
    releaseRequest.resolve();
    currentPage = null;
    await context.close();
  }
}

async function testFailureMode(viewport, kind) {
  const {context, observed} = await newContext(viewport);
  const gate = deferred();
  const reached = deferred();
  const endpoint = kind === 'catalog' ? '/locales/catalog.json' : '/data/v2-translation.json';
  let intercepted = false;
  await context.route(url => new URL(url).pathname.endsWith(endpoint), async route => {
    intercepted = true;
    reached.resolve();
    await gate.promise;
    await route.fulfill({status: 503, contentType: 'application/json', body: '{}'});
  });
  const page = await context.newPage();
  currentPage = page;
  try {
    await check(viewport.width, kind + '_load_error_retains_input_and_usable_interface', async () => {
      await page.goto(origin + '/translation.html?lang=sv', {waitUntil: 'domcontentloaded'});
      await waitDeferred(reached);
      await page.locator('#source-text').fill('sova');
      if (kind === 'catalog') await ready(page);
      gate.resolve();
      assert.equal(intercepted, true);
      if (kind === 'catalog') {
        await page.waitForFunction(() => document.querySelector('[data-locale-selector]').disabled);
        assert.equal(await page.locator('[data-locale-selector]').isDisabled(), true);
        assert.equal(await page.locator('[data-localization-status]').isVisible(), true);
        assert.equal(await page.locator('[data-localization-status]').getAttribute('lang'), 'en');
        assert.ok((await page.locator('[data-localization-status]').textContent()).trim());
        assert.equal(await page.locator('#source-text').inputValue(), 'sova');
        await submit(page, 'sv', 'sova', 'sove', 'draft');
      } else {
        await page.waitForFunction(() => document.querySelector('#translation-status').dataset.state === 'error');
        assert.equal(await page.locator('#translate-submit').isDisabled(), true);
        assert.equal(await page.locator('#source-text').inputValue(), 'sova');
        assert.ok((await page.locator('#translation-status').textContent()).trim());
        await page.locator('[data-locale-selector]').selectOption('nb');
        assert.equal(await page.locator('#translation-status').getAttribute('lang'), 'nb');
        assert.equal(await page.locator('#source-text').inputValue(), 'sova');
      }
      assert.equal(await page.locator('#source-text').isVisible(), true);
      await noOverflow(page);
      assert.deepEqual(observed.pageErrors, []);
      assert.deepEqual(observed.external, []);
      assert.ok(observed.resourceErrors.every(error => new URL(error.url).pathname.endsWith(endpoint) && error.status === 503));
      await screenshot(page, 'translation-' + kind + '-error-' + viewport.width);
    });
  } catch (error) {
    try { await screenshot(page, 'failure-' + kind + '-' + viewport.width); } catch { /* retain original error */ }
    throw error;
  } finally {
    gate.resolve();
    await context.close();
    currentPage = null;
  }
}

async function main() {
  await fs.mkdir(outputDir, {recursive: true});
  try {
    for (const filename of ['site-manifest.json', 'data/translation.json', 'locales/catalog.json',
      'translation.js', 'translation-ui.js', 'localization.js', 'translation.html']) {
      report.input_hashes[filename] = sha256(await fs.readFile(path.join(siteDir, filename)));
    }
    catalog = JSON.parse(await fs.readFile(path.join(siteDir, 'locales/catalog.json'), 'utf8'));
    const playwright = require(playwrightModule);
    try { report.playwright_version = require(path.join(path.dirname(require.resolve(playwrightModule)), 'package.json')).version; }
    catch { report.playwright_version = null; }
    await startServer();
    const launchOptions = {headless: true};
    if (process.env.PLAYWRIGHT_EXECUTABLE_PATH) {
      launchOptions.executablePath = process.env.PLAYWRIGHT_EXECUTABLE_PATH;
    }
    browser = await playwright.chromium.launch(launchOptions);
    report.browser_version = browser.version();
    for (const viewport of viewports) {
      for (const scenario of [() => testMainViewport(viewport), () => testProgressMigration(viewport),
        () => testProgressMigrationConcurrentWrite(viewport),
        () => testProgressMigrationConcurrentReset(viewport),
        () => testFailureMode(viewport, 'catalog'), () => testFailureMode(viewport, 'bundle')]) {
        try { await scenario(); }
        catch (error) {
          report.errors.push({viewport: viewport.width, error: errorText(error)});
          if (currentPage && !currentPage.isClosed()) {
            try { await screenshot(currentPage, 'failure-' + viewport.width + '-' + report.errors.length); } catch { /* original failure remains */ }
          }
        }
      }
    }
    report.passed = report.errors.length === 0 && report.checks.length > 0 && report.checks.every(row => row.passed);
  } catch (error) {
    report.errors.push({error: errorText(error)});
  } finally {
    if (browser) await browser.close();
    if (server) await new Promise(resolve => server.close(resolve));
    report.completed_at = new Date().toISOString();
    await fs.writeFile(reportPath, JSON.stringify(report, null, 2) + '\n');
    console.log(JSON.stringify({passed: report.passed, checks: report.checks.length,
      passed_checks: report.checks.filter(row => row.passed).length, screenshots: report.screenshots.length,
      report: reportPath, errors: report.errors.length}));
    if (!report.passed) process.exitCode = 1;
  }
}
main().catch(error => { console.error(errorText(error)); process.exitCode = 1; });
