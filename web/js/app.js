import * as g from './game.js';
import { verdict } from './check.js';

// The sponsor and the shelter are invented. Real ones would come from a small settings file.
const SPONSOR = { name: 'Kampung Kibble', shelter: 'Rumah Ekor', perGame: 'RM 0.10' };
const LABELS = { age: 'Age', breed: 'Breed', coat: 'Coat', gender: 'Sex', size: 'Size', care: 'Care', photos: 'Photos', story: 'Story', fee: 'Fee' };
const SPOKEN = { age: 'age', breed: 'breed', coat: 'coat', gender: 'sex', size: 'size', care: 'care', photos: 'the number of photos', story: 'the length of the story', fee: 'the fee' };
const KEY = 'two-tails.1';

const $ = (id) => document.getElementById(id);
const stage = $('stage'), head = $('head'), question = $('question'), sub = $('sub');

/** Build an element. Text always goes in as text, never as HTML. */
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat().filter((x) => x != null && x !== false));
  return el;
}

function mark(good) {
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', good ? 'M3 8.5 6.5 12 13 4.5' : 'M4 4l8 8M12 4l-8 8'); svg.append(path);
  return svg;
}
const pip = (state) => h('span', { class: `pip${state ? ` pip--${state}` : ''}` }, state === 'right' || state === 'wrong' ? [mark(state === 'right'), h('span', { class: 'visually-hidden' }, state)] : null);

const memory = {
  read() { try { return g.cleanSave(JSON.parse(localStorage.getItem(KEY)), data); } catch { return { games: {}, seen: [] }; } },
  write(v) { try { localStorage.setItem(KEY, JSON.stringify(v)); } catch { /* private mode: play on without saving */ } },
};

const params = new URLSearchParams(location.search);
const today = g.dateKey();
let data, check, set, practice, pairs, play, drawnAt = 0, shownAt = 0;
const pairIds = () => data.days[set].map(g.pairId);

const outcome = (band) => (band === 4 ? 'Still waiting after 100 days' : `Home ${data.bands[band]}`);
const looks = (pet) => `${pet.name}, a ${pet.species}, ${pet.facts.coat.toLowerCase()}`;
const photo = (pet, extra = {}) => h('img', { src: `img/${pet.id}-s.webp`, srcset: `img/${pet.id}-s.webp 400w, img/${pet.id}.webp 720w`, sizes: '(min-width: 75rem) 340px, (min-width: 44rem) 30vw, 46vw', width: 400, height: 500, alt: looks(pet), ...extra });

function scoreboard(asking = false) {
  const at = play.picks.length, line = (name, good) => h('div', { class: 'score__row' }, h('span', {}, name), pairs.map((p, i) => pip(i < at ? (good(p, i) ? 'right' : 'wrong') : i === at && asking && name === 'You' ? 'now' : '')));
  head.querySelector('.score')?.remove();
  head.append(h('div', { class: 'score', role: 'group', 'aria-label': 'You against the AI' }, line('You', (p, i) => play.picks[i] === p.first), line('AI', (p) => p.model === p.first)));
}

function save() {
  const m = memory.read();
  m.seen = [...new Set([...m.seen, ...pairIds()])];
  if (!practice) m.games[today] = play;
  for (const k of Object.keys(m.games).sort().slice(0, -60)) delete m.games[k];
  memory.write(m);
}

function facts(p, answered) {
  const most = Math.max(...p.tilt.map((t) => Math.abs(t.lean)), 0.001);
  const pull = (key, side) => {
    const t = answered && p.tilt.find((x) => x.fact === key);
    if (!t || (side === 'left' ? t.lean <= 0 : t.lean >= 0)) return null;
    return [h('span', { class: 'pull', 'aria-hidden': 'true', style: { '--pull': Math.abs(t.lean) / most, '--i': Object.keys(LABELS).indexOf(key) } }), h('span', { class: 'visually-hidden' }, `, pulls towards ${p[side].name}`)];
  };
  const rows = Object.entries(LABELS).map(([k, label]) => h('tr', {}, h('td', {}, p.left.facts[k], pull(k, 'left')), h('th', { scope: 'row' }, label), h('td', {}, p.right.facts[k], pull(k, 'right'))));
  return h('table', {}, h('colgroup', {}, h('col'), h('col', { class: 'mid' }), h('col')), h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, p.left.name), h('th', { scope: 'col' }, 'Fact'), h('th', { scope: 'col' }, p.right.name))), h('tbody', {}, rows));
}

function ask() {
  const at = play.picks.length, p = pairs[at];
  question.textContent = 'Which one found a home first?';
  if (at > 0 || practice) sub.textContent = `${practice ? 'Practice game, pair' : 'Pair'} ${at + 1} of ${g.ROUNDS}`;
  scoreboard(true);
  const pet = (side) => h('button', { class: 'pet', type: 'button', 'data-side': side, 'aria-label': `Choose ${looks(p[side])}`, onclick: (e) => choose(side, e) }, h('span', { class: 'pet__photo' }, photo(p[side], { fetchpriority: 'high' })), h('span', { class: 'pet__name' }, p[side].name));
  const note = (side) => h('p', { class: 'note', 'data-side': side }, p[side].note);
  const el = h('div', { class: 'pair' }, pet('left'), h('div', { class: 'facts' }, facts(p, false), h('div', { class: 'after' })), pet('right'), note('left'), note('right'));
  stage.replaceChildren(el);
  drawnAt = performance.now(); shownAt = 0;
  // The clock starts when both photos can be seen, or after a second and a half on a slow line.
  const ready = Promise.all([...el.querySelectorAll('img')].map((i) => i.decode().catch(() => {})));
  Promise.race([ready, new Promise((r) => setTimeout(r, 1500))]).then(() => { if (el.isConnected) shownAt ||= performance.now(); });
  for (const next of pairs.slice(at + 1, at + 2)) for (const q of [next.left, next.right]) photo(q);
}

function choose(side, e) {
  const at = play.picks.length, p = pairs[at], now = performance.now();
  if (!p || stage.querySelector('.pair')?.classList.contains('is-answered')) return;
  const box = e?.currentTarget?.getBoundingClientRect?.(), pointed = e?.detail > 0 && box;
  play.picks.push(side);
  play.rounds.push({ choiceMs: Math.round(now - (shownAt || drawnAt)), readMs: 0, at: Date.now(), aim: pointed ? Math.round(1000 * Math.abs((e.clientX - box.left) / box.width - 0.5)) / 1000 : null, right: side === p.first, sure: p.sureOfTruth });
  if (e && !e.isTrusted) play.scripted = true;
  save();
  reveal(at);
}

function reveal(at) {
  const p = pairs[at], pick = play.picks[at], good = pick === p.first, slow = p.first === 'left' ? 'right' : 'left', el = stage.querySelector('.pair');
  question.textContent = `${good ? 'Yes' : 'No'}, ${p[p.first].name} went first.`;
  sub.textContent = p[slow].band === 4 ? `${p[slow].name} was still waiting after 100 days.` : `${p[slow].name} found a home ${data.bands[p[slow].band]}.`;
  scoreboard();
  el.classList.add('is-answered', 'is-fresh');
  for (const side of ['left', 'right']) {
    const b = el.querySelector(`.pet[data-side="${side}"]`);
    b.setAttribute('aria-disabled', 'true'); b.setAttribute('aria-pressed', String(side === pick)); b.setAttribute('aria-label', `${p[side].name}. ${outcome(p[side].band)}`);
    b.querySelector('.pet__photo').append(h('span', { class: `tag tag--${p[side].band === 4 ? 'waiting' : 'home'}` }, outcome(p[side].band)));
    if (side === pick) b.querySelector('.pet__name').append(h('small', {}, 'Your pick'));
  }
  const why = SPOKEN[g.strongest(p.tilt, p.model)], last = at === g.ROUNDS - 1;
  const modelLine = `The AI ${p.model === pick ? 'also ' : ''}picked ${p[p.model].name}. It was ${Math.round(p.sure * 100)}% sure, mostly because of ${why}.`, more = at === 0 && ' The blue bars show what pulled it.';
  const next = h('button', { class: 'btn btn--go', type: 'button', onclick: go }, last ? 'See the result' : 'Next pair');
  el.querySelector('.facts').replaceChildren(facts(p, true), h('div', { class: 'after' }, h('p', {}, modelLine, more && h('span', { class: 'after__more' }, more)), next));
  $('say').textContent = `${question.textContent} ${sub.textContent} ${modelLine}`;
  next.focus({ preventScroll: true });
  if (scrollY > 0) scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}

/** Time spent on the answer. Uses the wall clock, so it still works after the page was reloaded. */
function closeRound() {
  const last = play.rounds.at(-1);
  if (last && !last.readMs) last.readMs = Math.max(1, Date.now() - (last.at ?? Date.now()));
}

function go() {
  closeRound();
  if (play.picks.length < g.ROUNDS) { save(); ask(); question.focus({ preventScroll: true }); scrollTo({ top: 0 }); return; }
  if (!play.done) {
    play.done = true;
    if (!practice) {
      const { games } = memory.read(), before = Object.keys(games).filter((k) => k < today && games[k].done).sort().map((k) => games[k]);
      Object.assign(play, verdict(check, play, g.firstTimes([...before, play])));
    }
  }
  save(); finish(); question.focus({ preventScroll: true }); scrollTo({ top: 0 });
}

function finish() {
  document.querySelector('.field').classList.add('is-end');
  const mine = g.score(play.picks, pairs), model = g.modelScore(pairs), games = memory.read().games, number = g.gameNumber(today);
  question.textContent = mine > model ? `You got ${mine}. You beat the AI.` : mine === model ? `You got ${mine}. So did the AI.` : `You got ${mine}. The AI got ${model}.`;
  sub.textContent = practice ? 'Practice games are for fun. They pay nothing.' : g.dateKey() === today ? `Game ${number} done. The next five pairs come in ${g.untilTomorrow()}.` : `Game ${number} done. `;
  if (!practice && g.dateKey() !== today) sub.append(h('a', { href: './' }, 'The next five pairs are ready.'));
  scoreboard();
  const look = g.secondLook(play.picks, pairs), she = look.pet.she;
  const misses = Object.values(games).filter((x) => x.done && x.v === data.version).flatMap((x) => x.picks.map((pick, i) => ({ pick, pair: g.readPair(data.days[x.set][i], data.pets) }))).filter((x) => x.pick !== x.pair.first).map((x) => ({ tilt: x.pair.tilt, pick: x.pick }));
  const spot = g.blindSpot(misses);

  const money = practice ? null : h('div', {},
    h('p', { class: 'money' }, play.counts ? `${SPONSOR.name} pays ${SPONSOR.perGame} to ${SPONSOR.shelter} for your game.` : 'We could not count this game.'),
    h('p', { class: 'small' }, play.counts ? 'All of this is made up while we test, and no money moves. Your score changes nothing: every finished game pays the same.' : `${play.why} Sponsors only pay for people. ${play.next}`));
  const said = h('p', { class: 'small', role: 'status' });
  const share = h('button', { class: 'btn btn--go', type: 'button', onclick: async () => {
    const text = g.shareText({ number: practice ? `practice ${set + 1}` : number, picks: play.picks, pairs, url: location.origin + location.pathname });
    try {
      if (navigator.share && matchMedia('(pointer: coarse)').matches) await navigator.share({ text });
      else { await navigator.clipboard.writeText(text); said.textContent = 'Copied. The names are not in it, so nobody’s game is spoiled.'; }
    } catch (err) { if (err?.name !== 'AbortError') said.textContent = 'Your browser did not allow copying.'; }
  } }, 'Share my result');

  const recap = h('table', { class: 'recap' }, h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'Home first'), h('th', { scope: 'col' }, 'You'), h('th', { scope: 'col' }, 'AI'))),
    h('tbody', {}, pairs.map((p, i) => { const a = p[p.first], b = p[p.first === 'left' ? 'right' : 'left']; return h('tr', {}, h('td', {}, h('div', { class: 'recap__pair' }, photo(a, { alt: '', sizes: '48px' }), h('span', {}, h('b', {}, a.name), ` before ${b.name}`))), h('td', {}, pip(play.picks[i] === p.first ? 'right' : 'wrong')), h('td', {}, pip(p.model === p.first ? 'right' : 'wrong'))); })));

  const status = h('p', { role: 'status' });
  const card = h('aside', { class: 'look', 'aria-label': `A second look at ${look.pet.name}` },
    h('div', { class: 'look__photo' }, photo(look.pet, { sizes: '(min-width: 44rem) 40vw, 92vw' }), h('span', { class: `tag tag--${look.pet.band === 4 ? 'waiting' : 'home'}` }, outcome(look.pet.band))),
    h('div', { class: 'look__words' }, h('h2', {}, `Give ${look.pet.name} a second look`), h('p', {}, `${look.missed ? `You thought ${she ? 'she' : 'he'} would go first. ` : ''}${look.pet.note}`),
      h('button', { class: 'btn', type: 'button', onclick: () => { status.textContent = 'This is a test version. Nothing was paid.'; } }, `Give RM 5 for pets like ${she ? 'her' : 'him'}`), status));

  const others = h('section', { class: 'practice' }, h('h2', {}, 'Play a practice game'), h('div', { class: 'row' }, data.days.map((_, i) => h('a', { class: 'btn', href: `?practice=${i + 1}`, 'aria-label': `Practice game ${i + 1}`, 'aria-current': practice && i === set ? 'true' : null }, String(i + 1))), practice ? h('a', { class: 'btn', href: './' }, 'Today’s game') : null));
  stage.replaceChildren(h('div', { class: 'end' }, h('div', { class: 'end__main' }, money, h('div', {}, h('div', { class: 'row' }, share), said), recap, spot ? h('p', { class: 'small' }, `What has fooled you most so far: ${SPOKEN[spot.fact]}, in ${spot.times} of ${spot.of} misses.`) : null), card, others));
  showStreak();
}

function showStreak() {
  const games = memory.read().games, n = g.streak(Object.keys(games).filter((k) => games[k].done), today);
  $('streak').hidden = n < 2; $('streak').textContent = `${n} days in a row`;
}

document.addEventListener('keydown', (e) => {
  const side = { ArrowLeft: 'left', ArrowRight: 'right' }[e.key];
  if (!side || e.altKey || e.ctrlKey || e.metaKey || !stage.querySelector('.pair:not(.is-answered):not(.is-loading)')) return;
  e.preventDefault(); choose(side, { isTrusted: e.isTrusted });
});

async function start() {
  const get = async (f) => { const r = await fetch(f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); };
  [data, check] = await Promise.all([get('data/game.json'), get('data/check.json')]);
  const wanted = Number(params.get('practice'));
  practice = Number.isInteger(wanted) && wanted >= 1 && wanted <= data.days.length;
  const memo = memory.read(), last = memo.games[today], saved = practice || last?.v !== data.version ? null : last;
  set = practice ? wanted - 1 : saved?.set ?? g.setFor(g.gameNumber(today), data.days.length);
  pairs = data.days[set].map((p) => g.readPair(p, data.pets));
  play = saved ?? { v: data.version, set, known: pairIds().some((x) => memo.seen.includes(x)), picks: [], rounds: [], done: false };
  showStreak();
  if (play.done) finish(); else if (play.picks.length === g.ROUNDS) go(); else { closeRound(); ask(); }
}

// A tab left open overnight moves on to the new day, but never in the middle of a game.
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && play && !practice && g.dateKey() !== today && (play.done || !play.picks.length)) location.reload();
});

start().catch((e) => {
  console.error(e);
  question.textContent = 'The pets did not load.'; sub.textContent = '';
  stage.replaceChildren(h('div', { class: 'notice' }, h('p', {}, 'Check your connection, then try again.'), h('p', {}, h('button', { class: 'btn btn--go', type: 'button', onclick: () => location.reload() }, 'Try again'))));
});

if ('serviceWorker' in navigator && (!/^(localhost|127\.)/.test(location.hostname) || params.has('offline'))) navigator.serviceWorker.register('sw.js');
