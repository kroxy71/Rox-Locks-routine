#!/usr/bin/env python3
"""Over/under early signs: how often NFL, NBA and NHL games went over, given the score
at the end of each quarter/period compared with the pre-game total.

Reads ESPN scoreboards (and the game summary's pick center when the scoreboard has
no total) for every day of the season so far. Raw rows are cached in
data/overs_games.json so a rerun only fetches new days. Writes data/overs.json,
which the site uses for the "Over chance now" line on live games.

Usage: python routine/overs_study.py [--refetch]
"""
import json, math, os, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMES_FILE = os.path.join(ROOT, "data", "overs_games.json")
OUT_FILE = os.path.join(ROOT, "data", "overs.json")
ESPN = "https://site.api.espn.com/apis/site/v2/sports/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

LEAGUES = {
    "NFL": {"path": "football/nfl", "start": date(2026, 9, 9), "periods": 4,
            "checkpoints": [("q1", 1, "end of Q1"), ("half", 2, "halftime"), ("q3", 3, "end of Q3")]},
    "NHL": {"path": "hockey/nhl", "start": date(2026, 10, 6), "periods": 3,
            "checkpoints": [("p1", 1, "end of 1st period"), ("p2", 2, "end of 2nd period")]},
    # Dec 7 2026: NBA added for the Game Center tab (bands of 5 points still needed)
    "NBA": {"path": "basketball/nba", "start": date(2026, 10, 20), "periods": 4,
            "checkpoints": [("q1", 1, "end of Q1"), ("half", 2, "halftime"), ("q3", 3, "end of Q3")]},
}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                print("  failed:", url, e, file=sys.stderr)
                return None
            time.sleep(1.5 * (i + 1))


def pick_total(arr):
    arr = [o for o in (arr or []) if o and o.get("overUnder") is not None]
    if not arr:
        return None
    dk = next((o for o in arr if "draftkings" in str((o.get("provider") or {}).get("name", "")).lower()), arr[0])
    try:
        return float(dk["overUnder"])
    except (TypeError, ValueError):
        return None


def fetch_day(sp, d):
    L = LEAGUES[sp]
    j = get(ESPN + L["path"] + "/scoreboard?dates=" + d.strftime("%Y%m%d"))
    rows = []
    for e in (j or {}).get("events", []):
        c = e["competitions"][0]
        if c.get("status", e.get("status", {})).get("type", {}).get("state") != "post":
            continue
        # preseason / all-star style games carry season type 1 or 4+: keep regular season (2) and playoffs (3)
        if (e.get("season") or {}).get("type") not in (2, 3, None):
            continue
        comps = c["competitors"]
        try:
            qs = [[float(q.get("value", 0) or 0) for q in x.get("linescores", [])] for x in comps]
            final = sum(float(x.get("score", 0) or 0) for x in comps)
        except (TypeError, ValueError):
            continue
        if any(len(q) < L["periods"] for q in qs):
            continue
        total = pick_total(c.get("odds"))
        if total is None:
            s = get(ESPN + L["path"] + "/summary?event=" + e["id"])
            total = pick_total((s or {}).get("pickcenter"))
        if total is None:
            continue
        per = [qs[0][i] + qs[1][i] for i in range(L["periods"])]
        rows.append({"id": e["id"], "date": d.isoformat(), "name": e.get("shortName", ""),
                     "total": total, "per": per, "final": final})
    return rows


def wilson(k, n, z=1.96):
    if not n:
        return (0.0, 0.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def result(g):
    return "over" if g["final"] > g["total"] else "under" if g["final"] < g["total"] else "push"


def group(games, key):
    buckets = {}
    for g in games:
        k = key(g)
        if k is None:
            continue
        b = buckets.setdefault(k, {"games": 0, "over": 0, "under": 0, "push": 0})
        b["games"] += 1
        b[result(g)] += 1
    out = []
    for k, b in buckets.items():
        decided = b["over"] + b["under"]
        lo, hi = wilson(b["over"], decided)
        out.append(dict(b, key=list(k) if isinstance(k, tuple) else k,
                        pct=round(b["over"] / decided, 3) if decided else None,
                        lo=round(lo, 3), hi=round(hi, 3)))
    return out


NFL_LINES = [("u42", "under 42.5", lambda t: t < 42.5), ("42-47", "42.5 to 47", lambda t: 42.5 <= t <= 47),
             ("47+", "47.5 and up", lambda t: t > 47)]


def nfl_need_band(need):
    # points still needed to go over, in bands of 3 (<=0 = already over)
    if need <= 0:
        return "over"
    lo = int((math.ceil(need) - 1) // 3) * 3 + 1
    return "%d-%d" % (lo, lo + 2) if lo < 37 else "37+"


def nba_pace_band(so_far, total, n):
    # NBA totals vary too much (200-250) for "points still needed" to group well, so group by pace instead:
    # points so far minus the total's share for the quarters played (total * n/4), in bands of 4, clamped to -24..+20.
    # The page (overChance in index.html) computes the same key.
    diff = so_far - total * n / 4.0
    return max(-24, min(20, int(math.floor(diff / 4.0)) * 4))


def nfl_band_lo(b):
    return -1 if b == "over" else int(b.split("-")[0].rstrip("+"))


def study():
    refetch = "--refetch" in sys.argv
    cache = {} if refetch or not os.path.exists(GAMES_FILE) else json.load(open(GAMES_FILE, encoding="utf-8"))
    today = datetime.now(timezone(timedelta(hours=-5))).date()
    for sp, L in LEAGUES.items():
        days = cache.setdefault(sp, {})
        d = L["start"]
        while d < today:
            k = d.isoformat()
            # refetch the last 2 cached days in case late games or lines were missing
            if k not in days or (today - d).days <= 2:
                days[k] = fetch_day(sp, d)
            d += timedelta(days=1)
        print(sp, sum(len(v) for v in days.values()), "games with a total")
    json.dump(cache, open(GAMES_FILE, "w", encoding="utf-8"), separators=(",", ":"))

    out = {"updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "min_games": 15}
    for sp, L in LEAGUES.items():
        games = [g for v in cache[sp].values() for g in v]
        res = {"games": len(games), "from": min((g["date"] for g in games), default=None),
               "to": max((g["date"] for g in games), default=None),
               "overall": group(games, lambda g: "all")[0] if games else None, "checkpoints": {}}
        for ck, n, label in L["checkpoints"]:
            so_far = lambda g, n=n: sum(g["per"][:n])
            if sp == "NFL":
                by_need = group(games, lambda g: nfl_need_band(g["total"] - so_far(g)))
                by_need.sort(key=lambda r: nfl_band_lo(r["key"]))
                by_line = []
                for lk, llabel, f in NFL_LINES:
                    rows = group([g for g in games if f(g["total"])], lambda g: nfl_need_band(g["total"] - so_far(g)))
                    rows.sort(key=lambda r: nfl_band_lo(r["key"]))
                    by_line.append({"line": lk, "label": llabel, "rows": rows})
                # simple "points so far" view for reading cases like "35+ at half"
                pts = group(games, lambda g: min(int(so_far(g) // 7) * 7, 42))
                pts.sort(key=lambda r: r["key"])
                res["checkpoints"][ck] = {"label": label, "by_need": by_need, "by_line": by_line, "by_points": pts}
            elif sp == "NBA":
                by_need = group(games, lambda g, n=n: nba_pace_band(so_far(g), g["total"], n))
                by_need.sort(key=lambda r: r["key"])
                res["checkpoints"][ck] = {"label": label, "by_need": by_need, "mode": "pace"}
            else:
                lines = sorted({g["total"] for g in games})
                by_line = []
                for t in lines:
                    rows = group([g for g in games if g["total"] == t], lambda g: min(int(so_far(g)), 6))
                    rows.sort(key=lambda r: r["key"])
                    by_line.append({"line": t, "games": sum(r["games"] for r in rows), "rows": rows})
                by_need = group(games, lambda g: max(0, min(int(math.ceil(g["total"] - so_far(g))), 7)))   # 0 = already over
                by_need.sort(key=lambda r: r["key"])
                res["checkpoints"][ck] = {"label": label, "by_need": by_need, "by_line": by_line}
        out[sp.lower()] = res
    json.dump(out, open(OUT_FILE, "w", encoding="utf-8"), indent=1)
    return out


def show(out):
    pct = lambda r: "-" if r["pct"] is None else "%3d%%" % round(r["pct"] * 100)
    for sp in ("nfl", "nhl", "nba"):
        r = out[sp]
        ov = r["overall"]
        print("\n=== %s: %d games (%s to %s), overall over %s ===" % (sp.upper(), r["games"], r["from"], r["to"], pct(ov)))
        for ck, c in r["checkpoints"].items():
            print("-- %s: still needed to go over" % c["label"])
            for x in c["by_need"]:
                print("   need %-6s %4d games  over %s  (%d-%d%%)" % (x["key"], x["games"], pct(x), x["lo"] * 100, x["hi"] * 100))
            if sp == "nhl":
                for bl in c["by_line"]:
                    if bl["games"] < 15:
                        continue
                    print("   line %s (%d games): " % (bl["line"], bl["games"]) + ", ".join(
                        "%s%s goals %s/%d" % (x["key"], "+" if x["key"] == 6 else "", pct(x).strip(), x["games"]) for x in bl["rows"]))


if __name__ == "__main__":
    show(study())
