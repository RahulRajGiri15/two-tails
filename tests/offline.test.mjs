// Runs the service worker against a pretend browser, to check what works with no connection.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import vm from 'node:vm';
import * as g from '../web/js/game.js';

const SITE = 'https://game.example/two-tails/', file = (url) => new URL(`../web/${url.slice(SITE.length).split('?')[0] || 'index.html'}`, import.meta.url);

/** The few browser calls that sw.js uses. online and full can be changed by a test. */
function browser() {
  const on = {}, caches = new Map(), b = { online: true, full: false, fetched: [], saved: () => [...caches.values()].flatMap((c) => [...c.keys()]).map((u) => u.slice(SITE.length)) };
  const at = (r) => new URL(r.url ?? r, SITE).href, plain = (u) => u.split('?')[0];
  const fetch = async (r) => {
    if (!b.online) throw new TypeError('Failed to fetch');
    b.fetched.push(at(r).slice(SITE.length));
    return existsSync(file(at(r))) ? new Response(readFileSync(file(at(r)))) : new Response('', { status: 404 });
  };
  const open = (name) => {
    if (!caches.has(name)) caches.set(name, new Map());
    const kept = caches.get(name);
    const put = async (r, v) => { if (b.full) throw new Error('QuotaExceededError'); kept.set(at(r), await v.arrayBuffer()); };
    return { put, match: async (r, o) => { const u = o?.ignoreSearch ? plain(at(r)) : at(r); return kept.has(u) ? new Response(kept.get(u)) : undefined; },
      addAll: async (all) => { for (const r of all) { const v = await fetch(r); if (!v.ok) throw new TypeError('not found'); await put(r, v); } } };
  };
  const self = { addEventListener: (name, f) => { on[name] = f; }, skipWaiting: async () => {}, clients: { claim: async () => {} } };
  class Request { constructor(u) { this.url = new URL(u, SITE).href; } }
  vm.runInNewContext(readFileSync(new URL('../web/sw.js', import.meta.url), 'utf8'),
    { self, caches: { open: async (n) => open(n), keys: async () => [...caches.keys()], delete: async (n) => caches.delete(n) }, fetch, Request, URL, location: { origin: new URL(SITE).origin } });
  const wait = async (name, e) => { const jobs = []; on[name]({ ...e, waitUntil: (p) => jobs.push(p) }); await Promise.all(jobs); };
  b.install = async () => { await wait('install', {}); await wait('activate', {}); };
  b.ask = (days) => wait('message', { data: { days } });
  b.get = async (path) => { let r; on.fetch({ request: { method: 'GET', url: SITE + path }, respondWith: (p) => { r = p; } }); return r; };
  return b;
}
const pets = (path) => Object.keys(JSON.parse(readFileSync(file(SITE + path))).pets).map((id) => `img/${id}.webp`);

test('the days a page asks for work offline, with their photos', async () => {
  const b = browser(), days = [5, 6, 7, 8].map(g.dayFile);
  await b.install(); await b.ask(days);
  const before = b.fetched.length; await b.ask(days); assert.equal(b.fetched.length, before, 'nothing is fetched twice');
  b.online = false;
  for (const path of ['', '?practice=3', 'shelter.html', 'data/practice.json', ...pets('data/practice.json'), ...days, ...days.flatMap(pets)]) assert.ok((await b.get(path)).ok, path);
  await assert.rejects(b.get(g.dayFile(9)));
});

test('only the days that were asked for are saved', async () => {
  const b = browser(); await b.install();
  assert.deepEqual(b.saved().filter((u) => u.startsWith('data/days/')), []);
  await b.ask([g.dayFile(0)]);
  assert.deepEqual(b.saved().filter((u) => u.startsWith('data/days/')), [g.dayFile(0)]);
});

test('a day that is not saved yet comes from the network and is kept, and a full disk does not stop it', async () => {
  const b = browser(); await b.install();
  assert.ok((await b.get(g.dayFile(2))).ok); assert.ok(b.saved().includes(g.dayFile(2)));
  b.full = true;
  const r = await b.get(g.dayFile(3)); assert.equal((await r.json()).pairs.length, g.ROUNDS);
});
