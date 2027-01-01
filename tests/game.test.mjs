import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as g from '../web/js/game.js';
import { pace, answers, gates, verdict } from '../web/js/check.js';
import { releaseId, stamped } from '../scripts/stamp.mjs';

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
const game = read('../web/data/game.json'), check = read('../web/data/check.json'), examples = read('./fixtures/check-examples.json');
const pairs = game.days[0].map((p) => g.readPair(p, game.pets));

test('a new game starts at local midnight', () => {
  assert.equal(g.dateKey(new Date(2027, 0, 1, 23, 59)), '2027-01-01');
  assert.equal(g.dateKey(new Date(2027, 0, 2, 0, 0)), '2027-01-02');
});

test('game numbers run on, and the sets repeat', () => {
  assert.equal(g.gameNumber('2027-01-01'), 1);
  assert.equal(g.gameNumber('2027-03-01'), 60);
  assert.equal(g.gameNumber('2020-05-05'), 1);
  assert.deepEqual([1, 7, 8].map((n) => g.setFor(n, 7)), [0, 6, 0]);
});

test('the answer and the model agree with the data', () => {
  for (const day of game.days) for (const p of day) {
    const r = g.readPair(p, game.pets);
    assert.ok(r[r.first].band < r[r.first === 'left' ? 'right' : 'left'].band);
    assert.ok(r.sure >= 0.5 && r.sure <= 1);
    assert.equal(r.sureOfTruth > 0.5, r.model === r.first);
    const lean = r.tilt.reduce((a, t) => a + t.lean, 0);
    assert.equal(lean > 0, r.model === 'left', 'the facts must add up to the side the model picked');
  }
});

test('scores', () => {
  assert.equal(g.score(pairs.map((p) => p.first), pairs), 5);
  assert.equal(g.score(pairs.map((p) => (p.first === 'left' ? 'right' : 'left')), pairs), 0);
  for (const day of game.days) {
    const all = day.map((p) => g.readPair(p, game.pets));
    assert.equal(g.modelScore(all), all.filter((p) => p.sureOfTruth > 0.5).length);
  }
});

test('streaks forgive today until it is over', () => {
  assert.equal(g.streak(['2027-01-01', '2027-01-02', '2027-01-03'], '2027-01-03'), 3);
  assert.equal(g.streak(['2027-01-01', '2027-01-02'], '2027-01-03'), 2);
  assert.equal(g.streak(['2027-01-01'], '2027-01-03'), 0);
  assert.equal(g.streak(['2026-12-31', '2027-01-01'], '2027-01-01'), 2);
  assert.equal(g.streak([], '2027-01-01'), 0);
});

test('a blind spot needs enough misses', () => {
  const miss = (lean, pick) => ({ tilt: [{ fact: 'photos', lean }, { fact: 'age', lean: lean / 2 }], pick });
  assert.equal(g.blindSpot([miss(1, 'left')]), null);
  assert.deepEqual(g.blindSpot([miss(1, 'left'), miss(-1, 'right'), miss(1, 'left'), miss(1, 'left')]), { fact: 'photos', times: 4, of: 4 });
});

test('the second look goes to the animal this player misjudged', () => {
  const slower = (p) => (p.first === 'left' ? p.right : p.left), right = pairs.map((p) => p.first);
  pairs.forEach((p, i) => { // one miss: always that pair's slower animal
    const picks = right.with(i, p.first === 'left' ? 'right' : 'left');
    assert.deepEqual(g.secondLook(picks, pairs), { pet: slower(p), missed: true });
  });
  const longest = Math.max(...pairs.map((p) => slower(p).band));
  const { pet, missed } = g.secondLook(right, pairs); // no misses: one that waited longest
  assert.equal(missed, false); assert.equal(pet.band, longest);
});

test('the shared text never gives the answers away', () => {
  const t = g.shareText({ number: 12, picks: pairs.map((p) => p.first), pairs, url: 'https://example.com' });
  assert.match(t, /me 5\/5/);
  for (const p of pairs) { assert.ok(!t.includes(p.left.name)); assert.ok(!t.includes(p.right.name)); }
});

test('time until tomorrow', () => {
  assert.equal(g.untilTomorrow(new Date(2027, 0, 1, 16, 48)), '7\u00a0h\u00a012\u00a0min');
  assert.equal(g.untilTomorrow(new Date(2027, 0, 1, 22, 0)), '2\u00a0h');
  assert.equal(g.untilTomorrow(new Date(2027, 0, 1, 23, 59, 30)), '1\u00a0min');
});

const round = { choiceMs: 3000, readMs: 2000, aim: null, right: true, sure: 0.7 };
const saved = (n, more = {}) => ({ v: game.version, set: 0, known: false, picks: Array(n).fill('left'), rounds: Array(n).fill(round), done: n === 5, ...more });

test('damaged saves are left out', () => {
  const fine = { '2027-01-01': saved(5), '2027-01-02': saved(2), '2027-01-03': saved(0), '2026-12-01': saved(5, { v: 'older', set: 40 }) };
  assert.deepEqual(g.cleanSave({ games: fine, seen: ['a:1'] }, game), { games: fine, seen: ['a:1'] });
  const bad = [saved(5, { set: 9 }), saved(5, { v: undefined }), saved(2, { done: true }), saved(2, { picks: ['left', 'up'] }), saved(2, { rounds: [round] }),
    saved(1, { rounds: [{ ...round, sure: 1 }] }), saved(1, { rounds: [{ ...round, choiceMs: null }] }), {}, null, 'x'];
  for (const x of bad) assert.deepEqual(g.cleanSave({ games: { '2027-01-01': x } }, game).games, {});
  for (const raw of [null, undefined, [], 'x', { games: null, seen: 'x' }, { games: { today: saved(5) }, seen: [1, null] }]) assert.deepEqual(g.cleanSave(raw, game), { games: {}, seen: [] });
});

test('a pair keeps its name on either side, and no pair comes twice', () => {
  const all = game.days.flat();
  for (const p of all) assert.equal(g.pairId(p), g.pairId({ left: p.right, right: p.left }));
  assert.equal(new Set(all.map(g.pairId)).size, all.length);
});

test('only the first meeting with a pair says anything about a player', () => {
  const rounds = (n) => Array(5).fill({ ...round, choiceMs: n });
  const games = Array.from({ length: 20 }, (_, i) => saved(5, { known: i % 2 === 1, rounds: rounds(i) }));
  assert.deepEqual([...new Set(g.firstTimes(games).map((r) => r.choiceMs))], [0, 2, 4, 6, 8, 10, 12, 14, 16, 18]);
  assert.equal(g.firstTimes(Array(30).fill(saved(5))).length, 14 * 5);
});

const toRounds = (e) => e.choice_ms.map((c, i) => ({ choiceMs: c, readMs: e.read_ms[i], aim: e.aim[i], right: !!e.right[i], sure: e.sure[i] }));
const example = (kind, games) => toRounds(examples.find((e) => e.kind === kind && e.games === games));
const near = (a, b, what) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-6, `${what} ${i}: ${v} and ${b[i]}`));

test('the browser check gives the same numbers as Python', () => {
  for (const e of examples) {
    const all = toRounds(e), today = all.slice(-5);
    near(pace(check.rule, today), e.pace, `${e.kind} pace`);
    near(answers(all), e.answers, `${e.kind} answers`);
    assert.deepEqual(gates(check, today, all).map(Number), e.gates, e.kind);
  }
  assert.deepEqual([0, 1].map((k) => examples.some((e) => e.gates[k])), [true, true], 'both gates are seen closing');
});

test('verdicts', () => {
  const person = example('person', 1), slow = (r) => ({ ...r, choiceMs: r.choiceMs * 20 });
  const judge = (rounds, firstTimes, more) => verdict(check, { rounds, ...more }, firstTimes);
  assert.equal(judge(person, person).counts, true);
  assert.equal(judge(person.map((r) => ({ ...r, aim: null })), person).counts, true, 'a keyboard player is a person');
  assert.equal(judge(person.map(slow), person).counts, true, 'a slow player is a person');
  assert.equal(judge(person.with(2, { ...person[2], choiceMs: 90 }), person).counts, true, 'one quick tap is no crime');
  assert.match(judge(person, person, { scripted: true }).why, /script/);
  assert.match(judge(person.map((r) => ({ ...r, choiceMs: 120 })), person).why, /faster/);
  const knows = example('knows the answers', 14);
  assert.match(judge(knows.slice(-5), knows).why, /right and wrong/);
  assert.match(judge(knows.slice(-5), knows).next, /play on/);
  assert.match(judge(person, knows, { known: true }).next, /not seen before/, 'never promise that old pairs can help');
  assert.equal(judge(knows.slice(-5), []).counts, true, 'answers to pairs seen before prove nothing');
});

test('the offline copy has a new name after every change', () => {
  assert.equal(stamped(), releaseId(), 'run: node scripts/stamp.mjs');
});
