/* A worker owns one coherent course version. Its successor waits until
 * open practice tabs close. A failed install leaves the old version intact. */
importScripts('./precache.js');
const prefix = 'skandisk-practice-shell-';
const cacheName = prefix + self.courseRevision;
const base = new URL('./', self.location);
const index = new URL('./index.html', base);
const files = new Map(self.courseAssets.map(name => [new URL(name, base).href, self.courseIntegrity[name]]));
const mime = response => response.headers.get('content-type')?.split(';')[0].trim().toLowerCase();

async function install() {
  // The site packager rewrites the HTML metadata after the hashes are built.
  const page = await fetch(index, {cache: 'reload'});
  const html = await page.clone().text();
  const required = ['<script type="module" src="./app.mjs">', 'id="main"', 'id="storage"',
    'id="header"', 'id="footer"', 'id="skip"', 'id="audio"', '</html>'];
  if (!page.ok || mime(page) !== 'text/html' || !required.every(part => html.includes(part))) {
    throw new Error('Incomplete Practice page');
  }
  // A partial rollout can return HTTP 200 with stale data or an empty module.
  const requests = [];
  for (const [url, integrity] of files) {
    if (url !== index.href) requests.push(new Request(url, {cache: 'reload', integrity}));
  }
  const existing = await caches.has(cacheName);
  const cache = await caches.open(cacheName);
  try {
    await cache.addAll(requests);
    // Correct module bytes served as text/plain still won't execute.
    const scripts = requests.filter(request => /\.m?js$/.test(request.url));
    await Promise.all(scripts.map(async request => {
      const type = mime(await cache.match(request));
      if (!/^(application|text)\/(java|ecma)script$/.test(type)) throw new Error('Invalid module type');
    }));
    await cache.put(index, page);
  } catch (error) {
    if (!existing) await caches.delete(cacheName);
    throw error;
  }
}

self.addEventListener('install', event => {
  event.waitUntil(install());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(prefix) && name !== cacheName) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== base.origin) return;
  url.search = '';
  url.hash = '';
  const key = url.href === base.href ? index.href : url.href;
  if (!files.has(key)) return;
  event.respondWith(caches.open(cacheName).then(async cache =>
    (await cache.match(key)) || fetch(request, {integrity: files.get(key)})));
});
