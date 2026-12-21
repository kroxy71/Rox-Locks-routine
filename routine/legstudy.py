#!/usr/bin/env python3
"""Can the best legs of a big capper ticket be picked BEFORE the games? (Dec 12 2026)

  python routine/legstudy.py [--min 8] [--rows] [--out data/legs.json]

For every NBA/NHL/NFL player leg on tickets with --min or more legs in data/cappers.json, ESPN's game log gives the result on the
day and, from the games BEFORE that day only, how often the player reached that number (last 10 and season). Legs are ranked
inside their own ticket by that chance, and the top 3 / top 5 are compared with the ticket's average leg. Intervals come
from resampling whole days, because tickets on one night share players.

First result (Dec 12, 28 tickets): top-3 legs hit 74% against 67% for all legs, but all three hit on only 9 of 28.
--out writes the page's "Strongest legs" file: that record plus the top 3 of every big ticket for today and later.
Run it with --out after routine/capadd.py and in the morning results run. Without --out nothing is written.
"""
import collections
import datetime
import json
import os
import random
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = ZoneInfo('America/New_York')
PATH = {'NBA': 'basketball/nba', 'NHL': 'hockey/nhl', 'NFL': 'football/nfl'}
G3 = 'threePointFieldGoalsMade-threePointFieldGoalsAttempted'
KEYS = {
    'NBA': {'pts': ['points'], 'reb': ['totalRebounds'], 'ast': ['assists'], 'blk': ['blocks'], 'stl': ['steals'], 'threes': [G3],
            'pra': ['points', 'totalRebounds', 'assists'], 'pr': ['points', 'totalRebounds'], 'pa': ['points', 'assists'],
            'ra': ['totalRebounds', 'assists']},
    'NHL': {'sog': ['shotsTotal'], 'hpts': ['points'], 'atg': ['goals'], 'ast': ['assists']},
    'NFL': {'recyds': ['receivingYards'], 'rushyds': ['rushingYards'], 'passyds': ['passingYards'], 'rec': ['receptions'],
            'rushrecyds': ['rushingYards', 'receivingYards'], 'passtd': ['passingTouchdowns'], 'longrec': ['longReception'],
            'td': ['rushingTouchdowns', 'receivingTouchdowns']}}


def get(url):
    for _ in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))
        except Exception:
            pass
    return {}


def words(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return [w for w in re.sub(r'[^a-z ]', '', s.replace('-', ' ')).split() if w not in ('jr', 'sr', 'ii', 'iii', 'iv')]


def same(a, b):
    a, b = words(a), words(b)
    return bool(a and b) and a[-1] == b[-1] and a[0][:3] == b[0][:3]


def num(v):
    try:
        return float(str(v).split('-')[0].replace(',', ''))
    except ValueError:
        return 0.0


def logs(who):
    """(sport, name) -> one game list per player with that name: [(ET date, {stat: value})], newest first"""
    sp, name = who
    s = get('https://site.web.api.espn.com/apis/common/v3/search?query=%s&limit=5&type=player' % urllib.parse.quote(name))
    out = []
    for it in s.get('items') or []:
        if str(it.get('league', '')).upper() != sp or not same(name, it.get('displayName', '')):
            continue
        j = get('https://site.web.api.espn.com/apis/common/v3/sports/%s/athletes/%s/gamelog' % (PATH[sp], it['id']))
        ev, names, games = j.get('events') or {}, j.get('names') or [], {}
        for st in j.get('seasonTypes') or []:
            if re.search('pre-?season', st.get('displayName', ''), re.I):
                continue
            for c in st.get('categories') or []:
                for e in c.get('events') or []:
                    d = (ev.get(e.get('eventId')) or {}).get('gameDate')
                    if d:
                        t = datetime.datetime.fromisoformat(d.replace('Z', '+00:00')).astimezone(ET)
                        games[e['eventId']] = (t.date().isoformat(), dict(zip(names, e.get('stats') or [])))
        out.append(sorted(games.values(), key=lambda g: g[0], reverse=True))
    return who, out


def chance(vals, need):
    """share of games at or over the number: last 10 and season in equal parts, pulled toward 60% when there are few games"""
    l10 = vals[:10]
    r = lambda v: (sum(x >= need for x in v) + 0.6 * 3) / (len(v) + 3)
    return (r(l10) + r(vals)) / 2


def main():
    least = int(sys.argv[sys.argv.index('--min') + 1]) if '--min' in sys.argv else 8
    bets = json.load(open(os.path.join(REPO, 'data', 'cappers.json'), encoding='utf-8'))['bets']
    today = datetime.datetime.now(ET).date().isoformat()
    tickets, who = [], set()
    for b in bets:
        if len(b['legs']) < least or (b['date'] >= today and '--out' not in sys.argv):
            continue
        legs = []
        for n, l in enumerate(b['legs']):
            s = l.get('spec') or {}
            if s.get('per'):
                continue  # Dec 21: one-quarter props are not full-game stats
            if s.get('k') == 'td' and len(s.get('players') or []) == 1:
                s = {'k': 'p', 'sp': s['sp'], 'player': s['players'][0], 'stat': 'td', 'min': s.get('need') or 1}
            if s.get('k') == 'p' and s.get('stat') in KEYS.get(s.get('sp'), {}):
                legs.append((n, s))
                who.add((s['sp'], s['player']))
        tickets.append((b, legs))
    L = dict(ThreadPoolExecutor(8).map(logs, sorted(who)))
    rows, lost = [], collections.Counter()
    for i, (b, legs) in enumerate(tickets):
        for n, s in legs:
            if b['date'] >= today:
                continue
            days = {b['date']}
            if s['sp'] == 'NFL':
                days.add((datetime.date.fromisoformat(b['date']) + datetime.timedelta(1)).isoformat())
            hit = None
            for g in L.get((s['sp'], s['player'])) or []:
                on = [x for x in g if x[0] in days]
                if on:
                    val = lambda v: sum(num(v.get(k, 0)) for k in KEYS[s['sp']][s['stat']])
                    prior = [val(x[1]) for x in g if x[0] < b['date']]
                    hit = (val(on[-1][1]) >= s['min'], prior)
                    break
            if not hit:
                lost['no game that day'] += 1
            elif len(hit[1]) < 5:
                lost['under 5 earlier games'] += 1
            else:
                rows.append({'t': i, 'd': b['date'], 'who': b['capper'], 'sp': s['sp'], 'stat': s['stat'], 'leg': '%s %s+ %s' % (s['player'], s['min'], s['stat']),
                             'p': chance(hit[1], s['min']), 'hit': hit[0]})
    coming = []
    for b, legs in tickets:
        if b['date'] < today:
            continue
        got = []
        for n, s in legs:
            # two players with that name who both played lately: can't tell which one, so leave the leg out
            g = [x for x in L.get((s['sp'], s['player'])) or [] if x and (datetime.date.fromisoformat(b['date']) - datetime.date.fromisoformat(x[0][0])).days <= 21]
            if len(g) != 1:
                continue
            prior = [sum(num(x[1].get(k, 0)) for k in KEYS[s['sp']][s['stat']]) for x in g[0] if x[0] < b['date']]
            if len(prior) >= 5:
                got.append({'i': n, 'raw': chance(prior, s['min']), 'l10': [sum(v >= s['min'] for v in prior[:10]), len(prior[:10])]})
        if len(got) >= 6:
            got.sort(key=lambda x: -x['raw'])
            coming.append({'capper': b['capper'], 'post': b['post'], 'title': b['title'], 'date': b['date'], 'legs': got[:3]})
    by = collections.defaultdict(list)
    for r in rows:
        by[r['t']].append(r)
    by = {t: sorted(v, key=lambda r: -r['p']) for t, v in by.items() if len(v) >= 6}
    print('tickets with %d+ legs: %d, used (6+ legs with a history): %d, legs: %d, left out: %s' % (least, len(tickets), len(by), sum(map(len, by.values())), dict(lost)))
    if '--out' in sys.argv:
        hits = lambda v: sum(r['hit'] for r in v)
        # the raw chance is too sure at the top (said 85%, hit 78%), so no leg gets more than our top legs have really hit
        cap = sum(hits(v[:3]) for v in by.values()) / (3 * len(by)) if len(by) >= 10 else 0.7
        for t in coming:
            for x in t['legs']:
                x['p'] = round(min(x.pop('raw'), cap), 2)
        out = {'updated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'min': least, 'record': {
            'tickets': len(by), 'top': [sum(hits(v[:3]) for v in by.values()), 3 * len(by)], 'all': [sum(map(hits, by.values())), sum(map(len, by.values()))],
            'three': sum(hits(v[:3]) == 3 for v in by.values())}, 'tickets': coming}
        with open(sys.argv[sys.argv.index('--out') + 1], 'w', encoding='utf-8', newline='\n') as f:
            json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
        print('legs.json: %d coming tickets, record %s' % (len(coming), out['record']))
    if not by:
        return
    rate = lambda v: sum(r['hit'] for r in v) / len(v)

    def gain(ts, n):
        return sum(rate(by[t][:n]) - rate(by[t]) for t in ts) / len(ts)
    days = collections.defaultdict(list)
    for t, v in by.items():
        days[v[0]['d']].append(t)
    rnd = random.Random(7)
    print('average leg on these tickets: %.1f%%' % (100 * rate([r for v in by.values() for r in v])))
    for n in (3, 5, 7):
        boots = sorted(gain([t for d in rnd.choices(list(days), k=len(days)) for t in days[d]], n) for _ in range(4000))
        alls = sum(all(r['hit'] for r in v[:n]) for v in by.values())
        rand = sum(1 for v in by.values() for _ in range(2000) if all(r['hit'] for r in rnd.sample(v, min(n, len(v))))) / 2000
        top = [r for v in by.values() for r in v[:n]]
        print('top %d: legs hit %.1f%%, gain over the ticket average %+.1f points (95%% range %+.1f to %+.1f); all %d hit on %d of %d tickets, random pick would be %.1f'
              % (n, 100 * rate(top), 100 * gain(list(by), n), 100 * boots[100], 100 * boots[3900], n, alls, len(by), rand))
    uniq = {(r['d'], r['leg']): r for r in rows}.values()
    print('chance said -> really hit (each leg once):')
    for lo, hi in ((0, .5), (.5, .6), (.6, .7), (.7, .8), (.8, 1.01)):
        v = [r for r in uniq if lo <= r['p'] < hi]
        if v:
            print('  %2d-%d%%: %d of %d = %.0f%% (said %.0f%%)' % (100 * lo, min(100, 100 * hi), sum(r['hit'] for r in v), len(v), 100 * rate(v), 100 * sum(r['p'] for r in v) / len(v)))
    if '--rows' in sys.argv:
        for v in by.values():
            print(v[0]['d'], v[0]['who'], ' | '.join('%s %.0f%% %s' % (r['leg'], 100 * r['p'], 'HIT' if r['hit'] else 'miss') for r in v))


if __name__ == '__main__':
    main()
