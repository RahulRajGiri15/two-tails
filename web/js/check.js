// The bot check, the same sums as twotails/botcheck.py. A test compares the two number by number.

const sum = (v) => v.reduce((a, b) => a + b, 0), mean = (v) => sum(v) / v.length;
const std = (v) => { const m = mean(v); return Math.sqrt(mean(v.map((x) => (x - m) ** 2))); };
const spread = (v) => std(v) / Math.max(mean(v), 1);

/** Assumed chance that a person gets a pair right, from the chance the model gave the real answer. */
export const humanRightChance = (sure) => 1 / (1 + Math.exp(-(0.75 * Math.log(sure / (1 - sure)) + 0.1)));

/** Quick choices, unevenness of choosing and of reading, and spread of the taps, in one game. */
export function pace(rule, rounds) {
  const aim = rounds.map((r) => r.aim);
  return [
    rounds.filter((r) => r.choiceMs < rule.quick_ms).length, spread(rounds.map((r) => r.choiceMs)), spread(rounds.map((r) => r.readMs)),
    aim.includes(null) ? null : std(aim), // no tap position on a keyboard, and that is no evidence either way
  ];
}

/** How the answers sit next to what we expect of people: too many right, and right on the easy pairs. */
export function answers(rounds) {
  const q = rounds.map((r) => humanRightChance(r.sure)), right = rounds.map((r) => Number(r.right));
  const v = q.map((x) => x * (1 - x)), mq = mean(q), mr = mean(right), w = q.map((x) => x - mq);
  return [
    (sum(right) - sum(q)) / Math.sqrt(sum(v)),
    sum(w.map((x, i) => x * (right[i] - mr))) / Math.sqrt(Math.max(sum(w.map((x, i) => x * x * v[i])), 1e-9)),
  ];
}

const badPace = (rule, [quick, choice, read, aim]) => quick >= rule.quick_picks || (choice < rule.even && read < rule.even) || (aim !== null && aim < rule.same_spot);

function unlikePeople({ middle, unmix, limit }, m) {
  const d = m.map((x, i) => x - middle[i]);
  return Math.hypot(...unmix[0].map((_, k) => sum(d.map((x, i) => x * unmix[i][k])))) > limit;
}

/** Two gates: [today's pace is unlike people, the answers so far are unlike people]. */
export function gates(check, today, firstTimes) {
  // Compared with people who played as many games.
  const usual = check.usual[Math.min(firstTimes.length / 5, Object.keys(check.usual).length)];
  return [badPace(check.rule, pace(check.rule, today)), firstTimes.length > 0 && unlikePeople(usual, answers(firstTimes))];
}

/**
 * Does today's game count? play: today's game. firstTimes: the rounds of up to 14 games in which
 * every animal was new to the player, because people remember answers.
 */
export function verdict(check, play, firstTimes) {
  const fresh = 'If you are one, tomorrow starts fresh.';
  if (play.scripted) return { counts: false, why: 'The choices came from a script, not from a person.', next: fresh };
  const [badToday, oddAnswers] = gates(check, play.rounds, firstTimes);
  if (badToday) return { counts: false, why: 'The choices came faster, or more evenly, than people manage.', next: fresh };
  if (oddAnswers) return { counts: false, why: 'The right and wrong answers so far do not look like a person guessing.', next: play.known ? 'Only games with pets that are all new to you can change this result, and this test version has few of those after two weeks.' : 'If you are one, play on: luck evens out over more games with new pets.' };
  return { counts: true, why: '', next: '' };
}
