-- One row per player per day. "player" is a random number made by the browser.
CREATE TABLE IF NOT EXISTS games (
  player TEXT NOT NULL,
  day TEXT NOT NULL,
  version TEXT NOT NULL,
  set_no INTEGER NOT NULL,
  picks TEXT NOT NULL,
  rounds TEXT NOT NULL,
  known INTEGER NOT NULL,
  counts INTEGER NOT NULL,
  PRIMARY KEY (player, day)
);
-- The guesses added up, so that showing them stays cheap however many people play.
-- "picks" is five letters, L or R, one for each pair.
CREATE TABLE IF NOT EXISTS tally (
  version TEXT NOT NULL,
  set_no INTEGER NOT NULL,
  picks TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (version, set_no, picks)
);
