// The guess counter: a small Cloudflare Worker with two tables.
//
// POST /games     one finished game. The server works out the score itself, runs the same bot check
//                 as the page, and answers with the share of players who got each pair.
// GET  /guesses   the pairs that fewest people got, for the shelter page.
//
// It stores a random number per browser, the picks, their timing, and how far from the middle of the
// picture each tap was. No name, no address, no cookie.
import game from './answers.json' with { type: 'json' };
import check from '../web/data/check.json' with { type: 'json' };
import * as g from '../web/js/game.js';
import { verdict } from '../web/js/check.js';

const LOOK_BACK = 14, ENOUGH = 20, MOST_BYTES = 4000, KEEP_DAYS = 30;
const pairsOf = (set) => game.days[set].map((p) => g.readPair(p, game.pets));
const time = (v) => Number.isFinite(v) && v >= 0 && v < 1e9;

/** A game that could have come from the page, or null. Nothing else in the body is used. */
export function cleanGame(x, now = Date.now()) {
  const round = (r) => r && time(r.choiceMs) && time(r.readMs) && (r.aim === null || (Number.isFinite(r.aim) && r.aim >= 0 && r.aim <= 1));
  if (!x || typeof x.player !== 'string' || !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(x.player) || x.v !== game.version) return null;
  // The player's own date can be a day ahead of or behind the server's.
  if (typeof x.day !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(x.day) || !(Math.abs(Date.parse(`${x.day}T12:00:00Z`) - now) < 36 * 3600e3)) return null;
  if (x.set !== g.setFor(g.gameNumber(x.day))) return null;
  if (!Array.isArray(x.picks) || x.picks.length !== g.ROUNDS || !x.picks.every((p) => p === 'left' || p === 'right')) return null;
  if (!Array.isArray(x.rounds) || x.rounds.length !== g.ROUNDS || !x.rounds.every(round)) return null;
  return { player: x.player, day: x.day, set: x.set, picks: x.picks, scripted: !!x.scripted, known: x.known === true, rounds: x.rounds.map(({ choiceMs, readMs, aim }) => ({ choiceMs, readMs, aim })) };
}

/** Adds what the page must not be trusted with: which picks were right, and how hard each pair was. */
const judged = (picks, rounds, set) => pairsOf(set).map((p, i) => ({ ...rounds[i], right: picks[i] === p.first, sure: p.sureOfTruth }));

/** Share of players who got each pair, from rows of { picks, n }. Null until enough people played. */
export function shares(rows, set) {
  const n = rows.reduce((a, r) => a + r.n, 0);
  return n < ENOUGH ? null : pairsOf(set).map((p, i) => rows.reduce((a, r) => a + (r.picks[i] === (p.first === 'left' ? 'L' : 'R') ? r.n : 0), 0) / n);
}

/** The five pairs fewest people got. Left out are the days that are still being played somewhere in the world. */
export function hardest(rows, now = Date.now()) {
  const open = [-1, 0, 1].map((d) => g.setFor(g.gameNumber(new Date(now + d * 864e5).toISOString().slice(0, 10))));
  const played = Map.groupBy(rows, (r) => r.set_no);
  return [...played].filter(([set]) => !open.includes(set)).flatMap(([set, mine]) => {
    const got = shares(mine, set);
    return got ? pairsOf(set).map((p, i) => ({ first: p[p.first].name, second: p[p.first === 'left' ? 'right' : 'left'].name, share: got[i] })) : [];
  }).sort((a, b) => a.share - b.share).slice(0, 5);
}

async function addGame(db, x) {
  const { results } = await db.prepare('SELECT day, set_no, version, picks, rounds, known FROM games WHERE player = ? AND day <> ? ORDER BY day DESC LIMIT 60').bind(x.player, x.day).all();
  const mine = results.filter((r) => r.version === game.version).reverse(), met = new Set(mine.flatMap((r) => g.petsIn(game.days[r.set_no])));
  const known = g.petsIn(game.days[x.set]).some((pet) => met.has(pet));
  const before = mine.filter((r) => r.day < x.day).map((r) => ({ known: !!r.known, rounds: judged([...r.picks].map((c) => (c === 'L' ? 'left' : 'right')), JSON.parse(r.rounds), r.set_no) }));
  const play = { rounds: judged(x.picks, x.rounds, x.set), known, scripted: x.scripted };
  const { counts } = verdict(check, play, g.firstTimes([...before.slice(-LOOK_BACK * 4), play]));
  // One game per player per day: a second one changes nothing.
  const picks = x.picks.map((p) => p[0].toUpperCase()).join('');
  const { meta } = await db.prepare('INSERT OR IGNORE INTO games (player, day, version, set_no, picks, rounds, known, counts) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
    .bind(x.player, x.day, game.version, x.set, picks, JSON.stringify(x.rounds), Number(known), Number(counts)).run();
  // Only games with new animals are added up, because people remember answers. The page remembers for
  // longer than this server. Its word can keep a game out of the sum, and changes nothing else: a cheat
  // could say it too.
  if (meta.changes && counts && !known && !x.known) await db.prepare('INSERT INTO tally (version, set_no, picks, n) VALUES (?, ?, ?, 1) ON CONFLICT DO UPDATE SET n = n + 1').bind(game.version, x.set, picks).run();
  return counts;
}

const TALLY = 'SELECT set_no, picks, n FROM tally WHERE version = ?';

export default {
  async fetch(request, env) {
    const url = new URL(request.url), origin = request.headers.get('origin');
    const headers = { 'access-control-allow-origin': env.SITE, vary: 'origin', 'content-type': 'application/json' };
    const busy = async () => env.LIMIT && !(await env.LIMIT.limit({ key: request.headers.get('cf-connecting-ip') ?? 'unknown' })).success;
    const reply = (status, body, more) => new Response(body === null ? null : JSON.stringify(body), { status, headers: { ...headers, ...more } });
    if (request.method === 'OPTIONS') return reply(204, null, { 'access-control-allow-methods': 'POST, GET', 'access-control-allow-headers': 'content-type', 'access-control-max-age': '86400' });
    if (request.method === 'GET' && url.pathname === '/guesses') {
      if (await busy()) return reply(429, { error: 'too many requests' });
      const { results } = await env.DB.prepare(TALLY).bind(game.version).all();
      return reply(200, { hardest: hardest(results) }, { 'cache-control': 'public, max-age=300' });
    }
    if (request.method === 'POST' && url.pathname === '/games') {
      if (origin !== env.SITE) return reply(403, { error: 'not from the game' });
      if (await busy()) return reply(429, { error: 'too many requests' });
      const text = Number(request.headers.get('content-length')) > MOST_BYTES ? '' : await request.text();
      let body = null;
      if (text.length <= MOST_BYTES) try { body = cleanGame(JSON.parse(text)); } catch { /* not JSON: refused below */ }
      if (!body) return reply(400, { error: 'not a finished game' });
      const counts = await addGame(env.DB, body);
      const { results } = await env.DB.prepare(`${TALLY} AND set_no = ?`).bind(game.version, body.set).all();
      return reply(200, { counts, others: shares(results, body.set) });
    }
    return reply(404, { error: 'nothing here' });
  },
  /** Once a day: single games are only needed for the bot check, so old ones go. The tally stays. */
  async scheduled(_, env) {
    await env.DB.prepare('DELETE FROM games WHERE day < ?').bind(new Date(Date.now() - KEEP_DAYS * 864e5).toISOString().slice(0, 10)).run();
  },
};
