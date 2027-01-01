"""Turn a listing into numbers a model can use and a person can read.

Left out on purpose:
- RescuerID and how many pets a rescuer has listed. It predicts well, but it counts listings
  posted later, so it would not be known on the day a pet is listed.
- What the story says. Only its length is used.

What the first photo looks like comes from photos.py, and only when the photos are at hand.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIXED_BREED = 307
DOMESTIC_CAT = (264, 265, 266)

# The words used when the game explains an answer. One group can hold several features.
GROUPS: dict[str, list[str]] = {
    "age": ["age_months", "is_baby"],
    "photos": ["photos", "has_video"],
    "care": ["vaccinated", "dewormed", "neutered", "hurt"],
    "coat": ["fur", "colours", "mostly_black"],
    "breed": ["is_mixed"],
    "size": ["size"],
    "gender": ["is_female"],
    "fee": ["fee"],
    "story": ["words"],
    "species": ["is_cat"],
    "look": ["look"],
}
# What can be known without opening a photo.
FEATURES = [f for g, fs in GROUPS.items() if g != "look" for f in fs]


def _yes(s: pd.Series) -> pd.Series:
    """The form has 1 = yes, 2 = no, 3 = not sure. Yes is 1, not sure is a half."""
    return s.map({1: 1.0, 2: 0.0, 3: 0.5}).astype(float)


def build(d: pd.DataFrame) -> pd.DataFrame:
    cat = d.Type.eq(2)
    mixed = (d.Breed1.eq(MIXED_BREED) | d.Breed2.fillna(0).gt(0) | d.Breed1.isin(DOMESTIC_CAT))
    x = pd.DataFrame({
        "age_months": d.Age.clip(0, 120),
        "is_baby": d.Age.le(3),
        "photos": d.PhotoAmt.clip(0, 15),
        "has_video": d.VideoAmt.gt(0),
        "vaccinated": _yes(d.Vaccinated),
        "dewormed": _yes(d.Dewormed),
        "neutered": _yes(d.Sterilized),
        "fur": d.FurLength.clip(1, 3),
        "colours": 1 + d.Color2.gt(0).astype(int) + d.Color3.gt(0).astype(int),
        "mostly_black": d.Color1.eq(1) & d.Color2.eq(0),
        "is_mixed": mixed,
        "size": d.MaturitySize.clip(1, 4),
        "is_female": d.Gender.eq(2),
        "fee": d.Fee.clip(0, 500),
        "hurt": d.Health.ge(2),
        "words": d.Description.fillna("").str.split().str.len().clip(0, 300),
        "is_cat": cat,
    }, index=d.index)
    return x[FEATURES].astype(float)


def group_matrix(columns: list[str] = FEATURES) -> np.ndarray:
    """Rows are explanation groups, columns are features: 1 where the feature is in the group."""
    return np.array([[float(c in fs) for c in columns] for fs in GROUPS.values()])
