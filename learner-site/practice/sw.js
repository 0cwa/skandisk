/* A worker owns one coherent course version. Its successor waits until
 * open practice tabs close. A failed install leaves the old version intact. */
importScripts('./precache.js');
const prefix = 'skandisk-practice-shell-';
const cacheName = prefix + self.courseRevision;
const base = new URL('./', self.location);
const index = new URL('./index.html', base);
const files = new Set(self.courseFiles.map(name => new URL(name, base).href));

self.addEventListener('install', event => {
  event.waitUntil(caches.open(cacheName).then(cache =>
    cache.addAll([...files].map(url => new Request(url, {cache: 'reload'})))));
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
  event.respondWith(caches.open(cacheName).then(async cache => (await cache.match(key)) || fetch(request)));
});
