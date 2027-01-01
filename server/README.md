# The guess counter

Counts the first guesses of every player, so the game can say "47% got this" and a shelter can see which pairs people misjudge. **It is switched off in the public game**, because it needs a Cloudflare account. Without it the page sends nothing anywhere.

It is one small [Cloudflare Worker](https://developers.cloudflare.com/workers/) with a database of two tables. The server works out the score itself and runs the same bot check file as the page, so changing the page in a browser does not help a cheat.

**What it stores:** a random number made by the browser, the day, the five picks, how long each one took, and how far from the middle of the picture each tap was. No name, no email address, no internet address, no cookie. Single games are deleted after 30 days. Only the totals stay.

## Switch it on

You need a free Cloudflare account and Node 22. The address will be `two-tails-counter.<your account's name>.workers.dev`, so use an account whose name may be public. Run these in the `server` folder:

1. `npx wrangler login` opens the browser. Sign in and allow it.
2. `npx wrangler d1 create two-tails` makes the database and prints an id. Put that id in `wrangler.toml`, at `database_id`.
3. `npx wrangler d1 execute two-tails --remote --file schema.sql` makes the tables.
4. `npx wrangler deploy` puts it online and prints its address.
5. Put that address in `web/js/settings.js`, at `COUNTER`, without a slash at the end.
6. In `web/how.html` and the main `README.md`, change the lines that say your games are sent nowhere, so that they say what is sent. The list above has the words. A test fails until the page is changed.
7. Run `node scripts/stamp.mjs` and the tests, then push.

The server has its own list of pairs and answers, `answers.json`, written by `twotails/export_game.py`. After new pairs are exported, run step 4 again. Until then the counter refuses games with the new pairs.

To switch it off again, empty `COUNTER` and push.

On 1 January 2027 the free plan allowed [100,000 requests](https://developers.cloudflare.com/workers/platform/limits/) and [100,000 written rows](https://developers.cloudflare.com/d1/platform/pricing/) a day. A finished game is one or two requests and about six rows, with the later delete, so the free plan should carry some 16,000 games a day.

## Try it on your own computer

No account needed:

```
npx wrangler d1 execute two-tails --local --file schema.sql
npx wrangler dev --local --var SITE:http://localhost:8351
```

Set `COUNTER` to `http://localhost:8787`, serve the `web` folder on port 8351, and play. `node --test tests/counter.test.mjs` runs the same code against an SQLite database.

## Before real money

- A bot can make itself a new random number. That is why a new player's games must wait two weeks before they are paid out, and why a sponsor's day has a limit.
- Add a check that a browser is real, such as [Cloudflare Turnstile](https://developers.cloudflare.com/turnstile/). It needs a key, so it is not in here yet.
- The second part of the bot check uses only games in which every pet is new to the player. No pet comes back within two weeks, so for somebody who plays every day that is the first 14 games. Somebody who skips days has fewer, and the days of this test version hold hardly any more. Only these games are added up for "47% got this". The server forgets single games after 30 days, and then it forgets this result too. Keep the result with the player before real money moves.
- Learn what people look like from real games. Today the bot check knows only simulated people.
