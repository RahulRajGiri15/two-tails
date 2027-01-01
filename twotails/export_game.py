"""Write the files the web pages load.

    python -m twotails.export_game --data path/to/train.csv --photo-numbers data/photo_numbers.npz
    ... --photos path/to/train_images    also cut the photos again
    python -m twotails.export_game --only check      just the bot check and the simulated players, needs no data

The daily game does no machine learning in the browser. It gets one small file a day, with five
pairs, how sure the model was, and how each fact tipped the pair. The practice games have a file and
animals of their own, so they give nothing away about the days to come. Every animal is scored by a
model that never saw its rescuer. Without --photo-numbers the model goes by the facts alone. The
shelter page gets a small model of its own that knows only the facts, because nobody uploads a photo
there. The bot table is written straight into how.html, and the simulated numbers into the sponsor
and shelter pages, so they can be read without JavaScript.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import botcheck, data, features, pairs, photos, simulated, synth
from .explain import tilt
from .model import ListingModel, out_of_fold

ROOT = Path(__file__).resolve().parents[1]
SIZE = {1: "Small", 2: "Medium", 3: "Large", 4: "Very large"}
HAIR = {1: "short", 2: "medium", 3: "long"}
SPECIES = {1: "dog", 2: "cat"}
# The practice games, and the daily ones: from 1 January to 30 April 2027.
PRACTICE, DAYS = 7, 120
# An animal shown today stays away for 13 days. So any two weeks hold 140 different animals, and the
# bot check has up to 14 games in which nobody can know an answer from an earlier game.
REST = 13
# Words in a listing that could lead to a person. A quote with any of these is refused.
PRIVATE = re.compile(r"\d{4}|@|http|www|\.com|call|contact|whats|sms|e-?mail|facebook|instagram|\b(?:mr|mrs|ms|dr|jalan|taman|road|street)\b", re.I)


def chosen(part: str) -> list[dict]:
    """The listings for "practice" or "daily": an id, a name, a line of their own text, and where to crop."""
    return json.loads((ROOT / "demo" / "listings.json").read_text(encoding="utf-8"))[part]


def labels(folder: Path) -> tuple[dict, dict]:
    """Breed and colour names, from the two small tables that come with the listings."""
    b, c = pd.read_csv(folder / "breed_labels.csv"), pd.read_csv(folder / "color_labels.csv")
    return dict(zip(b.BreedID, b.BreedName)), dict(zip(c.ColorID, c.ColorName))


def breed_words(p, breeds: dict) -> str:
    soft = lambda n: n.capitalize() if n.startswith(("Domestic", "Mixed")) else n
    one, two = soft(breeds.get(p.Breed1, "Mixed breed")), soft(breeds.get(p.Breed2, ""))
    if not two or two == one:
        return one
    return f"{one} mix" if two == "Mixed breed" else f"{two} mix" if one == "Mixed breed" else f"{one} and {two}"


def coat_words(p, colours: dict) -> str:
    names = [colours[c].lower() for c in (p.Color1, p.Color2, p.Color3) if c in colours]
    text = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    return f"{text}, {HAIR[p.FurLength]} hair".capitalize()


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
        words = (done or ["none yet"]) + (["rest not sure"] if len(done) + len(unsure) == 3 else [f"{w} not sure" for w in unsure])
    if p["Health"] == 2:
        words.append("minor injury")
    return ", ".join(words).capitalize()


def card(p, note: str, waits: float, breeds: dict, colours: dict) -> dict:
    """What the player sees. Each fact is keyed by the group the model explains it with.

    waits is the chance that this animal is still waiting after 100 days, by the facts alone: the
    shelter page compares it with a pet whose photo it never sees.
    """
    words = len(str(p.Description).split())
    return {
        "id": p.PetID, "name": p.Name.strip(), "species": SPECIES[p.Type], "she": p.Gender == 2, "band": int(p.AdoptionSpeed), "waits": round(float(waits), 3), "note": note,
        "facts": {
            "age": age_words(p.Age), "breed": breed_words(p, breeds), "coat": coat_words(p, colours), "gender": "Female" if p.Gender == 2 else "Male",
            "size": SIZE[p.MaturitySize], "care": care_words(p._asdict()), "photos": f"{int(p.PhotoAmt)}" + (" and a video" if p.VideoAmt else ""),
            "story": f"{words} words", "fee": "Free" if p.Fee == 0 else f"RM {p.Fee}",
        },
    }


def pick_chosen(d: pd.DataFrame, picks: list[dict]) -> np.ndarray:
    """Row numbers of the chosen listings, after checking that each one may be shown."""
    where = pd.Series(np.arange(len(d)), index=d.PetID)
    rows = where.reindex([c["id"] for c in picks])
    if rows.isna().any():
        raise ValueError(f"not in the data: {[c['name'] for c, r in zip(picks, rows) if pd.isna(r)]}")
    rows = rows.to_numpy(int)
    ok = data.playable(d)[rows]
    for c, r, fine in zip(picks, rows, ok):
        if not fine:
            raise ValueError(f"{c['name']} may not be shown")
        if c["note"] not in " ".join(str(d.Description[r]).split()):
            raise ValueError(f"{c['name']}: the quote is not in the listing")
        if PRIVATE.search(c["note"]):
            raise ValueError(f"{c['name']}: the quote could lead to a person")
    return rows


def version(game: dict) -> str:
    """Changes whenever the pets or the days change, so old saved games are not read as new ones."""
    return hashlib.sha256(json.dumps([game["pets"], game["days"]], sort_keys=True).encode()).hexdigest()[:10]


def judge(d: pd.DataFrame, seen: np.ndarray | None = None, **how) -> dict:
    """What the models say about every listing. Each one is judged by a copy that never saw its rescuer."""
    band, groups = d.AdoptionSpeed.to_numpy(int), data.split_groups(d, photos.twins(seen))
    x = features.build(d)
    _, bands, parts = out_of_fold(x, band, groups, **how)
    waits = bands[:, -1]
    if seen is not None:
        _, bands, parts = out_of_fold(x, band, groups, seen, **how)
    return {"groups": groups, "bands": bands, "parts": parts, "waits": waits}


def build(d: pd.DataFrame, said: dict, picks: list[dict], breeds: dict, colours: dict, days: int, rest: int = 0) -> dict:
    """Days of pairs out of the chosen listings. said comes from judge()."""
    rows, groups, bands = pick_chosen(d, picks), said["groups"], said["bands"]
    plan = pairs.pick_days(pairs.candidates(d.AdoptionSpeed.to_numpy(int)[rows], d.Type.to_numpy()[rows], groups[rows], bands[rows]), days, rest=rest)
    plan["left"], plan["right"] = rows[plan.left], rows[plan.right]
    shown, notes = sorted(set(plan.left) | set(plan.right)), {r: c["note"] for r, c in zip(rows, picks)}
    ids = d.PetID.to_numpy()
    game = {
        "source": "PetFinder.my",
        "bands": data.BANDS,
        "pets": {ids[r]: card(p, notes[r], said["waits"][r], breeds, colours) for r, p in zip(shown, d.iloc[shown].itertuples(index=False))},
        "days": [[{"left": ids[r.left], "right": ids[r.right], "p_left": round(r.p_left, 3), "tilt": tilt(said["parts"], r.left, r.right)}
                  for r in day.itertuples()] for _, day in plan.groupby("day")],
    }
    return {"version": version(game), **game}


def one_day(game: dict, day: int) -> dict:
    """Everything the page needs for one day, and nothing about any other day."""
    five = game["days"][day]
    return {"version": game["version"], "bands": game["bands"], "pets": {r[side]: game["pets"][r[side]] for r in five for side in ("left", "right")}, "pairs": five}


def answers(game: dict) -> dict:
    """What the guess counter needs: the pairs and the real answers, without the cards."""
    return {"version": game["version"], "pets": {k: {"name": p["name"], "band": p["band"]} for k, p in game["pets"].items()},
            "days": [[{k: r[k] for k in ("left", "right", "p_left")} for r in day] for day in game["days"]]}


def summary(game: dict, draws: int = 10_000, seed: int = 0) -> dict:
    """How the model does on the pairs of a game, in all and for each step of the day.

    The same animals come back in many pairs, so the range draws the animals again, not the pairs.
    """
    rows = [(r["left"], r["right"], r["p_left"], game["pets"][r["left"]]["band"] < game["pets"][r["right"]]["band"]) for day in game["days"] for r in day]
    at = {k: i for i, k in enumerate(game["pets"])}
    a, b = (np.array([at[r[i]] for r in rows]) for i in (0, 1))
    p, left = np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
    right, sure, r = (p >= .5) == left, np.maximum(p, 1 - p), np.random.default_rng(seed)
    times = np.array([np.bincount(r.integers(0, len(at), len(at)), minlength=len(at)) for _ in range(draws)])
    weight = times[:, a] * times[:, b]
    steps = len(game["days"][0])

    def spread(part: slice) -> list[float]:
        w = weight[:, part]
        w = w[w.any(1)]
        return np.quantile((w * right[part]).sum(1) / w.sum(1), (.025, .975)).tolist()

    return {"pets": len(at), "days": len(game["days"]), "pairs": len(rows), "right": int(right.sum()), "said": float(sure.sum()), "share": float(right.mean()),
            "range": spread(slice(None)),
            "steps": [{"sure": float(sure[i::steps].mean()), "was": float(right[i::steps].mean()), "range": spread(slice(i, None, steps))} for i in range(steps)]}


def export_model(d: pd.DataFrame, seen: np.ndarray | None = None, **how) -> tuple[dict, ListingModel]:
    """The model, trained on every listing, as plain numbers: small enough for a web page.

    A node is [feature, threshold, left, right], a leaf is a single number. Go left when the value
    is at or below the threshold. With photos, a missing value follows the fifth number: 1 is left.
    """
    m = ListingModel(**how).fit(features.build(d), d.AdoptionSpeed.to_numpy(int), data.split_groups(d, photos.twins(seen)), seen)

    def flat(node: dict, out: list) -> int:
        at = len(out)
        if "leaf_value" in node:
            out.append(round(node["leaf_value"], 6))
            return at
        if node["decision_type"] != "<=":
            raise ValueError("only plain thresholds are written out")
        out.append(None)
        out[at] = [node["split_feature"], float(f"{node['threshold']:.6g}"), flat(node["left_child"], out), flat(node["right_child"], out)]
        if seen is not None:
            out[at].append(int(node["default_left"]))
        return at

    trees = []
    for t in m.booster.dump_model()["tree_info"]:
        trees.append([])
        flat(t["tree_structure"], trees[-1])
    out = {"listings": len(d), "features": m.booster.feature_name(), "cuts": m.cuts.round(6).tolist(), "slope": round(float(m.slope), 6), "trees": trees}
    if seen is not None:
        short = lambda v: [float(f"{n:.6g}") for n in v]
        out["look"] = {"made_by": photos.NETWORK, "side": photos.SIDE, "middle": short(m.line.middle), "spread": short(m.line.spread), "weights": short(m.line.weights[:, 0]), "base": m.line.base, "strength": m.line.strength}
    return out, m


def model_examples(m: ListingModel) -> list[dict]:
    """Worked examples on made-up listings, so that the browser version can be tested."""
    made_up = synth.listings(80, seed=5)
    made_up = made_up[(made_up[["Vaccinated", "Dewormed", "Sterilized"]] < 3).all(axis=1)]  # the form on the page has no "not sure"
    x = features.build(made_up)
    return [{"pet": typed(p), "features": f, "bands": b} for p, f, b in zip(made_up.itertuples(), x.to_dict("records"), m.bands(x).round(6).tolist())]


def typed(p) -> dict:
    """A listing as a shelter would type it into the page."""
    return {
        "species": SPECIES[p.Type], "age": p.Age, "photos": p.PhotoAmt, "video": p.VideoAmt > 0, "words": len(p.Description.split()), "fee": p.Fee,
        "size": SIZE[p.MaturitySize].lower(), "hair": HAIR[p.FurLength], "colours": 1 + (p.Color2 > 0) + (p.Color3 > 0), "black": p.Color1 == 1 and p.Color2 == 0,
        "female": p.Gender == 2, "mixed": p.Breed1 in (features.MIXED_BREED, *features.DOMESTIC_CAT) or p.Breed2 > 0,
        "vaccinated": p.Vaccinated == 1, "dewormed": p.Dewormed == 1, "neutered": p.Sterilized == 1, "hurt": p.Health >= 2,
    }


def crop(source: Path, target: Path, across: float, down: float, keep: float) -> None:
    """Cut a 4 by 5 portrait out of a photo, and save it small. Photos are never made larger."""
    from PIL import Image

    im = Image.open(source).convert("RGB")
    w, h = im.size
    tall = min(h, w * 5 / 4) * keep
    wide = tall * 4 / 5
    left, top = round((w - wide) * across / 100), round((h - tall) * down / 100)
    im = im.crop((left, top, left + round(wide), top + round(tall)))
    im.thumbnail((480, 600))
    im.save(target, "WEBP", quality=80, method=6)


def export_check(c: botcheck.BotCheck) -> tuple[dict, list[dict]]:
    """The bot check as plain numbers, plus worked examples so the browser version can be tested."""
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


def fill(page: str, part: str, rows: str) -> str:
    """Put rows between <!-- part --> and <!-- end part --> in a page."""
    new, n = re.subn(rf"(<!-- {part} -->\n).*?(<!-- end {part} -->)", lambda m: m[1] + rows + "\n" + m[2], page, flags=re.S)
    if n != 1:
        raise ValueError(f"the page needs one place for {part}")
    return new


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--data", type=Path, help="train.csv from the contest, with the two label tables one folder up")
    a.add_argument("--photo-numbers", type=Path, help="the file made by twotails.photos")
    a.add_argument("--photos", type=Path, help="train_images from the contest, to cut the photos again")
    a.add_argument("--only", choices=["game", "check"])
    o = a.parse_args()
    web = ROOT / "web"
    write = lambda path, text: path.write_text(text, encoding="utf-8", newline="\n")
    save = lambda path, v: write(path, json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n")
    if o.only != "check":
        if not o.data:
            a.error("the pairs need --data, the listings from the contest")
        export_pairs(o.data, o.photo_numbers, o.photos, web, save)
    if o.only == "game":
        return
    c = botcheck.learn()
    check, examples = export_check(c)
    save(web / "data" / "check.json", check)
    save(ROOT / "tests" / "fixtures" / "check-examples.json", examples)
    practice = json.loads((web / "data" / "practice.json").read_text(encoding="utf-8"))
    for name, parts in {"how.html": {"bots": bot_rows(check["caught"])}, **simulated.tables(c, practice)}.items():
        page = (web / name).read_text(encoding="utf-8")
        for part, rows in parts.items():
            page = fill(page, part, rows)
        write(web / name, page)


def export_pairs(path: Path, numbers: Path | None, folder: Path | None, web: Path, save) -> None:
    d = data.load(path)
    seen = photos.load(numbers, d.PetID) if numbers else None
    said, words = judge(d, seen), labels(path.parents[1])
    practice = build(d, said, chosen("practice"), *words, PRACTICE)
    daily = build(d, said, chosen("daily"), *words, DAYS, REST)
    save(web / "data" / "practice.json", practice)
    (web / "data" / "days").mkdir(exist_ok=True)
    for day in range(DAYS):
        save(web / "data" / "days" / f"{day + 1}.json", one_day(daily, day))
    save(ROOT / "server" / "answers.json", answers(daily))
    small, m = export_model(d)
    save(web / "data" / "model.json", small)
    save(ROOT / "tests" / "fixtures" / "model-examples.json", model_examples(m))
    if seen is not None:
        save(ROOT / "models" / "with-photos.json", export_model(d, seen)[0])
    if folder:
        for c in chosen("practice") + chosen("daily"):
            if c["id"] in practice["pets"] or c["id"] in daily["pets"]:
                crop(folder / f"{c['id']}-1.jpg", web / "img" / f"{c['id']}.webp", *c["crop"])
    for name, game in (("practice", practice), ("daily", daily)):
        t = summary(game)
        print(f"{name}: {t['days']} days with {t['pets']} pets. The model is right on {t['right']} of {t['pairs']} pairs ({t['share']:.1%}, range {t['range'][0]:.1%} to {t['range'][1]:.1%}). "
              f"Its own chances add up to {t['said']:.1f}")
        print("  pair of the day, sure and right: " + ", ".join(f"{x['sure']:.0%} {x['was']:.0%} ({x['range'][0]:.0%} to {x['range'][1]:.0%})" for x in t["steps"]))


if __name__ == "__main__":
    main()
