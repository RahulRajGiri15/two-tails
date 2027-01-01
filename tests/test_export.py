import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from twotails import data, photos, simulated
from twotails import export_game as e

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


@pytest.fixture(scope="module")
def game():
    return json.loads((WEB / "data" / "game.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def made_up(d):
    """Made-up listings, and ten cats and ten dogs out of them to show."""
    d = d.assign(Name=[f"Mochi {chr(97 + i % 26)}{chr(97 + i // 26 % 26)}" for i in range(len(d))])
    fine = d[data.playable(d) & (d.Description.str.len() > 20)].drop_duplicates("RescuerID")
    show = pd.concat([fine[fine.Type == t].head(10) for t in (1, 2)])
    return d, [{"id": p.PetID, "name": p.Name, "note": "word word", "crop": [50, 50, 1]} for p in show.itertuples()]


LABELS = {307: "Mixed Breed", 266: "Domestic Short Hair", 265: "Domestic Medium Hair", 264: "Domestic Long Hair", 285: "Persian", 292: "Siamese", 141: "Labrador Retriever", 103: "Golden Retriever", 205: "Shih Tzu"}
COLOURS = dict(enumerate(["Black", "Brown", "Golden", "Yellow", "Cream", "Gray", "White"], 1))


def test_a_week_can_be_made_from_any_listings_in_this_format(made_up):
    d, picks = made_up
    game = e.build(d, picks, LABELS, COLOURS, days=2, folds=3, rounds=40)
    band = d.set_index("PetID").AdoptionSpeed
    assert [len(day) for day in game["days"]] == [5, 5]
    used = {r[side] for day in game["days"] for r in day for side in ("left", "right")}
    assert used == set(game["pets"]) <= {c["id"] for c in picks}, "only the chosen listings, and only those in play"
    for k, p in game["pets"].items():
        assert p["band"] == band[k] and 0 < p["waits"] < 1 and "RescuerID" not in p
    json.dumps(game)


@pytest.mark.parametrize("change, words", [
    ({"note": "a line that is not there"}, "quote is not"), ({"id": "nobody"}, "not in the data"),
])
def test_a_wrong_choice_is_refused(made_up, change, words):
    d, picks = made_up
    with pytest.raises(ValueError, match=words):
        e.pick_chosen(d, [{**picks[0], **change}])


def test_nothing_private_and_nothing_unfit_is_shown(made_up):
    d, picks = made_up
    at = d.index[d.PetID == picks[0]["id"]][0]
    for text in ("call me on 0123456789", "WhatsApp Jenny", "write to a@b.co"):
        with pytest.raises(ValueError, match="person"):
            e.pick_chosen(d.assign(Description=d.Description.where(d.index != at, text)), [{**picks[0], "note": text}])
    with pytest.raises(ValueError, match="may not be shown"):
        e.pick_chosen(d.assign(Quantity=d.Quantity.where(d.index != at, 4)), picks[:1])


REAL, NUMBERS = data.find_kaggle_csv(ROOT / "data"), ROOT / "data" / "photo_numbers.npz"


@pytest.mark.skipif(REAL is None or not NUMBERS.exists(), reason="needs the contest data and the photo numbers")
def test_the_file_on_the_site_is_the_one_the_code_makes(game):
    """If this fails, run: python -m twotails.export_game --data path/to/train.csv --photo-numbers data/photo_numbers.npz"""
    d = data.load(REAL)
    new = e.build(d, e.chosen(), *e.labels(REAL.parents[1]), photos.load(NUMBERS, d.PetID))
    assert new["bands"] == game["bands"] and {k: {**p, "waits": 0} for k, p in new["pets"].items()} == {k: {**p, "waits": 0} for k, p in game["pets"].items()}
    for a, b in zip(sum(new["days"], []), sum(game["days"], []), strict=True):
        assert (a["left"], a["right"]) == (b["left"], b["right"])
        assert a["p_left"] == pytest.approx(b["p_left"], abs=.005)  # other computers may round differently
        leans = lambda r: {t["fact"]: t["lean"] for t in r["tilt"] if abs(t["lean"]) > .05}
        assert leans(a) == pytest.approx(leans(b), abs=.02)


def test_the_version_belongs_to_the_pairs(game):
    assert game["version"] == e.version(game)
    other = json.loads(json.dumps(game))
    other["days"][0][0]["p_left"] = .5
    assert e.version(other) != game["version"]


def test_every_day_has_five_clear_pairs(game):
    assert len(game["days"]) == 7
    for day in game["days"]:
        assert len(day) == 5
        for r in day:
            l, q = game["pets"][r["left"]], game["pets"][r["right"]]
            assert abs(l["band"] - q["band"]) >= 2 and l["species"] == q["species"]
            assert all(t["fact"] in l["facts"] or t["fact"] in ("the rest", "species", "look") for t in r["tilt"])


def test_the_pets_on_the_site_are_the_chosen_ones(game):
    picks = {c["id"]: c for c in e.chosen()}
    assert len(picks) <= 40, "only a small part of the listings may be shown"
    assert {f.stem for f in (WEB / "img").glob("*.webp")} == set(game["pets"]) <= set(picks)
    for k, p in game["pets"].items():
        assert p["name"] == picks[k]["name"] and p["note"] == picks[k]["note"] and not e.PRIVATE.search(p["note"])


def test_photographs_are_cut_small_and_never_made_larger(tmp_path):
    image = pytest.importorskip("PIL.Image")
    for size, want in {(640, 480): (384, 480), (300, 400): (300, 375), (2000, 2000): (480, 600)}.items():
        image.new("RGB", size, "red").save(tmp_path / "a.jpg")
        e.crop(tmp_path / "a.jpg", tmp_path / "a.webp", 50, 50, 1)
        assert image.open(tmp_path / "a.webp").size == want


def test_the_numbers_in_the_pages_come_from_the_simulation(game, usual_people):
    """If this fails, run: python -m twotails.export_game --only check"""
    for name, parts in simulated.tables(usual_people, game).items():
        page = (WEB / name).read_text(encoding="utf-8")
        for part, rows in parts.items():
            assert e.fill(page, part, rows) == page, (name, part)
        assert page.count('class="sim">Simulated<') == page.count("<caption"), "every simulated table says so"


def test_the_bill_adds_up(usual_people):
    day = simulated.day_report(usual_people, players=200, bots=20)
    assert day["paid"] == 200 - day["bots_held"] - day["people_held"] and 0 <= day["bots_held"] <= 20


def test_a_page_without_the_right_place_is_an_error():
    with pytest.raises(ValueError, match="credits"):
        e.fill("<html></html>", "credits", "x")


@pytest.mark.parametrize("months, words", [(1, "1 month"), (11, "11 months"), (12, "1 year"), (20, "1 year and a half"), (40, "3 years"), (120, "10 years")])
def test_ages_read_well(months, words):
    assert e.age_words(months) == words


@pytest.mark.parametrize("form, health, words", [
    ((1, 1, 1), 1, "Full vet care"), ((1, 1, 2), 1, "Vaccinated, dewormed"), ((2, 2, 2), 1, "None yet"), ((3, 3, 2), 1, "Not sure"),
    ((3, 1, 2), 1, "Dewormed, vaccinated not sure"), ((1, 3, 3), 1, "Vaccinated, rest not sure"), ((1, 1, 1), 2, "Full vet care, minor injury"),
])
def test_care_says_what_the_form_says(form, health, words):
    assert e.care_words(dict(zip(("Vaccinated", "Dewormed", "Sterilized"), form), Health=health)) == words


@pytest.mark.parametrize("one, two, words", [(307, 0, "Mixed breed"), (266, 0, "Domestic short hair"), (141, 307, "Labrador Retriever mix"), (307, 141, "Labrador Retriever mix"), (285, 292, "Persian and Siamese"), (285, 285, "Persian"), (0, 0, "Mixed breed")])
def test_breeds_read_well(one, two, words):
    assert e.breed_words(SimpleNamespace(Breed1=one, Breed2=two), LABELS) == words


@pytest.mark.parametrize("colours, hair, words", [((1, 0, 0), 1, "Black, short hair"), ((2, 7, 0), 2, "Brown and white, medium hair"), ((1, 2, 3), 3, "Black, brown and golden, long hair")])
def test_coats_read_well(colours, hair, words):
    assert e.coat_words(SimpleNamespace(Color1=colours[0], Color2=colours[1], Color3=colours[2], FurLength=hair), COLOURS) == words
