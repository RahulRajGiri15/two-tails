"""Say why one animal went home first, in the order that mattered most to the model."""
from __future__ import annotations

import pandas as pd


def tilt(parts: pd.DataFrame, left: int, right: int, keep: float = 0.02) -> list[dict]:
    """How far each group of facts tips the pair. Positive leans left, negative leans right.

    The values add up to the difference between the two scores. Parts too small to see are left
    out, and their sum is returned as "the rest" so nothing is hidden.
    """
    diff = (parts.iloc[left] - parts.iloc[right]).sort_values(key=abs, ascending=False)
    big = diff[diff.abs() >= keep]
    out = [{"fact": k, "lean": round(float(v), 3)} for k, v in big.items()]
    rest = float(diff.sum() - big.sum())
    if abs(rest) >= 0.001:
        out.append({"fact": "the rest", "lean": round(rest, 3)})
    return out
