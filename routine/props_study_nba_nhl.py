#!/usr/bin/env python3
"""NBA + NHL player-prop study for the Rox Locks Props tab (Dec 8 2026).

Same idea as props_study.py (NFL), with ESPN play-by-play as the source: for every
final regular-season game this season it reads ESPN's game summary, rebuilds each
player's stats at every few minutes of game time, and learns how much more a player
tends to produce in the rest of the game as a share of his usual output (his average
in earlier games). The page turns that into "chance he goes over his line" live.

NBA: pts, reb, ast, pra, threes, blk, stl (marks every 4 minutes of 48)
NHL: sog, hpts (goals + assists), atg (goals; anytime goal = over 0.5) (every 5 of 60)

Writes data/props_nba.json and data/props_nhl.json, each with the spreads, a box-score
check (rebuilt finals vs ESPN's box) and a held-out calibration table, plus each
player's season averages (for players with no DraftKings line).

Usage: python routine/props_study_nba_nhl.py [nba|nhl ...]   (default: both)
"""
import json, os, re, sys, time, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESPN = "https://site.api.espn.com/apis/site/v2/sports/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
NQ = 41
MIN_GAMES = 3
PACE = [0.6, 1.4]
MIN_CELL = 30
HOLDOUT_DAYS = 14

SPORTS = {
    "nba": {
        "path": "basketball/nba", "start": date(2026, 10, 15), "len": 48, "marks": list(range(0, 48, 4)),
        "stats": ["pts", "reb", "ast", "pra", "threes", "blk", "stl"],
        "min_base": {"pts": 5, "reb": 2, "ast": 1.5, "pra": 8, "threes": 0.8, "blk": 0.4, "stl": 0.5},
        "tiers": {"pts": [12, 20], "reb": [5, 8], "ast": [3, 6], "pra": [20, 32], "threes": [1.5, 2.5], "blk": [0.8, 1.5], "stl": [0.8, 1.3]},
        "box": {"pts": "PTS", "reb": "REB", "ast": "AST", "threes": "3PT", "blk": "BLK", "stl": "STL"},
    },
    "nhl": {
        "path": "hockey/nhl", "start": date(2026, 10, 1), "len": 60, "marks": list(range(0, 60, 5)),
        "stats": ["sog", "hpts", "atg"],
        "min_base": {"sog": 1.0, "hpts": 0.25, "atg": 0.1},
        "tiers": {"sog": [2, 3], "hpts": [0.5, 0.8], "atg": [0.25, 0.4]},
        "box": {"sog": "S", "atg": "G", "hpts": None},
    },
}


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))


def clock_min(s):
    """'11:24' or '45.3' -> minutes"""
    s = str(s or "0")
    m = re.match(r"^(\d+):(\d+(?:\.\d+)?)$", s)
    if m:
        return int(m.group(1)) + float(m.group(2)) / 60
    try:
        return float(s) / 60
    except ValueError:
        return 0.0


def elapsed(sp, period, clock):
    """minutes of regulation game time elapsed; overtime -> None (counts only in the final)"""
    if sp == "nba":
        if period > 4:
            return None
        return (period - 1) * 12 + (12 - clock_min(clock))          # NBA clock counts down
    if period > 3:
        return None
    return (period - 1) * 20 + clock_min(clock)                       # NHL clock counts up


def part_ids(p):
    return [str((x.get("athlete") or {}).get("id") or "") for x in (p.get("participants") or [])]


def adds_nba(p):
    """(athlete id, stat, value) credited by one NBA play"""
    t = ((p.get("type") or {}).get("text") or "").lower()
    txt = (p.get("text") or "").lower()
    ids = part_ids(p)
    out = []
    if not ids:
        return out
    if p.get("shootingPlay"):
        if p.get("scoringPlay"):
            v = int(p.get("scoreValue") or 0)
            out.append((ids[0], "pts", v))
            if v == 3:
                out.append((ids[0], "threes", 1))
            if "free throw" not in t and len(ids) > 1 and "assist" in txt:
                out.append((ids[1], "ast", 1))
        elif "block" in txt and len(ids) > 1:
            out.append((ids[1], "blk", 1))
    elif "rebound" in t:
        out.append((ids[0], "reb", 1))
    if "steal" in txt and len(ids) > 1 and not p.get("shootingPlay"):
        out.append((ids[-1], "stl", 1))
    return out


def adds_nhl(p):
    t = ((p.get("type") or {}).get("text") or "").lower()
    ids = part_ids(p)
    out = []
    if not ids:
        return out
    if t == "shot":
        out.append((ids[0], "sog", 1))
    elif t == "goal":
        out.append((ids[0], "sog", 1))
        out.append((ids[0], "atg", 1))
        out.append((ids[0], "hpts", 1))
        m = re.search(r"assists?:\s*(.+)$", p.get("text") or "", re.I)
        na = len([x for x in m.group(1).split(",") if x.strip()]) if m else 0
        for a in ids[1:1 + na]:
            out.append((a, "hpts", 1))
    return out


def day_games(sp, d):
    j = get(ESPN + SPORTS[sp]["path"] + "/scoreboard?dates=" + d.strftime("%Y%m%d"))
    out = []
    for e in j.get("events", []):
        st = (e.get("status") or {}).get("type") or {}
        if (e.get("season") or {}).get("type") == 2 and st.get("state") == "post":
            out.append((e["id"], d.isoformat()))
    return out


def game(sp, gid, d):
    """one game -> {date, players: {aid: {stat: [value before each mark..., final]}}, box, names, teams}"""
    C = SPORTS[sp]
    s = get(ESPN + C["path"] + "/summary?event=" + gid)
    marks = C["marks"]
    pl = defaultdict(lambda: {k: [0.0] * (len(marks) + 1) for k in C["stats"]})
    seen = set()
    for p in s.get("plays") or []:
        pid = p.get("id")
        if pid in seen:
            continue
        seen.add(pid)
        per = int(((p.get("period") or {}).get("number")) or 1)
        if sp == "nhl" and per >= 5:
            continue                                               # shootout: not in player stats
        el = elapsed(sp, per, (p.get("clock") or {}).get("displayValue"))
        for aid, stat, v in (adds_nba(p) if sp == "nba" else adds_nhl(p)):
            if not aid:
                continue
            arr = pl[aid][stat]
            if el is not None:
                for i, m in enumerate(marks):
                    if el < m:
                        arr[i] += v
            arr[-1] += v
    if sp == "nba":
        for a in pl.values():
            a["pra"] = [x + y + z for x, y, z in zip(a["pts"], a["reb"], a["ast"])]
    box, names, teams, goalies = {}, {}, {}, set()
    for tp in (s.get("boxscore") or {}).get("players") or []:
        team = (tp.get("team") or {}).get("abbreviation", "")
        for grp in tp.get("statistics") or []:
            labels = grp.get("labels") or []
            for a in grp.get("athletes") or []:
                ath = a.get("athlete") or {}
                aid = str(ath.get("id") or "")
                if not aid or not a.get("stats"):
                    continue
                names[aid] = ath.get("displayName", "")
                teams[aid] = team
                if grp.get("name") == "goalies":
                    goalies.add(aid)
                    continue
                b = box.setdefault(aid, {})
                for lab, v in zip(labels, a["stats"]):
                    b[lab] = v
    # players who dressed but recorded nothing still played: give them zero rows so averages count the game
    for aid in box:
        pl[aid]
    for g in goalies:
        pl.pop(g, None)
    return {"id": gid, "date": d, "players": {k: v for k, v in pl.items() if k in box}, "box": box, "names": names, "teams": teams}


def box_val(sp, b, stat):
    lab = SPORTS[sp]["box"].get(stat)
    if sp == "nhl" and stat == "hpts":
        return float(b.get("G") or 0) + float(b.get("A") or 0)
    if lab is None or lab not in b:
        return None
    v = str(b[lab])
    if lab == "3PT":
        v = v.split("-")[0]
    try:
        return float(v)
    except ValueError:
        return None


def box_check(sp, games):
    res = defaultdict(lambda: [0, 0])
    bad = []
    for g in games:
        for aid, st in g["players"].items():
            b = g["box"].get(aid)
            if not b:
                continue
            for s in SPORTS[sp]["stats"]:
                bv = box_val(sp, b, s)
                if bv is None:
                    continue
                if st[s][-1] == 0 and bv == 0:
                    continue
                res[s][1] += 1
                if abs(st[s][-1] - bv) < 0.01:
                    res[s][0] += 1
                elif len(bad) < 10:
                    bad.append("%s %s %s pbp %g box %g" % (g["date"], g["names"].get(aid, aid), s, st[s][-1], bv))
    return {s: {"match": m, "checked": n, "pct": round(100 * m / n, 1) if n else None} for s, (m, n) in res.items()}, bad


def tier_of(sp, stat, base):
    return sum(1 for c in SPORTS[sp]["tiers"][stat] if base >= c)


def pace_of(sp, at, base, i):
    if i == 0:
        return 1
    C = SPORTS[sp]
    r = (at / base) / (C["marks"][i] / C["len"])
    return 0 if r < PACE[0] else 2 if r >= PACE[1] else 1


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


def samples(sp, games):
    """(stat, tier, mark index, ratio, at mark, base, final, date, pace) with a baseline from earlier games"""
    C = SPORTS[sp]
    seen = defaultdict(lambda: defaultdict(list))
    out = []
    for g in sorted(games, key=lambda g: (g["date"], g["id"])):
        for aid, st in g["players"].items():
            for s in C["stats"]:
                hist = seen[aid][s]
                if len(hist) >= MIN_GAMES:
                    base = sum(hist) / len(hist)
                    if base >= C["min_base"][s]:
                        fin = st[s][-1]
                        for i in range(len(C["marks"])):
                            out.append((s, tier_of(sp, s, base), i, (fin - st[s][i]) / base, st[s][i], base, fin, g["date"], pace_of(sp, st[s][i], base, i)))
        for aid, st in g["players"].items():
            for s in C["stats"]:
                seen[aid][s].append(st[s][-1])
    return out


def spreads(sp, smp):
    C = SPORTS[sp]
    by, byp = defaultdict(list), defaultdict(list)
    for x in smp:
        by[(x[0], x[1], x[2])].append(x[3])
        byp[(x[0], x[1], x[2], x[8])].append(x[3])
    res = {}
    for s in C["stats"]:
        res[s] = []
        for t in range(len(C["tiers"][s]) + 1):
            # m = average rest-of-game output / usual output: the page uses it with a count model for COUNT stats
            res[s].append([{"n": len(by[(s, t, i)]), "q": quantiles(by[(s, t, i)]), "m": mean(by[(s, t, i)]),
                            "p": [{"n": len(byp[(s, t, i, k)]), "m": mean(byp[(s, t, i, k)]), "q": quantiles(byp[(s, t, i, k)]) if len(byp[(s, t, i, k)]) >= MIN_CELL else []} for k in range(3)]}
                           for i in range(len(C["marks"]))])
    return res


def mean(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


# low-count stats: rest of game ~ Poisson(usual output x average share still to come). On 14 held-out days this
# scored slightly better than the quantile spread for each of these and does not flatten players inside a tier.
COUNT = {"sog", "hpts", "atg", "blk", "stl"}


def pois_ge(lam, k):
    import math
    s, t = 0.0, math.exp(-lam)
    for i in range(k):
        s += t; t *= lam / (i + 1)
    return 1 - s


def chance(cell, pace, stat, line, at, base):
    if at > line:
        return 1.0
    if stat in COUNT:
        c = cell["p"][pace]
        mu = c["m"] if c["n"] >= MIN_CELL and c["m"] is not None else cell["m"]
        if mu is None:
            return None
        import math
        return pois_ge(base * mu, int(math.floor(line - at)) + 1)
    return p_over(pick_q(cell, pace), (line - at) / base)


def pick_q(cell, pace):
    c = cell["p"][pace]
    return c["q"] if c["n"] >= MIN_CELL and c["q"] else cell["q"]


def calibration(sp, smp):
    """train on all but the last HOLDOUT_DAYS days; predict them with a line near his usual output"""
    C = SPORTS[sp]
    last = max(x[7] for x in smp)
    cut = (date.fromisoformat(last) - timedelta(days=HOLDOUT_DAYS)).isoformat()
    train = [x for x in smp if x[7] <= cut]
    n = len(C["marks"])
    probe = {0, n // 2, (3 * n) // 4}                      # pre-game, halftime, three quarters in
    test = [x for x in smp if x[7] > cut and x[2] in probe]
    spr = spreads(sp, train)
    bins = defaultdict(lambda: [0, 0, 0.0])
    by_stat = defaultdict(lambda: [0, 0.0, 0])
    for s, t, i, ratio, at, base, fin, d, pace in test:
        line = int(base) + 0.5
        p = chance(spr[s][t][i], pace, s, line, at, base)
        if p is None:
            continue
        b = min(int(p * 10), 9)
        bins[b][0] += 1; bins[b][1] += fin > line; bins[b][2] += p
        bs = by_stat[s]; bs[0] += 1; bs[1] += (p - (1.0 if fin > line else 0.0)) ** 2; bs[2] += fin > line
    rows = []
    for b in range(10):
        k, o, ps = bins[b]
        if k:
            rows.append({"band": "%d-%d%%" % (b * 10, b * 10 + 10), "n": k, "said": round(100 * ps / k), "happened": round(100 * o / k)})
    brier = {s: round(v[1] / v[0], 3) for s, v in by_stat.items() if v[0]}
    return {"days_held_out": HOLDOUT_DAYS, "through": last, "rows": rows, "brier": brier}


def opp_factors(sp, games):
    """team -> stat -> [factor, n]: how players did against that team relative to their own average before the game
    (Dec 8, for the player cards: 'DEN allows 8% more rebounds than usual')"""
    C = SPORTS[sp]
    seen = defaultdict(lambda: defaultdict(list))
    acc = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0]))   # actual sum, expected sum, n
    for g in sorted(games, key=lambda g: (g["date"], g["id"])):
        teams = set(t for t in g["teams"].values() if t)
        for aid, st in g["players"].items():
            mine = g["teams"].get(aid)
            opp = [t for t in teams if t != mine]
            if len(opp) != 1:
                continue
            for s in C["stats"]:
                hist = seen[aid][s]
                if len(hist) >= MIN_GAMES:
                    base = sum(hist) / len(hist)
                    if base >= C["min_base"][s]:
                        a = acc[opp[0]][s]; a[0] += st[s][-1]; a[1] += base; a[2] += 1
        for aid, st in g["players"].items():
            for s in C["stats"]:
                seen[aid][s].append(st[s][-1])
    return {t: {s: [round(v[0] / v[1], 3), v[2]] for s, v in d.items() if v[1] > 0} for t, d in acc.items()}


def season_avgs(sp, games):
    """athlete id -> [games, name, team, avg per stat in SPORTS[sp]['stats'] order]"""
    C = SPORTS[sp]
    tot = defaultdict(lambda: defaultdict(float)); cnt = defaultdict(int); nm = {}; tm = {}
    for g in sorted(games, key=lambda g: g["date"]):
        for aid, st in g["players"].items():
            cnt[aid] += 1; nm[aid] = g["names"].get(aid, ""); tm[aid] = g["teams"].get(aid, "")
            for s in C["stats"]:
                tot[aid][s] += st[s][-1]
    return {aid: [n, nm[aid], tm[aid]] + [round(tot[aid][s] / n, 3) for s in C["stats"]] for aid, n in cnt.items() if n >= 1}


def run(sp):
    C = SPORTS[sp]
    today = datetime.now(timezone.utc).date()
    days = [C["start"] + timedelta(days=i) for i in range((today - C["start"]).days + 1)]
    with ThreadPoolExecutor(8) as ex:
        ids = [x for lst in ex.map(lambda d: day_games(sp, d), days) for x in lst]
    ids = list(dict.fromkeys(ids))
    print(sp, "final games", len(ids), flush=True)
    games, fails = [], 0
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(lambda x: _safe(sp, x), ids):
            if r is None:
                fails += 1
            else:
                games.append(r)
    print(sp, "read", len(games), "failed", fails, flush=True)
    smp = samples(sp, games)
    check, bad = box_check(sp, games)
    out = {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "sport": sp, "games": len(games),
        "player_games": sum(len(g["players"]) for g in games), "len": C["len"], "marks": C["marks"], "tiers": C["tiers"],
        "pace": PACE, "min_cell": MIN_CELL, "min_base": C["min_base"], "nq": NQ, "spreads": spreads(sp, smp),
        "box_check": check, "calibration": calibration(sp, smp), "stats": C["stats"], "count": sorted(COUNT & set(C["stats"])), "avgs": season_avgs(sp, games), "opp": opp_factors(sp, games),
    }
    path = os.path.join(ROOT, "data", "props_%s.json" % sp)
    json.dump(out, open(path, "w", encoding="utf-8"), separators=(",", ":"))
    print(sp, "games", out["games"], "player-games", out["player_games"], "size", os.path.getsize(path))
    print(sp, "box check", json.dumps(check))
    for b in bad:
        print("  differs:", b)
    print(sp, "calibration (said vs happened):")
    for r in out["calibration"]["rows"]:
        print("  %-8s n=%5d said %3d%% happened %3d%%" % (r["band"], r["n"], r["said"], r["happened"]))
    print(sp, "brier by stat", json.dumps(out["calibration"]["brier"]))


def _safe(sp, x):
    try:
        return game(sp, x[0], x[1])
    except Exception as e:
        print("  skip", sp, x[0], e, flush=True)
        return None


if __name__ == "__main__":
    for sp in (sys.argv[1:] or ["nba", "nhl"]):
        run(sp.lower())
