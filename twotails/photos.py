"""Let the model look at the first photo of each listing.

Step 1. An open image model describes each photo with 384 numbers. It is used as it is, and never
        trained on the outcomes:

    python -m twotails.photos --data path/to/train.csv --folder path/to/train_images --out data/photo_numbers.npz

Step 2. A straight line, learned from the listings, turns those numbers into one: how quickly pets
        in photos like this one found a home. The trees in model.py use it as one more fact.

Step 1 uses DINOv2 (small), by Meta, under the Apache 2.0 licence. It runs without a graphics card
and needs three more libraries: python -m pip install -e ".[photos]"
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

NETWORK = "vit_small_patch14_dinov2.lvd142m"
SIDE = 224
STRENGTHS = (1000, 3000, 10000, 30000, 100000)  # how hard the line is held back from fitting noise


def embed(files: list[Path], batch: int = 32) -> np.ndarray:
    """One row per file. A row of zeros where the file is missing."""
    import timm
    import torch
    from PIL import Image

    net = timm.create_model(NETWORK, pretrained=True, num_classes=0, img_size=SIDE).eval()
    look = timm.data.create_transform(**{**timm.data.resolve_model_data_config(net), "input_size": (3, SIDE, SIDE)}, is_training=False)
    have = [i for i, f in enumerate(files) if f.exists()]
    out = np.zeros((len(files), net.num_features), np.float32)
    with torch.inference_mode():
        for at in range(0, len(have), batch):
            rows = have[at:at + batch]
            out[rows] = net(torch.stack([look(Image.open(files[i]).convert("RGB")) for i in rows])).numpy()
            if at // batch % 50 == 0:
                print(f"{at:,} of {len(have):,} photos", flush=True)
    return out


def load(path: str | Path, pet_ids: pd.Series) -> np.ndarray:
    """The saved numbers, in the order of these listings."""
    saved = np.load(path, allow_pickle=False)
    at = pd.Series(np.arange(len(saved["pet_ids"])), index=saved["pet_ids"]).reindex(pet_ids)
    if at.isna().any():
        raise ValueError(f"{int(at.isna().sum())} listings are not in {path}")
    return saved["numbers"][at.to_numpy(int)].astype(np.float32)


def twins(numbers: np.ndarray | None, alike: float = 0.9) -> list[tuple[int, int]]:
    """Pairs of rows with nearly the same photo: posted twice, cropped again, or taken a second later."""
    if numbers is None:
        return []
    unit = numbers / np.maximum(np.linalg.norm(numbers, axis=1, keepdims=True), 1e-9)
    found = []
    for at in range(0, len(unit), 2000):
        a, b = np.nonzero(unit[at:at + 2000] @ unit.T > alike)
        found += [(int(i), int(j)) for i, j in zip(a + at, b) if i < j]
    return found


def _wide(numbers: np.ndarray, is_cat: np.ndarray) -> np.ndarray:
    """What cats and dogs share, next to what is different for cats."""
    return np.column_stack([numbers, numbers * np.asarray(is_cat, np.float32)[:, None]])


@dataclass
class PhotoLine:
    middle: np.ndarray
    spread: np.ndarray
    weights: np.ndarray
    base: float
    strength: float | None = None

    @classmethod
    def fit(cls, numbers: np.ndarray, is_cat: np.ndarray, target: np.ndarray, strengths: tuple) -> "PhotoLine":
        """Ridge regression. One column of weights for each strength."""
        z = _wide(numbers, is_cat)
        middle, spread = z.mean(0), z.std(0)
        spread[spread < 1e-6] = 1
        z = (z - middle) / spread
        square, side = (z.T @ z).astype(float), z.T.astype(float) @ (target - target.mean())
        return cls(middle, spread, np.column_stack([np.linalg.solve(square + a * np.eye(len(square)), side) for a in strengths]), float(target.mean()))

    def read(self, numbers: np.ndarray, is_cat: np.ndarray) -> np.ndarray:
        """Higher means a faster home. Not a number where there is no photo."""
        out = self.base + (_wide(numbers, is_cat) - self.middle) / self.spread @ self.weights
        out[~numbers.any(1)] = np.nan
        return out


def learn_look(numbers: np.ndarray, is_cat: np.ndarray, target: np.ndarray, groups: np.ndarray, folds: int = 5) -> tuple[PhotoLine, np.ndarray]:
    """The line, and its value for every training photo from a line that never saw that rescuer.

    Without the second part the trees would trust the photo too much, because a line always looks
    good on the photos it was made from. The strength is picked inside the training listings too.
    """
    is_cat, has = np.asarray(is_cat), numbers.any(1)
    tries = np.full((len(target), len(STRENGTHS)), np.nan)
    for tr, te in GroupKFold(folds).split(numbers, groups=groups):
        tr = tr[has[tr]]
        tries[te] = PhotoLine.fit(numbers[tr], is_cat[tr], target[tr], STRENGTHS).read(numbers[te], is_cat[te])
    best = int(np.argmin(((tries[has] - target[has, None]) ** 2).mean(0)))
    line = PhotoLine.fit(numbers[has], is_cat[has], target[has], STRENGTHS[best:best + 1])
    line.strength = STRENGTHS[best]
    return line, tries[:, best]


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--data", required=True)
    a.add_argument("--folder", required=True, help="photos named <PetID>-1.jpg")
    a.add_argument("--out", required=True)
    o = a.parse_args()
    ids = pd.read_csv(o.data, usecols=["PetID"]).PetID
    numbers = embed([Path(o.folder) / f"{i}-1.jpg" for i in ids])
    np.savez_compressed(o.out, pet_ids=ids.to_numpy(str), numbers=numbers.astype(np.float16))
    print(f"{int(numbers.any(1).sum()):,} of {len(ids):,} listings have a photo")


if __name__ == "__main__":
    main()
