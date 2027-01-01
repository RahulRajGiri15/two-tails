import json
from pathlib import Path

import numpy as np
import pytest

from twotails import botcheck as b
from twotails import export_game

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def check():
    return b.learn(n=1500, seed=3)


def caught(check, kind, games, n=300):
    return check.is_bot(*b.simulate(np.random.default_rng(9), n, games, kind), games).mean()


@pytest.mark.parametrize("games", [1, 2, 4, 7, 10, 13, 14])
def test_few_people_are_held(check, games):
    assert caught(check, None, games, 800) < .035


@pytest.mark.parametrize("kind", ["instant", "steady"])
def test_clumsy_bots_fail_in_their_first_game(check, kind):
    assert caught(check, kind, 1) > .98


def test_knowing_the_answers_gives_a_bot_away_within_a_week(check):
    assert caught(check, "knows the answers", 1) < .2, "one perfect game is not proof, people manage it too"
    assert caught(check, "knows the answers", 7) > .95


@pytest.mark.parametrize("kind", ["guesses at random", "human score"])
def test_a_copycat_is_found_by_its_answers_over_time(check, kind):
    assert caught(check, kind, 14) > caught(check, kind, 1) + .2


def test_missing_the_hard_pairs_is_what_simulated_people_do():
    r = np.random.default_rng(0)
    people, copies = b.simulate(r, 200, 14)[1], b.simulate(r, 200, 14, "human score")[1]
    assert people[:, 1].mean() > copies[:, 1].mean() + 1


def held_people(check, change, n=600):
    """Share of people held in their first game after something about them is changed."""
    r, held = np.random.default_rng(4), []
    for _ in range(n):
        p = b.person(r, 1)
        change(p, r)
        held.append(check.is_bot(b.pace(p), b.answers(p), 1)[0])
    return np.mean(held)


@pytest.mark.parametrize("times", [.35, 12])
def test_quick_and_slow_people_are_still_people(check, times):
    def change(p, r):
        p.choice_ms, p.read_ms = p.choice_ms * times, p.read_ms * times
    assert held_people(check, change) < .05


def test_one_quick_tap_is_no_crime(check):
    def change(p, r):
        p.choice_ms[r.integers(5)] = 200
    assert held_people(check, change) < .1


def test_a_rushed_game_is_forgotten_the_next_day():
    p = b.person(np.random.default_rng(0), 2)
    p.choice_ms[:5] = 100
    rushed = b.Plays(*(v[:5] for v in (p.choice_ms, p.read_ms, p.aim, p.right, p.sure)))
    assert b.bad_pace(b.pace(rushed))[0] and not b.bad_pace(b.pace(p))[0]


def test_always_the_same_spot_is_a_bot():
    p = b.person(np.random.default_rng(0), 1)
    assert not b.bad_pace(b.pace(p))[0]
    p.aim[:] = .2
    assert b.bad_pace(b.pace(p))[0]


def test_answers_are_compared_with_people_who_played_as_much(check):
    so_far = b.answers(b.bot(np.random.default_rng(0), 7, "knows the answers"))
    today = b.pace(b.person(np.random.default_rng(0), 1))
    for games, size in [(0, 1), (2, 2), (6, 6), (99, 14)]:
        u = check.usual[size]
        assert check.reasons(today, so_far, games)[0, 1] == (u.distance(so_far)[0] > u.limit)


def test_unknown_bot_kind():
    with pytest.raises(ValueError):
        b.bot(np.random.default_rng(0), 1, "nobody")


def test_the_files_on_the_site_come_from_this_code(usual_people):
    """If this fails, run: python -m twotails.export_game --only check"""
    check, examples = export_game.export_check(usual_people)
    saved = json.loads((ROOT / "web" / "data" / "check.json").read_text(encoding="utf-8"))
    assert saved["rule"] == check["rule"]
    for size, u in saved["usual"].items():
        for k, v in u.items():
            # The sign of each direction may differ between computers. The distance does not use it.
            assert np.abs(v) == pytest.approx(np.abs(check["usual"][size][k]), abs=1e-3)
    for old, new in zip(saved["caught"], check["caught"], strict=True):
        assert (old["games"], old["bot"]) == (new["games"], new["bot"])
        assert [old[k] for k in ("caught", "simple_rule", "people_held")] == pytest.approx([new[k] for k in ("caught", "simple_rule", "people_held")], abs=.005)
    fixture = json.loads((ROOT / "tests" / "fixtures" / "check-examples.json").read_text(encoding="utf-8"))
    for old, new in zip(fixture, examples, strict=True):
        assert (old["kind"], old["games"], old["gates"]) == (new["kind"], new["games"], new["gates"])
        assert old["pace"] + old["answers"] == pytest.approx(new["pace"] + new["answers"], abs=1e-6)
    page = (ROOT / "web" / "how.html").read_text(encoding="utf-8")
    assert export_game.fill(page, "bots", export_game.bot_rows(saved["caught"])) == page
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = [[r["caught"] for r in saved["caught"] if r["bot"] == kind] for kind in b.KINDS]
    for row in rows + [[r["people_held"] for r in saved["caught"] if r["bot"] == "instant"]]:
        assert "| " + " | ".join(f"{v:.0%}" for v in row) + " |" in readme
