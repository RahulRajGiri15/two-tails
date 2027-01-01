"""Train, test against the baselines, and write one report.

    python -m twotails.report                      made-up data, about half a minute
    python -m twotails.report --data path/to/train.csv
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from . import botcheck, data, evaluate, features, synth
from .model import out_of_fold


def run(d, draws: int = 200, rounds: int = 250) -> dict:
    groups = data.split_groups(d)
    x, band, species = features.build(d), d.AdoptionSpeed.to_numpy(int), d.Type.to_numpy()
    score, bands, _ = out_of_fold(x, band, groups, rounds=rounds)
    ways = {**evaluate.baselines(d, x, band, groups), "our model": score}
    acc = lambda s, i: evaluate.pair_accuracy(s[i], band[i], species[i])
    every = np.arange(len(band))
    table = []
    for name, s in ways.items():
        row = {"way": name, "right": round(acc(s, every), 6)}
        if draws and name != "coin flip":
            row["range"] = evaluate.by_rescuer_interval(lambda i, s=s: acc(s, i), groups, draws)
        table.append(row)
    best = max((k for k in ways if k != "our model"), key=lambda k: acc(ways[k], every))
    out = {"listings": len(d), "groups": int(groups.max() + 1), "pair_accuracy": table, "best_baseline": best}
    if draws:
        out["our_model_minus_best"] = evaluate.by_rescuer_interval(
            lambda i: acc(score, i) - acc(ways[best], i), groups, draws)
    age = d.Age.to_numpy()
    parts = {"cats": species == 2, "dogs": species == 1, "under 4 months": age < 4, "4 to 12 months": (age >= 4) & (age <= 12),
             "over a year": age > 12, "one photo or none": d.PhotoAmt.to_numpy() <= 1}
    out["by_group"] = [{"group": k, "listings": int(m.sum()), "right": round(acc(score, np.flatnonzero(m)), 4)} for k, m in parts.items()]
    out["calibration"] = evaluate.pair_calibration(bands, band, species).to_dict("records")
    return out


def show(rep: dict) -> None:
    print(f"\n{rep['listings']:,} listings from {rep['groups']:,} rescuers, source: {rep['source']}\n")
    print("Which of two went home first? Same species, outcomes at least two bands apart.")
    for r in rep["pair_accuracy"]:
        print(f"  {r['way']:<24}{r['right']:.1%}   {'' if 'range' not in r else '{:.1%} to {:.1%}'.format(*r['range'])}")
    if "our_model_minus_best" in rep:
        print("  our model minus the best baseline ({}): {:+.1%} to {:+.1%}".format(rep["best_baseline"], *rep["our_model_minus_best"]))
    print("\nWhere it is weak")
    for r in rep["by_group"]:
        print(f"  {r['group']:<24}{r['right']:.1%}   {r['listings']:,} listings")
    print("\nWhen it says it is sure, is it?")
    for r in rep["calibration"]:
        print(f"  says {r['said']:.0%}   was right {r['was']:.0%}   {r['pairs']:,} pairs")
    print("\nBots caught, with about 1% of people held (simulated players, the check never learns from bots)")
    for r in rep["bots"]:
        print(f"  after {r['games']:>2} games  {r['bot']:<24} check {r['caught']:.0%}   simple rule {r['simple_rule']:.0%}   people held {r['people_held']:.1%}")


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--data", help="train.csv from the contest. Leave out to use made-up listings")
    a.add_argument("--out", default="artifacts/report.json")
    a.add_argument("--draws", type=int, default=200)
    o = a.parse_args()
    path = o.data or data.find_kaggle_csv()
    d = data.load(path) if path else synth.listings(4000, seed=7)
    rep = {"source": "contest data" if path else "made-up listings, the scores say nothing about real pets", **run(d, o.draws), "bots": botcheck.run()}
    Path(o.out).parent.mkdir(parents=True, exist_ok=True)
    Path(o.out).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    show(rep)


if __name__ == "__main__":
    main()
