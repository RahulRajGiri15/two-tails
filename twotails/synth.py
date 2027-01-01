"""Made-up listings in the contest's format.

They exist so the code can be tested and the first version of the game can run without any
contest data. The effect sizes below are my own guesses. A score on this data says the code
works. It says nothing about real pets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .features import MIXED_BREED

# How much each fact pushes a listing towards a faster home, on the same scale as the noise.
TRUE_EFFECTS = {
    "log_age": -0.55, "baby": 0.35, "log_photos": 0.45, "no_photo": -1.2, "video": 0.15,
    "pure_breed": 0.45, "long_fur": 0.3, "mostly_black": -0.2, "hurt": -0.5, "log_fee": -0.06,
    "log_words": 0.12, "female": 0.08, "neutered": -0.15,
}
# Shares of the five bands, close to what the contest page describes.
BAND_SHARE = np.array([0.03, 0.20, 0.27, 0.22, 0.28])
RESCUER_SPREAD = 0.55
NOISE = 1.0


def push(d: pd.DataFrame) -> np.ndarray:
    """The true push towards a home for each listing. Only the made-up world knows this."""
    words = d.Description.fillna("").str.split().str.len()
    t = TRUE_EFFECTS
    return (
        t["log_age"] * np.log1p(d.Age) + t["baby"] * d.Age.le(3)
        + t["log_photos"] * np.log1p(d.PhotoAmt) + t["no_photo"] * d.PhotoAmt.eq(0)
        + t["video"] * d.VideoAmt.gt(0)
        + t["pure_breed"] * (~(d.Breed1.eq(MIXED_BREED) | d.Breed2.gt(0) | d.Breed1.isin([264, 265, 266])))
        + t["long_fur"] * d.FurLength.eq(3) + t["mostly_black"] * (d.Color1.eq(1) & d.Color2.eq(0))
        + t["hurt"] * d.Health.ge(2) + t["log_fee"] * np.log1p(d.Fee)
        + t["log_words"] * np.log1p(words) + t["female"] * d.Gender.eq(2)
        + t["neutered"] * d.Sterilized.eq(1)
    ).to_numpy(float)


def _bands(latent: np.ndarray, cuts: np.ndarray) -> np.ndarray:
    """High push means a fast home, so the highest values get band 0."""
    return np.searchsorted(cuts, -latent, side="right")


def listings(n: int = 3000, seed: int = 0) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    # Many small rescuers and a few busy ones, as on a real listings site.
    size = np.minimum(r.zipf(1.9, n), 60)
    owner = np.repeat(np.arange(n), size)[:n]
    r.shuffle(owner)
    cat = r.random(n) < 0.46
    breed = np.where(cat, r.choice([266, 265, 264, 285, 292], n, p=[.5, .2, .16, .08, .06]),
                     r.choice([MIXED_BREED, 141, 103, 205], n, p=[.72, .1, .1, .08]))
    age = np.clip(np.round(r.lognormal(1.35, 1.0, n)), 0, 180).astype(int)
    words = np.clip(r.lognormal(3.6, 0.8, n), 0, 400).astype(int)
    d = pd.DataFrame({
        "PetID": [f"made-up-{i:05d}" for i in range(n)],
        "RescuerID": [f"rescuer-{i:05d}" for i in owner],
        "Type": np.where(cat, 2, 1),
        "Name": r.choice(["Mochi", "Kopi", "Oyen", "Santan", "Kicap", "Bubur"], n),
        "Age": age, "Breed1": breed,
        "Breed2": np.where(r.random(n) < 0.2, MIXED_BREED, 0),
        "Gender": r.choice([1, 2], n), "Color1": r.choice(range(1, 8), n),
        "Color2": np.where(r.random(n) < 0.6, r.choice(range(2, 8), n), 0),
        "Color3": np.where(r.random(n) < 0.25, 7, 0),
        "MaturitySize": r.choice([1, 2, 3, 4], n, p=[.22, .69, .08, .01]),
        "FurLength": r.choice([1, 2, 3], n, p=[.59, .35, .06]),
        "Vaccinated": r.choice([1, 2, 3], n, p=[.39, .48, .13]),
        "Dewormed": r.choice([1, 2, 3], n, p=[.56, .32, .12]),
        "Sterilized": r.choice([1, 2, 3], n, p=[.21, .67, .12]),
        "Health": r.choice([1, 2, 3], n, p=[.965, .032, .003]),
        "Quantity": np.where(r.random(n) < 0.77, 1, r.integers(2, 8, n)),
        "Fee": np.where(r.random(n) < 0.84, 0, r.choice([20, 50, 100, 150, 200, 300], n)),
        "State": 41326, "VideoAmt": (r.random(n) < 0.04).astype(int),
        "PhotoAmt": np.minimum(r.poisson(3.9, n), 30),
        "Description": [" ".join(["word"] * w) + f" {i}" for i, w in enumerate(words)],
    })
    latent = push(d) + r.normal(0, RESCUER_SPREAD, n)[owner] + r.normal(0, NOISE, n)
    cuts = np.quantile(-latent, np.cumsum(BAND_SHARE)[:-1])
    d["AdoptionSpeed"] = _bands(latent, cuts)
    d.attrs["cuts"] = tuple(cuts)
    return d


def outcomes_for(facts: pd.DataFrame, cuts: tuple, seed: int) -> np.ndarray:
    """Give hand-written listings an outcome from the same made-up world."""
    r = np.random.default_rng(seed)
    noise = np.hypot(RESCUER_SPREAD, NOISE)
    return _bands(push(facts) + r.normal(0, noise, len(facts)), cuts)
