#!/usr/bin/env python3
"""Edge Finder history: every finished NFL / NBA / NHL game this season with DraftKings' open and close lines.

  python3 routine/edge_data.py [--sports nfl,nba,nhl] [--days 3]

Keeps data/edge_games.json up to date (adds new finished games; with --days it only re-reads the last N days of
scoreboards, which is what the daily routine does). Lines come from ESPN's core odds endpoint (DraftKings): open,
close, for moneyline, spread / puck line and total. Standard library only; no API key needed.

Each game: {id, date (ET), start, home, away, hn, an, hs, as, per (periods played), open: {...}, close: {...}}
  line block: {mlh, mla, sph, spho, spao, tot, ov, un}  (american odds; sph = the home spread, e.g. -3.5)
"""
import datetime
import json
import os
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'edge_games.json')
ET = ZoneInfo('America/New_York')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
LG = {'nfl': ('football', 'nfl'), 'nba': ('basketball', 'nba'), 'nhl': ('hockey', 'nhl')}
START = {'nfl': datetime.date(2026, 9, 9), 'nba': datetime.date(2026, 10, 20), 'nhl': datetime.date(2026, 10, 6)}
REG_PERIODS = {'nfl': 4, 'nba': 4, 'nhl': 3}


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            if i == tries - 1:
                print('  failed:', url.split('?')[0][-80:], e, file=sys.stderr)
                return None
            time.sleep(1.5 * (i + 1))


def am(x):
    """american odds from ESPN's {american: "-110"} / number; None if missing"""
    if isinstance(x, dict):
        x = x.get('american', x.get('alternateDisplayValue'))
    try:
        s = str(x).strip().upper()
        if s in ('EVEN', 'EV'):
            return 100
        v = float(s)
        return int(v) if v == int(v) else v
    except (TypeError, ValueError):
        return None


def num(x):
    if isinstance(x, dict):
        x = x.get('american', x.get('alternateDisplayValue'))
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def lines(o, when):
    h, a, t = (o.get('homeTeamOdds') or {}).get(when) or {}, (o.get('awayTeamOdds') or {}).get(when) or {}, o.get(when) or {}
    b = {'mlh': am(h.get('moneyLine')), 'mla': am(a.get('moneyLine')), 'sph': num(h.get('pointSpread')),
         'spho': am(h.get('spread')), 'spao': am(a.get('spread')), 'tot': num(t.get('total')),
         'ov': am(t.get('over')), 'un': am(t.get('under'))}
    return {k: v for k, v in b.items() if v is not None}


def day_games(sp, d):
    cat, lg = LG[sp]
    j = get('https://site.api.espn.com/apis/site/v2/sports/%s/%s/scoreboard?dates=%s&limit=200' % (cat, lg, d.strftime('%Y%m%d')))
    out = []
    for e in (j or {}).get('events', []):
        if (e.get('season') or {}).get('type') not in (2, 3):
            continue
        c = e['competitions'][0]
        if (c.get('status') or e.get('status') or {}).get('type', {}).get('state') != 'post':
            continue
        cs = {x['homeAway']: x for x in c['competitors']}
        if 'home' not in cs or 'away' not in cs:
            continue
        try:
            hs, as_ = int(float(cs['home']['score'])), int(float(cs['away']['score']))
        except (KeyError, TypeError, ValueError):
            continue
        start = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
        out.append({'id': e['id'], 'date': start.astimezone(ET).date().isoformat(), 'start': e['date'],
                    'home': cs['home']['team'].get('abbreviation', ''), 'away': cs['away']['team'].get('abbreviation', ''),
                    'hn': cs['home']['team'].get('displayName', ''), 'an': cs['away']['team'].get('displayName', ''),
                    'hs': hs, 'as': as_, 'per': max(len(cs['home'].get('linescores') or []), 1),
                    'neutral': bool(c.get('neutralSite'))})
    return out


def odds(sp, gid):
    cat, lg = LG[sp]
    j = get('https://sports.core.api.espn.com/v2/sports/%s/leagues/%s/events/%s/competitions/%s/odds' % (cat, lg, gid, gid))
    items = (j or {}).get('items') or []
    dk = next((o for o in items if 'draftkings' in str((o.get('provider') or {}).get('name', '')).lower()), items[0] if items else None)
    if not dk:
        return None
    return {'open': lines(dk, 'open'), 'close': lines(dk, 'close')}


def main():
    args = sys.argv[1:]
    sports = ['nfl', 'nba', 'nhl']
    days = None
    if '--sports' in args:
        sports = args[args.index('--sports') + 1].split(',')
    if '--days' in args:
        days = int(args[args.index('--days') + 1])
    try:
        db = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        db = {}
    today = datetime.datetime.now(ET).date()
    for sp in sports:
        have = {g['id']: g for g in db.get(sp, [])}
        d = START[sp] if days is None else today - datetime.timedelta(days=days)
        added = 0
        while d <= today:
            if sp == 'nfl' and d.weekday() not in (0, 3, 4, 5, 6):   # NFL plays Thu-Mon (Sat late season)
                d += datetime.timedelta(days=1)
                continue
            for g in day_games(sp, d):
                if g['id'] in have and have[g['id']].get('close'):
                    continue
                o = odds(sp, g['id'])
                if not o or not o['close'].get('mlh'):
                    continue
                g.update(o)
                have[g['id']] = g
                added += 1
                time.sleep(0.15)
            d += datetime.timedelta(days=1)
        db[sp] = sorted(have.values(), key=lambda g: g['start'])
        print('%s: %d games (+%d)' % (sp, len(db[sp]), added))
    tmp = OUT + '.tmp'
    json.dump(db, open(tmp, 'w', encoding='utf-8'), separators=(',', ':'))
    os.replace(tmp, OUT)


if __name__ == '__main__':
    main()
