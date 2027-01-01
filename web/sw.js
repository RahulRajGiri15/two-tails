// Opens at once from a saved copy, and works with no connection.
//
// One cache is one release. Files are never swapped one by one, so an old page cannot meet new
// data. After any change in this folder run "node scripts/stamp.mjs": it writes a new RELEASE,
// browsers notice that this file changed, and they save the whole new release in the background.
// The days are the exception. They are fetched later, so an old page can meet a newer day file:
// fields may be added to those files, but never renamed or removed.
const RELEASE = '0b1d93cc72';
const CACHE = `two-tails-${RELEASE}`;
const CORE = ['./', 'how.html', 'css/tokens.css', 'css/base.css', 'css/game.css', 'js/app.js', 'js/ui.js', 'js/settings.js', 'js/counter.js', 'js/game.js', 'js/check.js', 'data/check.json', 'fonts/gabarito.woff2', 'img/icon.svg', 'manifest.webmanifest'];

const fresh = (urls) => urls.map((u) => new Request(u, { cache: 'reload', priority: 'low' }));

// Saves a file with pets and then their photos. What is saved already is not fetched again.
const savePets = async (cache, file) => {
  const save = async (url) => { if (!(await cache.match(url))) await cache.addAll(fresh([url])); };
  await save(file);
  const { pets } = await (await cache.match(file)).json();
  await Promise.all(Object.keys(pets).map((id) => save(`img/${id}.webp`)));
};

// The two other pages and the practice games. The game does not wait for them.
const rest = async (cache) => {
  await cache.addAll(fresh(['sponsor.html', 'shelter.html', 'js/sponsor.js', 'js/shelter.js', 'js/model.js', 'data/model.json']));
  await savePets(cache, 'data/practice.json');
};

self.addEventListener('install', (e) => e.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  await cache.addAll(fresh(CORE));
  await rest(cache).catch(() => {});
  await self.skipWaiting();
})()));

self.addEventListener('activate', (e) => e.waitUntil((async () => {
  const old = (await caches.keys()).filter((k) => k.startsWith('two-tails-') && k !== CACHE);
  await Promise.all(old.map((k) => caches.delete(k)));
  await self.clients.claim();
})()));

// The game says which days come next, so that they also work offline. One day after the other.
self.addEventListener('message', (e) => e.waitUntil((async () => {
  const cache = await caches.open(CACHE);
  for (const day of e.data?.days ?? []) await savePets(cache, day).catch(() => {});
})()));

async function answer(request, url) {
  const cache = await caches.open(CACHE);
  // Practice links differ only after the "?", so they share one saved page.
  const saved = await cache.match(request, { ignoreSearch: true });
  if (saved) return saved;
  const r = await fetch(request, url.pathname.includes('/days/') ? { cache: 'no-cache' } : undefined);
  if (r.ok && /\.webp$|\/days\/\d+\.json$/.test(url.pathname)) await cache.put(url.pathname, r.clone()).catch(() => {}); // a full disk must not stop the game
  return r;
}

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (e.request.method === 'GET' && url.origin === location.origin) e.respondWith(answer(e.request, url));
});
