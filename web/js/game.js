// The rules of the game. No page, no storage, no clock of its own, so every line can be tested.

export const FIRST_DAY = '2027-01-01';
export const ROUNDS = 5;

/** Local calendar date as yyyy-mm-dd. A new day starts at the player's own midnight. */
export function dateKey(d = new Date()) {
  const two = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

const dayCount = (key) => Math.round(Date.parse(`${key}T00:00:00Z`) / 86400000);

/** Game number: 1 on the first day, and never below 1 if a clock is wrong. */
export function gameNumber(key) {
  return Math.max(1, dayCount(key) - dayCount(FIRST_DAY) + 1);
}

/** Which set of pairs a game number uses. The sample has a few sets and repeats them. */
export const setFor = (number, sets) => (number - 1) % sets;

/** Everything there is to say about one pair, with the real answer worked out. */
export function readPair(pair, pets) {
  const left = pets[pair.left], right = pets[pair.right];
  const first = left.band < right.band ? 'left' : 'right';
  const model = pair.p_left >= 0.5 ? 'left' : 'right';
  return {
    left, right, first, model,
    sure: Math.max(pair.p_left, 1 - pair.p_left),            // how sure the model was of its own pick
    sureOfTruth: first === 'left' ? pair.p_left : 1 - pair.p_left, // the chance it gave the real answer
    tilt: pair.tilt,
  };
}

export const score = (picks, pairs) => picks.filter((p, i) => p === pairs[i].first).length;
export const modelScore = (pairs) => pairs.filter((p) => p.model === p.first).length;

/** How far each row of the table leans. What the first photo looks like goes with the number of photos. */
export function rows(tilt) {
  const out = {};
  for (const t of tilt) { const row = t.fact === 'look' ? 'photos' : t.fact; out[row] = (out[row] ?? 0) + t.lean; }
  return out;
}

/** The fact that pulled hardest towards one side. Both animals are the same species, so that is never a reason. */
export function strongest(tilt, side) {
  const wanted = tilt.filter((t) => t.fact !== 'the rest' && t.fact !== 'species' && (side === 'left' ? t.lean > 0 : t.lean < 0));
  return wanted.sort((a, b) => Math.abs(b.lean) - Math.abs(a.lean))[0]?.fact ?? null;
}

/** Days in a row up to today. Yesterday still counts until today is over. */
export function streak(doneKeys, today) {
  const have = new Set(doneKeys.map(dayCount));
  let day = dayCount(today);
  if (!have.has(day)) day -= 1;
  let n = 0;
  while (have.has(day)) { n += 1; day -= 1; }
  return n;
}

/**
 * The fact that fooled this player most often: on each miss, the strongest fact on the side they
 * picked. Says nothing until there are enough misses for a pattern to mean something.
 */
export function blindSpot(misses, atLeast = 4) {
  const counts = {};
  const facts = misses.map((m) => strongest(m.tilt, m.pick)).filter(Boolean);
  if (facts.length < atLeast) return null;
  for (const f of facts) counts[f] = (counts[f] ?? 0) + 1;
  const [fact, times] = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
  return times >= 2 ? { fact, times, of: facts.length } : null;
}

/** Of the animals that waited, the one this player misjudged by the most. */
export function secondLook(picks, pairs) {
  const rows = pairs.map((p, i) => ({ p, missed: picks[i] !== p.first, slow: p.first === 'left' ? p.right : p.left }));
  const pool = rows.filter((r) => r.missed).length ? rows.filter((r) => r.missed) : rows;
  const r = pool.sort((a, b) => b.slow.band - a.slow.band || a.p.sureOfTruth - b.p.sureOfTruth)[0];
  return { pet: r.slow, missed: r.missed };
}

export function shareText({ number, picks, pairs, url }) {
  const row = (good) => good.map((g) => (g ? '🟩' : '⬜')).join('');
  const you = picks.map((p, i) => p === pairs[i].first), model = pairs.map((p) => p.model === p.first);
  const n = (v) => v.filter(Boolean).length;
  return [`Two Tails ${number}: which one found a home first?`, `${row(you)} me ${n(you)}/${ROUNDS}`, `${row(model)} the AI ${n(model)}/${ROUNDS}`, url].join('\n');
}

/**
 * What was saved, with anything damaged left out, so old data can never stop the game.
 * games: one per date. seen: the pairs this player has met.
 */
export function cleanSave(raw, data) {
  const time = (v) => Number.isFinite(v) && v >= 0;
  const round = (r) => r && time(r.choiceMs) && time(r.readMs) && (r.aim === null || time(r.aim)) && typeof r.right === 'boolean' && r.sure > 0 && r.sure < 1;
  const good = ([key, x]) => /^\d{4}-\d\d-\d\d$/.test(key) && x && typeof x.v === 'string' && Number.isInteger(x.set) && x.set >= 0 && (x.v !== data.version || x.set < data.days.length)
    && Array.isArray(x.picks) && x.picks.length <= ROUNDS && x.picks.every((p) => p === 'left' || p === 'right')
    && Array.isArray(x.rounds) && x.rounds.length === x.picks.length && x.rounds.every(round)
    && (!x.done || x.picks.length === ROUNDS);
  return {
    games: Object.fromEntries(Object.entries(raw?.games ?? {}).filter(good)),
    seen: Array.isArray(raw?.seen) ? raw.seen.filter((x) => typeof x === 'string').slice(-500) : [],
  };
}

/** A name for a pair, whichever side its animals are on and whatever else is known about them. */
export const pairId = (p) => [p.left, p.right].sort().join('+');

/** The rounds of the last 14 games in which the player met the pairs for the first time. */
export const firstTimes = (games) => games.filter((x) => !x.known).slice(-14).flatMap((x) => x.rounds);

/** Time left until the next game, in words. */
export function untilTomorrow(now = new Date()) {
  const next = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const min = Math.max(1, Math.ceil((next - now) / 60000)), h = Math.floor(min / 60), m = min % 60;
  return [h && `${h}\u00a0h`, (m || !h) && `${m}\u00a0min`].filter(Boolean).join('\u00a0');
}
