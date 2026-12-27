import {clip} from './course.mjs';

const AUDIO = 'skandisk-heads-fa73cad';
let playing = 0;
let objectURL;
let cancelLine;
let download;

export async function register(status) {
  if (!('serviceWorker' in navigator)) return status('offlineFail');
  try {
    const registration = await navigator.serviceWorker.register('./sw.js', {scope: './', updateViaCache: 'none'});
    const worker = registration.installing;
    if (worker) worker.addEventListener('statechange', () => {
      if (worker.state === 'redundant' && !registration.active) status('offlineFail');
    });
    await navigator.serviceWorker.ready;
    status('offlineReady');
  } catch {
    status('offlineFail');
  }
}

async function recording(entry, cache, signal) {
  const url = new URL(clip(entry), location.href);
  const cached = await cache?.match(url);
  if (cached) return cached;
  const response = await fetch(url, {signal});
  if (!response.ok || response.headers.get('content-type')?.includes('text/html')) throw new Error('Missing audio');
  if (cache) await cache.put(url, response.clone());
  return response;
}

export function silence() {
  playing++;
  cancelLine?.();
  const audio = document.querySelector('#audio');
  audio.pause();
  audio.removeAttribute('src');
  if (objectURL) URL.revokeObjectURL(objectURL);
  objectURL = null;
}

// A single user action starts the dialogue. Revoking a line on navigation,
// stop or replay must also unblock the promise waiting for its end.
function playLine(audio, blob, slow) {
  if (objectURL) URL.revokeObjectURL(objectURL);
  objectURL = URL.createObjectURL(blob);
  audio.src = objectURL;
  audio.playbackRate = slow ? 0.75 : 1;
  return new Promise((resolve, reject) => {
    const cleanup = () => {
      audio.onended = audio.onerror = cancelLine = null;
    };
    audio.onended = () => { cleanup(); resolve(true); };
    audio.onerror = () => { cleanup(); reject(new Error('Audio playback failed')); };
    cancelLine = () => { cleanup(); resolve(false); };
    const cancel = cancelLine;
    audio.play().catch(error => {
      if (cancelLine === cancel) { cleanup(); reject(error); }
    });
  });
}

export async function playPhrases(lines, slow, player, ui) {
  silence();
  const ticket = playing;
  const audio = document.querySelector('#audio');
  const message = player.querySelector('.audio-error');
  const status = player.querySelector('.line-status');
  const stop = player.querySelector('[data-do="stop"]');
  message.textContent = '';
  stop.hidden = false;
  try {
    for (const [index, line] of lines.entries()) {
      const response = await fetch('./audio/' + line.file);
      if (!response.ok) throw new Error('Missing recording');
      const blob = await response.blob();
      if (playing !== ticket || !player.isConnected) return false;
      status.textContent = ui.heard.replace('{now}', index + 1).replace('{total}', lines.length);
      if (!await playLine(audio, blob, slow) || ticket !== playing) return false;
    }
    return true;
  } catch {
    if (playing === ticket) message.textContent = ui.listenError;
    return false;
  } finally {
    if (playing === ticket) stop.hidden = true;
  }
}

export async function play(entry, slow, player, ui) {
  silence();
  const ticket = playing;
  const audio = document.querySelector('#audio');
  const message = player.querySelector('.audio-error');
  message.textContent = '';
  try {
    let cache;
    try { cache = await caches.open(AUDIO); } catch { /* Optional. */ }
    const response = await recording(entry, cache).catch(() => recording(entry));
    const blob = await response.blob();
    if (ticket !== playing || !player.isConnected) return false;
    objectURL = URL.createObjectURL(blob);
    audio.src = objectURL;
    audio.playbackRate = slow ? 0.75 : 1;
    await audio.play();
    return ticket === playing;
  } catch {
    if (ticket === playing) message.textContent = ui.listenError;
    return false;
  }
}

// Explicit opt-in for the extra recordings. A stopped download resumes by
// reading existing cache entries. Keep background network concurrency bounded.
export async function pack(entries, status) {
  if (download) { download.abort(); return; }
  const controller = new AbortController();
  download = controller;
  try {
    const cache = await caches.open(AUDIO);
    const iterator = entries.values();
    let count = 0;
    status('caching', 0);
    async function worker() {
      while (!controller.signal.aborted) {
        const {done, value} = iterator.next();
        if (done) return;
        await recording(value, cache, controller.signal);
        status('caching', ++count);
      }
    }
    await Promise.all([worker(), worker(), worker()]);
    status(count === entries.size ? 'cacheDone' : 'paused', count);
  } catch {
    status(controller.signal.aborted ? 'paused' : 'cacheError');
    controller.abort();
  } finally { download = null; }
}
