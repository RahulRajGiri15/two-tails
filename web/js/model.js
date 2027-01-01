// The listing model in the browser: the same trees and the same curve as twotails/model.py.
// A test compares the two number by number.

const HAIR = { short: 1, medium: 2, long: 3 }, SIZES = { small: 1, medium: 2, large: 3, 'very large': 4 };
const between = (x, lo, hi) => Math.min(hi, Math.max(lo, Number.isFinite(x) ? x : lo));

/** What a shelter types in, as the numbers the model was trained on. See twotails/features.py. */
export function toFeatures(p) {
  const age = between(p.age, 0, 120);
  return {
    age_months: age, is_baby: Number(age <= 3), photos: between(p.photos, 0, 15), has_video: Number(!!p.video), vaccinated: Number(!!p.vaccinated),
    dewormed: Number(!!p.dewormed), neutered: Number(!!p.neutered), hurt: Number(!!p.hurt), fur: HAIR[p.hair], colours: between(p.colours, 1, 3),
    mostly_black: Number(!!p.black), is_mixed: Number(!!p.mixed), size: SIZES[p.size], is_female: Number(!!p.female), fee: between(p.fee, 0, 500),
    words: between(p.words, 0, 300), is_cat: Number(p.species === 'cat'),
  };
}

export function score(model, features) {
  const x = model.features.map((f) => features[f]);
  let total = 0;
  for (const tree of model.trees) {
    let node = tree[0];
    while (Array.isArray(node)) node = tree[x[node[0]] <= node[1] ? node[2] : node[3]];
    total += node;
  }
  return total;
}

/** Chance of each waiting time: the same day, the first week, 8 to 30 days, 1 to 3 months, still waiting after 100 days. */
export function chances(model, features) {
  const s = model.slope * score(model, features), by = [0, ...model.cuts.map((c) => 1 / (1 + Math.exp(-(c + s)))), 1];
  return by.slice(1).map((x, i) => x - by[i]);
}
