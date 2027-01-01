import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as g from '../web/js/game.js';
import { pace, answers, gates, verdict } from '../web/js/check.js';
import { chances, toFeatures } from '../web/js/model.js';
import { cleanTrial } from '../web/js/ui.js';
import { releaseId, stamped } from '../scripts/stamp.mjs';

const read = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
const practice = read('../web/data/practice.json'), check = read('../web/data/check.json'), examples = read('./fixtures/check-examples.json');
const daily = Array.from({ length: g.DAYS }, (_, set) => read(`../web/${g.dayFile(set)}`));
const every = [...daily, ...practice.days.map((pairs) => ({ pairs, pets: practice.pets }))].map((day) => day.pairs.map((p) => g.readPair(p, day.pets)));
const pairs = every[0];

test('a new game starts at local midnight', () => {
  assert.equal(g.dateKey(new Date(2027, 0, 1, 23, 59)), '2027-01-01');
  assert.equal(g.dateKey(new Date(2027, 0, 2, 0, 0)), '2027-01-02');
});

test('game numbers run on, and the days start again after April', () => {
  assert.equal(g.gameNumber('2027-01-01'), 1);
  assert.equal(g.gameNumber('2027-03-01'), 60);
  assert.equal(g.gameNumber('2020-05-05'), 1);
  assert.deepEqual(['2027-01-01', '2027-04-30', '2027-05-01'].map((day) => g.setFor(g.gameNumber(day))), [0, 119, 0]);
});

test('the answer and the model agree with the data', () => {
  for (const r of every.flat()) {
    assert.ok(r[r.first].band < r[r.first === 'left' ? 'right' : 'left'].band);
    assert.ok(r.sure >= 0.5 && r.sure <= 1);
    assert.equal(r.sureOfTruth > 0.5, r.model === r.first);
    const lean = r.tilt.reduce((a, t) => a + t.lean, 0);
    assert.equal(lean > 0, r.model === 'left', `${r.left.name} and ${r.right.name}: the facts must add up to the side the model picked`);
  }
});

test('the fact the AI names has a bar on the side it picked', () => {
  assert.deepEqual(g.rows([{ fact: 'look', lean: 1 }, { fact: 'photos', lean: -0.25 }, { fact: 'age', lean: 0.5 }]), { photos: 0.75, age: 0.5 });
  for (const p of every.flat()) {
    const named = g.strongest(p.tilt, p.model), lean = g.rows(p.tilt)[named === 'look' ? 'photos' : named];
    assert.ok(p.model === 'left' ? lean > 0 : lean < 0, `${p.left.name} and ${p.right.name}: ${named} ${lean}`);
    for (const side of ['left', 'right']) { const fact = g.strongest(p.tilt, side); assert.ok(fact === null || fact === 'look' || fact in p.left.facts, `no word for ${fact}`); }
  }
});

test('scores', () => {
  assert.equal(g.score(pairs.map((p) => p.first), pairs), 5);
  assert.equal(g.score(pairs.map((p) => (p.first === 'left' ? 'right' : 'left')), pairs), 0);
  for (const all of every) {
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
  const pair = (lean) => ({ first: lean > 0 ? 'right' : 'left', tilt: [{ fact: 'photos', lean }, { fact: 'age', lean: lean / 2 }] });
  assert.deepEqual(g.fooledBy(['left', 'right', 'right', 'left'], [pair(1), pair(-1), pair(1), pair(1)]), ['photos', 'photos', 'photos']);
  assert.deepEqual(g.fooledBy(['left'], [{ first: 'right', tilt: [{ fact: 'photos', lean: -1 }] }]), [], 'no fact spoke for the side they picked');
  assert.equal(g.blindSpot(['photos']), null);
  assert.deepEqual(g.blindSpot(['photos', 'age', 'photos', 'photos']), { fact: 'photos', times: 3, of: 4 });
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
const saved = (n, more = {}) => ({ v: 'now', set: 0, known: false, picks: Array(n).fill('left'), rounds: Array(n).fill(round), done: n === 5, ...more });

test('damaged saves are left out', () => {
  const fine = { '2027-01-01': saved(5), '2027-01-02': saved(2), '2027-01-03': saved(0), '2026-12-01': saved(5, { v: 'older', fooled: ['age'] }) };
  assert.deepEqual(g.cleanSave({ games: fine, seen: ['a1'] }), { games: fine, seen: ['a1'] });
  const bad = [saved(5, { set: -1 }), saved(5, { fooled: 'age' }), saved(5, { fooled: [1] }), saved(5, { v: undefined }), saved(2, { done: true }), saved(2, { picks: ['left', 'up'] }), saved(2, { rounds: [round] }),
    saved(1, { rounds: [{ ...round, sure: 1 }] }), saved(1, { rounds: [{ ...round, choiceMs: null }] }), {}, null, 'x'];
  for (const x of bad) assert.deepEqual(g.cleanSave({ games: { '2027-01-01': x } }).games, {});
  for (const raw of [null, undefined, [], 'x', { games: null, seen: 'x' }, { games: { today: saved(5) }, seen: [1, null] }]) assert.deepEqual(g.cleanSave(raw), { games: {}, seen: [] });
});

test('no pair comes twice, and no animal comes back within two weeks', () => {
  const all = daily.flatMap((day) => day.pairs.map((p) => g.petsIn([p]).sort().join('+')));
  assert.equal(new Set(all).size, 5 * g.DAYS);
  for (let day = 0; day + 14 <= g.DAYS; day++) assert.equal(new Set(daily.slice(day, day + 14).flatMap((x) => g.petsIn(x.pairs))).size, 140, `from day ${day + 1}`);
});

test('a day says nothing about other days, and practice games nothing about any day', () => {
  for (const day of daily) assert.deepEqual(Object.keys(day.pets).sort(), g.petsIn(day.pairs).sort());
  assert.equal(new Set(daily.map((day) => day.version)).size, 1);
  assert.equal(practice.days.length, g.PRACTICE);
  const inPractice = new Set(Object.keys(practice.pets));
  for (const day of daily) assert.ok(g.petsIn(day.pairs).every((k) => !inPractice.has(k)));
});

test('only games with new animals say anything about a player', () => {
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
  assert.match(judge(person, knows, { known: true }).next, /all new to you/, 'never promise that other games can help');
  assert.equal(judge(knows.slice(-5), []).counts, true, 'answers about animals met before prove nothing');
});

test('the model in the browser gives the same chances as Python', () => {
  const model = read('../web/data/model.json'), cases = read('./fixtures/model-examples.json');
  assert.ok(cases.length > 20);
  for (const c of cases) {
    const x = toFeatures(c.pet);
    assert.deepEqual(x, Object.fromEntries(Object.keys(x).map((k) => [k, c.features[k]])), JSON.stringify(c.pet));
    assert.deepEqual(Object.keys(x).sort(), [...model.features].sort());
    chances(model, x).forEach((p, i) => assert.ok(Math.abs(p - c.bands[i]) < 2e-3, `${p} and ${c.bands[i]}`));
  }
});

test('odd numbers in the shelter form do no harm', () => {
  const model = read('../web/data/model.json'), pet = read('./fixtures/model-examples.json')[0].pet;
  for (const odd of [{ age: NaN }, { age: -3 }, { photos: 9999 }, { fee: NaN }, { words: 1e9 }]) {
    const c = chances(model, toFeatures({ ...pet, ...odd }));
    assert.ok(Math.abs(c.reduce((a, b) => a + b, 0) - 1) < 1e-9 && c.every((p) => p >= 0), JSON.stringify(odd));
  }
});

test('a typed-in sponsor is cleaned, and odd ones are ignored', () => {
  assert.deepEqual(cleanTrial({ name: '  Kopi   Corner ', perGame: 0.25 }), { name: 'Kopi Corner', perGame: 0.25, trial: true });
  assert.equal(cleanTrial({ name: 'x'.repeat(90), perGame: 0.1 }).name.length, 30);
  for (const x of [null, {}, 'x', { name: '', perGame: 0.1 }, { name: ' ', perGame: 0.1 }, { name: 5, perGame: 0.1 }, { name: 'A', perGame: 0 }, { name: 'A', perGame: 2 }, { name: 'A', perGame: '0.1' }, { name: 'A' }]) assert.equal(cleanTrial(x), null);
});

test('the page says so when games are sent somewhere', () => {
  const text = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');
  assert.equal(text('../web/js/settings.js').includes("COUNTER = ''"), text('../web/how.html').includes('sent nowhere'));
});

test('the offline copy has a new name after every change', () => {
  assert.equal(stamped(), releaseId(), 'run: node scripts/stamp.mjs');
});
