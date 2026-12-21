#!/usr/bin/env python3
"""Hockey goal test (Dec 13 2026, Keith): up to 5 anytime-goal paper picks a day, plus the expected-goals numbers for Stats & Matchups.

  python routine/nhl_picks.py            update the data, settle old picks, make today's once, note the latest price of each open pick
  python routine/nhl_picks.py auto       what the PC job runs: the full update until today's picks are made, only prices after that
  python routine/nhl_picks.py prices     only note the latest prices (quick; the later runs of the day)
  python routine/nhl_picks.py --dry      do everything but write nothing under data/ or sheet/data/

The rule is H4 from nhl_model.py, frozen on Dec 13 2026: model + price blend learned on earlier days only, bet when the chance makes the price
worth 3% or more. At most 5, strongest first (by quarter-Kelly size, so a long shot needs a bigger edge). $10 pretend stakes.
From Dec 14 2026 only odds of +400 or shorter (Keith: the first day was all long shots). The limit was chosen after seeing how the odds ranges did
on past games, so those returns don't count as proof. The 100 / 300 pick count starts Dec 14; the four Dec 13 picks stay and are graded.
Dec 18 2026 (Keith): tonight's opposing goalie is now given to the model (ESPN's probable starter, else the team's last starter, or on a back-to-back
its other goalie). Before that every pick was scored against a league-average goalie. The rule changed, so the record was wiped (Keith, Dec 18; backup nhl_picks_master_before_2026-12-18.json) and the 100 / 300 count restarts Dec 18
(COUNT_FROM); earlier picks stay on the record. Each pick's note also lists the numbers behind it: last 5 and 10 games, the opponent's chances
allowed, the goalie's save % and goals saved vs expected (shown only; tests found they add nothing beyond what the model already uses).
Nothing here is a proven edge: the test on past seasons came close but did not pass. A saved pick is never changed or removed;
only its result and the latest price before the game are filled in.
"""
import collections
import datetime
import json
import math
import os
import re
import sys
import urllib.request
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nhl_data as D   # noqa: E402
import nhl_model as M   # noqa: E402

ET = ZoneInfo('America/New_York')
PICKS = os.path.join(D.REPO, 'data', 'nhl_picks.json')
MASTER = os.path.join(D.OUT, 'nhl_picks_master.json')   # the record itself, outside the repo: a site update can't drop a saved pick
LAB = os.path.join(D.REPO, 'sheet', 'data', 'nhl_xg.json')
KEY, EDGE, MOST, STAKE, LATEST = 'gtest', 0.03, 5, 10, 17
LONGEST, COUNT_FROM = 5.0, '2026-12-18'   # +400 as decimal odds; first day that counts toward 100 and 300 (Dec 14 until the goalie fix)
RULE = 'H4 + goalie (Dec 18)'
DRY = '--dry' in sys.argv
NAME = {v: k for k, v in M.TEAM.items()}
NAME['UTA'] = 'Utah Mammoth'


def now():
    return datetime.datetime.now(ET)


def start(e):
    return datetime.datetime.fromisoformat(e['start'].replace('Z', '+00:00'))


def am(o):
    o = round((o - 1) * 100) if o >= 2 else -round(100 / (o - 1))
    return '+%d' % o if o > 0 else str(o)


def worth(p):
    """longest-shot side rounding: the lowest American odds at which the chance p is still worth 3%"""
    o = (1 + EDGE) / p
    if o >= 2:
        return '+%d' % math.ceil((o - 1) * 100 - 1e-9)
    return '-%d' % math.floor(100 / (o - 1) + 1e-9)


def slate(day):
    j = D.get('https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?limit=50&dates=' + day.replace('-', ''))
    out = []
    for e in j.get('events') or []:
        c = {x['homeAway']: x['team']['displayName'] for x in e['competitions'][0]['competitors']}
        if M.TEAM.get(c['home']) and M.TEAM.get(c['away']):
            gk = {}   # team -> ESPN's probable starting goalie (name)
            for x in e['competitions'][0]['competitors']:
                for pr in x.get('probables') or []:
                    if pr.get('name') == 'probableStartingGoalie' and (pr.get('athlete') or {}).get('displayName'):
                        gk[M.TEAM.get(x['team']['displayName'])] = pr['athlete']['displayName']
            out.append({'id': e['id'], 'start': e['date'], 'home': M.TEAM[c['home']], 'away': M.TEAM[c['away']], 'state': e['status']['type']['state'],
                        'ok': e['status']['type']['name'] not in ('STATUS_POSTPONED', 'STATUS_CANCELED'), 'gk': gk})
    return out


def goal_prices(eid):
    """DraftKings anytime-goal prices right now: ESPN player id -> decimal odds"""
    out, page = {}, 1
    while True:
        r = D.get(D.CORE + 'events/%s/competitions/%s/odds/100/propBets?limit=1000&page=%d' % (eid, eid, page), missing={}) or {}
        for i in r.get('items') or []:
            m = re.search(r'athletes/(\d+)', (i.get('athlete') or {}).get('$ref', ''))
            if m and (i.get('type') or {}).get('name') == 'Anytime Goalscorer':
                o = M.dec((((i.get('odds') or {}).get('american')) or {}).get('value'))
                if o:
                    out[m.group(1)] = o
        if page >= int(r.get('pageCount') or 1):
            return out
        page += 1


def espn_names(ids):
    f = D.path('athletes.json')
    have = D.load(f) if os.path.exists(f) else {}
    need = [i for i in ids if not have.get(i)]
    if need:
        D.run(lambda i: have.__setitem__(i, (D.get(D.CORE + 'athletes/' + i, missing={}) or {}).get('displayName', '')), need, 'athletes')
        D.save(f, have)
    return have


def roster(before):
    """folded name -> [(player id, team, position, name)] from each player's latest game this season"""
    names, last = {}, {}
    for f in sorted(os.listdir(os.path.join(D.OUT, 'toi'))):
        if f[:10] >= '2026-09':
            for r in D.load(D.path('toi', f)):
                names[r[1]] = r[2]
    for g in D.load(D.path('games.json')):
        if g['season'] == D.SEASONS[-1] and g['date'] < before:
            for b in D.load(D.path('game', '%d.json' % g['id']))['box']:
                last[b[0]] = (b[2], b[3], names.get(b[0], b[1]))
    out = collections.defaultdict(list)
    for pid, (t, pos, nm) in last.items():
        if pos != 'G':
            out[M.fold(nm)].append((pid, t, pos, nm))
    return out, last


def starts(day):
    """team -> [(date, goalie id)] of this season's starts before day, oldest first"""
    out = collections.defaultdict(list)
    for g in D.load(D.path('games.json')):
        if g['season'] == D.SEASONS[-1] and g['date'] < day:
            for b in D.load(D.path('game', '%d.json' % g['id']))['box']:
                if b[3] == 'G' and b[8]:
                    out[b[2]].append((g['date'], b[0]))
    return {t: sorted(v) for t, v in out.items()}


def dfo_goalies(day):
    """Daily Faceoff's starting goalies: team -> (name, 'Confirmed' | 'Likely' | 'Unconfirmed'); {} if the page can't be read"""
    try:
        req = urllib.request.Request('https://www.dailyfaceoff.com/starting-goalies/' + day, headers={'User-Agent': 'Mozilla/5.0'})
        raw = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')
        rows = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', raw, re.S).group(1))['props']['pageProps'].get('data') or []
    except Exception as e:
        print('Daily Faceoff goalies not read: %s' % str(e)[:80])
        return {}
    out = {}
    for r in rows:
        for side in ('home', 'away'):
            t, nm = M.TEAM.get(r.get(side + 'TeamName') or ''), r.get(side + 'GoalieName')
            if t and nm:
                out[t] = (nm, r.get(side + 'NewsStrengthName') or 'Unconfirmed')
    return out


def starter(team, probable, day, last, S, dfo=None):
    """tonight's goalie for team: (NHL id, name, where it came from) or None.
    Dec 19 (Keith): Daily Faceoff "Confirmed" first, then ESPN's probable, then Daily Faceoff's likely pick, then recent starts"""
    gs = {pid: v[2] for pid, v in last.items() if v[1] == 'G' and v[0] == team}

    def find(name):
        f = M.fold(name)
        hit = [pid for pid, nm in gs.items() if M.fold(nm) == f] or [pid for pid, nm in gs.items() if M.fold(nm).split()[-1:] == f.split()[-1:]]
        return hit[0] if len(hit) == 1 else None
    df = (dfo or {}).get(team)
    for name, where in ((df[0], 'Daily Faceoff confirmed') if df and df[1] == 'Confirmed' else (None, ''), (probable, 'ESPN probable'),
                        (df[0], 'Daily Faceoff ' + (df[1] or 'unconfirmed').lower()) if df else (None, '')):
        pid = find(name) if name else None
        if pid:
            return pid, gs[pid], where
    st = S.get(team) or []
    if not st:
        return None
    yday = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
    if st[-1][0] == yday:   # played last night: the other goalie with the most of the last 10 starts usually goes
        c = collections.Counter(pid for _, pid in st[-10:] if pid != st[-1][1])
        if c:
            pid = c.most_common(1)[0][0]
            return pid, gs.get(pid) or (last.get(pid) or ('', '', str(pid)))[2], 'back-to-back backup'
    pid = st[-1][1]
    return pid, gs.get(pid) or (last.get(pid) or ('', '', str(pid)))[2], 'last start'


def offers_today(games, day):
    R, last = roster(day)
    S = starts(day)
    dfo = dfo_goalies(day)
    px = {e['id']: goal_prices(e['id']) for e in games}
    names = espn_names({a for p in px.values() for a in p})
    up, off, lost = [], [], 0
    for n, e in enumerate(games):
        box, gks = [], {}
        for t in (e['home'], e['away']):   # tonight's goalies, so the model knows who the shooters face
            s = starter(t, e.get('gk', {}).get(t), day, last, S, dfo)
            if s:
                gks[t] = s
                box.append([s[0], s[1], t, 'G', 0, 0, 0, '0:00', 1])
                print('goalie %s %s (%s)' % (t, s[1], s[2]))
        for a, o in px[e['id']].items():
            m = [x for x in R.get(M.fold(names.get(a, '')), []) if x[1] in (e['home'], e['away'])]
            if len(m) != 1:
                lost += 1
                continue
            pid, t, pos, nm = m[0]
            box.append([pid, nm, t, pos, 0, 0, 0, '0:00', 0])
            opp = e['away'] if t == e['home'] else e['home']
            off.append({'pid': pid, 'name': names[a], 'aid': a, 'team': t, 'opp': opp, 'odds': o, 'e': e, 'gk': gks.get(opp)})
        up.append(({'id': n + 1, 'date': day, 'season': D.SEASONS[-1], 'home': e['home'], 'away': e['away'], 'up': 1}, {'shots': [], 'box': box}))
    print('today: %d games, %d goal prices matched, %d not (new player or name)' % (len(games), len(off), lost))
    return up, off


def chances(off, L, day):
    """the frozen H4 rule: adds 'p' (blended chance) and 'm' (the model alone) to each offer"""
    A, c, B = M.offers('open')
    d0, sea = datetime.date.fromisoformat(day).toordinal(), A[:, c['season']]
    keep = A[B[:, 0].astype(int), c['day']] < d0
    B = B[keep]
    hit = M.outcome(A, c, B)
    Rw = B[:, 0].astype(int)
    p = np.full(len(B), np.nan)
    for s in np.unique(sea[Rw]):
        if s > int(M.DEV[0]):
            m = sea[Rw] == s
            p[m] = M.model_p(A, c, sea < s, B[m])
    ok = ~np.isnan(p)
    f = M.glm(M.blend_X(B, np.where(ok, p, 0.5))[ok], hit[ok].astype(float), 'logit', 5.0)
    row = {int(r[0]): i for i, r in enumerate(L)}
    use = [o for o in off if o['pid'] in row]
    T = np.array([(row[o['pid']], 1, 1, o['odds'], 100) for o in use], float)
    mp = M.model_p(np.vstack([A, L]), c, np.append(sea < int(D.SEASONS[-1]), np.zeros(len(L), bool)), np.column_stack([T[:, 0] + len(A), T[:, 1:]]))
    q = M.sig(M.blend_X(T, mp) @ f)
    for o, a, b in zip(use, q, mp):
        o['p'], o['m'] = float(a), float(b)
    return use


def choose(use):
    good = [o for o in use if o['p'] * o['odds'] - 1 >= EDGE and o['odds'] <= LONGEST + 1e-9]
    return sorted(good, key=lambda o: -(o['p'] * o['odds'] - 1) / (o['odds'] - 1))[:MOST], len(good)


def settle(S):
    n = 0
    G = {(g['date'], g['home']): g['id'] for g in D.load(D.path('games.json'))}
    for b in S['bets']:
        if b['res'] != 'pending' or (b['date'], b['home']) not in G:
            continue
        box = {x[0]: x for x in D.load(D.path('game', '%d.json' % G[(b['date'], b['home'])]))['box']}
        x = box.get(b['pid'])
        lg = b['legs'][0]
        if not x or x[7] in ('', '0:00', '00:00'):
            lg['res'], lg['val'], b['res'], b['profit'] = 'void', 'did not play (leg voided)', 'push', 0
        else:
            won = x[4] >= 1
            lg['res'], lg['val'], b['res'] = 'hit' if won else 'miss', '%d G' % x[4], 'win' if won else 'loss'
            b['profit'] = round(STAKE * (M.dec(b['odds']) - 1), 2) if won else -STAKE
        b['live'] = False
        n += 1
    print('settled', n)


def prices(S):
    """the latest price of every open pick whose game hasn't started; the last one noted stands as the price before the game"""
    t, n = now(), 0
    open_ = [b for b in S['bets'] if b['res'] == 'pending' and start(b) > t]
    for eid in {b['eid'] for b in open_}:
        px = goal_prices(eid)
        for b in open_:
            if b['eid'] == eid and px.get(b['aid']):
                v = am(px[b['aid']])
                if v != b.get('last'):
                    n += 1
                    b['last'], b['lastAt'] = v, t.isoformat(timespec='minutes')   # lastAt = when it last moved
    print('prices: %d open, %d moved' % (len(open_), n))
    return n   # Dec 21: price-only runs every 30 min from 12:30 PM save (and publish) only when a price moved


# ---------- expected-goals tables for the Stats page ----------
def tables(day):
    """this season's skater, team and goalie numbers before day (Stats & Matchups and the pick notes)"""
    bx = np.load(D.path('xg.npy'))
    P, T, GK = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list)
    ice = {}
    games = [g for g in D.load(D.path('games.json')) if g['season'] == D.SEASONS[-1] and g['date'] < day]
    for d in sorted({g['date'] for g in games}):
        if not os.path.exists(D.path('toi', d + '.json')):   # Dec 18: the NHL stats site refuses these since Dec 16; box-score ice time is used
            continue
        for r in D.load(D.path('toi', d + '.json')):
            ice[(r[0], r[1])] = (r[4] / 60, r[5] / 60)
    _, last = roster(day)
    tx = tg = 0
    for g in games:
        d = D.load(D.path('game', '%d.json' % g['id']))
        sh = M.shot_rows(d)
        v = M.sig(np.array([r[0] for r in sh], float) @ bx)
        tx += v.sum()
        tg += sum(r[1] for r in sh)
        x, big, att, tm = collections.Counter(), collections.Counter(), collections.Counter(), {t: np.zeros(4) for t in (g['home'], g['away'])}   # team: shots, xG, big chances, goals
        for r, p in zip(sh, v):
            x[r[2]] += p
            big[r[2]] += p >= 0.15
            tm[r[3]] += (0, p, p >= 0.15, r[1])
        for s in d['shots']:
            if s[6]:
                att[s[6]] += 1
        for b in d['box']:
            if b[3] != 'G':
                tm[b[2]][0] += b[6]
                t, pp = ice.get((g['id'], b[0]), (M.secs(b[7]) / 60, 0))
                if t >= 1:
                    P[b[0]].append((x[b[0]], b[4], b[6], att[b[0]], big[b[0]], t, pp))
        for t, o in ((g['home'], g['away']), (g['away'], g['home'])):
            T[t].append(np.concatenate([tm[t], tm[o]]))
            for b in d['box']:
                if b[3] == 'G' and b[2] == t and M.secs(b[7]) > 0:   # each goalie only answers for the shots he faced
                    GK[b[0]].append((sum(p for r, p in zip(sh, v) if r[4] == b[0]), sum(r[1] for r in sh if r[4] == b[0]), b[6]))
    k = tg / tx   # our expected goals run a little high; scaled so the season adds up to the goals really scored
    r2 = lambda z: round(float(z), 2)

    def cut(H, n):
        h = np.array(H[-n:] if n else H, float)
        return [len(h), r2(h[:, 0].sum() * k), int(h[:, 1].sum()), int(h[:, 2].sum()), int(h[:, 3].sum()), int(h[:, 4].sum()), round(float(h[:, 5].mean()), 1), round(float(h[:, 6].mean()), 1)]
    sk = [[pid, last[pid][2], last[pid][0], last[pid][1], cut(H, 5), cut(H, 10), cut(H, 0)] for pid, H in P.items() if len(H) >= 5 and pid in last]

    def tc(H, n):
        h = np.array(H[-n:] if n else H, float).mean(0)
        return [len(H[-n:] if n else H), round(h[0], 1), r2(h[1] * k), round(h[2], 1), round(h[4], 1), r2(h[5] * k), round(h[6], 1)]
    te = [[t, tc(H, 10), tc(H, 0)] for t, H in T.items()]

    def gc(H, n):
        h = np.array(H[-n:] if n else H, float)
        return [len(h), r2(h[:, 0].sum() * k), int(h[:, 1].sum()), int(h[:, 2].sum())]
    go = [[pid, last[pid][2], last[pid][0], gc(H, 10), gc(H, 0)] for pid, H in GK.items() if len(H) >= 3 and pid in last]
    return {'sk': sk, 'te': te, 'go': go, 'games': games, 'mp': moneypuck()}


def moneypuck():
    """MoneyPuck's season numbers per skater (Dec 19, Keith): id -> (games, MoneyPuck xG, power-play minutes). Downloaded once a day; {} if it fails.
    Tested Dec 19: MoneyPuck's per-shot xG in place of ours did not improve the goal model (H4 goals +9.8% vs +13.4%), so it is shown, not used."""
    y = D.SEASONS[-1][:4]
    f = os.path.join(D.OUT, 'moneypuck', 'skaters_%s_%s.csv' % (y, D.today()))
    try:
        if not os.path.exists(f):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            req = urllib.request.Request('https://moneypuck.com/moneypuck/playerData/seasonSummary/%s/regular/skaters.csv' % y, headers={'User-Agent': 'Mozilla/5.0'})
            b = urllib.request.urlopen(req, timeout=60).read()
            with open(f, 'wb') as h:
                h.write(b)
            for old in os.listdir(os.path.dirname(f)):   # keep only today's copy
                if old.startswith('skaters_') and old != os.path.basename(f):
                    os.remove(os.path.join(os.path.dirname(f), old))
        out, pp = {}, {}
        import csv
        with open(f, encoding='utf-8') as h:
            for r in csv.DictReader(h):
                if r['situation'] == '5on4':
                    pp[int(r['playerId'])] = float(r['icetime']) / 60
                elif r['situation'] == 'all':
                    out[int(r['playerId'])] = (int(float(r['games_played'])), float(r['I_F_xGoals']))
        return {k: (g, x, pp.get(k, 0.0)) for k, (g, x) in out.items()}
    except Exception as e:
        print('MoneyPuck not read: %s' % str(e)[:80])
        return {}


def why(o, tb):
    """the numbers behind a pick, for its note: form, the opponent's defense, tonight's goalie"""
    out = []
    s = next((x for x in tb['sk'] if x[0] == o['pid']), None)
    if s:
        f5, f10 = s[4], s[5]
        out.append('Last %d: %d G on %d shots (%.1f xG)' % (f5[0], f5[2], f5[3], f5[1]) + ' · last %d: %d G, %d shots' % (f10[0], f10[2], f10[3]))
    te = {x[0]: x[1] for x in tb['te'] if x[1][0]}
    if o['opp'] in te:
        by = sorted(te, key=lambda t: -te[t][5])   # xG allowed a game, last 10
        r = by.index(o['opp']) + 1
        out.append('%s allow the %s-most chances (last 10)' % (o['opp'], ordinal(r)))
    mp = (tb.get('mp') or {}).get(o['pid'])
    if mp and mp[0]:
        out.append('MoneyPuck: %.2f xG and %.1f PP min a game' % (mp[1] / mp[0], mp[2] / mp[0]))
    gk = o.get('gk')
    if gk:
        g = next((x for x in tb['go'] if x[0] == gk[0]), None)
        if g and g[4][0]:
            n, xga, ga, sv = g[4]
            out.append('vs %s %s, %d GP' % (gk[1], ('.%03d' % round(1000 * sv / (sv + ga))) if sv + ga else '', n) + (', %+.1f goals saved vs expected' % (xga - ga)) + ('' if gk[2] in ('ESPN probable', 'Daily Faceoff confirmed') else ' (goalie not confirmed: %s)' % gk[2]))
        else:
            out.append('vs %s (few games this season)' % gk[1])
    return ' · '.join(out)


def ordinal(n):
    return '%d%s' % (n, 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th'))


def lab(use, picks, day, tb=None):
    tb = tb or tables(day)
    sk, te, go, games = tb['sk'], tb['te'], tb['go'], tb['games']
    ids = {o['pid'] for o in picks}
    tn = [{'id': o['pid'], 'opp': o['opp'], 'home': o['team'] == o['e']['home'], 'at': o['e']['start'], 'odds': am(o['odds']), 'p': round(o['p'], 3), 'pick': o['pid'] in ids} for o in use]
    return {'updated': now().isoformat(timespec='minutes'), 'through': games[-1]['date'], 'day': day, 'games': len(games),
            'cols': {'skater': ['games', 'xg', 'goals', 'shots', 'attempts', 'big', 'toi', 'pp'], 'team': ['games', 'sf', 'xgf', 'bigf', 'sa', 'xga', 'biga'], 'goalie': ['games', 'xga', 'ga', 'saves']},
            'skaters': sk, 'teams': te, 'goalies': go, 'tonight': tn}


def write(f, d):
    if DRY:
        print('dry run, not written:', os.path.basename(f), len(json.dumps(d)))
        return
    with open(f + '.tmp', 'w', encoding='utf-8', newline='\n') as h:
        json.dump(d, h, ensure_ascii=False, separators=(',', ':'))
    os.replace(f + '.tmp', f)


def main():
    S = D.load(MASTER) if os.path.exists(MASTER) else D.load(PICKS) if os.path.exists(PICKS) else {'capper': {'name': 'Goal Test', 'trial': True, 'test': True, 'style': 'Our own expected-goals model on anytime goals. Paper bets only; not proven.'}, 'from': D.today(), 'days': {}, 'bets': []}
    S['from'] = COUNT_FROM
    if 'prices' in sys.argv or ('auto' in sys.argv and D.today() in S['days']):
        if prices(S):
            S['updated'] = now().isoformat(timespec='minutes')
            write(MASTER, S)
            write(PICKS, S)
        return
    games = D.schedule()
    D.run(D.one_game, games, 'games')
    D.toi(games)
    D.run(D.one_props, D.events(games), 'props')
    D.athletes()
    settle(S)
    day, t = D.today(), now()
    todo = [e for e in slate(day) if e['ok'] and e['state'] == 'pre' and start(e) > t + datetime.timedelta(minutes=10)]
    up, off = offers_today(todo, day)
    L = M.build(up)
    use = chances(off, L, day) if len(L) and off else []
    picks = []
    priced = len({o['e']['id'] for o in use})
    tb = None
    if t.hour < 12 and priced < 0.75 * len(todo):
        print('only %d of %d games have prices yet; picks wait for the next run' % (priced, len(todo)))
    late = t.hour >= LATEST and '--now' not in sys.argv   # --now: make today's picks after 5 PM (by hand, while games are still to start)
    if not (t.hour < 12 and priced < 0.75 * len(todo)) and day not in S['days'] and use and not late:
        tb = tables(day)
        picks, good = choose(use)
        S['days'][day] = {'at': t.isoformat(timespec='minutes'), 'offers': len(use), 'worth': good, 'picks': len(picks)}
        for o in picks:
            w = why(o, tb)
            S['bets'].append({'capper': KEY, 'post': 'g%s-%d' % (day, o['pid']), 'date': day, 'title': o['name'] + ' anytime goal', 'odds': am(o['odds']), 'stake': STAKE, 'rule': RULE,
                              'goalie': '%s (%s)' % (o['gk'][1], o['gk'][2]) if o.get('gk') else '',
                              'legs': [{'text': o['name'] + ' anytime goal', 'spec': {'k': 'p', 'sp': 'NHL', 'player': o['name'], 'stat': 'atg', 'min': 1, 'team': NAME[o['team']]}, 'res': 'pending'}],
                              'note': 'Our chance %.0f%%, the price needs %.0f%%. Worth it at %s or better. Saved %s ET, %s, $10 pretend bet.' % (100 * o['p'], 100 / o['odds'], worth(o['p']), t.strftime('%I:%M %p').lstrip('0'), 'DraftKings price') + (' ' + w + '.' if w else ''),
                              'res': 'pending', 'profit': None, 'live': True, 'p': round(o['p'], 4), 'model': round(o['m'], 4), 'saved': t.isoformat(timespec='seconds'),
                              'last': am(o['odds']), 'lastAt': t.isoformat(timespec='minutes'), 'pid': o['pid'], 'aid': o['aid'], 'eid': o['e']['id'], 'start': o['e']['start'], 'home': o['e']['home']})
            print('PICK %-24s %s v %s %s ours %.1f%% model %.1f%%' % (o['name'], o['team'], o['opp'], am(o['odds']), 100 * o['p'], 100 * o['m']))
    prices(S)
    S['updated'] = now().isoformat(timespec='minutes')
    write(MASTER, S)
    write(PICKS, S)
    today = {b['pid'] for b in S['bets'] if b['date'] == day}
    write(LAB, lab(use, [o for o in use if o['pid'] in today], day, tb))


if __name__ == '__main__':
    main()
