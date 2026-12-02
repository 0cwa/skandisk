const assets = [
  ['model.intgemm.alphas.bin', 197093, 'ea5f5b814baba7739b028c5c769847f0a0da08fac54dcca9219690d9fa7e650c'],
  ['lex.s2t.bin', 2360, '749ef310e9ef3c47d97173712a77a0b50afc4eebfc6f9b29fac6648a16d31f56'],
  ['vocab.spm', 240226, '504429a09873527768ab6bee92305a5029321eb11034fb6ce0a3e76a59d82757'],
];
const route = {from: 'nordic', to: 'skandisk'};
const badPack = 'Select all three files from the supported Skandisk beta pack.';
const form = document.querySelector('#beta-form');
const files = document.querySelector('#model-files');
const language = document.querySelector('#beta-language');
const source = document.querySelector('#beta-source');
const inspect = document.querySelector('#beta-inspect');
const button = form.querySelector('button');
const status = document.querySelector('#beta-status');
const result = document.querySelector('#beta-result');
const output = document.querySelector('#beta-output');
const candidate = document.querySelector('#beta-candidate');
const candidateText = document.querySelector('#beta-candidate-text');
let session;
let translator;
let revision = 0;

async function readPack(selection) {
  if (selection.length !== assets.length) throw new Error(badPack);
  return Promise.all(assets.map(async ([name, length, expected]) => {
    const file = selection.find(item => item.name === name);
    if (file?.size !== length) throw new Error(badPack);
    const bytes = await file.arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    const hash = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
    if (hash !== expected) throw new Error(badPack);
    return bytes;
  }));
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

async function rules() {
  if (translator) return translator;
  const response = await fetch(new URL('./data/translation.json', import.meta.url));
  if (!response.ok) throw new Error('The sentence rules could not load.');
  translator = window.UscanTranslation.createTranslator(await response.json());
  return translator;
}

function show(text, locale, message) {
  output.textContent = text;
  output.lang = locale;
  result.hidden = false;
  status.textContent = message;
}

form.addEventListener('input', () => {
  revision++;
  result.hidden = true;
  candidate.hidden = true;
  status.textContent = '';
});
files.addEventListener('change', () => {
  session?.close();
  session = undefined;
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (button.disabled) return;
  const text = source.value;
  const from = language.value;
  const showCandidate = inspect.checked;
  const current = revision;
  if (!text.trim() || /[\r\n]/u.test(text) || text.length > 400) {
    status.textContent = 'Enter one sentence on a single line, up to 400 characters.';
    return;
  }
  button.disabled = true;
  result.hidden = true;
  candidate.hidden = true;
  status.textContent = 'Checking this sentence…';
  try {
    const controlled = (await rules()).translate({text, sourceLanguage: from, mode: 'controlled'});
    if (current !== revision) return;
    const supported = controlled.status === 'draft' && controlled.counts.draftSentences === 1;
    if (!supported && !showCandidate) {
      show(text, from, 'This sentence is outside the beta’s verified scope. Original kept.');
      return;
    }
    if (!session) {
      const loaded = await startSession(await readPack(Array.from(files.files)));
      if (current !== revision) {
        loaded.close();
        return;
      }
      session = loaded;
    }
    const [prediction] = await session.call('translate', {
      models: [route],
      texts: [{text: '[' + from + '] ' + text.trim(), html: false, qualityScores: false}],
    });
    if (current !== revision) return;
    const draft = prediction?.target?.text;
    if (supported && draft === controlled.text) {
      show(draft, 'x-skandisk', 'The model and sentence rules agree. Review this draft before using it.');
    } else {
      show(text, from, supported ? 'The model and sentence rules differ. Original kept.' :
        'This sentence is outside the beta’s verified scope. Original kept.');
      if (showCandidate && draft?.trim()) {
        candidateText.textContent = draft;
        candidate.hidden = false;
      }
    }
  } catch (error) {
    session?.close();
    session = undefined;
    if (current === revision) {
      show(text, from, error.message === badPack ? badPack : 'The beta could not finish. Original kept.');
    }
  } finally {
    button.disabled = false;
  }
});
