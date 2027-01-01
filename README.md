# Two Tails

**Five pairs of rescue pets a day. Which one found a home first?**

A free daily guessing game, made to raise money for animal shelters. Everybody gets the same five pairs. The plan: one sponsor pays for the whole day, and each finished game by a real person sends a small fixed amount to a shelter. An AI plays the same five pairs, so you can try to beat it.

![The game after one answer: two cats side by side, a table of facts between them, and blue bars showing which facts pulled the AI](docs/game.webp)

Built for the [PetFinder.my AI Fur Good](https://www.kaggle.com/competitions/petfinder-ai-fur-good) hackathon on Kaggle.

> **This is a first test version.** The 28 pets, their waiting times, the sponsor, the shelter and the money are made up. The photos show other animals, used under open licences. The seven sample days repeat each week, and no money moves. No number here says anything about real pets yet.

## Play it

There is nothing to build and no server to run. You need Python only to serve the files:

```
python -m http.server 8351 --directory web
```

Then open http://localhost:8351. Arrow keys pick a side, Enter goes on. Add `?practice=3` to the address to play any of the seven sample days again.

Your games stay in your own browser. The page sends nothing anywhere.

## Why a guessing game

- **Nobody has to pay.** Players play, sponsors pay. That works for people who cannot give. A gift at the end is a free choice.
- **The guesses are useful.** When most people pick the wrong animal, that shows which animals people misjudge. The game already tells each player what fools them most. Counting everybody's guesses needs a small server, and comes next.
- **A wrong answer pays the same as a right one.** The answers sit in the page, so knowing them must be worth nothing.
- **The animal that waited gets the last word.** Each game ends with a second look at the one you misjudged.

## One score, three jobs

The model gives each listing a single score, and turns it into a chance for each of five waiting times. From two listings it works out the chance that one went home before the other. That one chance does three jobs:

1. **Picks fair pairs.** A day starts easy (about 85% sure) and ends close to a coin flip (about 55%). Pairs are chosen by how sure the model is, never by whether it was right. The sample's outcomes are made up, and picked to be typical: the AI is right on 27 of the 35 pairs, and its own chances add up to 24.
2. **Plays against you.** You see its pick, how sure it was, and which facts pulled it. Because there is one score, the difference between two animals splits exactly into age, photos, care and so on, and the parts add up (tree SHAP values).
3. **Helps to spot bots.** We expect people to miss hard pairs more often than easy ones. A bot with the answers misses none.

## Does it work?

**Not known yet for real pets.** The table below comes from 4,000 made-up listings, and only shows that the code works from start to finish. In this made-up world the facts add up in a straight line, so a straight-line model wins, as it should.

| Which of two went home first? | Right |
|---|---|
| Coin flip | 50.0% |
| The one with more photos | 59.1% |
| The younger one | 74.0% |
| Table of age and species | 71.9% |
| Straight-line model | **78.4%** |
| Our model | 77.8% |

Each listing is scored by a model that never saw its rescuer. Listings with the same long description count as the same rescuer. Pairs are the same species, with waiting times at least two bands apart.

**Bot check, on simulated players.** Share of players held back, by number of games played:

| Player | 1 game | 3 | 7 | 14 |
|---|---|---|---|---|
| Answers at once, or always at the same pace | 100% | 100% | 100% | 100% |
| Reads the answers from the page | 0% | 73% | 100% | 100% |
| Guesses at random | 6% | 16% | 30% | 61% |
| Copies a human score | 2% | 9% | 22% | 49% |
| People held by mistake | 1% | 1% | 2% | 1% |

The last three bots copy human timing and taps perfectly, so only their answers can give them away. There are two gates. The first is a plain rule on today's pace. The second compares a player's answers over two weeks with what we expect of people, and it never learns from bots. We also tried a learned model of human timing. It caught little extra and stopped people who are simply quick, so we took it out.

One game is not enough to catch a careful bot, so a new player's money should wait two weeks before it is paid out. Only the first meeting with a pair counts, because people remember answers. The simulated people come from rules we wrote down in [`botcheck.py`](twotails/botcheck.py). Real players will replace them.

The check runs in the browser here, where a determined cheat could change it. A real launch must run it on a server.

## Run the model code

Python 3.11 or newer, and Node 22.7 or newer for the last two. On Mac and Linux write `.venv/bin/python`.

```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest                    # tests of the model and the bot check
.venv/Scripts/python -m twotails.report           # the tables above, about half a minute
.venv/Scripts/python -m twotails.export_game      # rebuilds the files the page loads
node scripts/stamp.mjs                            # after any change in web/, so saved copies update
node --test tests/game.test.mjs                   # tests of the game rules
```

The numbers above came from the exact library versions in [`requirements-lock.txt`](requirements-lock.txt).

With the files of the [PetFinder.my Adoption Prediction](https://www.kaggle.com/competitions/petfinder-adoption-prediction) competition, downloaded from Kaggle under its own rules, `python -m twotails.report --data path/to/train.csv` runs the same report on real listings. Those files are not in this repository.

## What is where

| Path | What it does |
|---|---|
| `web/` | The game: plain HTML, CSS and JavaScript, no build step |
| `twotails/data.py`, `features.py` | Load and check listings, group rescuers, turn listings into numbers |
| `twotails/model.py`, `explain.py` | The score, the chances and the reasons |
| `twotails/pairs.py` | Picks five fair pairs a day |
| `twotails/botcheck.py` | Simulated players and bots, and the check |
| `twotails/evaluate.py`, `report.py` | Simple rules to compare with, and the tables above |
| `twotails/synth.py` | The generator of made-up listings |
| `demo/listings.json` | The 28 made-up pets, with a credit for every photo |
| `scripts/stamp.mjs` | Gives the offline copy of the game a new name after a change |
| `tests/` | Tests, including one that the browser and Python give the same bot check numbers |

## What we do not claim

- "Still waiting after 100 days" means no adoption was seen in that time. It does not mean the animal never found a home.
- The blue bars explain the AI. They do not say why a real family chose an animal.
- RM 0.10 a game is a stand-in, not a researched price.

## Licence

The code is under the [MIT licence](LICENSE). Each photo keeps its own licence (CC0 or CC BY), listed with its author in [`demo/listings.json`](demo/listings.json) and on the "How it works" page. The typeface is [Gabarito](https://github.com/naipefoundry/gabarito), under the [SIL Open Font License](web/fonts/OFL.txt).
