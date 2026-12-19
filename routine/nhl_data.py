#!/usr/bin/env python3
"""Free NHL data for the hockey pick model (Dec 13 2026). Research only: runs on Keith's PC, nothing here is published.

  python routine/nhl_data.py games     schedule, every shot attempt with its location, box scores (NHL public API)
  python routine/nhl_data.py toi       ice time and power-play time per player and game (NHL stats API)
  python routine/nhl_data.py props     past prop prices per game from ESPN: ESPN BET (58) and DraftKings (100)
  python routine/nhl_data.py all

Writes sheet/data/cache/nhl/ (git-ignored): one small file per game, so a stopped run picks up where it left off.
Both sources are unofficial. Check their terms before anything built on this is sold.
"""
import datetime
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get('NHL_CACHE') or os.path.join(REPO, 'sheet', 'data', 'cache', 'nhl')
SEASONS = ['20232024', '20242025', '20252026', '20262027']
WEB, STATS = 'https://api-web.nhle.com/v1/', 'https://api.nhle.com/stats/rest/en/'
CORE = 'https://sports.core.api.espn.com/v2/sports/hockey/leagues/nhl/'
SHOTS = {'shot-on-goal': 'S', 'goal': 'G', 'missed-shot': 'M', 'blocked-shot': 'B'}
PROPS = {'Anytime Goalscorer': ('goals', 'any'), 'Total Goals': ('goals', 'ou'), 'Points Milestones': ('points', 'ms'), 'Total Points': ('points', 'ou'),
         'Shots on Goal Milestones': ('shots', 'ms'), 'Total Shots on Goal': ('shots', 'ou')}


def today():
    return datetime.datetime.now(ZoneInfo('America/New_York')).date().isoformat()


def get(url, tries=5, missing=None):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=40) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return missing
            if i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(2 * (i + 1))


def path(*p):
    f = os.path.join(OUT, *p)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    return f


def save(f, d):
    with open(f + '.tmp', 'w', encoding='utf-8') as h:
        json.dump(d, h, ensure_ascii=False, separators=(',', ':'))
    os.replace(f + '.tmp', f)


def load(f):
    with open(f, encoding='utf-8') as h:
        return json.load(h)


def run(fn, todo, what, workers=6):
    bad, t0 = [], time.time()

    def one(x):
        try:
            fn(x)
        except Exception as e:
            bad.append((x if isinstance(x, (str, int)) else x.get('id'), str(e)[:80]))
    with ThreadPoolExecutor(workers) as ex:
        for n, _ in enumerate(ex.map(one, todo), 1):
            if n % 250 == 0:
                print('%s %d/%d, %d failed, %.0fs' % (what, n, len(todo), len(bad), time.time() - t0), flush=True)
    print('%s done: %d, failed %d %s' % (what, len(todo), len(bad), bad[:3]), flush=True)


def schedule():
    """finished regular-season games, with the real start time in UTC"""
    # finished seasons come from the last copy; only the current one is asked for again
    have = load(path('games.json')) if os.path.exists(path('games.json')) else []
    seen = {g['id']: g for g in have if g['season'] != SEASONS[-1]}
    for s in SEASONS if not seen else SEASONS[-1:]:
        teams = ['ANA', 'BOS', 'BUF', 'CAR', 'CBJ', 'CGY', 'CHI', 'COL', 'DAL', 'DET', 'EDM', 'FLA', 'LAK', 'MIN', 'MTL', 'NJD', 'NSH', 'NYI', 'NYR', 'OTT', 'PHI', 'PIT',
                 'SEA', 'SJS', 'STL', 'TBL', 'TOR', 'VAN', 'VGK', 'WPG', 'WSH', 'ARI' if s == '20232024' else 'UTA']
        for t in teams:
            for g in (get(WEB + 'club-schedule-season/%s/%s' % (t, s), missing={}) or {}).get('games', []):
                if g['gameType'] == 2 and g['gameState'] in ('OFF', 'FINAL') and g['gameDate'] < today():   # whole days only: each day is saved once
                    seen[g['id']] = {'id': g['id'], 'season': s, 'date': g['gameDate'], 'start': g['startTimeUTC'], 'home': g['homeTeam']['abbrev'], 'away': g['awayTeam']['abbrev'],
                                     'hs': g['homeTeam'].get('score'), 'as': g['awayTeam'].get('score')}
    out = list(seen.values())
    out.sort(key=lambda g: (g['date'], g['id']))
    save(path('games.json'), out)
    print('games', len(out), out[0]['date'], out[-1]['date'], flush=True)
    return out


def one_game(g):
    f = path('game', '%d.json' % g['id'])
    if os.path.exists(f):
        return
    p = get(WEB + 'gamecenter/%d/play-by-play' % g['id'])
    b = get(WEB + 'gamecenter/%d/boxscore' % g['id'])
    ab = {p['homeTeam']['id']: p['homeTeam']['abbrev'], p['awayTeam']['id']: p['awayTeam']['abbrev']}
    shots = []
    for x in p['plays']:
        k = SHOTS.get(x['typeDescKey'])
        d = x.get('details') or {}
        if not k or x['periodDescriptor']['periodType'] == 'SO':
            continue
        m, s = x['timeInPeriod'].split(':')
        shots.append([x['periodDescriptor']['number'], int(m) * 60 + int(s), k, d.get('xCoord'), d.get('yCoord'), d.get('shotType'), d.get('shootingPlayerId') or d.get('scoringPlayerId'),
                      d.get('goalieInNetId'), ab.get(d.get('eventOwnerTeamId')), x.get('situationCode'), x.get('homeTeamDefendingSide'), d.get('zoneCode')])
    box = []
    for side, t in (('homeTeam', p['homeTeam']['abbrev']), ('awayTeam', p['awayTeam']['abbrev'])):
        for grp in ('forwards', 'defense'):
            for r in b['playerByGameStats'][side][grp]:
                box.append([r['playerId'], r['name']['default'], t, r['position'], r['goals'], r['assists'], r['sog'], r['toi'], r['powerPlayGoals']])
        for r in b['playerByGameStats'][side]['goalies']:
            box.append([r['playerId'], r['name']['default'], t, 'G', 0, 0, r.get('saves') or 0, r['toi'], 1 if r.get('starter') else 0])
    save(f, {'id': g['id'], 'start': p['startTimeUTC'], 'home': p['homeTeam']['abbrev'], 'away': p['awayTeam']['abbrev'], 'shots': shots, 'box': box})


def toi(games):
    days = sorted({g['date'] for g in games})

    def day(d):
        f = path('toi', d + '.json')
        if os.path.exists(f):
            return
        rows, start = [], 0
        while True:
            # Dec 19 2026: the NHL stopped accepting gameDate="D" and sort=playerId (HTTP 400 since Dec 16); a date range and a JSON sort work
            q = urllib.parse.quote('gameDate<="%s 23:59:59" and gameDate>="%s" and gameTypeId=2' % (d, d))   # this order exactly, or 400
            srt = urllib.parse.quote('[{"property":"playerId","direction":"ASC"}]')
            r = get(STATS + 'skater/timeonice?isAggregate=false&isGame=true&limit=100&start=%d&sort=%s&cayenneExp=%s' % (start, srt, q))
            rows += [[x['gameId'], x['playerId'], x['skaterFullName'], x['teamAbbrev'], x['timeOnIce'], x['ppTimeOnIce'], x['shTimeOnIce']] for x in r['data']]
            start += 100
            if start >= r['total']:
                break
        save(f, rows)
    run(day, days, 'toi')


def events(games):
    """ESPN event ids for every game day"""
    def day(d):
        f = path('espn', d + '.json')
        if os.path.exists(f):
            return
        j = get('https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?limit=50&dates=' + d.replace('-', ''))
        save(f, [{'id': e['id'], 'start': e['date'], 'home': next(c['team']['displayName'] for c in e['competitions'][0]['competitors'] if c['homeAway'] == 'home'),
                  'away': next(c['team']['displayName'] for c in e['competitions'][0]['competitors'] if c['homeAway'] == 'away')} for e in j.get('events') or []])
    days = sorted({g['date'] for g in games if g['season'] >= '20242025'})
    run(day, days, 'espn days')
    out = {}
    for d in days:
        for e in load(path('espn', d + '.json')):
            out[e['id']] = dict(e, date=d)
    return list(out.values())


def one_props(e):
    f = path('props', e['id'] + '.json')
    if os.path.exists(f):
        return
    rows = []
    for prov in (58, 100):
        page = 1
        while True:
            r = get(CORE + 'events/%s/competitions/%s/odds/%d/propBets?limit=1000&page=%d' % (e['id'], e['id'], prov, page), missing={})
            for i in r.get('items') or []:
                t, m = PROPS.get((i.get('type') or {}).get('name')), re.search(r'athletes/(\d+)', (i.get('athlete') or {}).get('$ref', ''))
                if not t or not m:
                    continue
                am = (i.get('odds') or {}).get('american') or {}
                cur, op = i.get('current') or {}, i.get('open') or {}
                side = 'over' if 'over' in cur or 'over' in op else 'under' if 'under' in cur or 'under' in op else ''
                tgt = lambda z: (z.get('target') or {}).get('value')
                rows.append([prov, m.group(1), t[0], t[1], side, tgt(cur), am.get('value'), tgt(op), am.get('open'), i.get('lastUpdated')])
            if page >= int(r.get('pageCount') or 1):
                break
            page += 1
    save(f, dict(e, props=rows))


def athletes():
    """ESPN player id -> name, for matching prices to NHL players"""
    f = path('athletes.json')
    have = load(f) if os.path.exists(f) else {}
    need = set()
    for x in os.listdir(os.path.join(OUT, 'props')):
        need |= {r[1] for r in load(path('props', x))['props']}
    need = sorted(need - set(have))

    def one(i):
        j = get(CORE.replace('/leagues/nhl/', '/leagues/nhl/athletes/') + i, missing={})
        have[i] = j.get('displayName', '')
    run(one, need, 'athletes')
    save(f, have)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else 'all'
    games = schedule() if what in ('all', 'games') or not os.path.exists(path('games.json')) else load(path('games.json'))
    if what in ('all', 'games'):
        run(one_game, games, 'games')
    if what in ('all', 'toi'):
        toi(games)
    if what in ('all', 'props'):
        run(one_props, events(games), 'props')
        athletes()


if __name__ == '__main__':
    main()
