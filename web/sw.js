// Opens at once from a saved copy, and works with no connection.
//
// One cache is one release. Files are never swapped one by one, so an old page can not meet new
// data. After any change in this folder run "node scripts/stamp.mjs": it writes a new RELEASE,
// browsers notice that this file changed, and they save the whole new release in the background.
const RELEASE = 'b46fc7e9cd';
const CACHE = `two-tails-${RELEASE}`;
const CORE = ['./', 'how.html', 'css/tokens.css', 'css/base.css', 'css/game.css', 'js/app.js', 'js/game.js', 'js/check.js', 'data/game.json', 'data/check.json', 'fonts/gabarito.woff2', 'img/icon.svg', 'manifest.webmanifest'];

const fresh = (urls) => urls.map((u) => new Request(u, { cache: 'reload' }));

// The small photos too, so that tomorrow's game also works offline. The game does not wait for them.
const photos = async (cache) => {
  const { pets } = await (await cache.match('data/game.json')).json();
  await cache.addAll(fresh(Object.keys(pets).map((id) => `img/${id}-s.webp`)));
};

self.addEventListener('install', (e) => e.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  await cache.addAll(fresh(CORE));
  await photos(cache).catch(() => {});
  await self.skipWaiting();
})()));

self.addEventListener('activate', (e) => e.waitUntil((async () => {
  const old = (await caches.keys()).filter((k) => k.startsWith('two-tails-') && k !== CACHE);
  await Promise.all(old.map((k) => caches.delete(k)));
  await self.clients.claim();
})()));

async function answer(request, url) {
  const cache = await caches.open(CACHE);
  // Practice links differ only after the "?", so they share one saved page.
  const saved = await cache.match(request, { ignoreSearch: true });
  if (saved) return saved;
  try {
    const r = await fetch(request);
    if (r.ok && url.pathname.endsWith('.webp')) await cache.put(url.pathname, r.clone());
    return r;
  } catch (err) {
    // With no connection, a small photo stands in for a large one that was never loaded.
    const small = await cache.match(url.pathname.replace(/\.webp$/, '-s.webp'));
    if (small) return small;
    throw err;
  }
}

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method === 'GET' && url.origin === location.origin) e.respondWith(answer(e.request, url));
});
