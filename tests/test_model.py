import itertools

import numpy as np
import pandas as pd
import pytest

from twotails import data, evaluate, pairs, report
from twotails.explain import tilt
from twotails.model import ListingModel, band_to_target, chance_first, fit_cuts, bands_from_score


def slow_pair_accuracy(score, band, species, gap):
    right = total = 0
    for i, j in itertools.combinations(range(len(band)), 2):
        if species[i] == species[j] and abs(band[i] - band[j]) >= gap:
            fast, slow = (i, j) if band[i] < band[j] else (j, i)
            right += 1.0 if score[fast] > score[slow] else 0.5 if score[fast] == score[slow] else 0
            total += 1
    return right / total


@pytest.mark.parametrize("gap", [1, 2, 3])
def test_pair_accuracy_matches_counting_by_hand(gap):
    r = np.random.default_rng(gap)
    score, band, species = r.integers(0, 9, 80).astype(float), r.integers(0, 5, 80), r.integers(1, 3, 80)
    assert evaluate.pair_accuracy(score, band, species, gap) == pytest.approx(slow_pair_accuracy(score, band, species, gap))


def test_a_coin_flip_scores_half_and_the_truth_scores_all(ready):
    band = ready[1]
    assert evaluate.pair_accuracy(np.zeros(len(band)), band) == 0.5
    assert evaluate.pair_accuracy(-band, band) == 1.0


def test_chance_first_by_hand():
    a, b = np.array([.5, 0, .5, 0, 0]), np.array([0, 0, .5, 0, .5])
    # allowed outcomes: A0 B2 (.25), A0 B4 (.25), A2 B4 (.25). B is never first.
    assert chance_first(a, b)[0] == pytest.approx(1.0)
    c = np.array([.2] * 5)
    assert chance_first(c, c)[0] == pytest.approx(.5)
    p = np.random.default_rng(0).dirichlet(np.ones(5), 20)
    q = np.random.default_rng(1).dirichlet(np.ones(5), 20)
    assert np.allclose(chance_first(p, q) + chance_first(q, p), 1)


def test_cuts_recover_a_known_curve():
    r = np.random.default_rng(0)
    cuts, slope = np.array([-3., -1, .2, 1.3]), 1.7
    s = r.normal(0, 1, 20000)
    p = bands_from_score(s, cuts, slope)
    band = (r.random(len(s))[:, None] > np.cumsum(p, 1)).sum(1)
    c, k = fit_cuts(s, band)
    assert np.allclose(c, cuts, atol=.12) and k == pytest.approx(slope, abs=.08)


def test_targets_run_from_slow_to_fast():
    t = band_to_target(np.arange(5), np.full(5, .2))
    assert np.all(np.diff(t) < 0) and t.max() <= 1 and t.min() >= -1


def test_the_model_beats_a_coin_on_rescuers_it_never_saw(d, ready, oof):
    score, bands, _ = oof
    assert np.allclose(bands.sum(1), 1)
    assert evaluate.pair_accuracy(score, ready[1], d.Type) > .68


def test_shuffled_outcomes_teach_nothing(d, ready):
    """If this scores above a coin flip, the split leaks."""
    from twotails.model import out_of_fold
    x, band, g = ready
    fake = np.random.default_rng(0).permutation(band)
    score, _, _ = out_of_fold(x, fake, g, folds=3, rounds=40)
    assert abs(evaluate.pair_accuracy(score, fake, d.Type) - .5) < .06


def test_the_parts_add_up_to_the_score(ready):
    x, band, g = ready
    m = ListingModel(rounds=40).fit(x, band, g)
    diff = m.slope * (m.score(x.iloc[[0]]) - m.score(x.iloc[[1]]))[0]
    leans = tilt(m.parts(x), 0, 1)
    assert sum(v["lean"] for v in leans) == pytest.approx(diff, abs=.01)
    big = [abs(v["lean"]) for v in leans if v["fact"] != "the rest"]
    assert big == sorted(big, reverse=True)


def test_baselines_are_tested_on_unseen_rescuers(d, ready):
    b = evaluate.baselines(d, *ready, folds=3)
    assert set(b) == {"coin flip", "more photos first", "younger first", "age and species table", "straight-line model", "the same, cats and dogs apart"}
    for name in ("straight-line model", "the same, cats and dogs apart"):
        assert evaluate.pair_accuracy(b[name], ready[1], d.Type) > .68


@pytest.fixture(scope="module")
def days(d, ready, oof):
    c = pairs.candidates(ready[1], d.Type, d.RescuerID, oof[1], limit=20000)
    return pairs.pick_days(c, 10, seed=1)


def test_every_day_is_fair(d, ready, days):
    band = ready[1]
    assert (days.groupby("day").size() == 5).all()
    l, q = days.left.to_numpy(), days.right.to_numpy()
    assert (np.abs(band[l] - band[q]) >= 2).all()
    assert (d.Type.to_numpy()[l] == d.Type.to_numpy()[q]).all()
    assert (d.RescuerID.to_numpy()[l] != d.RescuerID.to_numpy()[q]).all()
    for _, day in days.groupby("day"):
        assert len(set(day.left) | set(day.right)) == 10, "an animal is shown once a day"
        assert len(d.Type.iloc[day.left].unique()) == 2, "every day has cats and dogs"


def test_an_animal_can_be_kept_away_after_it_was_shown(d, ready, oof):
    c = pairs.candidates(ready[1], d.Type, ready[2], oof[1])
    t = pairs.pick_days(c, 12, seed=1, rest=6)
    for first in range(12 - 6):
        week = t[t.day.between(first, first + 6)]
        assert pd.concat([week.left, week.right]).is_unique
    with pytest.raises(ValueError, match="to fill day"):
        pairs.pick_days(c[(c.a < 60) & (c.b < 60)], 9, rest=99)


def test_days_get_harder_and_the_model_is_not_picked_to_look_good(ready, days):
    band = ready[1]
    sure = np.maximum(days.p_left, 1 - days.p_left)
    assert np.allclose(sure.groupby(days.slot).mean(), pairs.LADDER, atol=.05)
    right = (days.p_left > .5).to_numpy() == (band[days.left] < band[days.right])
    assert right.mean() < 1, "the model has to lose some"
    assert .2 < (days.p_left > .5).mean() < .8, "the likely answer is not always on one side"


def test_the_report_plays_the_game_by_its_own_rules(d, ready, oof):
    rows = report.game_days(d, ready[1], oof[1], ready[2], days=40)
    assert [r["step"] for r in rows] == [1, 2, 3, 4, 5] and {r["pairs"] for r in rows} == {40}
    assert [r["said"] for r in rows] == pytest.approx(pairs.LADDER, abs=.06)
    assert rows[0]["was"] > .65, "the easy pairs are easy"
    band, hidden = ready[1], ~data.playable(d)
    assert hidden.any()
    turned = report.game_days(d, np.where(hidden, 4 - band, band), oof[1], ready[2], days=40)
    assert turned == rows, "only listings that can be shown are played"
    with pytest.raises(ValueError, match="not enough"):  # all from one rescuer
        report.game_days(d, band, oof[1], np.zeros(len(d), int), days=40)
    # With every outcome turned around the same pairs are picked, and each answer changes.
    flipped = report.game_days(d, 4 - band, oof[1], ready[2], days=40)
    assert [r["was"] for r in flipped] == pytest.approx([1 - r["was"] for r in rows], abs=.002)


def test_too_few_listings_is_an_error_not_a_bad_day():
    c = pd.DataFrame({"a": [0], "b": [1], "p_a": [.8], "sure": [.8], "species": [1]})
    with pytest.raises(ValueError, match="not enough"):
        pairs.pick_days(c, 1)
