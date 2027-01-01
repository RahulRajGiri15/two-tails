"""Made-up players for the sponsor and shelter pages, until real people have played.

Everything in this file is simulated, and the pages say so next to every number. The players come
from botcheck.py and the pairs are those of the practice games.
"""
from __future__ import annotations

import numpy as np

from . import botcheck


def day_report(check: botcheck.BotCheck, players: int = 1000, bots: int = 50, seed: int = 11) -> dict:
    """One day of players who each finished a game, and which games the sponsor would pay for."""
    r = np.random.default_rng(seed)
    held = {"people": 0, "bots": 0}
    for i in range(players):
        games, kind = int(r.integers(1, botcheck.LOOK_BACK + 1)), botcheck.KINDS[i % len(botcheck.KINDS)] if i < bots else None
        p = botcheck.person(r, games) if kind is None else botcheck.bot(r, games, kind)
        held["bots" if kind else "people"] += int(check.is_bot(botcheck.pace(p), botcheck.answers(p), games)[0])
    return {"finished": players, "bots": bots, "bots_held": held["bots"], "people_held": held["people"], "paid": players - held["bots"] - held["people"]}


def guesses(game: dict, players: int = 1000, seed: int = 12) -> list[list[float]]:
    """For each pair, the share of simulated people who got it."""
    r, band = np.random.default_rng(seed), {k: p["band"] for k, p in game["pets"].items()}
    sure = lambda x: x["p_left"] if band[x["left"]] < band[x["right"]] else 1 - x["p_left"]
    return [[round(r.binomial(players, botcheck.human_right_chance(sure(x))) / players, 3) for x in day] for day in game["days"]]


def week(check: botcheck.BotCheck, seed: int = 13) -> list[dict]:
    """Seven days of a slowly growing game, for the shelter's money table."""
    r, rows = np.random.default_rng(seed), []
    for i in range(7):
        players = int(r.normal(600 + 40 * i, 40))
        d = day_report(check, players, bots=players // 20, seed=seed + 1 + i)
        rows.append({"finished": d["finished"], "paid": d["paid"]})
    return rows


def tables(check: botcheck.BotCheck, game: dict, price: float = 0.10) -> dict[str, dict[str, str]]:
    """The rows for both pages, by page and by the place they belong to."""
    row = lambda name, *cells: f'<tr><th scope="row">{name}</th>' + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
    rm = lambda games: f"RM&nbsp;{games * price:,.2f}"
    d, w = day_report(check), week(check)
    bill = [row("Finished", f"{d['finished']:,}"), row("Held back by the bot check", d["finished"] - d["paid"]), row("Paid for", d["paid"]), row("Your bill", rm(d["paid"]))]
    misses = (f"<p>The check held back {d['bots_held']} of the {d['bots']} bots, and {d['people_held']} of the {d['finished'] - d['bots']} people by mistake. "
              f"So you still paid for {d['bots'] - d['bots_held']} bot games. Some careful bots need two weeks to give themselves away, and some never do.</p>")
    name, pairs = lambda k: game["pets"][k]["name"], []
    for day, shares in zip(game["days"], guesses(game)):
        for x, share in zip(day, shares):
            first, second = sorted((x["left"], x["right"]), key=lambda k: game["pets"][k]["band"])
            pairs.append((share, f"{name(first)} before {name(second)}"))
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    days = [row(n, f"{x['finished']:,}", f"{x['paid']:,}", rm(x["paid"])) for n, x in zip(names, w)]
    total = {k: sum(x[k] for x in w) for k in ("finished", "paid")}
    return {
        "sponsor.html": {"bill": "\n".join(bill), "misses": misses},
        "shelter.html": {"guesses": "\n".join(row(n, f"{s:.0%}") for s, n in sorted(pairs)[:5]),
                         "week": "\n".join(days + [row("The week", f"{total['finished']:,}", f"{total['paid']:,}", rm(total["paid"]))])},
    }
