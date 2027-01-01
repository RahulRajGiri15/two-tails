import pytest

from twotails import data, features, synth


@pytest.fixture(scope="session")
def d():
    return synth.listings(1200, seed=3)


@pytest.fixture(scope="session")
def ready(d):
    return features.build(d), d.AdoptionSpeed.to_numpy(int), data.split_groups(d)


@pytest.fixture(scope="session")
def usual_people():
    """The bot check exactly as the site has it."""
    from twotails import botcheck
    return botcheck.learn()


@pytest.fixture(scope="session")
def oof(ready):
    from twotails.model import out_of_fold
    return out_of_fold(*ready, folds=3, rounds=60)
