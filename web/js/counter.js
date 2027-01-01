// Talks to the guess counter in server/. Does nothing at all while no address is set in settings.js.
import { COUNTER } from './settings.js';
import { keep } from './ui.js';

const KEY = 'two-tails.player';

/** A random number for this browser. It holds no name and nothing about the person. */
function player() {
  const old = keep.read(KEY);
  if (typeof old === 'string' && /^[0-9a-f-]{36}$/.test(old)) return old;
  const id = crypto.randomUUID();
  keep.write(KEY, id);
  return id;
}

/** Sends a finished game. Gives back, for each pair, the share of players who got it, or null. */
export async function send(play, day) {
  if (!COUNTER || !play.done) return null;
  const body = { player: player(), day, v: play.v, set: play.set, picks: play.picks, scripted: !!play.scripted, known: !!play.known, rounds: play.rounds.map(({ choiceMs, readMs, aim }) => ({ choiceMs, readMs, aim })) };
  try {
    const r = await fetch(`${COUNTER}/games`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body), signal: AbortSignal.timeout(6000) });
    return r.ok ? (await r.json()).others : null;
  } catch { return null; }
}

/** Everybody's guesses so far on these very pairs, for the shelter page: one row per pair, or null. */
export async function guesses(version) {
  if (!COUNTER) return null;
  try {
    const r = await fetch(`${COUNTER}/guesses`, { signal: AbortSignal.timeout(6000) });
    const all = r.ok ? await r.json() : null;
    return all?.version === version ? all.days : null;
  } catch { return null; }
}
