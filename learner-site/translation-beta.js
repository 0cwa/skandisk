const route = {from: 'nordic', to: 'skandisk'};
const badPack = 'Select all three files from the supported Skandisk beta pack.';
const form = document.querySelector('#translation-form');
const files = document.querySelector('#model-files');
const inspect = document.querySelector('#beta-inspect');
const button = document.querySelector('#beta-run');
const status = document.querySelector('#beta-status');
const result = document.querySelector('#beta-result');
const output = document.querySelector('#beta-output');
const candidate = document.querySelector('#beta-candidate');
const candidateText = document.querySelector('#beta-candidate-text');
let session;
let revision = 0;
const languages = new Set(['sv', 'da', 'nb']);

async function readPack(selection) {
  const response = await fetch(new URL('./data/translation-beta-model.json', import.meta.url), {cache: 'no-cache'});
  if (!response.ok) throw new Error('The model pack specification could not load.');
  const manifest = await response.json();
  if (manifest.schema !== 1 || typeof manifest.version !== 'string' || !manifest.version) {
    throw new Error('Unsupported model pack specification.');
  }
  const specs = ['model', 'shortlist', 'vocab'].map(role => manifest.files?.[role]);
  if (specs.some(file => !file || typeof file.name !== 'string' || !file.name ||
      !Number.isSafeInteger(file.bytes) || file.bytes < 1 || !/^[0-9a-f]{64}$/.test(file.sha256)) ||
      new Set(specs.map(file => file.name)).size !== specs.length) {
    throw new Error('Invalid model pack specification.');
  }
  const bytes = await Promise.all(specs.map(async ({name, bytes: length, sha256}) => {
    const file = selection.find(item => item.name === name);
    if (file?.size !== length) throw new Error(badPack);
    const data = await file.arrayBuffer();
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
  status.textContent = '';
}

function closeSession() {
  session?.then(loaded => loaded.close(), () => {});
  session = undefined;
}

form.addEventListener('uscan:translationreset', resetResult);
inspect.addEventListener('change', resetResult);
files.addEventListener('change', () => {
  resetResult();
  closeSession();
  button.disabled = files.files.length !== 3;
  if (!button.disabled) status.textContent = 'Model files selected. Create a draft to check and load them.';
});

form.addEventListener('uscan:translation', async ({detail: {request, controlled}}) => {
  resetResult();
  if (!files.files.length) return;
  const {text, sourceLanguage: from} = request;
  if (!text.trim()) return;
  if (!languages.has(from)) {
    status.textContent = 'The beta supports Swedish, Danish, and Norwegian Bokmål.';
    return;
  }
  if (/[\r\n]/u.test(text) || text.length > 400) {
    status.textContent = 'The beta accepts one line of up to 400 characters.';
    return;
  }
  if (files.files.length !== 3) {
    status.textContent = badPack;
    return;
  }
  const current = revision;
  const showCandidate = inspect.checked;
  let loading;
  try {
    const ruleResult = controlled();
    const supported = ruleResult.status === 'draft' && ruleResult.counts.draftSentences === 1;
    if (!supported && !showCandidate) {
      show(text, from, 'This sentence is outside the beta’s verified scope. Original kept.');
      return;
    }
    status.textContent = 'Running on this device…';
    loading = session ??= readPack(Array.from(files.files));
    const loaded = await loading;
    if (current !== revision) return;
    const [prediction] = await loaded.call('translate', {
      models: [route],
      texts: [{text: '[' + from + '] ' + text, html: false, qualityScores: false}],
    });
    if (current !== revision) return;
    const draft = prediction?.target?.text;
    if (supported && draft === ruleResult.text) {
      show(draft, 'x-skandisk', 'Model ' + loaded.version + ' and the sentence rules agree. Review this draft before using it.');
    } else {
      show(text, from, supported ? 'The model and sentence rules differ. Original kept.' :
        'This sentence is outside the beta’s verified scope. Original kept.');
      if (showCandidate && draft?.trim()) {
        candidateText.textContent = draft;
        candidate.hidden = false;
      }
    }
  } catch (error) {
    if (loading && session === loading) closeSession();
    if (current === revision) {
      show(text, from, error.message === badPack ? badPack : 'The beta could not finish. Original kept.');
    }
  }
});
