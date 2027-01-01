"""Write the files the web page loads.

    python -m twotails.export_game                 everything, less than a minute
    python -m twotails.export_game --only game     just the pairs, a few seconds
    python -m twotails.export_game --find-draw     repeat the search behind DRAW

The page does no machine learning of its own for the daily game. It gets five pairs a day, how
sure the model was, and how each fact tipped the pair. It also gets the bot check, which runs
in the browser. The photo credits and the bot table are written straight into how.html, so they
can be read without JavaScript.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import botcheck, data, features, pairs, synth
from .explain import tilt
from .model import ListingModel

ROOT = Path(__file__).resolve().parents[1]
SIZE = {1: "Small", 2: "Medium", 3: "Large", 4: "Very large"}
SPECIES = {1: "dog", 2: "cat"}
DAYS = 7
# The made-up outcomes come from one random draw, picked by find_draw() below.
DRAW = 161


def read_demo(path: Path) -> tuple[pd.DataFrame, list[dict]]:
    raw = json.loads(path.read_text(encoding="utf-8"))["listings"]
    for p in raw:
        if p["Words"] < len(p["Note"].split()):
            raise ValueError(f"{p['Name']}: the note is longer than the story it comes from")
    d = pd.DataFrame(raw)
    d["Description"] = [n + " more" * (w - len(n.split())) for n, w in zip(d.Note, d.Words)]
    return d, raw


def age_words(months: int) -> str:
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''}"
    years, rest = divmod(months, 12)
    return f"{years} year{'s' if years != 1 else ''}" + (" and a half" if rest >= 6 and years < 5 else "")


def care_words(p: dict) -> str:
    """Every field the model counts as care, in a few words. 3 on the form means "not sure"."""
    jobs = {"Vaccinated": "vaccinated", "Dewormed": "dewormed", "Sterilized": "neutered"}
    done = [w for k, w in jobs.items() if p[k] == 1]
    unsure = [w for k, w in jobs.items() if p[k] == 3]
    if len(done) == 3:
        words = ["full vet care"]
    elif unsure and not done:
        words = ["not sure"]
    else:
        words = (done or ["none yet"]) + [f"{w} not sure" for w in unsure]
    if p["Health"] == 2:
        words.append("minor injury")
    return ", ".join(words).capitalize()


def card(p: dict, band: int) -> dict:
    """What the player sees. Each fact is keyed by the group the model explains it with."""
    return {
        "id": p["PetID"], "name": p["Name"], "species": SPECIES[p["Type"]], "she": p["Gender"] == 2, "band": int(band), "note": p["Note"],
        "facts": {
            "age": age_words(p["Age"]), "breed": p["BreedText"], "coat": p["CoatText"], "gender": "Female" if p["Gender"] == 2 else "Male",
            "size": SIZE[p["MaturitySize"]], "care": care_words(p), "photos": f"{p['PhotoAmt']}" + (" and a video" if p["VideoAmt"] else ""),
            "story": f"{p['Words']} words", "fee": "Free" if p["Fee"] == 0 else f"RM {p['Fee']}",
        },
    }


@cache
def scored():
    """The demo listings, and what a model trained on 4,000 made-up listings thinks of them."""
    d, raw = read_demo(ROOT / "demo" / "listings.json")
    if not data.playable(d).all():
        raise ValueError(f"not playable: {d.Name[~data.playable(d)].tolist()}")
    world = synth.listings(4000, seed=7)
    m = ListingModel().fit(features.build(world), world.AdoptionSpeed.to_numpy(int), data.split_groups(world))
    x = features.build(d)
    return d, raw, world.attrs["cuts"], m.parts(x), m.bands(x)


def draw_days(seed: int, days: int = DAYS) -> tuple[np.ndarray, pd.DataFrame]:
    """Give the demo listings made-up outcomes, and pick the days."""
    d, _, cuts, _, bands = scored()
    band = synth.outcomes_for(d, cuts, seed)
    return band, pairs.pick_days(pairs.candidates(band, d.Type, d.RescuerID, bands), days, seed)


def find_draw(draws: int = 400) -> int:
    """The most typical draw: each day, the model is right about as often as it says it is.

    The outcomes of the demo are made up, so some draws flatter the model and some make it look
    foolish. This one does neither, which also means its score on the demo proves nothing. Only
    draws that use every animal, show cats and dogs every day and keep within 0.1 of the planned
    difficulty count.
    """
    d = scored()[0]
    best = (np.inf, -1)
    for seed in range(draws):
        try:
            band, t = draw_days(seed)
        except ValueError:  # not enough clear pairs in this draw
            continue
        sure = np.maximum(t.p_left, 1 - t.p_left)
        right = (t.p_left > .5).to_numpy() == (band[t.left] < band[t.right])
        mixed = pd.Series(d.Type.to_numpy()[t.left]).groupby(t.day.to_numpy()).nunique().min() == 2
        if mixed and len(set(t.left) | set(t.right)) == len(d) and np.abs(sure - np.take(pairs.LADDER, t.slot)).max() <= .1:
            best = min(best, (float(((right - sure).groupby(t.day).sum() ** 2).sum()), seed))
    return best[1]


def version(game: dict) -> str:
    """Changes whenever the pets or the days change, so old saved games are not read as new ones."""
    return hashlib.sha256(json.dumps([game["pets"], game["days"]], sort_keys=True).encode()).hexdigest()[:10]


def build(seed: int = DRAW) -> dict:
    d, raw, _, parts, _ = scored()
    band, picked = draw_days(seed)
    data.check(d.assign(AdoptionSpeed=band))
    game = {
        "source": "made-up listings",
        "bands": data.BANDS,
        "pets": {p["PetID"]: card(p, b) for p, b in zip(raw, band)},
        "days": [[{"left": raw[r.left]["PetID"], "right": raw[r.right]["PetID"], "p_left": round(r.p_left, 3),
                   "tilt": tilt(parts, r.left, r.right)} for r in day.itertuples()] for _, day in picked.groupby("day")],
    }
    return {"version": version(game), **game}


def export_check() -> tuple[dict, list[dict]]:
    """The bot check as plain numbers, plus worked examples so the browser version can be tested."""
    c = botcheck.learn()
    r = np.random.default_rng(5)
    examples = []
    for kind, games in [(None, 1), (None, 7), ("instant", 1), ("steady", 3), ("knows the answers", 7), ("knows the answers", 14), ("guesses at random", 14)]:
        p = botcheck.person(r, games) if kind is None else botcheck.bot(r, games, kind)
        p = botcheck.Plays(*(np.round(v, 4) for v in (p.choice_ms, p.read_ms, p.aim)), p.right, np.round(p.sure, 4))
        today, so_far = botcheck.pace(p), botcheck.answers(p)
        examples.append({"kind": kind or "person", "games": games, "choice_ms": p.choice_ms.tolist(), "read_ms": p.read_ms.tolist(), "aim": p.aim.tolist(),
                         "right": p.right.astype(int).tolist(), "sure": p.sure.tolist(), "pace": today.tolist(), "answers": so_far.tolist(),
                         "gates": c.reasons(today, so_far, games)[0].astype(int).tolist()})
    usual = {str(g): {"middle": u.middle.round(6).tolist(), "unmix": u.unmix.round(6).tolist(), "limit": round(u.limit, 6)} for g, u in c.usual.items()}
    return {"source": "simulated players", "rule": botcheck.RULE, "usual": usual, "caught": botcheck.run(c)}, examples


BOT_NAMES = {"instant": "Answers at once", "steady": "Same pace every time", "knows the answers": "Reads the answers from the page",
             "guesses at random": "Guesses at random", "human score": "Copies a human score"}


def bot_rows(caught: list[dict]) -> str:
    row = lambda name, cells: f'<tr><th scope="row">{name}</th>' + "".join(f"<td>{c:.0%}</td>" for c in cells) + "</tr>"
    rows = [row(name, [r["caught"] for r in caught if r["bot"] == kind]) for kind, name in BOT_NAMES.items()]
    return "\n".join(rows + [row("People held by mistake", [r["people_held"] for r in caught if r["bot"] == "instant"])])


def credit_rows(raw: list[dict]) -> str:
    rows = []
    for p in raw:
        f = {k: html.escape(v) for k, v in p["Photo"].items()}
        title = f"“{f['title']}”" if "title" in f else "photo"
        by = "photographer not named" if f["by"] == "unknown" else f"by {f['by']}"
        rows.append(f'<li>{html.escape(p["Name"])}: <a href="{f["page"]}" rel="noopener">{title}</a> {by}, {f["where"]}, <a href="{f["licence_url"]}" rel="noopener">{f["licence"]}</a></li>')
    return "\n".join(rows)


def fill(page: str, part: str, rows: str) -> str:
    """Put rows between <!-- part --> and <!-- end part --> in a page."""
    new, n = re.subn(rf"(<!-- {part} -->\n).*?(<!-- end {part} -->)", lambda m: m[1] + rows + "\n" + m[2], page, flags=re.S)
    if n != 1:
        raise ValueError(f"the page needs one place for {part}")
    return new


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--only", choices=["game", "check"])
    a.add_argument("--find-draw", action="store_true")
    o = a.parse_args()
    if o.find_draw:
        print("best draw:", find_draw())
        return
    web = ROOT / "web"
    write = lambda path, text: path.write_text(text, encoding="utf-8", newline="\n")
    save = lambda path, v: write(path, json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n")
    page = (web / "how.html").read_text(encoding="utf-8")
    if o.only != "game":
        check, examples = export_check()
        save(web / "data" / "check.json", check)
        save(ROOT / "tests" / "fixtures" / "check-examples.json", examples)
        page = fill(page, "bots", bot_rows(check["caught"]))
    if o.only != "check":
        game = build()
        save(web / "data" / "game.json", game)
        page = fill(page, "credits", credit_rows(scored()[1]))
        for i, day in enumerate(game["days"], 1):
            print(f"day {i}")
            for r in day:
                l, q = game["pets"][r["left"]], game["pets"][r["right"]]
                first, model = (l if l["band"] < q["band"] else q), (l if r["p_left"] > .5 else q)
                print(f"  {l['name']:<10} v {q['name']:<10} first: {first['name']:<10} model: {model['name']:<10} {max(r['p_left'], 1 - r['p_left']):.0%}  {r['tilt'][0]['fact']}")
    write(web / "how.html", page)


if __name__ == "__main__":
    main()
