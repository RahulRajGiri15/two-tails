# Two Tails

**Five pairs of rescue pets a day. Which one found a home first?**

A free daily guessing game, made to raise money for animal shelters. Everybody gets the same five pairs. The plan: one sponsor pays for the whole day, and each finished game by a real person sends a small fixed amount to a shelter. An AI plays the same five pairs, so you can try to beat it.

![The game after one answer: two dogs side by side, a table of facts between them, and blue bars showing what pulled the AI](docs/game.webp)

Built for the [PetFinder.my AI Fur Good](https://www.kaggle.com/competitions/petfinder-ai-fur-good) hackathon on Kaggle.

> **This is a test version.** The pets are real: 232 old listings from [PetFinder.my](https://www.petfinder.my/), with their real waiting times, used within the rules of the contest. The sponsor, the shelter, the money and every player count are made up, and marked as simulated where they appear. There are new pairs for every day until 30 April 2027, and no money moves.

## Play it

**[rahulrajgiri15.github.io/two-tails](https://rahulrajgiri15.github.io/two-tails/)**. It works on phones. After a visit, that day and the next three also work without internet (only that day, if the browser saves data).

Or run it on your own computer. There is nothing to build, and you need Python only to serve the files:

```
python -m http.server 8351 --directory web
```

Then open http://localhost:8351. Arrow keys pick a side, Enter goes on. Add `?practice=3` to the address to play one of the seven practice games.

Your games stay in your own browser. The page sends nothing anywhere.

There are two more screens:

- [For sponsors](https://rahulrajgiri15.github.io/two-tails/sponsor.html): type in a name and a price, play a day with that sponsor, and see a sample bill.
- [For shelters](https://rahulrajgiri15.github.io/two-tails/shelter.html): describe a pet, and a small model puts it in line with pets that waited. Below it: which pairs people misjudge, and a week of money. Both are simulated until real people play.

## Why a guessing game

- **Nobody has to pay.** Players play, sponsors pay. That works for people who cannot give. A gift at the end is a free choice.
- **The guesses are useful.** When most people pick the wrong animal, that shows which animals people misjudge. The game tells each player what fools them most. A small server to count the first guesses of every player is written and tested in [`server/`](server/README.md). It is switched off, because it needs a Cloudflare account.
- **A wrong answer pays the same as a right one.** The answers are in the files the page loads, so knowing them must be worth nothing.
- **The animal that waited gets the last word.** Each game ends with a second look at the one you misjudged.

## One score, three jobs

The model looks at the first photo and reads the facts on the card, such as the age and the number of photos. Of the story it knows only the length. It gives each listing a single score, and turns it into a chance for each of five waiting times: the same day, the first week, 8 to 30 days, 1 to 3 months, and still waiting after 100 days. From two listings it works out the chance that one went home before the other. That one chance does three jobs:

1. **Picks fair pairs.** A day starts easy (about 85% sure) and ends close to a coin flip (about 55%). Pairs are chosen by how sure the model is, never by whether it was right. Until 30 April no pair comes twice, and no animal comes back within two weeks.
2. **Plays against you.** You see its pick, how sure it was, and which facts pulled it. Because there is one score, the difference between two animals splits exactly into age, photo, care and so on, and the parts add up (tree SHAP values).
3. **Helps to spot bots.** We expect people to miss hard pairs more often than easy ones. A bot with the answers misses none.

## Does it work?

**The model, on 14,993 real listings.** They come from PetFinder.my, in the [Adoption Prediction](https://www.kaggle.com/competitions/petfinder-adoption-prediction) data of the contest, and were posted by 5,595 rescuers. Each listing is scored by a model that never saw its rescuer. Rescuers who posted the same long description, or nearly the same photo, count as one.

| Which of two went home first? | Right | 95% range |
|---|---|---|
| Coin flip | 50.0% | |
| The one with more photos | 52.7% | 51.0 to 54.4% |
| Table of age and species | 61.5% | 60.0 to 62.8% |
| The younger one | 61.8% | 60.2 to 63.0% |
| Straight-line model on the facts | 67.1% | 65.8 to 68.4% |
| The same, with cats and dogs apart and age in steps | 68.8% | 67.5 to 70.0% |
| Our model, without photos | 70.1% | 68.7 to 71.3% |
| The first photo and nothing else | 71.3% | 70.0 to 72.3% |
| **Our model** | **73.8%** | 72.7 to 75.0% |

**One photo says more than all the facts together**, by 0.2 to 2.3 points (95% range). Adding it to our model gains 3.2 to 4.5 points. Both pets are the same species, and their waits are at least two steps apart on the list of five above. For the range we drew the rescuers again at random 200 times, because one rescuer's pets are alike.

**How it sees a photo.** [DINOv2](https://github.com/facebookresearch/dinov2) (small), an open image model, describes each first photo with 384 numbers. It is used as it is. A straight line then learns from the listings how quickly pets in such photos found a home, and the trees get that one number next to the facts. Each listing trains the trees with a number from a line that never saw its rescuer. A photo also shows age, breed and coat, so this does not mean that a better photo finds a home sooner.

**Is it sure for a reason?** We let the model trained on real listings play 500 days of pairs, picked by the game's own rules from the 8,656 listings that can be shown:

| Pair of the day | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| The AI says it is sure | 85% | 76% | 69% | 62% | 55% |
| It was right | 88% | 80% | 75% | 63% | 59% |

Added up, the AI gets 3.7 of 5 right on an average day, so there is room to beat it. Each column is 500 pairs, so it can be off by 3 to 4 points.

**On the pairs that are online:** 600 pairs for 120 days, from 1 January to 30 April 2027, with 202 animals. The AI is right on 427 of them, 71.2% (95% range 63.4 to 78.5%). Its own chances add up to 417. By pair of the day it is right on 90, 84, 72, 62 and 47%. The last one should be 55%, but one step can be off by up to 16 points. The ranges are wide because the same animals come back in new pairs, so we drew the animals again, not the pairs. The seven practice games have 30 other animals, and give nothing away about the days to come. There the AI had a lucky week: 28 of 35, where its own chances add up to 24.

**Where it is weak:** young animals. When both pets are under four months old it is right 68.3% of the time, from four months to a year 69.3%, and over a year 77.1%. Photos helped the youngest most: without them it was 61.8%. It is also better with dogs (75.1%) than with cats (72.2%).

**Bot check, on simulated players.** Share of players held back, by number of games played:

| Player | 1 game | 3 | 7 | 14 |
|---|---|---|---|---|
| Answers at once, or always at the same pace | 100% | 100% | 100% | 100% |
| Reads the answers from the page | 0% | 73% | 100% | 100% |
| Guesses at random | 6% | 16% | 30% | 61% |
| Copies a human score | 2% | 9% | 22% | 49% |
| People held by mistake | 1% | 1% | 2% | 1% |

The last three bots copy human timing and taps perfectly, so only their answers can give them away. There are two gates. The first is a plain rule on today's pace. The second compares a player's answers over two weeks with what we expect of people, and it never learns from bots. We also tried a learned model of human timing. It caught little extra and stopped people who are simply quick, so we took it out.

One game is not enough to catch a careful bot, so a new player's money should wait two weeks before it is paid out. People also remember answers, so the second gate uses only games in which every animal is new to the player. No animal comes back within two weeks. So for somebody who plays every day these are the first 14 games, and somebody who skips days has fewer. The simulated people come from rules we wrote down in [`botcheck.py`](twotails/botcheck.py). Real players will replace them.

Without the server the check runs in the browser, where a determined cheat could change it. The server runs the same file, works out the score itself, and never trusts what the page says about right answers.

## Run the code

Python 3.11 or newer, and Node 22.13 or newer for the last two. On Mac and Linux write `.venv/bin/python`.

```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest                                 # tests of the models and the bot check
.venv/Scripts/python -m twotails.report                        # a trial run on made-up listings, about half a minute
.venv/Scripts/python -m twotails.export_game --only check      # simulated players: the bot check and the sample tables
node scripts/stamp.mjs                                         # after any change in web/, so saved copies update
node --test tests/*.test.mjs                                   # tests of the game, the counter and the offline copy
```

The numbers above came from the exact library versions in [`requirements-lock.txt`](requirements-lock.txt).

The real listings are not in this repository. Download them from the [contest data](https://www.kaggle.com/competitions/petfinder-ai-fur-good/data) on Kaggle, under its own rules. You need the folder `petfinder-adoption-prediction`: `train/train.csv`, `breed_labels.csv`, `color_labels.csv`, and the first photo of each listing in `train_images`. Then:

```
.venv/Scripts/python -m pip install -e ".[photos]"
.venv/Scripts/python -m twotails.photos --data path/to/train.csv --folder path/to/train_images --out data/photo_numbers.npz
.venv/Scripts/python -m twotails.report --data path/to/train.csv --photo-numbers data/photo_numbers.npz
.venv/Scripts/python -m twotails.export_game --data path/to/train.csv --photo-numbers data/photo_numbers.npz --photos path/to/train_images
```

The first step takes about 35 minutes on a laptop without a graphics card, the other two a few minutes each. Leave out `--photo-numbers` and everything works on the facts alone.

The trial run uses a made-up world where the facts add up in a straight line. There the straight-line model wins (78.4% against 77.8%), as it should. That run only shows that the code works from start to finish.

## What is where

| Path | What it does |
|---|---|
| `web/` | The game and the other screens: plain HTML, CSS and JavaScript, no build step |
| `server/` | The guess counter, [switched off](server/README.md) |
| `models/with-photos.json` | The same model trained on all listings, as plain numbers, for use on new ones. `export_game.py` says how to read it. The game uses copies that never saw the pet's rescuer |
| `twotails/data.py`, `features.py` | Load and check listings, group rescuers, turn listings into numbers |
| `twotails/photos.py` | Turns a first photo into one number |
| `twotails/model.py`, `explain.py` | The score, the chances and the reasons |
| `twotails/pairs.py` | Picks five fair pairs a day, and keeps animals away after they were shown |
| `twotails/botcheck.py` | Simulated players and bots, and the check |
| `twotails/evaluate.py`, `report.py` | Simple rules to compare with, and the tables above |
| `twotails/synth.py`, `simulated.py` | Made-up listings for the tests, and made-up players for the sample tables |
| `twotails/export_game.py` | Writes the files the page loads |
| `web/data/days/` | One small file a day: five pairs, ten cards, and nothing about other days |
| `demo/listings.json` | The few listings that may be shown, and how they were chosen |
| `scripts/stamp.mjs` | Gives the offline copy of the game a new name after a change |
| `tests/` | Tests, including that the browser and Python give the same numbers |

## What we do not claim

- "Still waiting after 100 days" means no adoption was seen in that time. It does not mean the animal never found a home.
- The pets in the game were chosen by hand for a clear photo and a kind line of text, before looking at their waiting times or at what the model says. They are 1.5% of the listings, and not a fair sample of them.
- Animals come back after two weeks or more, next to another one. A player who remembers them has an edge over the AI, which remembers nothing.
- The data shows how a listing looked when it was collected. Photos or text may have been added after the first day, and we cannot see that.
- The blue bars explain the AI. They do not say why a real family chose an animal.
- RM 0.10 a game is a stand-in, not a researched price.

## Licence and credit

The code is under the [MIT licence](LICENSE). **The photos, names and details of the pets are not.** They belong to [PetFinder.my](https://www.petfinder.my/) and the people who listed the animals. They come from the data of the contest, and are here only to show how this entry works. Please do not reuse them.

Photos are described by [DINOv2](https://github.com/facebookresearch/dinov2) by Meta, under the Apache 2.0 licence. Its weights are not in this repository. The typeface is [Gabarito](https://github.com/naipefoundry/gabarito), under the [SIL Open Font License](web/fonts/OFL.txt).
