"""Decide which finished games count, so a sponsor only pays for people.

There are no real play logs yet. People and bots are simulated below, and every assumption is
written down. The scores say how the check does against this simulation, not in real life.

Two gates:

1. Pace, on today's game alone: too fast, too even, or every tap on the same spot. It is a plain
   rule. A learned model of human timing was tried too. It caught little extra, and it stopped
   people who are simply quick. One rushed game never follows a person around.
2. Answers, over the last 14 games. The listing model knows how hard each pair is, and we expect
   people to miss hard pairs more often than easy ones. A bot that guesses at random misses both
   the same, and a bot that knows the answers misses none. A few games cannot show this. Two weeks
   can. Only games with animals that are new to the player count, because people remember answers.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ROUNDS = 5
# The answers gate looks back this many games. The tables show four points on the way.
LOOK_BACK = 14
SHOWN = (1, 3, 7, 14)
RULE = {"quick_ms": 500, "quick_picks": 2, "even": 0.1, "same_spot": 0.005}
KINDS = ("instant", "steady", "knows the answers", "guesses at random", "human score")


def human_right_chance(sure: np.ndarray, skill: float = 0.0) -> np.ndarray:
    """Assumed chance that a person is right on a pair.

    Weaker than the model, but pulled by the same facts. To be replaced by real plays.
    """
    return 1 / (1 + np.exp(-(0.75 * np.log(sure / (1 - sure)) + 0.1 + skill)))


@dataclass
class Plays:
    """Everything one player did: one row per round, games stacked, today's game last."""
    choice_ms: np.ndarray
    read_ms: np.ndarray
    aim: np.ndarray
    right: np.ndarray
    sure: np.ndarray


def first(p: Plays, games: int) -> Plays:
    n = games * ROUNDS
    return Plays(p.choice_ms[:n], p.read_ms[:n], p.aim[:n], p.right[:n], p.sure[:n])


def pair_sureness(r: np.random.Generator, n: int) -> np.ndarray:
    """Chance, by the model, of the animal that really went first. Below a half on upsets."""
    ladder = np.tile([0.85, 0.76, 0.69, 0.62, 0.55], n) + r.normal(0, 0.02, n * ROUNDS)
    ladder = np.clip(ladder, .51, .95)
    return np.where(r.random(len(ladder)) < ladder, ladder, 1 - ladder)


def person(r: np.random.Generator, games: int) -> Plays:
    n = games * ROUNDS
    sure = pair_sureness(r, games)
    hard = 1 - np.abs(2 * sure - 1)
    pace, habit = r.normal(np.log(5200), .45), r.uniform(.25, .6)
    choice = 250 + np.exp(r.normal(pace + .25 * hard, habit, n))
    choice = np.where(r.random(n) < .04, choice * r.uniform(3, 12, n), choice)  # looked away
    choice = np.where(r.random(n) < .03, r.uniform(250, 900, n), choice)        # a snap choice, or a slip
    read = 200 + np.exp(r.normal(r.normal(np.log(3000), .6), r.uniform(.3, .7), n))
    aim = np.abs(r.normal(0, r.uniform(.08, .28), n))
    right = r.random(n) < human_right_chance(sure, r.normal(0, .35))
    return Plays(choice, read, aim, right, sure)


def bot(r: np.random.Generator, games: int, kind: str) -> Plays:
    """The last three kinds copy human timing and taps, and differ only in how they answer."""
    n = games * ROUNDS
    like, coin = person(r, games), r.random(n) < .5
    if kind == "instant":
        return Plays(r.uniform(20, 400, n), r.uniform(20, 300, n), np.zeros(n) + r.uniform(0, .03), coin, like.sure)
    if kind == "steady":
        a, b = r.uniform(1500, 7000), r.uniform(800, 4000)
        return Plays(a + r.uniform(0, 300, n), b + r.uniform(0, 200, n), r.uniform(0, .05, n), coin, like.sure)
    if kind == "knows the answers":
        like.right = np.ones(n, bool)
    elif kind == "guesses at random":
        like.right = coin
    elif kind == "human score":  # right as often as people, but no more often on the easy pairs
        like.right = r.random(n) < human_right_chance(like.sure).mean()
    else:
        raise ValueError(kind)
    return like


def pace(p: Plays) -> np.ndarray:
    """Quick choices, unevenness of choosing and of reading, and spread of the taps, in today's game."""
    spread = lambda v: float(np.std(v[-ROUNDS:]) / max(np.mean(v[-ROUNDS:]), 1.0))
    return np.array([(p.choice_ms[-ROUNDS:] < RULE["quick_ms"]).sum(), spread(p.choice_ms), spread(p.read_ms), float(np.std(p.aim[-ROUNDS:]))])


def answers(p: Plays) -> np.ndarray:
    """How a player's answers sit next to what we expect of people, in standard steps.

    First: more right answers than people get on these pairs.
    Second: easy pairs right more often than hard ones, which is what people do.
    """
    q = human_right_chance(p.sure)
    var = q * (1 - q)
    w = q - q.mean()
    return np.array([(p.right.sum() - q.sum()) / np.sqrt(var.sum()),
                     (w * (p.right - p.right.mean())).sum() / np.sqrt(max((w ** 2 * var).sum(), 1e-9))])


def bad_pace(m: np.ndarray) -> np.ndarray:
    """The plain rule most sites would use. Being slow, or pausing, is never suspicious."""
    quick, choice, read, aim = np.atleast_2d(m).T
    return (quick >= RULE["quick_picks"]) | ((choice < RULE["even"]) & (read < RULE["even"])) | (aim < RULE["same_spot"])


@dataclass
class Usual:
    """What people's answers look like, and how far from that is too far."""
    middle: np.ndarray
    unmix: np.ndarray
    limit: float = 0.0

    @classmethod
    def learn(cls, people: np.ndarray, held: float) -> "Usual":
        """Learn the usual spread from half the people, set the limit on the other half.

        It never learns from bots, because a new bot would not look like the ones we thought of.
        """
        half = len(people) // 2
        w, v = np.linalg.eigh(np.cov(people[:half].T))
        u = cls(people[:half].mean(0), v / np.sqrt(w))
        u.limit = float(np.quantile(u.distance(people[half:]), 1 - held))
        return u

    def distance(self, m: np.ndarray) -> np.ndarray:
        """Distance from the middle, in people-sized steps, with linked measures untangled."""
        return np.sqrt((((np.atleast_2d(m) - self.middle) @ self.unmix) ** 2).sum(1))


@dataclass
class BotCheck:
    """Today's game is held when either gate says "not like a person".

    Answers are compared with people who played as many games: usual has one entry per number of games.
    """
    usual: dict[int, Usual]

    def reasons(self, today: np.ndarray, so_far: np.ndarray, games: int) -> np.ndarray:
        """One row per player, one column per gate. games counts the ones in so_far."""
        u = self.usual[min(max(games, 1), LOOK_BACK)]
        return np.column_stack([bad_pace(today), u.distance(so_far) > u.limit])

    def is_bot(self, today: np.ndarray, so_far: np.ndarray, games: int) -> np.ndarray:
        return self.reasons(today, so_far, games).any(1)


def simulate(r: np.random.Generator, n: int, games: int, kind: str | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Pace of today's game and answers so far, for n players who have played this many games."""
    plays = [person(r, games) if kind is None else bot(r, games, kind) for _ in range(n)]
    return np.array([pace(p) for p in plays]), np.array([answers(p) for p in plays])


def learn(n: int = 4000, seed: int = 1, held: float = 0.01) -> BotCheck:
    """held is the share of people we accept to stop by mistake."""
    r = np.random.default_rng(seed)
    people = [person(r, LOOK_BACK) for _ in range(n)]
    return BotCheck({g: Usual.learn(np.array([answers(first(p, g)) for p in people]), held) for g in range(1, LOOK_BACK + 1)})


def run(check: BotCheck | None = None, n: int = 2000, seed: int = 0) -> list[dict]:
    """How many bots are caught after 1, 3, 7 and 14 games, and how many new people are held."""
    r, check = np.random.default_rng(seed), check or learn()
    share = lambda v: round(float(v.mean()), 3)
    rows = []
    for g in SHOWN:
        people = share(check.is_bot(*simulate(r, n, g), g))
        for k in KINDS:
            today, so_far = simulate(r, n // 2, g, k)
            rows.append({"games": g, "bot": k, "caught": share(check.is_bot(today, so_far, g)),
                         "simple_rule": share(bad_pace(today)), "people_held": people})
    return rows
