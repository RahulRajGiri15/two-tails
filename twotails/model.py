"""The listing model: one score per listing, turned into chances for the five time bands.

Step 1. Gradient-boosted trees give each listing a single score. Higher means a faster home. They
        use the facts, and what the first photo looks like when that is known.
Step 2. An ordered logistic curve turns the score into chances:
        P(home by band k) = sigmoid(cut_k + slope * score).

Why one score and not five separate class models: the game has to explain why one animal beat
another. With one score, the difference between two listings splits exactly into parts for age,
photo, care and so on, and the parts add up to the whole.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.model_selection import GroupKFold

from .data import N_BANDS
from .features import GROUPS, group_matrix
from .photos import PhotoLine, learn_look

PARAMS = dict(objective="regression", learning_rate=0.04, num_leaves=15, min_child_samples=40,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
              verbosity=-1, n_jobs=4)
ROUNDS = 250


def band_to_target(band: np.ndarray, share: np.ndarray) -> np.ndarray:
    """Replace each band by the middle of its place in the queue, from slow (-1) to fast (+1)."""
    edges = np.concatenate([[0.0], np.cumsum(share)])
    return (1 - (edges[:-1] + edges[1:]))[band]


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


def fit_cuts(score: np.ndarray, band: np.ndarray) -> tuple[np.ndarray, float]:
    """Fit the ordered logistic curve. Cuts are kept in order by adding positive steps."""
    def unpack(v):
        return np.cumsum(np.concatenate([[v[0]], np.exp(v[1:N_BANDS - 1])])), np.exp(v[-1])

    def loss(v):
        cuts, slope = unpack(v)
        p = bands_from_score(score, cuts, slope)
        return -np.log(np.clip(p[np.arange(len(band)), band], 1e-9, 1)).mean()

    share = np.clip(np.cumsum(np.bincount(band, minlength=N_BANDS) / len(band))[:-1], .005, .995)
    start = np.log(share / (1 - share))
    v0 = np.concatenate([[start[0]], np.log(np.maximum(np.diff(start), .05)), [0.0]])
    return unpack(minimize(loss, v0, method="L-BFGS-B").x)


def bands_from_score(score: np.ndarray, cuts: np.ndarray, slope: float) -> np.ndarray:
    by = sigmoid(cuts[None, :] + slope * np.asarray(score)[:, None])
    by = np.column_stack([np.zeros(len(by)), by, np.ones(len(by))])
    return np.diff(by, axis=1)


def chance_first(pa: np.ndarray, pb: np.ndarray, min_gap: int = 2) -> np.ndarray:
    """Chance that A went home before B, given the two outcomes are at least min_gap bands apart."""
    pa, pb = np.atleast_2d(pa), np.atleast_2d(pb)
    i, j = np.indices((N_BANDS, N_BANDS))
    a_first = np.einsum("ni,nj,ij->n", pa, pb, (j - i >= min_gap).astype(float))
    b_first = np.einsum("ni,nj,ij->n", pa, pb, (i - j >= min_gap).astype(float))
    return a_first / np.clip(a_first + b_first, 1e-12, None)


@dataclass
class ListingModel:
    seed: int = 0
    rounds: int = ROUNDS
    booster: lgb.Booster | None = None
    cuts: np.ndarray = field(default_factory=lambda: np.zeros(N_BANDS - 1))
    slope: float = 1.0
    line: PhotoLine | None = None

    def fit(self, x: pd.DataFrame, band: np.ndarray, groups: np.ndarray, seen: np.ndarray | None = None) -> "ListingModel":
        """Fit the trees on everything, and the curve on scores from listings the trees never saw.

        seen holds the numbers from photos.py, one row per listing. Leave it out to use facts only.
        """
        share = np.bincount(band, minlength=N_BANDS) / len(band)
        t = band_to_target(band, share)
        if seen is not None:
            self.line, look = learn_look(seen, x.is_cat, t, groups)
            x = x.assign(look=look)
        held_out = np.zeros(len(band))
        for tr, te in GroupKFold(4).split(x, band, groups):
            held_out[te] = self._trees(x.iloc[tr], t[tr]).predict(x.iloc[te])
        self.cuts, self.slope = fit_cuts(held_out, band)
        self.booster = self._trees(x, t)
        return self

    def _trees(self, x, t) -> lgb.Booster:
        return lgb.train({**PARAMS, "seed": self.seed}, lgb.Dataset(x, t), self.rounds)

    def with_look(self, x: pd.DataFrame, seen: np.ndarray | None) -> pd.DataFrame:
        """Add what the photo looks like, which score, bands and parts need when the model uses photos."""
        return x if self.line is None else x.assign(look=self.line.read(seen, x.is_cat)[:, 0])

    def score(self, x: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(x)

    def bands(self, x: pd.DataFrame) -> np.ndarray:
        return bands_from_score(self.score(x), self.cuts, self.slope)

    def parts(self, x: pd.DataFrame) -> pd.DataFrame:
        """Split each score into one part per group of facts (exact tree SHAP values)."""
        contrib = self.booster.predict(x, pred_contrib=True)[:, :-1]
        return pd.DataFrame(self.slope * contrib @ group_matrix(list(x.columns)).T, columns=list(GROUPS), index=x.index)


def out_of_fold(x: pd.DataFrame, band: np.ndarray, groups: np.ndarray, seen: np.ndarray | None = None,
                folds: int = 5, seed: int = 0, rounds: int = ROUNDS) -> tuple[np.ndarray, np.ndarray, pd.DataFrame]:
    """Scores, band chances and parts for every listing, from a model that never saw its rescuer."""
    score, bands = np.zeros(len(band)), np.zeros((len(band), N_BANDS))
    parts = pd.DataFrame(0.0, index=x.index, columns=list(GROUPS))
    for tr, te in GroupKFold(folds).split(x, band, groups):
        m = ListingModel(seed, rounds).fit(x.iloc[tr], band[tr], groups[tr], None if seen is None else seen[tr])
        new = m.with_look(x.iloc[te], None if seen is None else seen[te])
        score[te], bands[te], parts.iloc[te] = m.slope * m.score(new), m.bands(new), m.parts(new).to_numpy()
    return score, bands, parts
