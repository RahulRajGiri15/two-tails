"""Load listings in the contest's format and clean them for the game.

AdoptionSpeed is an ordered band, not a number of days:
0 = the day it was listed, 1 = days 1 to 7, 2 = days 8 to 30, 3 = days 31 to 90,
4 = no adoption in the first 100 days. Band 4 does not mean "never adopted".
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

BANDS = [
    "the same day",
    "in the first week",
    "in 8 to 30 days",
    "in 1 to 3 months",
    "still waiting after 100 days",
]
N_BANDS = len(BANDS)

COLUMNS = [
    "PetID", "RescuerID", "Type", "Name", "Age", "Breed1", "Breed2", "Gender", "Color1", "Color2",
    "Color3", "MaturitySize", "FurLength", "Vaccinated", "Dewormed", "Sterilized", "Health",
    "Quantity", "Fee", "State", "VideoAmt", "PhotoAmt", "Description", "AdoptionSpeed",
]

# Words that tell the player the answer, in English and Malay.
GIVEAWAY = re.compile(
    r"\b(?:adopted|reserved|found (?:a |its |his |her |their )?(?:\w+ ){0,3}home|no longer available|"
    r"rehomed|taken|closed|sudah diambil|telah diambil)\b",
    re.IGNORECASE,
)


def load(path: str | Path) -> pd.DataFrame:
    """Read a listings file and check that it is what we expect."""
    d = pd.read_csv(path)
    missing = [c for c in COLUMNS if c not in d.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    return check(d)


def check(d: pd.DataFrame) -> pd.DataFrame:
    if not d.AdoptionSpeed.isin(range(N_BANDS)).all():
        raise ValueError("AdoptionSpeed must be 0 to 4")
    if d.PetID.duplicated().any():
        raise ValueError("PetID must be unique")
    if d.RescuerID.isna().any():
        raise ValueError("every listing needs a RescuerID, the splits depend on it")
    return d.reset_index(drop=True)


def find_kaggle_csv(root: str | Path = "/kaggle/input") -> Path | None:
    """Find the adoption file inside the contest bundle, here or on Kaggle."""
    hits = sorted(Path(root).glob("**/petfinder-adoption-prediction/train/train.csv"))
    return hits[0] if hits else None


def split_groups(d: pd.DataFrame, same_photo=()) -> np.ndarray:
    """One label per listing so that related listings never end up on both sides of a split.

    Listings are related when they share a rescuer, or when two rescuers posted the same long
    description word for word (one person with two accounts, or a copied advert). same_photo adds
    pairs of row numbers whose first photos are nearly the same, from photos.twins.
    """
    parent: dict = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    text = d.Description.fillna("").str.lower().str.replace(r"\W+", " ", regex=True).str.strip()
    for rescuer, words in zip(d.RescuerID, text):
        root = find(("rescuer", rescuer))
        if len(words) >= 60:
            parent[find(("text", words))] = root
    who = d.RescuerID.to_numpy()
    for a, b in same_photo:
        parent[find(("rescuer", who[a]))] = find(("rescuer", who[b]))
    roots = [find(("rescuer", r)) for r in d.RescuerID]
    return pd.factorize(pd.Series(roots))[0]


def playable(d: pd.DataFrame) -> np.ndarray:
    """Listings that may be shown in the game.

    One animal (not a litter), at least one photo, a real name, no serious injury,
    and a description that does not give the answer away.
    """
    name = d.Name.fillna("").str.strip()
    real_name = name.str.len().ge(2) & ~name.str.contains(r"\d|no name|unnamed|kitten|pupp", case=False, regex=True)
    gives_away = d.Description.fillna("").str.contains(GIVEAWAY) | name.str.contains(GIVEAWAY)
    return ((d.Quantity == 1) & (d.PhotoAmt >= 1) & real_name & (d.Health < 3) & ~gives_away).to_numpy()
