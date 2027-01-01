"""Pick the five pairs for each day.

Rules:
- both animals are the same species, from different rescuers, and no animal appears twice in a day;
- the real outcomes are at least two time bands apart, so the answer is clear;
- pairs are chosen by how sure the model is, never by whether it was right. Each animal is scored
  by a model that never saw its rescuer, so the model's score each day is an honest test;
- a day starts easy and ends close to a coin flip;
- no pair comes twice, and an animal can be kept away for some days after it was shown.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import chance_first

LADDER = (0.85, 0.76, 0.69, 0.62, 0.55)


def candidates(band, species, owner, bands, limit: int = 200_000, seed: int = 0, min_gap: int = 2) -> pd.DataFrame:
    """All allowed pairs, or a random sample of them when there are too many."""
    band, species, owner = map(np.asarray, (band, species, owner))
    n = len(band)
    if n * (n - 1) // 2 <= limit:
        a, b = np.triu_indices(n, 1)
    else:
        r = np.random.default_rng(seed)
        a, b = r.integers(0, n, limit), r.integers(0, n, limit)
    ok = (a != b) & (species[a] == species[b]) & (owner[a] != owner[b]) & (np.abs(band[a] - band[b]) >= min_gap)
    a, b = a[ok], b[ok]
    p = chance_first(bands[a], bands[b], min_gap)
    return pd.DataFrame({"a": a, "b": b, "p_a": p, "sure": np.maximum(p, 1 - p), "species": species[a]})


def pick_days(c: pd.DataFrame, days: int, seed: int = 0, ladder=LADDER, rest: int = 0) -> pd.DataFrame:
    """Fill each day's ladder with the closest pair, spreading the animals out over the days.

    rest is the number of days an animal stays away after it was shown.
    """
    if c.empty:
        raise ValueError("not enough listings: no pair is allowed")
    r = np.random.default_rng(seed)
    a, b, p_a, sure = (c[k].to_numpy() for k in ("a", "b", "p_a", "sure"))
    _, kind = np.unique(c.species.to_numpy(), return_inverse=True)
    used = np.zeros(max(a.max(), b.max()) + 1)
    back = np.zeros(len(used))  # the first day on which an animal may be shown again
    taken = np.zeros(len(c), bool)
    rows = []
    for day in range(days):
        kinds = np.zeros(kind.max() + 1)
        for slot, target in enumerate(ladder):
            # Close to the wanted difficulty, with animals not shown much yet, and the rarer species today.
            cost = np.abs(sure - target) + 0.04 * (used[a] + used[b]) + 0.08 * kinds[kind]
            blocked = (back[a] > day) | (back[b] > day) | taken
            if blocked.all():
                raise ValueError(f"not enough listings to fill day {day + 1}")
            k = int(np.argmin(np.where(blocked, np.inf, cost)))
            i, j, p = int(a[k]), int(b[k]), float(p_a[k])
            taken |= (np.minimum(a, b) == min(i, j)) & (np.maximum(a, b) == max(i, j))
            back[[i, j]] = day + rest + 1
            used[[i, j]] += 1
            kinds[kind[k]] += 1
            if r.random() < 0.5:
                i, j, p = j, i, 1 - p
            rows.append({"day": day, "slot": slot, "left": i, "right": j, "p_left": p})
    return pd.DataFrame(rows)
