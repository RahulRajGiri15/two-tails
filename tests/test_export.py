import json
from pathlib import Path

import pytest

from twotails import export_game as e

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


@pytest.fixture(scope="module")
def game():
    return json.loads((WEB / "data" / "game.json").read_text(encoding="utf-8"))


def test_the_file_on_the_site_is_the_one_the_code_makes(game):
    """If this fails, run: python -m twotails.export_game"""
    new = e.build()
    assert new["pets"] == game["pets"] and new["bands"] == game["bands"]
    for a, b in zip(sum(new["days"], []), sum(game["days"], []), strict=True):
        assert (a["left"], a["right"]) == (b["left"], b["right"])
        assert a["p_left"] == pytest.approx(b["p_left"], abs=.005)  # other computers may round differently
        leans = lambda r: {t["fact"]: t["lean"] for t in r["tilt"] if abs(t["lean"]) > .05}
        assert leans(a) == pytest.approx(leans(b), abs=.02)


def test_the_sample_is_the_typical_draw():
    assert e.find_draw() == e.DRAW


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
            assert all(t["fact"] in l["facts"] or t["fact"] in ("the rest", "species") for t in r["tilt"])


def test_every_photo_is_there_and_credited():
    _, raw = e.read_demo(ROOT / "demo" / "listings.json")
    for p in raw:
        assert (WEB / "img" / f"{p['PetID']}.webp").exists() and (WEB / "img" / f"{p['PetID']}-s.webp").exists()
        f = p["Photo"]
        assert f["page"].startswith("https://") and f["by"] and f["licence"] in {"CC0", "CC BY 2.0", "CC BY 3.0", "CC BY 4.0"}
        assert f["licence"] == "CC0" or f["by"] != "unknown", "CC BY needs a name"
    page = (WEB / "how.html").read_text(encoding="utf-8")
    assert e.fill(page, "credits", e.credit_rows(raw)) == page, "run: python -m twotails.export_game"


def test_a_page_without_the_right_place_is_an_error():
    with pytest.raises(ValueError, match="credits"):
        e.fill("<html></html>", "credits", "x")


@pytest.mark.parametrize("months, words", [(1, "1 month"), (11, "11 months"), (12, "1 year"), (20, "1 year and a half"), (40, "3 years"), (120, "10 years")])
def test_ages_read_well(months, words):
    assert e.age_words(months) == words


@pytest.mark.parametrize("form, health, words", [
    ((1, 1, 1), 1, "Full vet care"), ((1, 1, 2), 1, "Vaccinated, dewormed"), ((2, 2, 2), 1, "None yet"), ((3, 3, 2), 1, "Not sure"),
    ((3, 1, 2), 1, "Dewormed, vaccinated not sure"), ((1, 1, 1), 2, "Full vet care, minor injury"),
])
def test_care_says_what_the_form_says(form, health, words):
    assert e.care_words(dict(zip(("Vaccinated", "Dewormed", "Sterilized"), form), Health=health)) == words


def test_a_note_longer_than_its_story_is_refused(tmp_path):
    f = tmp_path / "x.json"
    f.write_text(json.dumps({"listings": [{"Name": "Mochi", "Words": 2, "Note": "three words here"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="Mochi"):
        e.read_demo(f)
