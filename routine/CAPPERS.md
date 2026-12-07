# Cappers: daily collection (runs on Keith's PC)

Since Dec 7 2026 the site shows these bets in Game Center, Results and Accuracy (the separate Cappers tab was removed).

Instagram and X only show posts to a signed-in browser, so this job runs in Claude Code on Keith's PC with
Claude in Chrome (his own signed-in Chrome). It is read-only: never like, comment, follow, message, or open a
sportsbook "link in story/bio". Never type a password; if a site asks to sign in, stop and tell Keith.
Aim to finish in about 20 minutes.

## Who

| key | name | where |
|---|---|---|
| bae | Parlay Bae | instagram.com/parlaybaex |
| cody | Cody Brown | instagram.com/codybrownpicks |
| dan | Dan's Free Picks | instagram.com/dangambleai |
| ps | ParlayScience | x.com/ParlayScience (site "x") |
| jd | JDGoldboys | x.com/JDGoldboys (site "x"; added Dec 5, fill in name/style from the profile) |
| matty | mattycoverss | x.com/mattycoverss (site "x"; added Dec 5) |
| debt | InDebtBet | x.com/InDebtBet (site "x"; added Dec 5) |
| chedz | Top Cheddar | x.com/Chedzz (site "x"; added Dec 7; several NHL/NBA parlays a day) |
| rio | Rio | x.com/RioStaysTrue (site "x"; added Dec 7) |
| brookie | BrookieJ | x.com/BrookieJ07 (site "x"; added Dec 7) |
| joke | Joke | x.com/Jokeeee_ (site "x"; added Dec 7; skip his group promos) |
| stim | StimmSimm | x.com/stimsimm (site "x"; added Dec 7; mostly posts cashed winners: only bets posted before the games count) |

A new capper needs an entry in `cappers` in `data/cappers.json` (name, handle, style, and `"site": "x"` for X).

## What counts

- Posts from the last 3 days that show a bet (a slip, or a named pick like "Bet of the Day: X over 18.5 points")
  for games that have not finished. `date` = the ET date of the games (a Friday post for Sunday NFL gets Sunday's date).
- Skip: stat sheets, "100% hit rate" and trend charts, TD sheets, narratives, recaps/"winner" posts, season futures,
  promos/sign-up offers, subscriber-only or blurred slips, and anything already in `data/cappers.json` (same post id).
- On X also check replies in the capper's own threads (e.g. "Just a .10u sprinkle" under a promo post).

## How to read the posts

Instagram (one tab, read-only):
1. Open the profile; in JS read the grid links `a[href*="/p/"], a[href*="/reel/"]` and each `img.alt`
   ("Photo by ... on December 04, 2026") for the post dates.
2. Captions: `fetch('/p/<id>/')` and read `<meta property="og:description">` (print in slices; tool output is short).
3. Slip: open `/p/<id>/`, overlay the first `img` with `naturalWidth > 500` full screen on black and take a screenshot.
   Carousels: click the `Next` button and repeat. If a slip shows only some legs ("10 leg parlay" with 5 listed),
   add the hidden ones as legs with text "Leg not shown on the slip" and no spec.

X:
1. Open the profile; in JS read `article` elements: `time[datetime]`, the status link, `[data-testid=tweetText]`, image count.
2. Open `https://x.com/<handle>/status/<id>/photo/1` (and /photo/2) and screenshot. If the slip is cut off, overlay the
   largest `img[src*="/media/"]` with `name=large` on a white page and scroll.
3. `post` = the status id.

## Writing the bets

Put the new bets in a JSON list (scratch file) and run `python routine/capadd.py <file>` from the repo; it validates and
skips duplicates. Bet fields: `capper, post, date, title, odds ("+499" or null), stake (number or null), legs, note`.
- odds/stake exactly as on the slip; boosted odds = the boosted price, and say the boost in `note` (e.g. "+284 with a
  50% profit boost to +426"). No stake shown (or units only) -> `stake: null` and say so in `note`.
- Leg = `{"text": "Tyrese Maxey 20+ points", "spec": {...}}`. Specs the page grades live from ESPN:
  - `{"k":"p","sp":"NBA","player":"Tyrese Maxey","stat":"pts","min":20}` (X+ or over N.5 -> min = N+1)
  - `{"k":"pu","sp":"NFL","player":"...","stat":"passyds","line":206.5}` (unders)
  - `{"k":"ml","sp":"NBA","team":"Philadelphia 76ers"}`, `{"k":"spread","sp":"NCAAF","team":"Louisiana Tech","line":7.5}`
  - `{"k":"total","sp":"NBA","a":"Team A","b":"Team B","ou":"over","line":224.5}`
  - `{"k":"td","sp":"NFL","players":["..."]}` anytime TD
  - stats: pts reb ast pra pr pa ra stl blk threes sog atg hpts (NHL points; never use pts for hockey) rec recyds rushyds passyds rushrecyds passrushyds passtd longrec
  - sp: NFL NCAAF NBA NCAAB NHL MLB. College teams: check the ESPN scoreboard for which sport and game it is.
  - Quarter, half, first-scorer, soccer and anything else the list cannot express: leave the spec out (shows "?").

## Publish

Local `main` often carries page commits Keith has not released yet, so never push local `main` to origin from
this job. Work in a throwaway copy of origin instead (Dec 5 2026):
1. In `C:\Users\Keith\Documents\roxlocks-site`: `git fetch -q origin`, then `git worktree add --detach ../rl-cap origin/main`.
2. Run `python routine/capadd.py <file>` from `C:\Users\Keith\Documents\rl-cap` (not from the main checkout).
3. There: `git add data/cappers.json && git commit -m "Cappers: <date> bets (<n>)"` (end the message with the
   Co-Authored-By line), `git push origin HEAD:main` (if rejected: `git pull --rebase origin main`, push again).
4. Back in the main checkout: `git worktree remove ../rl-cap`, then `git pull --rebase origin main`.
Skip UAT. Keith approved data-only capper updates going straight to live (Dec 4 2026); page code changes
still go to UAT first. Do this by 10:45 AM and 5:45 PM ET when you can: the Rox Locks Computer reads the
capper bets (routine/experts.py) before its Saturday 11 AM / weekday 6 PM deadlines.

Finish with one line: `Cappers <date>: added N (bae a, cody b, dan c, ps d); skipped: <what and why>`.
