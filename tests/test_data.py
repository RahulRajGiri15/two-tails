import numpy as np
import pandas as pd
import pytest
from sklearn.model_selection import GroupKFold

from twotails import data, features, photos, synth


def test_made_up_listings_have_the_contest_columns(d):
    assert list(d.columns) == data.COLUMNS
    data.check(d)


def test_bad_files_are_refused(d, tmp_path):
    f = tmp_path / "x.csv"
    d.drop(columns="RescuerID").to_csv(f, index=False)
    with pytest.raises(ValueError, match="RescuerID"):
        data.load(f)
    with pytest.raises(ValueError, match="0 to 4"):
        data.check(d.assign(AdoptionSpeed=7))
    with pytest.raises(ValueError, match="unique"):
        data.check(pd.concat([d, d.head(1)]))


def test_a_file_survives_the_round_trip(d, tmp_path):
    f = tmp_path / "x.csv"
    d.to_csv(f, index=False)
    assert len(data.load(f)) == len(d)


def test_no_rescuer_is_ever_on_both_sides(d):
    g = data.split_groups(d)
    for tr, te in GroupKFold(5).split(d, groups=g):
        assert not set(d.RescuerID.iloc[tr]) & set(d.RescuerID.iloc[te])


def test_copied_adverts_join_two_rescuers_even_through_a_third():
    long_a, long_b = "a very gentle dog " * 6, "a shy cat with one white paw " * 4
    d = pd.DataFrame({"RescuerID": ["r1", "r2", "r2", "r3", "r4", "r5"],
                      "Description": [long_a, long_a.upper() + "!!", long_b, long_b, "cute", "cute"]})
    g = data.split_groups(d)
    assert len({g[0], g[1], g[2], g[3]}) == 1
    assert g[4] != g[5], "short texts like 'cute' are no proof that two rescuers are one"


@pytest.mark.parametrize("change", [
    {"Quantity": 3}, {"PhotoAmt": 0}, {"Name": None}, {"Name": "3 kittens"}, {"Health": 3},
    {"Description": "Update: ADOPTED, thank you all"}, {"Description": "Found a new home last week"}, {"Description": "Star found her loving new home"}, {"Name": "Oyen (reserved)"},
])
def test_listings_that_cannot_be_shown(d, change):
    good = d.head(1).assign(Quantity=1, PhotoAmt=2, Name="Mochi", Health=1, Description="Looking for a home")
    assert data.playable(good).all()
    assert not data.playable(good.assign(**change)).any()


def test_features_are_numbers_and_never_include_the_answer_or_the_rescuer(d):
    x = features.build(d)
    assert list(x.columns) == features.FEATURES and not x.isna().any().any()
    y = features.build(d.assign(AdoptionSpeed=0, RescuerID="other"))
    pd.testing.assert_frame_equal(x, y)


def test_every_feature_has_one_place_in_the_explanation():
    assert (features.group_matrix().sum(0) == 1).all()


def test_band_shares_are_as_planned():
    share = np.bincount(synth.listings(4000, 1).AdoptionSpeed) / 4000
    assert np.allclose(share, synth.BAND_SHARE, atol=.01)


def test_the_same_photo_joins_two_rescuers(d):
    numbers = np.random.default_rng(0).normal(0, 1, (len(d), 30)).astype(np.float32)
    numbers[7] = 0  # no photo
    numbers[9] = 0
    plain = data.split_groups(d)
    i, j = 0, int(np.flatnonzero(plain != plain[0])[0])
    numbers[j] = numbers[i] * 1.01
    pairs = photos.twins(numbers)
    assert (i, j) in pairs and not any({7, 9} & set(p) for p in pairs) and photos.twins(None) == []
    joined = data.split_groups(d, [(i, j)])
    assert joined[i] == joined[j] and joined.max() == plain.max() - 1
    assert all(len(set(joined[plain == k])) == 1 for k in range(plain.max() + 1)), "a rescuer is never torn apart"
