import { guesses } from './counter.js';
import { readPair } from './game.js';
import { chances, toFeatures } from './model.js';
import { $, h, load, percent, photo, worker } from './ui.js';

const form = $('form');
let model, waiting;

function typed() {
  const num = (id) => $(id).valueAsNumber, tick = (id) => $(id).checked, colours = $('colours').value;
  return {
    name: $('name').value.trim() || 'Your pet', species: $('species').value, age: num('age'), photos: num('photos'), words: num('words'), fee: num('fee'),
    size: $('size').value, hair: $('hair').value, colours: colours === 'black' ? 1 : Number(colours), black: colours === 'black',
    female: tick('female'), mixed: !tick('pure'), vaccinated: tick('vaccinated'), dewormed: tick('dewormed'), neutered: tick('neutered'), hurt: tick('hurt'),
  };
}

/** Shows the line of pets, the longest wait first, and gives it back in that order. */
function draw(pets) {
  const line = [...pets].sort((a, b) => b.waits - a.waits);
  $('line').replaceChildren(...line.map((p) => h('li', { class: p.mine ? 'is-mine' : null }, p.mine ? h('span', { class: 'line__blank', 'aria-hidden': 'true' }, [...p.name][0]) : photo(p, { alt: '', loading: 'lazy' }),
    h('b', {}, p.name), h('span', { class: 'line__bar', 'aria-hidden': 'true', style: { '--share': p.waits } }), h('span', {}, percent(p.waits)))));
  return line;
}

function show() {
  const wrong = form.querySelector('input:invalid');
  if (wrong) { $('answer').textContent = `“${wrong.labels[0].textContent}” needs a whole number from ${wrong.min} to ${Number(wrong.max).toLocaleString('en')}.`; draw(waiting); return; }
  const pet = typed(), waits = chances(model, toFeatures(pet))[4];
  const at = draw([...waiting, { name: pet.name, waits, mine: true }]).findIndex((p) => p.mine);
  $('answer').textContent = `${pet.name} has a ${percent(waits)} chance of still waiting after 100 days. That makes ${pet.female ? 'her' : 'him'} number ${at + 1} in line.`;
}

/** The pairs fewest people got, worst first. */
function hardest(game, shares) {
  return game.days.flatMap((day, d) => (shares[d] ? day.map((p, i) => ({ ...readPair(p, game.pets), share: shares[d][i] })) : [])).sort((a, b) => a.share - b.share).slice(0, 5);
}

load('data/model.json', 'data/game.json').then(async ([m, game]) => {
  model = m;
  waiting = Object.values(game.pets).filter((p) => p.band === 4);
  form.addEventListener('input', show); form.addEventListener('submit', (e) => e.preventDefault());
  show();
  const real = await guesses(game.version);
  if (!real?.some(Boolean)) return;
  $('guess-note').textContent = 'The five hardest pairs so far, counted from real games.';
  $('guesses').replaceChildren(...hardest(game, real).map((p) => h('tr', {}, h('th', { scope: 'row' }, `${p[p.first].name} before ${p[p.first === 'left' ? 'right' : 'left'].name}`), h('td', {}, percent(p.share)))));
}).catch((e) => { console.error(e); $('answer').textContent = 'The AI did not load. Check your connection, then open this page again.'; });
worker();
