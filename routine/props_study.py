#!/usr/bin/env python3
"""NFL player-prop study for the Rox Locks Props tab.

From nflverse play-by-play (free, github.com/nflverse) it rebuilds every player's
rushing yards, receiving yards, receptions, passing yards and rushing + receiving
yards at every 5 minutes of game time, then learns how much more a player tends to
produce in the rest of the game, as a share of his usual output (his average in
earlier games). The page turns that into "chance he goes over his line" live.

Writes data/props.json. Usage: python routine/props_study.py [pbp.csv.gz players.csv]
(with no arguments it downloads both files from nflverse).
"""
import csv, gzip, io, json, os, sys, urllib.request
from collections import defaultdict
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "props.json")
BOX = os.path.join(ROOT, "sheet", "data", "nfl_player_games.csv")
YEAR = 2026
PBP_URL = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_%d.csv.gz" % YEAR
PLAYERS_URL = "https://github.com/nflverse/nflverse-data/releases/download/players/players.csv"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

STATS = ["rush_yds", "rec_yds", "rushrec_yds", "rec", "pass_yds"]
# a player needs at least this usual output to be studied (DraftKings posts no lines below it)
MIN_BASE = {"rush_yds": 10, "rec_yds": 10, "rushrec_yds": 15, "rec": 1.5, "pass_yds": 100}
# baseline tiers: low-volume players swing more, so each tier gets its own spread
TIERS = {"rush_yds": [30, 60], "rec_yds": [30, 60], "rushrec_yds": [45, 80], "rec": [3, 5], "pass_yds": [200, 250]}
MARKS = list(range(0, 60, 5))          # minutes of game time elapsed
NQ = 41                                 # quantiles stored per spread (0%, 2.5%, ... 100%)
MIN_GAMES = 3                           # earlier games needed for a baseline
PACE = [0.6, 1.4]                       # so-far output / expected so far: behind < 0.6 <= on pace < 1.4 <= ahead
MIN_CELL = 30                           # fewer samples than this in a pace cell -> the page uses the all-pace spread
HOLDOUT_WEEKS = 3


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def num(v):
    try:
        return float(v) if v not in ("", "NA") else 0.0
    except ValueError:
        return 0.0


def pace_of(at, base, i):
    if i == 0:
        return 1
    r = (at / base) / (MARKS[i] / 60.0)
    return 0 if r < PACE[0] else 2 if r >= PACE[1] else 1


def tier_of(stat, base):
    t = 0
    for cut in TIERS[stat]:
        if base >= cut:
            t += 1
    return t


def quantiles(xs, n=NQ):
    xs = sorted(xs)
    if not xs:
        return []
    out = []
    for i in range(n):
        p = i / (n - 1) * (len(xs) - 1)
        lo = int(p); hi = min(lo + 1, len(xs) - 1)
        out.append(round(xs[lo] + (xs[hi] - xs[lo]) * (p - lo), 4))
    return out


def p_over(qs, need):
    """share of the spread above `need` (linear between stored quantiles)"""
    if not qs:
        return None
    if need < qs[0]:
        return 1.0
    if need >= qs[-1]:
        return 0.0
    for i in range(len(qs) - 1):
        if qs[i] <= need < qs[i + 1]:
            f = (need - qs[i]) / (qs[i + 1] - qs[i]) if qs[i + 1] > qs[i] else 0
            return 1 - (i + f) / (len(qs) - 1)
    return 0.0


def load(pbp_path=None, players_path=None):
    raw = open(pbp_path, "rb").read() if pbp_path else fetch(PBP_URL)
    rows = list(csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)), encoding="utf-8")))
    praw = open(players_path, "rb").read() if players_path else fetch(PLAYERS_URL)
    espn, names = {}, {}
    for p in csv.DictReader(io.StringIO(praw.decode("utf-8"))):
        if p.get("gsis_id"):
            if p.get("espn_id") and p["espn_id"] != "NA":
                espn[p["gsis_id"]] = p["espn_id"].split(".")[0]
            names[p["gsis_id"]] = p.get("display_name", "")
    return rows, espn, names


def build_games(rows):
    """game -> {week, date, players: {gsis: {stat: [value at each mark..., final]}}}"""
    games = {}
    for r in rows:
        if r.get("season_type") != "REG" or not r.get("game_id"):
            continue
        g = games.setdefault(r["game_id"], {"week": int(num(r["week"])), "date": r["game_date"], "plays": []})
        if r.get("two_point_attempt") == "1":
            continue
        q = int(num(r["qtr"]))
        el = 3600.0 if q >= 5 else 3600 - num(r["game_seconds_remaining"])
        adds = []
        if r["rusher_player_id"] not in ("", "NA"):
            adds.append((r["rusher_player_id"], "rush_yds", num(r["rushing_yards"])))
        if r["receiver_player_id"] not in ("", "NA"):
            adds.append((r["receiver_player_id"], "rec_yds", num(r["receiving_yards"])))
            adds.append((r["receiver_player_id"], "rec", 1.0 if r["complete_pass"] == "1" else 0.0))
        if r["passer_player_id"] not in ("", "NA"):
            adds.append((r["passer_player_id"], "pass_yds", num(r["passing_yards"])))
        if r["lateral_rusher_player_id"] not in ("", "NA"):
            adds.append((r["lateral_rusher_player_id"], "rush_yds", num(r["lateral_rushing_yards"])))
        if r["lateral_receiver_player_id"] not in ("", "NA"):
            adds.append((r["lateral_receiver_player_id"], "rec_yds", num(r["lateral_receiving_yards"])))
        if adds:
            g["plays"].append((el, adds))
    for g in games.values():
        pl = defaultdict(lambda: {s: [0.0] * (len(MARKS) + 1) for s in STATS})
        for el, adds in g["plays"]:
            for pid, stat, v in adds:
                arr = pl[pid][stat]
                # arr[i] = total from plays that started before mark i; arr[-1] = final (overtime included)
                for i, m in enumerate(MARKS):
                    if el < m * 60:
                        arr[i] += v
                arr[-1] += v
        for p in pl.values():
            p["rushrec_yds"] = [a + b for a, b in zip(p["rush_yds"], p["rec_yds"])]
        g["players"] = dict(pl)
        del g["plays"]
    return games


def samples(games, weeks=None):
    """yield (stat, tier, mark index, ratio, at_mark, base, final, week) with a baseline from earlier games"""
    order = sorted(games.items(), key=lambda kv: (kv[1]["date"], kv[0]))
    seen = defaultdict(lambda: defaultdict(list))      # gsis -> stat -> finals so far
    out = []
    for gid, g in order:
        for pid, st in g["players"].items():
            for s in STATS:
                hist = seen[pid][s]
                if len(hist) >= MIN_GAMES:
                    base = sum(hist) / len(hist)
                    if base >= MIN_BASE[s]:
                        fin = st[s][-1]
                        for i in range(len(MARKS)):
                            out.append((s, tier_of(s, base), i, (fin - st[s][i]) / base, st[s][i], base, fin, g["week"], pace_of(st[s][i], base, i)))
        for pid, st in g["players"].items():
            for s in STATS:
                seen[pid][s].append(st[s][-1])
    return out


def spreads(smp):
    """spreads[stat][tier][mark] = {n, q (all paces), p: [{n, q} behind, on, ahead]}"""
    by, byp = defaultdict(list), defaultdict(list)
    for x in smp:
        s, t, i, ratio = x[0], x[1], x[2], x[3]
        by[(s, t, i)].append(ratio)
        byp[(s, t, i, x[8])].append(ratio)
    res = {}
    for s in STATS:
        res[s] = []
        for t in range(len(TIERS[s]) + 1):
            res[s].append([{"n": len(by[(s, t, i)]), "q": quantiles(by[(s, t, i)]),
                            "p": [{"n": len(byp[(s, t, i, k)]), "q": quantiles(byp[(s, t, i, k)]) if len(byp[(s, t, i, k)]) >= MIN_CELL else []} for k in range(3)]}
                           for i in range(len(MARKS))])
    return res


def pick_q(cell, pace):
    c = cell["p"][pace]
    return c["q"] if c["n"] >= MIN_CELL and c["q"] else cell["q"]


def box_check(games, espn):
    """final totals from play-by-play against ESPN box scores (sheet/data/nfl_player_games.csv)"""
    if not os.path.exists(BOX):
        return None
    box = defaultdict(list)
    for r in csv.DictReader(open(BOX, encoding="utf-8")):
        d = datetime.strptime(r["date"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc) - timedelta(hours=5)
        box[(r["player_id"], d.date().isoformat())] .append(r)
    cols = {"rush_yds": "rush_yds", "rec_yds": "rec_yds", "rec": "rec", "pass_yds": "pass_yds"}
    res = {s: [0, 0] for s in cols}
    bad = []
    for gid, g in games.items():
        for pid, st in g["players"].items():
            eid = espn.get(pid)
            rows = eid and (box.get((eid, g["date"])) or box.get((eid, (datetime.fromisoformat(g["date"]) + timedelta(days=1)).date().isoformat())))
            if not rows:
                continue
            b = rows[0]
            for s, c in cols.items():
                if st[s][-1] == 0 and num(b[c]) == 0:
                    continue
                res[s][1] += 1
                if abs(st[s][-1] - num(b[c])) <= 1:
                    res[s][0] += 1
                elif len(bad) < 8:
                    bad.append("%s %s %s pbp %g box %g" % (g["date"], b["name"], s, st[s][-1], num(b[c])))
    return {s: {"match": m, "checked": n, "pct": round(100 * m / n, 1) if n else None} for s, (m, n) in res.items()}, bad


def calibration(games):
    """train on all but the last HOLDOUT_WEEKS weeks, predict those weeks with the line = usual output"""
    smp = samples(games)
    last = max(x[7] for x in smp)
    train = [x for x in smp if x[7] <= last - HOLDOUT_WEEKS]
    test = [x for x in smp if x[7] > last - HOLDOUT_WEEKS and x[2] in (0, 6, 9)]   # pre-game, halftime, end of Q3
    sp = spreads(train)
    bins = defaultdict(lambda: [0, 0, 0.0])
    for s, t, i, ratio, at, base, fin, wk, pace in test:
        line = int(base) + 0.5                          # a betting-style line near his usual output
        qs = pick_q(sp[s][t][i], pace)
        p = p_over(qs, (line - at) / base)
        if p is None:
            continue
        b = min(int(p * 10), 9)
        bins[b][0] += 1; bins[b][1] += fin > line; bins[b][2] += p
    rows = []
    for b in range(10):
        n, o, ps = bins[b]
        if n:
            rows.append({"band": "%d-%d%%" % (b * 10, b * 10 + 10), "n": n, "said": round(100 * ps / n), "happened": round(100 * o / n)})
    return {"weeks_held_out": HOLDOUT_WEEKS, "through_week": last, "rows": rows}


def halftime_table(games):
    """at halftime, share of his usual output already reached -> how often he finished above it"""
    rows = []
    smp = [x for x in samples(games) if x[2] == 6]
    bands = [(0, .25, "under 25%"), (.25, .5, "25-50%"), (.5, .75, "50-75%"), (.75, 1.0, "75-100%"), (1.0, 99, "already past")]
    for s in STATS:
        for lo, hi, lab in bands:
            xs = [x for x in smp if x[0] == s and lo <= x[4] / x[5] < hi]
            if xs:
                rows.append({"stat": s, "at_half": lab, "games": len(xs), "over_pct": round(100 * sum(x[6] > x[5] for x in xs) / len(xs))})
    return rows


def main():
    args = sys.argv[1:]
    rows, espn, names = load(*(args[:2] if len(args) >= 2 else []))
    games = build_games(rows)
    smp = samples(games)
    sp = spreads(smp)
    check, bad = box_check(games, espn) or (None, [])
    out = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "season": YEAR,
        "games": len(games), "weeks": max(g["week"] for g in games.values()),
        "player_games": len({(x[0], x[5], x[6], x[7]) for x in smp if x[2] == 0}),
        "marks": MARKS, "tiers": TIERS, "pace": PACE, "min_cell": MIN_CELL, "min_base": MIN_BASE, "nq": NQ, "spreads": sp,
        "box_check": check, "calibration": calibration(games), "halftime": halftime_table(games),
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), separators=(",", ":"))
    print("games", out["games"], "weeks", out["weeks"], "player-games", out["player_games"], "size", os.path.getsize(OUT))
    print("box check", json.dumps(check))
    for b in bad:
        print("  differs:", b)
    print("calibration (said vs happened):")
    for r in out["calibration"]["rows"]:
        print("  %-8s n=%5d said %3d%% happened %3d%%" % (r["band"], r["n"], r["said"], r["happened"]))
    print("halftime:")
    for r in out["halftime"]:
        print("  %-11s %-12s %4d games  over %3d%%" % (r["stat"], r["at_half"], r["games"], r["over_pct"]))


if __name__ == "__main__":
    main()
