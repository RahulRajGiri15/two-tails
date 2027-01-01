# Two Tails

**Five pairs of rescue pets a day. Which one found a home first?**

A free daily guessing game, made to raise money for animal shelters. Everybody gets the same five pairs. The plan: one sponsor pays for the whole day, and each finished game by a real person sends a small fixed amount to a shelter. An AI plays the same five pairs, so you can try to beat it.

![The game after one answer: two cats side by side, a table of facts between them, and blue bars showing which facts pulled the AI](docs/game.webp)

Built for the [PetFinder.my AI Fur Good](https://www.kaggle.com/competitions/petfinder-ai-fur-good) hackathon on Kaggle.

> **This is a first test version.** The 28 pets, their waiting times, the sponsor, the shelter and the money are made up. The photos show other animals, used under open licences. The seven sample days repeat each week, and no money moves. The model has been tested on real listings, [see below](#does-it-work). The game does not use them yet: its AI learned from 4,000 made-up listings.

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

The model reads the facts on the card, such as the age and the number of photos. It does not look at the photos or read the text. It gives each listing a single score, and turns it into a chance for each of five waiting times: the same day, the first week, 8 to 30 days, 1 to 3 months, and still waiting after 100 days. From two listings it works out the chance that one went home before the other. That one chance does three jobs:

1. **Picks fair pairs.** A day starts easy (about 85% sure) and ends close to a coin flip (about 55%). Pairs are chosen by how sure the model is, never by whether it was right. The sample's outcomes are made up, and picked to be typical: the AI is right on 27 of the 35 pairs, and its own chances add up to 24.
2. **Plays against you.** You see its pick, how sure it was, and which facts pulled it. Because there is one score, the difference between two animals splits exactly into age, photos, care and so on, and the parts add up (tree SHAP values).
3. **Helps to spot bots.** We expect people to miss hard pairs more often than easy ones. A bot with the answers misses none.

## Does it work?

**The model, on 14,993 real listings.** They come from PetFinder.my, in the [Adoption Prediction](https://www.kaggle.com/competitions/petfinder-adoption-prediction) data of the contest, and were posted by 5,595 rescuers. Each listing is scored by a model that never saw its rescuer. Rescuers who posted the same long description count as one.

| Which of two went home first? | Right | 95% range |
|---|---|---|
| Coin flip | 50.0% | |
| The one with more photos | 52.7% | 51.2 to 54.4% |
| Table of age and species | 61.2% | 59.7 to 62.2% |
| The younger one | 61.8% | 60.5 to 63.0% |
| Straight-line model | 66.9% | 65.9 to 68.0% |
| The same, with cats and dogs apart and age in steps | 68.6% | 67.5 to 69.6% |
| **Our model** | **69.8%** | 68.7 to 70.9% |

Our model beats the best of these simple ways by 0.6 to 2.0 points (95% range). That is a small gain, but not luck. Both pets are the same species, and their waits are at least two steps apart on the list of five above. For the range we drew the rescuers again at random 200 times, because one rescuer's pets are alike.

**Is it sure for a reason?** We let the model trained on real listings play 500 days of pairs, picked by the game's own rules from the 8,693 listings that can be shown:

| Pair of the day | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| The AI says it is sure | 85% | 76% | 69% | 62% | 55% |
| It was right | 89% | 80% | 67% | 63% | 57% |

Added up, the AI gets 3.6 of 5 right on an average day, so there is room to beat it. Each column is 500 pairs, so it can be off by 3 to 4 points.

**Where it is weak:** young animals. When both pets are under four months old it is right 61.3% of the time, from four months to a year 63.8%, and over a year 72.9%. It is also a little better with dogs (71.2%) than with cats (68.0%).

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
.venv/Scripts/python -m twotails.report           # a trial run on made-up listings, about half a minute
.venv/Scripts/python -m twotails.export_game      # rebuilds the files the page loads
node scripts/stamp.mjs                            # after any change in web/, so saved copies update
node --test tests/game.test.mjs                   # tests of the game rules
```

The numbers above came from the exact library versions in [`requirements-lock.txt`](requirements-lock.txt).

The numbers for real listings need `petfinder-adoption-prediction/train/train.csv` from the [contest data](https://www.kaggle.com/competitions/petfinder-ai-fur-good/data), downloaded from Kaggle under its own rules. It is not in this repository. Then run:

```
.venv/Scripts/python -m twotails.report --data path/to/train.csv      # one to two minutes
```

The trial run uses a made-up world where the facts add up in a straight line. There the straight-line model wins (78.4% against 77.8%), as it should. That run only shows that the code works from start to finish.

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
- The data shows how a listing looked when it was collected. Photos or text may have been added after the first day, and we cannot see that.
- The blue bars explain the AI. They do not say why a real family chose an animal.
- RM 0.10 a game is a stand-in, not a researched price.

## Licence

The code is under the [MIT licence](LICENSE). Each photo keeps its own licence (CC0 or CC BY), listed with its author in [`demo/listings.json`](demo/listings.json) and on the "How it works" page. The typeface is [Gabarito](https://github.com/naipefoundry/gabarito), under the [SIL Open Font License](web/fonts/OFL.txt).
