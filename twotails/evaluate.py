"""Honest scoring for the one question the game asks: which of these two went home first?"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .data import N_BANDS
from .model import chance_first
from .photos import learn_look


def _wins(fast: np.ndarray, slow: np.ndarray) -> float:
    """How many (fast, slow) pairs have the fast one scored higher. Ties count as a half."""
    s = np.sort(slow)
    return float((np.searchsorted(s, fast, "left") + np.searchsorted(s, fast, "right")).sum() / 2)


def pair_accuracy(score, band, species=None, min_gap: int = 2) -> float:
    """Share of all possible pairs the score gets right. Exact, no sampling.

    Pairs are the same species, with outcomes at least min_gap bands apart. Unlike the game, this
    also counts litters, listings without a photo and two pets of one rescuer.
    """
    score, band = np.asarray(score, float), np.asarray(band)
    species = np.zeros(len(band)) if species is None else np.asarray(species)
    right = total = 0.0
    for s in np.unique(species):
        by = [score[(species == s) & (band == b)] for b in range(N_BANDS)]
        for i in range(N_BANDS):
            for j in range(i + min_gap, N_BANDS):
                if len(by[i]) and len(by[j]):
                    right += _wins(by[i], by[j])
                    total += len(by[i]) * len(by[j])
    return right / total if total else float("nan")


def baselines(d: pd.DataFrame, x: pd.DataFrame, band: np.ndarray, groups: np.ndarray, seen: np.ndarray | None = None, folds: int = 5) -> dict:
    """Simple ways to answer, each tested on rescuers it never saw."""
    table, line, apart, photo = np.zeros((4, len(band)))
    age = pd.cut(d.Age, [-1, 1, 3, 6, 12, 36, 999], labels=False).to_numpy()
    cell = d.Type.to_numpy() * 10 + age
    logs = x.assign(age_months=np.log1p(x.age_months), photos=np.log1p(x.photos), words=np.log1p(x.words), fee=np.log1p(x.fee))
    # The same facts with age also in steps, and a weight of its own for cats and for dogs.
    steps = np.column_stack([logs.to_numpy(), np.eye(6)[age]])
    is_cat = x.is_cat.to_numpy()[:, None]
    twice = np.hstack([steps * is_cat, steps * (1 - is_cat)])
    fit = lambda v, tr, te: make_pipeline(StandardScaler(), Ridge(10.0)).fit(v[tr], -band[tr]).predict(v[te])
    for tr, te in GroupKFold(folds).split(x, band, groups):
        mean = pd.Series(-band[tr]).groupby(cell[tr]).mean()
        table[te] = pd.Series(cell[te]).map(mean).fillna(-band[tr].mean())
        line[te], apart[te] = fit(logs.to_numpy(), tr, te), fit(twice, tr, te)
        if seen is not None:
            look, _ = learn_look(seen[tr], x.is_cat.iloc[tr], -band[tr].astype(float), groups[tr])
            photo[te] = np.nan_to_num(look.read(seen[te], x.is_cat.iloc[te])[:, 0], nan=look.base)
    return {
        "coin flip": np.zeros(len(band)),
        "more photos first": d.PhotoAmt.to_numpy(float),
        "younger first": -d.Age.to_numpy(float),
        "age and species table": table,
        "straight-line model": line,
        "the same, cats and dogs apart": apart,
        **({} if seen is None else {"the first photo and nothing else": photo}),
    }


def by_rescuer_interval(fn, groups: np.ndarray, draws: int = 200, seed: int = 0) -> tuple[float, float]:
    """95% range from drawing whole rescuers again, because one rescuer's pets are alike."""
    r = np.random.default_rng(seed)
    members = pd.Series(np.arange(len(groups))).groupby(groups).apply(np.asarray).tolist()
    v = [fn(np.concatenate([members[k] for k in r.integers(0, len(members), len(members))])) for _ in range(draws)]
    return tuple(np.round(np.nanpercentile(v, [2.5, 97.5]), 6))


def pair_calibration(bands: np.ndarray, band: np.ndarray, species: np.ndarray, n: int = 40000, seed: int = 0, min_gap: int = 2) -> pd.DataFrame:
    """When the model says 70% sure on a pair, is it right 70% of the time?"""
    r = np.random.default_rng(seed)
    a, b = r.integers(0, len(band), n), r.integers(0, len(band), n)
    ok = (species[a] == species[b]) & (np.abs(band[a] - band[b]) >= min_gap)
    a, b = a[ok], b[ok]
    p = chance_first(bands[a], bands[b], min_gap)
    sure, right = np.maximum(p, 1 - p), (p > .5) == (band[a] < band[b])
    bins = pd.cut(sure, [.5, .6, .7, .8, .9, 1.0], include_lowest=True)
    t = pd.DataFrame({"sure": sure, "right": right}).groupby(bins, observed=True).agg(pairs=("sure", "size"), said=("sure", "mean"), was=("right", "mean"))
    return t.round(3).reset_index(names="bin").astype({"bin": str})
