"""The photo step, on made-up photo numbers. The image model itself is not needed here."""
import numpy as np
import pytest

from twotails import evaluate, export_game, features, photos
from twotails.model import ListingModel, band_to_target, out_of_fold


@pytest.fixture(scope="module")
def seen(d, ready):
    """Thirty numbers a photo. Two of them know something about the outcome, and five listings have no photo."""
    r = np.random.default_rng(1)
    numbers = r.normal(0, 1, (len(d), 30)).astype(np.float32)
    numbers[:, 0] -= ready[1] * .5
    numbers[:, 1] -= ready[1] * .5 * d.Type.eq(2)
    numbers[:5] = 0
    return numbers


def test_photos_that_know_something_help(d, ready, oof, seen):
    score, bands, parts = out_of_fold(*ready, seen, folds=3, rounds=60)
    acc = lambda s: evaluate.pair_accuracy(s, ready[1], d.Type)
    assert np.allclose(bands.sum(1), 1) and acc(score) > acc(oof[0]) + .05
    assert parts.look.abs().mean() > .1 and (oof[2].look == 0).all()


def test_photos_that_know_nothing_do_little_harm(d, ready, oof):
    noise = np.random.default_rng(2).normal(0, 1, (len(d), 30)).astype(np.float32)
    score, _, _ = out_of_fold(*ready, noise, folds=3, rounds=60)
    assert evaluate.pair_accuracy(score, ready[1], d.Type) > evaluate.pair_accuracy(oof[0], ready[1], d.Type) - .02


def test_the_trees_learn_from_lines_that_never_saw_the_rescuer(monkeypatch, ready, seen):
    """The value a listing trains with may not change when its own rescuer's outcomes change."""
    x, band, g = ready
    t = band_to_target(band, np.bincount(band, minlength=5) / len(band))
    mine = g == np.bincount(g).argmax()
    monkeypatch.setattr(photos, "STRENGTHS", (1000,))  # the strength is shared, so hold it still to see the rest
    _, a = photos.learn_look(seen, x.is_cat, t, g)
    _, b = photos.learn_look(seen, x.is_cat, np.where(mine, -t, t), g)
    assert np.allclose(a[mine], b[mine], equal_nan=True) and not np.allclose(a[~mine], b[~mine], equal_nan=True)


def test_a_listing_without_a_photo_still_gets_a_score(ready, seen):
    x, band, g = ready
    m = ListingModel(rounds=40).fit(x, band, g, seen)
    new = m.with_look(x, seen)
    assert new.look[:5].isna().all() and not new.look[5:].isna().any()
    assert np.isfinite(m.score(new)).all() and np.allclose(m.bands(new).sum(1), 1)
    total = m.parts(new).sum(axis=1) - m.slope * m.score(new)
    assert np.allclose(total, total.iloc[0], atol=1e-6), "the parts add up, apart from one number shared by all"


def test_the_line_is_plain_ridge_regression(ready, seen):
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    cat, t = ready[0].is_cat.to_numpy(), -ready[1].astype(float)
    wide = np.column_stack([seen, seen * cat[:, None]])[5:]
    want = make_pipeline(StandardScaler(), Ridge(300)).fit(wide, t[5:]).predict(wide)
    got = photos.PhotoLine.fit(seen[5:], cat[5:], t[5:], (300,)).read(seen[5:], cat[5:])[:, 0]
    assert np.allclose(got, want, atol=1e-3)


def test_photo_numbers_follow_the_listings(tmp_path, d):
    ids, numbers = d.PetID[:6], np.arange(12, dtype=np.float16).reshape(6, 2)
    np.savez_compressed(tmp_path / "n.npz", pet_ids=ids.to_numpy(str), numbers=numbers)
    assert np.array_equal(photos.load(tmp_path / "n.npz", ids[::-1]), numbers[::-1])
    with pytest.raises(ValueError, match="2 listings are not in"):
        photos.load(tmp_path / "n.npz", d.PetID[4:8])


def test_the_written_out_model_gives_the_same_score(d, seen):
    """Reads the plain numbers the way their description in export_game.py says."""
    out, m = export_game.export_model(d, seen, rounds=40)
    x = features.build(d)
    wide = np.column_stack([seen, seen * x.is_cat.to_numpy()[:, None]])
    look = out["look"]["base"] + (wide - out["look"]["middle"]) / out["look"]["spread"] @ np.array(out["look"]["weights"])
    look[~seen.any(1)] = np.nan
    rows = x.assign(look=look)[out["features"]].to_numpy()

    def walk(tree, row):
        node = tree[0]
        while isinstance(node, list):
            fact, limit, left, right, missing_left = node
            goes_left = missing_left if np.isnan(row[fact]) else row[fact] <= limit
            node = tree[left if goes_left else right]
        return node

    some = [0, 1, 2, 3, 4, *range(100, 160)]
    got = [sum(walk(t, rows[i]) for t in out["trees"]) for i in some]
    want = m.score(m.with_look(x, seen))[some]
    assert np.allclose(got, want, atol=2e-3)
