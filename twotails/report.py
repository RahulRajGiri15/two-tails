"""Train, test against the baselines, and write one report.

    python -m twotails.report                            made-up data, about half a minute
    python -m twotails.report --data path/to/train.csv   the real listings, one to two minutes
    ... --photo-numbers data/photo_numbers.npz           and their first photos, a few minutes more
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import botcheck, data, evaluate, features, pairs, photos, synth
from .model import out_of_fold


def game_days(d, band: np.ndarray, bands: np.ndarray, groups: np.ndarray, days: int = 500) -> list[dict]:
    """Let the model play days picked by the game's own rules. One row per step, from easy to hard."""
    show = np.flatnonzero(data.playable(d))
    t = pairs.pick_days(pairs.candidates(band[show], d.Type.to_numpy()[show], groups[show], bands[show]), days)
    l, q = show[t.left], show[t.right]
    sure, right = np.maximum(t.p_left, 1 - t.p_left), (t.p_left > .5).to_numpy() == (band[l] < band[q])
    return [{"step": int(s) + 1, "pairs": int(m.sum()), "said": round(float(sure[m].mean()), 3), "was": round(float(right[m].mean()), 3)}
            for s in range(len(pairs.LADDER)) for m in [(t.slot == s).to_numpy()]]


def run(d, draws: int = 200, rounds: int = 250, seen: np.ndarray | None = None) -> dict:
    groups = data.split_groups(d, photos.twins(seen))
    x, band, species = features.build(d), d.AdoptionSpeed.to_numpy(int), d.Type.to_numpy()
    score, bands, _ = out_of_fold(x, band, groups, rounds=rounds)
    simple = evaluate.baselines(d, x, band, groups, seen)
    ways = {**simple, "our model": score}
    if seen is not None:
        facts_only = score
        score, bands, _ = out_of_fold(x, band, groups, seen, rounds=rounds)
        ways = {**simple, "our model, without photos": facts_only, "our model": score}
    acc = lambda s, i: evaluate.pair_accuracy(s[i], band[i], species[i])
    every = np.arange(len(band))
    table = []
    for name, s in ways.items():
        row = {"way": name, "right": round(acc(s, every), 6)}
        if draws and name != "coin flip":
            row["range"] = evaluate.by_rescuer_interval(lambda i, s=s: acc(s, i), groups, draws)
        table.append(row)
    best = max(simple, key=lambda k: acc(simple[k], every))
    out = {"listings": len(d), "rescuers": int(d.RescuerID.nunique()), "groups": int(groups.max() + 1), "pair_accuracy": table, "best_baseline": best}
    if draws:
        out["our_model_minus_best"] = evaluate.by_rescuer_interval(
            lambda i: acc(score, i) - acc(ways[best], i), groups, draws)
        if seen is not None:
            alone = simple["the first photo and nothing else"]
            out["photos_add"] = evaluate.by_rescuer_interval(lambda i: acc(score, i) - acc(facts_only, i), groups, draws)
            out["photo_alone_minus_facts"] = evaluate.by_rescuer_interval(lambda i: acc(alone, i) - acc(facts_only, i), groups, draws)
    age = d.Age.to_numpy()
    parts = {"cats": species == 2, "dogs": species == 1, "under 4 months": age < 4, "4 to 12 months": (age >= 4) & (age <= 12),
             "over a year": age > 12, "one photo or none": d.PhotoAmt.to_numpy() <= 1}
    out["by_group"] = [{"group": k, "listings": int(m.sum()), "right": round(acc(score, np.flatnonzero(m)), 4)} for k, m in parts.items()]
    if seen is not None:
        for row, m in zip(out["by_group"], parts.values()):
            row["without_photos"] = round(acc(facts_only, np.flatnonzero(m)), 4)
    out["calibration"] = evaluate.pair_calibration(bands, band, species).to_dict("records")
    out["can_be_shown"] = int(data.playable(d).sum())
    out["game_days"] = game_days(d, band, bands, groups)
    return out


def show(rep: dict) -> None:
    print(f"\n{rep['listings']:,} listings from {rep['rescuers']:,} rescuers in {rep['groups']:,} groups, source: {rep['source']}\n")
    print("Which of two went home first? Same species, outcomes at least two bands apart.")
    for r in rep["pair_accuracy"]:
        print(f"  {r['way']:<36}{r['right']:.1%}   {'' if 'range' not in r else '{:.1%} to {:.1%}'.format(*r['range'])}")
    if "our_model_minus_best" in rep:
        print("  our model minus the best baseline ({}): {:+.1%} to {:+.1%}".format(rep["best_baseline"], *rep["our_model_minus_best"]))
    if "photos_add" in rep:
        print("  what the photos add to our model: {:+.1%} to {:+.1%}".format(*rep["photos_add"]))
        print("  the first photo alone minus our model without photos: {:+.1%} to {:+.1%}".format(*rep["photo_alone_minus_facts"]))
    print("\nWhere it is weak")
    for r in rep["by_group"]:
        print(f"  {r['group']:<24}{r['right']:.1%}   {r['listings']:,} listings" + (f"   without photos {r['without_photos']:.1%}" if "without_photos" in r else ""))
    print("\nWhen it says it is sure, is it?")
    for r in rep["calibration"]:
        print(f"  says {r['said']:.0%}   was right {r['was']:.0%}   {r['pairs']:,} pairs")
    print(f"\nOn 500 days of pairs picked by the game's rules, from {rep['can_be_shown']:,} listings that can be shown")
    for r in rep["game_days"]:
        print(f"  pair {r['step']}   says {r['said']:.0%}   was right {r['was']:.0%}")
    print(f"  {sum(r['was'] for r in rep['game_days']):.1f} of 5 a day")
    print("\nBots caught, with about 1% of people held (simulated players, the check never learns from bots)")
    for r in rep["bots"]:
        print(f"  after {r['games']:>2} games  {r['bot']:<24} check {r['caught']:.0%}   simple rule {r['simple_rule']:.0%}   people held {r['people_held']:.1%}")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--data", help="train.csv from the contest. Leave out to use made-up listings")
    a.add_argument("--photo-numbers", help="the file made by twotails.photos")
    a.add_argument("--out", default="artifacts/report.json")
    a.add_argument("--draws", type=int, default=200)
    o = a.parse_args()
    path = o.data or data.find_kaggle_csv()
    d = data.load(path) if path else synth.listings(4000, seed=7)
    seen = photos.load(o.photo_numbers, d.PetID) if o.photo_numbers else None
    rep = {"source": "contest data" if path else "made-up listings, the scores say nothing about real pets", **run(d, o.draws, seen=seen), "bots": botcheck.run()}
    Path(o.out).parent.mkdir(parents=True, exist_ok=True)
    Path(o.out).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    show(rep)


if __name__ == "__main__":
    main()
