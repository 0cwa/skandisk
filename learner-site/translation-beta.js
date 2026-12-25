const route = {from: 'nordic', to: 'skandisk'};
const badPack = 'The model files could not be verified.';
const form = document.querySelector('#translation-form');
const enable = document.querySelector('#beta-enable');
const status = document.querySelector('#beta-status');
const result = document.querySelector('#beta-result');
const output = document.querySelector('#beta-output');
const candidate = document.querySelector('#beta-candidate');
const candidateText = document.querySelector('#beta-candidate-text');
let session;
let revision = 0;
let lastDetail = null;
const languages = new Set(['sv', 'da', 'nb']);

async function loadPack() {
  const response = await fetch(new URL('./data/translation-beta-model.json', import.meta.url), {cache: 'no-cache'});
  if (!response.ok) throw new Error('The model pack specification could not load.');
  const manifest = await response.json();
  if (manifest.schema !== 1 || typeof manifest.version !== 'string' || !manifest.version) {
    throw new Error('Unsupported model pack specification.');
  }
  const specs = ['model', 'shortlist', 'vocab'].map(role => manifest.files?.[role]);
  if (specs.some(file => !file || typeof file.name !== 'string' || !/^[a-zA-Z0-9._-]+$/.test(file.name) ||
      file.name === '.' || file.name === '..' ||
      !Number.isSafeInteger(file.bytes) || file.bytes < 1 || !/^[0-9a-f]{64}$/.test(file.sha256)) ||
      new Set(specs.map(file => file.name)).size !== specs.length) {
    throw new Error('Invalid model pack specification.');
  }
  const bytes = await Promise.all(specs.map(async ({name, bytes: length, sha256}) => {
    const url = new URL('./data/translation-beta-model/' + name, import.meta.url);
    url.searchParams.set('sha256', sha256);
    const asset = await fetch(url, {redirect: 'error'});
    if (!asset.ok) throw new Error('Model file unavailable.');
    const data = await asset.arrayBuffer();
    if (data.byteLength !== length) throw new Error(badPack);
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', data));
    const hash = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    if (hash !== sha256) throw new Error(badPack);
    return data;
  }));
  return {...await startSession(bytes), version: manifest.version};
}

async function startSession([model, shortlist, vocab]) {
  const worker = new Worker(new URL('./bergamot/translator-worker.js', import.meta.url));
  const pending = new Map();
  let serial = 0;
  let closed = false;
  function close(error = new Error('The model session ended.')) {
    if (closed) return;
    closed = true;
    worker.terminate();
    for (const {reject, timer} of pending.values()) {
      clearTimeout(timer);
      reject(error);
    }
    pending.clear();
  }
  worker.addEventListener('error', () => close(new Error('The browser could not run the model.')));
  worker.addEventListener('message', ({data}) => {
    const request = pending.get(data.id);
    if (!request) return;
    pending.delete(data.id);
    clearTimeout(request.timer);
    if (data.error) request.reject(new Error('The browser could not run the model.'));
    else request.resolve(data.result);
  });
  function call(name, ...args) {
    if (closed) return Promise.reject(new Error('The model session ended.'));
    const id = ++serial;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => close(new Error('The model timed out.')), 20000);
      pending.set(id, {resolve, reject, timer});
      worker.postMessage({id, name, args});
    });
  }
  try {
    await call('initialize', {cacheSize: 0});
    await call('loadTranslationModel', route, {
      model, shortlist, vocabs: [vocab],
      config: {'beam-size': '1', 'normalize': '0', 'ssplit-mode': 'paragraph'},
    });
    return {call, close};
  } catch (error) {
    close();
    throw error;
  }
}

function show(text, locale, message) {
  output.textContent = text;
  output.lang = locale;
  result.hidden = false;
  status.textContent = message;
}

function resetResult() {
  revision++;
  result.hidden = true;
  candidate.hidden = true;
  candidate.open = false;
  status.textContent = enable?.checked
    ? 'Experimental pilot enabled. Type a sentence above to test it locally.'
    : 'Experimental browser pilot is off. Enable it above to test it locally.';
}

function closeSession() {
  session?.then(loaded => loaded.close(), () => {});
  session = undefined;
}

async function runBeta(detail) {
  resetResult();
  if (!enable?.checked) return;
  const {request, controlled} = detail;
  const {text, sourceLanguage: from} = request;
  if (!text.trim()) return;
  if (!languages.has(from)) {
    status.textContent = 'The experimental pilot supports Swedish, Danish, and Norwegian Bokmål.';
    return;
  }
  if (/[\r\n]/u.test(text) || text.length > 400) {
    status.textContent = 'The experimental pilot accepts one line of up to 400 characters.';
    return;
  }
  const current = revision;
  let loading;
  let rulesDraft;
  try {
    const ruleResult = controlled();
    const supported = ruleResult.status === 'draft' && ruleResult.counts.draftSentences === 1;
    if (supported) rulesDraft = ruleResult.text;
    status.textContent = session ? 'Drafting on this device…' : 'Loading the experimental pilot…';
    loading = session ??= loadPack();
    const loaded = await loading;
    if (current !== revision || !enable?.checked) return;
    const [prediction] = await loaded.call('translate', {
      models: [route],
      texts: [{text: '[' + from + '] ' + text, html: false, qualityScores: false}],
    });
    if (current !== revision || !enable?.checked) return;
    const draft = prediction?.target?.text;
    if (supported && draft === ruleResult.text) {
      show(draft, 'x-skandisk', 'Pilot ' + loaded.version + ' and the sentence rules agree. Review this draft before using it.');
    } else {
      show(supported ? ruleResult.text : text, supported ? 'x-skandisk' : from,
        supported ? 'Kept the rules result because the pilot disagrees.' :
          'The rules don’t cover this sentence. Original kept.');
      if (draft?.trim()) {
        candidateText.textContent = draft;
        candidate.open = false;
        candidate.hidden = false;
      }
    }
  } catch (error) {
    if (loading && session === loading) closeSession();
    if (current === revision) {
      const problem = error.message === badPack ? badPack : 'The pilot could not finish.';
      show(rulesDraft ?? text, rulesDraft === undefined ? from : 'x-skandisk',
        problem + (rulesDraft === undefined ? ' Original kept.' : ' Rules result kept.'));
    }
  }
}

form.addEventListener('uscan:translationreset', () => {
  lastDetail = null;
  resetResult();
});

form.addEventListener('uscan:translation', ({detail}) => {
  lastDetail = detail;
  if (!enable?.checked) {
    resetResult();
    return;
  }
  runBeta(detail);
});

enable?.addEventListener('change', () => {
  if (!enable.checked) {
    resetResult();
    closeSession();
    return;
  }
  if (lastDetail?.request?.text?.trim()) {
    runBeta(lastDetail);
  } else {
    resetResult();
  }
});
