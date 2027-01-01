// Runs the guess counter against a real SQLite database, which is what Cloudflare D1 is.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import worker, { cleanGame, hardest, shares } from '../server/worker.js';
import * as g from '../web/js/game.js';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
const game = JSON.parse(read('../server/answers.json')), SITE = 'https://game.example';
const today = new Date().toISOString().slice(0, 10), set = g.setFor(g.gameNumber(today));
const truth = game.days[set].map((p) => g.readPair(p, game.pets).first), other = (s) => (s === 'left' ? 'right' : 'left');
const id = (n) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const pace = [2100, 4000, 3100, 5600, 2600].map((c, i) => ({ choiceMs: c, readMs: [1500, 3000, 2200, 4000, 1800][i], aim: [.1, .3, .22, .05, .17][i] }));
const play = (n, more = {}) => ({ player: id(n), day: today, v: game.version, set, picks: truth.with(4, other(truth[4])), rounds: pace, scripted: false, ...more });

/** The few calls of D1 that the worker uses, on top of node's own SQLite. */
function database() {
  const db = new DatabaseSync(':memory:'); db.exec(read('../server/schema.sql'));
  const prepare = (sql) => { const q = db.prepare(sql); let values = []; const s = { bind: (...v) => { values = v; return s; }, all: async () => ({ results: q.all(...values) }), run: async () => ({ meta: { changes: Number(q.run(...values).changes) } }) }; return s; };
  return { db, DB: { prepare } };
}
const env = () => ({ ...database(), SITE });
const met = (a, b) => g.petsIn(game.days[a]).some((pet) => g.petsIn(game.days[b]).includes(pet));

test('the server has the pairs and the answers of the page', () => {
  assert.equal(game.days.length, g.DAYS);
  for (const [i, day] of game.days.entries()) {
    const page = JSON.parse(read(`../web/${g.dayFile(i)}`));
    assert.equal(page.version, game.version);
    assert.deepEqual(day, page.pairs.map(({ left, right, p_left }) => ({ left, right, p_left })));
    for (const [k, pet] of Object.entries(page.pets)) assert.deepEqual(game.pets[k], { name: pet.name, band: pet.band });
  }
});
const post = (e, body, headers = { origin: SITE }) => worker.fetch(new Request('https://counter.example/games', { method: 'POST', headers, body: typeof body === 'string' ? body : JSON.stringify(body) }), e);
const get = async (e, path) => (await worker.fetch(new Request(`https://counter.example${path}`), e)).json();

test('a finished game is counted once a day', async () => {
  const e = env();
  const first = await post(e, play(1)); assert.equal(first.status, 200);
  assert.deepEqual(await first.json(), { counts: true, others: null }, 'nothing is shown until enough people have played');
  await post(e, play(1, { picks: truth.map(other) }));
  const rows = e.db.prepare('SELECT * FROM games').all(); assert.equal(rows.length, 1);
  assert.equal(rows[0].picks, truth.with(4, other(truth[4])).map((p) => p[0].toUpperCase()).join(''), 'the first game of the day stands');
  assert.equal(e.db.prepare('SELECT SUM(n) AS n FROM tally').get().n, 1);
});

test('after twenty players the guesses are shown', async () => {
  const e = env(); let last;
  for (let n = 1; n <= 20; n++) last = await (await post(e, play(n, n <= 5 ? { picks: truth } : {}))).json();
  assert.deepEqual(last.others, [1, 1, 1, 1, 0.25]);
  assert.deepEqual(await get(e, '/guesses'), { hardest: [] }, 'nothing about a day that is still being played');
});

test('the shelter page gets the five pairs fewest people got', () => {
  const now = Date.parse('2027-02-10T20:00:00Z'), day = (key) => g.setFor(g.gameNumber(key));
  const all = (set_no, f, n) => ({ set_no, picks: game.days[set_no].map((p) => f(g.readPair(p, game.pets).first)[0].toUpperCase()).join(''), n });
  const old = day('2027-02-08'), rows = [all(old, other, 15), all(old, (s) => s, 5), all(old - 1, (s) => s, 30), all(old - 2, other, 19), ...['2027-02-09', '2027-02-10', '2027-02-11'].map((d) => all(day(d), other, 50))];
  const five = hardest(rows, now);
  assert.deepEqual(five.map((p) => p.share), [.25, .25, .25, .25, .25]);
  for (const [i, p] of game.days[old].entries()) { const r = g.readPair(p, game.pets); assert.equal(five[i].first, r[r.first].name); assert.ok([r.left.name, r.right.name].includes(five[i].second) && five[i].second !== five[i].first); }
  assert.deepEqual(hardest([], now), []);
});

test('the guesses of a finished day can be asked for', async () => {
  const e = env(), old = (set + 60) % g.DAYS, picks = game.days[old].map((p) => other(g.readPair(p, game.pets).first)[0].toUpperCase()).join('');
  e.db.prepare('INSERT INTO tally (version, set_no, picks, n) VALUES (?, ?, ?, 30)').run(game.version, old, picks);
  e.db.prepare('INSERT INTO tally (version, set_no, picks, n) VALUES (?, ?, ?, 30)').run('an older export', (old + 1) % g.DAYS, picks);
  const { hardest: five } = await get(e, '/guesses');
  const names = game.days[old].map((p) => game.pets[g.readPair(p, game.pets).first === 'left' ? p.left : p.right].name);
  assert.deepEqual(five.map((p) => [p.first, p.share]), names.map((n) => [n, 0]));
});

test('the server does the sums itself and keeps bots out of the tally', async () => {
  const e = env();
  assert.equal((await (await post(e, play(1, { rounds: pace.map((r) => ({ ...r, choiceMs: 90 })) }))).json()).counts, false, 'too fast');
  assert.equal((await (await post(e, play(2, { scripted: true }))).json()).counts, false, 'a script');
  await post(e, play(3, { rounds: pace.map((r) => ({ ...r, right: true, sure: 0.5 })) }));
  assert.ok(!e.db.prepare('SELECT rounds FROM games WHERE player = ?').get(id(3)).rounds.includes('right'), 'what the page says about right answers is thrown away');
  assert.equal(e.db.prepare('SELECT SUM(n) AS n FROM tally').get().n, 1);
});

test('a game with an animal met before does not count as a fresh guess', async () => {
  const e = env(), week = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10), again = game.days.findIndex((_, i) => i !== set && met(i, set));
  const like = game.days[again].map((p, i) => { const { first } = g.readPair(p, game.pets); return (i === 4 ? other(first) : first)[0].toUpperCase(); }).join('');
  e.db.prepare('INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, 0, 1)').run(id(1), week, game.version, again, like, JSON.stringify(pace));
  const r = await (await post(e, play(1))).json(); assert.equal(r.counts, true);
  assert.equal(e.db.prepare('SELECT known FROM games WHERE day = ?').get(today).known, 1);
  await post(e, play(2, { known: true }));
  assert.equal(e.db.prepare('SELECT COUNT(*) AS n FROM tally').get().n, 0, 'the page remembers it from long ago');
});

test('a player who knows every answer is held after some days', async () => {
  const e = env();
  for (let d = 6; d >= 1; d--) { // six earlier games with other animals, every pick right
    const day = new Date(Date.now() - d * 864e5).toISOString().slice(0, 10), s = set < 6 ? set + d : set - d;
    assert.ok(!met(s, set));
    e.db.prepare('INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, 0, 1)').run(id(1), day, game.version, s, game.days[s].map((p) => g.readPair(p, game.pets).first[0].toUpperCase()).join(''), JSON.stringify(pace));
  }
  assert.equal((await (await post(e, play(1, { picks: truth, known: true }))).json()).counts, false, 'saying "I practised" does not help');
  assert.equal(e.db.prepare('SELECT known FROM games WHERE day = ?').get(today).known, 0);
});

test('what does not come from a finished game is refused', async () => {
  const e = env(), bad = [{ player: 'me' }, { v: 'old' }, { day: '2020-01-01' }, { day: 'today' }, { set: (set + 1) % g.DAYS }, { set: 999 }, { picks: ['left'] }, { picks: Array(5).fill('up') }, { picks: 'LLLLL' },
    { rounds: [] }, { rounds: Array(5).fill(null) }, { rounds: pace.map((r) => ({ ...r, choiceMs: -1 })) }, { rounds: pace.map((r) => ({ ...r, aim: 'x' })) }, { rounds: pace.map((r) => ({ ...r, readMs: 1e12 })) }];
  for (const x of bad) { assert.equal(cleanGame(play(1, x)), null, JSON.stringify(x)); assert.equal((await post(e, play(1, x))).status, 400); }
  for (const x of ['', 'null', '[]', '{', '"x"', 'x'.repeat(5000)]) assert.equal((await post(e, x)).status, 400);
  assert.equal((await post(e, play(1), { origin: 'https://elsewhere.example' })).status, 403);
  assert.equal((await post(e, play(1), {})).status, 403);
  assert.equal((await post({ ...e, LIMIT: { limit: async () => ({ success: false }) } }, play(1))).status, 429);
  assert.equal((await worker.fetch(new Request('https://counter.example/guesses'), { ...e, LIMIT: { limit: async () => ({ success: false }) } })).status, 429);
  assert.equal((await post(e, play(1), { origin: SITE, 'content-length': '9999999' })).status, 400);
  assert.equal((await worker.fetch(new Request('https://counter.example/'), e)).status, 404);
  assert.equal(e.db.prepare('SELECT COUNT(*) AS n FROM games').get().n, 0);
});

test('the browser is told who may call, and a player can be a day ahead', async () => {
  const r = await worker.fetch(new Request('https://counter.example/games', { method: 'OPTIONS' }), env());
  assert.equal(r.status, 204); assert.equal(r.headers.get('access-control-allow-origin'), SITE);
  const at = Date.parse('2027-02-10T20:00:00Z'), on = (day) => cleanGame({ ...play(1), day, set: g.setFor(g.gameNumber(day)) }, at);
  assert.deepEqual(['2027-02-08', '2027-02-09', '2027-02-10', '2027-02-11', '2027-02-12'].map((d) => !!on(d)), [false, true, true, true, false]);
});

test('single games are forgotten after a month, the totals stay', async () => {
  const e = env(), ago = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);
  for (const n of [1, 29, 31, 400]) e.db.prepare('INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, 0, 1)').run(id(n), ago(n), game.version, 0, 'LLLLL', '[]');
  await post(e, play(2)); await worker.scheduled(null, e);
  assert.deepEqual(e.db.prepare('SELECT player FROM games ORDER BY player').all().map((r) => r.player), [id(1), id(2), id(29)]);
  assert.equal(e.db.prepare('SELECT SUM(n) AS n FROM tally').get().n, 1);
});

test('shares', () => {
  const as = (f) => truth.map(f).map((p) => p[0].toUpperCase()).join('');
  assert.equal(shares([{ picks: as((p) => p), n: 19 }], set), null);
  assert.deepEqual(shares([{ picks: as((p) => p), n: 15 }, { picks: as(other), n: 5 }], set), [.75, .75, .75, .75, .75]);
});
