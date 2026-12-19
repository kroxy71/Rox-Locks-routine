#!/usr/bin/env python3
"""Hockey player-prop model and its honest test (Dec 13 2026). Research only: prints a report, writes nothing the page uses.

  python routine/nhl_model.py build      per-player game table with pre-game numbers only -> cache table.npz
  python routine/nhl_model.py check      data checks: box scores, xG against real goals, matched prices
  python routine/nhl_model.py dev        fit and look at the model on the development seasons only
  python routine/nhl_model.py test       THE test (run once): seasons the model has not seen, at real prices
  python routine/nhl_model.py placebo    the same test with results shuffled inside each night: any edge must vanish

Development: 2023-24 and 2024-25. Test: 2025-26 (ESPN BET prices) and 2026-27 so far (DraftKings prices).

Written down before any test result was seen (Dec 13 2026):
  H1 Top Cheddar's goal rule: anytime goal, among the top 3 of his team in expected goals over his last 10 games, fewer goals than expected
     goals in them, price +130 or longer. Bet every one.
  H2 Soft defense: 2+, 3+ or 4+ shots, opponent in the league's top 8 for shots allowed, player got there in 6+ of his last 10.
  H3 Power-play promotion: 1+ point, power-play time in the last 3 games at least 1 minute over his usual, price -200 or longer.
  H4 The model blended with the price: bet when the blended chance makes the price worth 3% or more. Split by shots, points, goals.
A bet type "shows promise" only if its return is above zero and the 95% range (whole nights resampled) stays above -2%, on 200+ bets.
"""
import collections
import datetime
import json
import os
import re
import sys
import unicodedata

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nhl_data import OUT, load, path   # noqa: E402

DEV = ('20232024', '20242025')
TEAM = {'Anaheim Ducks': 'ANA', 'Arizona Coyotes': 'ARI', 'Boston Bruins': 'BOS', 'Buffalo Sabres': 'BUF', 'Calgary Flames': 'CGY', 'Carolina Hurricanes': 'CAR',
        'Chicago Blackhawks': 'CHI', 'Colorado Avalanche': 'COL', 'Columbus Blue Jackets': 'CBJ', 'Dallas Stars': 'DAL', 'Detroit Red Wings': 'DET', 'Edmonton Oilers': 'EDM',
        'Florida Panthers': 'FLA', 'Los Angeles Kings': 'LAK', 'Minnesota Wild': 'MIN', 'Montreal Canadiens': 'MTL', 'Nashville Predators': 'NSH', 'New Jersey Devils': 'NJD',
        'New York Islanders': 'NYI', 'New York Rangers': 'NYR', 'Ottawa Senators': 'OTT', 'Philadelphia Flyers': 'PHI', 'Pittsburgh Penguins': 'PIT', 'San Jose Sharks': 'SJS',
        'Seattle Kraken': 'SEA', 'St. Louis Blues': 'STL', 'Tampa Bay Lightning': 'TBL', 'Toronto Maple Leafs': 'TOR', 'Utah Hockey Club': 'UTA', 'Utah Mammoth': 'UTA',
        'Vancouver Canucks': 'VAN', 'Vegas Golden Knights': 'VGK', 'Washington Capitals': 'WSH', 'Winnipeg Jets': 'WPG'}
TYPES = ['wrist', 'snap', 'slap', 'backhand', 'tip-in', 'deflected', 'wrap-around']


def fold(s):
    return re.sub('[^a-z ]', '', unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()).strip()


def sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def glm(X, y, kind, ridge=1.0, it=40):
    """logistic or Poisson regression by Newton steps; the first column is the constant and is not shrunk"""
    b = np.zeros(X.shape[1])
    m = np.clip(y.mean(), 1e-4, None)
    b[0] = logit(m) if kind == 'logit' else np.log(m)
    R = np.eye(X.shape[1]) * ridge
    R[0, 0] = 0
    for _ in range(it):
        z = X @ b
        mu = sig(z) if kind == 'logit' else np.exp(np.clip(z, -12, 6))
        w = mu * (1 - mu) if kind == 'logit' else mu
        d = np.linalg.solve((X * w[:, None]).T @ X + R, X.T @ (y - mu) - R @ b)
        b += d
        if np.abs(d).max() < 1e-7:
            break
    return b


# ---------- expected goals: how often a shot like this one goes in ----------
def shot_rows(g):
    """unblocked attempts at a goalie: [features], goal?, shooter, team, goalie"""
    out, last = [], {}
    for per, sec, k, x, y, typ, who, goalie, team, sit, side, zone in sorted(g['shots'], key=lambda s: (s[0], s[1])):
        t = per * 1200 + sec
        prev = last.get(team)
        if k != 'B':
            last[team] = t
        if k == 'B' or x is None or y is None or not who or not goalie or not sit:
            continue
        home = team == g['home']
        right = (side == 'left') == home   # the team shoots at the net on the right (x = +89)
        if side not in ('left', 'right'):
            right = (zone == 'O') == (x > 0)
        dx, dy = 89 - (x if right else -x), abs(y)
        dist = float(np.hypot(max(dx, 0.5), dy))
        ang = float(np.degrees(np.arctan2(dy, max(dx, 0.5))))
        own, opp = (int(sit[2]), int(sit[1])) if home else (int(sit[1]), int(sit[2]))
        out.append(([1, np.log(dist), dist / 50, ang / 90, (ang / 90) ** 2, float(dx > 64), float(prev is not None and 0 <= t - prev <= 3), float(own > opp), float(own < opp)]
                    + [float(typ == q) for q in TYPES[1:]], k == 'G', who, team, goalie))
    return out


def secs(t):
    m, s = (t or '0:00').split(':')
    return int(m) * 60 + int(s)


COLS = ['pid', 'day', 'season', 'home', 'd', 'gp', 'sog', 'goals', 'points', 'toi_s', 'toi_l', 'pp_s', 'pp_l', 'pp3', 'r_sog_s', 'r_sog_l', 'r_att_l', 'r_xg_s', 'r_xg_l', 'r_g_l', 'r_pt_s', 'r_pt_l',
        'opp_sa', 'opp_xga', 'own_sf', 'own_xgf', 'goalie', 'b2b', 'obb', 'l10_2', 'l10_3', 'l10_4', 'l10_p', 'l10_xg', 'l10_g', 'xg_rank', 'sa_rank', 'gid']


def build(up=()):
    """the table; up = today's games as (game, {'shots': [], 'box': [...]}) with empty boxes: returns their rows, which teach the model nothing"""
    games = [g for g in load(path('games.json')) if os.path.exists(path('game', '%d.json' % g['id']))]
    raw = [load(path('game', '%d.json' % g['id'])) for g in games]
    tr = [r for g, d in zip(games, raw) if g['season'] == DEV[0] for r in shot_rows(d)]
    bx = glm(np.array([r[0] for r in tr], float), np.array([r[1] for r in tr], float), 'logit')
    np.save(path('xg.npy'), bx)
    print('xG fitted on %d shots, %d goals' % (len(tr), sum(r[1] for r in tr)))
    ice = {}
    for f in os.listdir(os.path.join(OUT, 'toi')):
        for gid, pid, name, team, toi, pp, sh in load(path('toi', f)):
            ice[(gid, pid)] = (toi / 60, pp / 60)
    names = {}
    for f in os.listdir(os.path.join(OUT, 'toi')):
        for r in load(path('toi', f)):
            names[str(r[1])] = r[2]
    json.dump(names, open(path('names.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    P, T, GK, lastday = {}, {}, {}, {}
    lg = np.array([30.0, 3.0])    # league shots and expected goals per team and game, moving
    pos = {0: np.array([7.3, 13.5, 0.75, 0.75, 1.9]), 1: np.array([4.2, 9.5, 0.2, 0.2, 1.0])}   # per 60 minutes: shots, attempts, xG, goals, points (forwards, defense)
    rows, live = [], []
    for g, d in list(zip(games, raw)) + list(up):
        day = datetime.date.fromisoformat(g['date']).toordinal()
        sh = shot_rows(d)
        p = sig(np.array([r[0] for r in sh], float) @ bx) if sh else []
        xg, tx, att = collections.Counter(), collections.Counter(), collections.Counter()
        for r, v in zip(sh, p):
            xg[r[2]] += v
            tx[r[3]] += v
        for s in d['shots']:
            if s[6]:
                att[s[6]] += 1
        sog = collections.Counter()
        for b in d['box']:
            if b[3] != 'G':
                sog[b[2]] += b[6]
        starter = {b[2]: b[0] for b in d['box'] if b[3] == 'G' and b[8]}
        tm = lambda t: T.setdefault(t, [np.array([30.0, 30, 3, 3]) * 10, 10.0])
        sa_order = sorted(T, key=lambda t: -T[t][0][1] / T[t][1])
        mates = collections.defaultdict(list)
        new = []
        for b in d['box']:
            if b[3] == 'G':
                continue
            pid, team = b[0], b[2]
            opp = g['away'] if team == g['home'] else g['home']
            st = P.get(pid)
            isd = int(b[3] == 'D')
            toi, pp = ice.get((g['id'], pid), (secs(b[7]) / 60, 0.0))
            if st and st['n'] >= 8:
                rate = lambda S, i, k: (S[1 + i] + k * pos[isd][i] / 60) / (S[0] + k)
                L, S = st['L'], st['S']
                h = st['h'][-10:]
                to, tt, gk = tm(opp), tm(team), GK.get(starter.get(opp), (0.0, 0.0))
                l10xg = sum(x[3] for x in h)
                mates[team].append((l10xg, len(new)))
                new.append([pid, day, int(g['season']), team == g['home'], isd, st['n'], b[6], b[4], b[4] + b[5],
                            st['t'][0] / st['t'][1], st['t'][2] / st['t'][3], st['p'][0] / st['t'][1], st['p'][1] / st['t'][3], np.mean([x[4] for x in st['h'][-3:]]),
                            rate(S, 0, 60), rate(L, 0, 120), rate(L, 1, 120), rate(S, 2, 90), rate(L, 2, 200), rate(L, 3, 900), rate(S, 4, 200), rate(L, 4, 400),
                            to[0][1] / to[1] / lg[0], to[0][3] / to[1] / lg[1], tt[0][0] / tt[1] / lg[0], tt[0][2] / tt[1] / lg[1],
                            gk[0] / (gk[1] + 40), lastday.get(team) == day - 1, lastday.get(opp) == day - 1,
                            np.mean([x[0] >= 2 for x in h]), np.mean([x[0] >= 3 for x in h]), np.mean([x[0] >= 4 for x in h]), np.mean([x[2] >= 1 for x in h]), l10xg, sum(x[1] for x in h),
                            99, sa_order.index(opp) + 1 if opp in sa_order else 99, g['id']])
        for m in mates.values():
            for k, (_, i) in enumerate(sorted(m, reverse=True), 1):
                new[i][COLS.index('xg_rank')] = k
        if g.get('up'):
            live += new
            continue
        rows += new
        # only now does tonight's game enter anybody's history
        for b in d['box']:
            if b[3] == 'G':
                continue
            pid = b[0]
            toi, pp = ice.get((g['id'], pid), (secs(b[7]) / 60, 0.0))
            if toi < 1:
                continue
            st = P.setdefault(pid, {'n': 0, 'L': np.zeros(6), 'S': np.zeros(6), 't': np.zeros(4), 'p': np.zeros(2), 'h': []})
            v = np.array([toi, b[6], att[pid], xg[pid], b[4], b[4] + b[5]], float)
            st['L'] = st['L'] * 0.5 ** (1 / 40) + v
            st['S'] = st['S'] * 0.5 ** (1 / 8) + v
            a, c = 0.5 ** (1 / 4), 0.5 ** (1 / 20)
            st['t'] = st['t'] * [a, a, c, c] + [toi, 1, toi, 1]
            st['p'] = st['p'] * [a, c] + [pp, pp]
            st['h'] = (st['h'] + [(b[6], b[4], b[4] + b[5], xg[pid], pp)])[-10:]
            st['n'] += 1
        for t, o in ((g['home'], g['away']), (g['away'], g['home'])):
            s = tm(t)
            q = 0.5 ** (1 / 25)
            s[0] = s[0] * q + np.array([sog[t], sog[o], tx[t], tx[o]], float)
            s[1] = s[1] * q + 1
            lg = lg * 0.998 + 0.002 * np.array([sog[t], tx[t]], float)
            lastday[t] = day
            # goals the starting goalie stopped beyond an average one, per expected goal
            if starter.get(t):
                a, n = GK.get(starter[t], (0.0, 0.0))
                ga = sum(1 for r in sh if r[3] == o and r[1])
                GK[starter[t]] = (a * 0.97 + tx[o] - ga, n * 0.97 + tx[o])
    A = np.array(rows, float)
    np.savez_compressed(path('table.npz'), A=A)
    print('player games', len(A))
    return np.array(live, float)


def table():
    A = np.load(path('table.npz'))['A']
    return A, {c: i for i, c in enumerate(COLS)}


def feats(A, c, what):
    l = lambda n: np.log(np.clip(A[:, c[n]], 1e-3, None))
    x = [np.ones(len(A)), l('toi_s'), l('toi_l'), A[:, c['pp_s']] / 3, A[:, c['pp_l']] / 3, A[:, c['home']], A[:, c['b2b']], A[:, c['obb']], A[:, c['d']]]
    if what == 'shots':
        x += [l('r_sog_s'), l('r_sog_l'), l('r_att_l'), l('opp_sa'), l('own_sf')]
    elif what == 'goals':
        x += [l('r_xg_s'), l('r_xg_l'), l('r_g_l'), l('r_att_l'), l('opp_xga'), l('own_xgf'), A[:, c['goalie']]]
    else:
        x += [l('r_pt_s'), l('r_pt_l'), l('r_xg_l'), l('opp_xga'), l('own_xgf'), A[:, c['goalie']]]
    return np.column_stack(x)


Y = {'shots': 'sog', 'goals': 'goals', 'points': 'points'}


def over(mu, k, r):
    """chance of k or more: negative binomial with size r (r = 0: Poisson)"""
    from scipy import stats
    return stats.nbinom.sf(k - 1, r, r / (r + mu)) if r else stats.poisson.sf(k - 1, mu)


def fit(A, c, rows, what):
    X, y = feats(A[rows], c, what), A[rows, c[Y[what]]]
    b = glm(X, y, 'poisson')
    r = 0
    if what == 'shots':
        mu = np.exp(X @ b)
        v = ((y - mu) ** 2 - mu).sum() / (mu ** 2).sum()
        r = 1 / v if v > 1e-3 else 0
    return b, r


# ---------- prices ----------
def dec(o):
    try:
        o = float(str(o).replace('EVEN', '100').replace('+', ''))
    except ValueError:
        return None
    return 1 + (o / 100 if o > 0 else 100 / -o) if abs(o) >= 100 else None


def prices():
    """priced overs matched to a player's game: (row key, what, need, opening odds, last odds, book, last update before puck drop?)"""
    A, c = table()
    names = json.load(open(path('names.json'), encoding='utf-8'))
    ath = load(path('athletes.json'))
    G = {(g['date'], g['home']): g for g in load(path('games.json'))}
    by = collections.defaultdict(list)
    for i, r in enumerate(A):
        by[int(r[c['gid']])].append(i)
    out, n = [], collections.Counter()
    for f in os.listdir(os.path.join(OUT, 'props')):
        e = load(path('props', f))
        g = G.get((e['date'], TEAM.get(e['home'])))
        if not g or g['away'] != TEAM.get(e['away']):
            n['game not matched'] += bool(e['props'])
            continue
        who = {}
        for i in by[g['id']]:
            who.setdefault(fold(names.get(str(int(A[i, 0])), '')), []).append(i)
        # nicknames: the same last name and first letter, when only one player in the game fits
        short = collections.defaultdict(list)
        for k, v in who.items():
            if k:
                short[(k.split()[-1], k[0])] += v
        for prov, aid, what, kind, side, line, last, oline, opn, upd in e['props']:
            if kind == 'ou' and side != 'over':
                n['under or side unknown'] += 1
                continue
            nm = fold(ath.get(aid, ''))
            m = who.get(nm) or (short.get((nm.split()[-1], nm[0])) if nm else None) or []
            if len(m) != 1:
                n['player not matched or new'] += 1
                continue
            # the opening price belongs to the opening line; a moved line has no usable opening price
            L = 1 if kind == 'any' else line
            O = 1 if kind == 'any' else oline
            if L is None and O is None:
                continue
            need = lambda z: None if z is None or (kind == 'ou' and float(z) % 1 == 0) else int(np.ceil(float(z)))   # 2+ is written 2.0 on a milestone, 1.5 on an over; whole-number overs can push, so they're out
            pre = bool(upd) and upd < g['start']
            out.append((m[0], what, need(O), dec(opn), need(L), dec(last), prov, pre))
            n['used %d' % prov] += 1
    return A, c, out, n


def check():
    A, c = table()
    games = {g['id']: g for g in load(path('games.json'))}
    rng = np.random.default_rng(1)
    ids = [int(x[:-5]) for x in os.listdir(os.path.join(OUT, 'game'))]
    print('games downloaded %d of %d' % (len(ids), len(games)))
    bad = tot = 0
    for i in rng.choice(ids, 50, replace=False):
        d = load(path('game', '%d.json' % i))
        n = collections.Counter(s[6] for s in d['shots'] if s[2] in 'SG')
        for b in d['box']:
            if b[3] != 'G':
                tot += 1
                bad += n[b[0]] != b[6]
    print('50 random games: shots from play-by-play match the box score for %d of %d players' % (tot - bad, tot))
    bx = np.load(path('xg.npy'))
    for s in sorted({g['season'] for g in games.values()}):
        r = [q for i in ids if games[i]['season'] == s for q in shot_rows(load(path('game', '%d.json' % i)))]
        p, y = sig(np.array([q[0] for q in r], float) @ bx), np.array([q[1] for q in r], float)
        o = np.argsort(p)
        t = np.array_split(o, 5)
        print(s, 'xG %.0f, real goals %.0f' % (p.sum(), y.sum()), '| by fifth, predicted / real %:', ' '.join('%.1f/%.1f' % (100 * p[k].mean(), 100 * y[k].mean()) for k in t))
    A, c, pr, n = prices()
    print(dict(n))
    for prov in (58, 100):
        for what in ('shots', 'points', 'goals'):
            for nm, a, b in (('open', 2, 3), ('last', 4, 5)):
                v = [(A[x[0], c[Y[what]]] >= x[a], 1 / x[b], x[7]) for x in pr if x[6] == prov and x[1] == what and x[a] and x[b]]
                if v:
                    z = np.array(v, float)
                    print(prov, what, nm, len(z), 'price says %.1f%%, hit %.1f%%, return %.1f%% | updated before puck drop: %.0f%%' % (100 * z[:, 1].mean(), 100 * z[:, 0].mean(), 100 * (z[:, 0] / z[:, 1] - 1).mean(), 100 * z[:, 2].mean()))



# ---------- the test ----------
SIDE = sys.argv[2] if len(sys.argv) > 2 else 'open'   # which price a bet is made at; see check


def offers(use=None):
    """one row per player, bet and book: best price on offer. Columns: row, kind (0 shots 1 goals 2 points), need, price, book"""
    A, c, pr, _ = prices()
    best = {}
    for i, what, on, op, ln, lp, prov, pre in pr:
        k, o = (on, op) if (use or SIDE) == 'open' else (ln, lp)
        # Dec 13, found on the development season: when ESPN's opening and last line differ, the opening price doesn't belong to the
        # opening line (1.5 points at a 0.5 price), which looks like an easy win. Only bets whose line never changed are used.
        if not k or not o or k > 5 or on != ln:
            continue
        q = (i, ('shots', 'goals', 'points').index(what), k, prov)
        best[q] = max(best.get(q, 0), o)
    return A, c, np.array([(q[0], q[1], q[2], o, q[3]) for q, o in sorted(best.items())], float)


def model_p(A, c, train, B):
    """the model's own chance for every offer, fitted on the training rows only"""
    out = np.zeros(len(B))
    for j, what in enumerate(('shots', 'goals', 'points')):
        b, r = fit(A, c, train, what)
        m = B[:, 1] == j
        mu = np.exp(feats(A[B[m, 0].astype(int)], c, what) @ b)
        out[m] = over(mu, B[m, 2], r)
    return np.clip(out, 1e-4, 1 - 1e-4)


def blend_X(B, p, full=True):
    q = logit(1 / B[:, 3])
    x = [np.ones(len(B)), q, (B[:, 4] == 100).astype(float)] + [(B[:, 1] == j).astype(float) for j in (1, 2)]
    return np.column_stack(x + ([(logit(p) - q) * (B[:, 1] == j) for j in (0, 1, 2)] if full else []))


def score(B, hit, day, pick, label, rng):
    v = np.where(hit, B[:, 3], 0)[pick] - 1
    n = len(v)
    if n < 30:
        print('  %-42s %5d bets: too few' % (label, n))
        return
    d = day[pick]
    u = np.unique(d)
    sm, ct = np.array([v[d == x].sum() for x in u]), np.array([(d == x).sum() for x in u])
    z = rng.integers(0, len(u), (4000, len(u)))
    bs = np.sort(sm[z].sum(1) / ct[z].sum(1))
    print('  %-42s %5d bets, hit %.1f%% (price needed %.1f%%), return %+.1f%%, 95%% range %+.1f%% to %+.1f%%'
          % (label, n, 100 * hit[pick].mean(), 100 * (1 / B[pick, 3]).mean(), 100 * v.mean(), 100 * bs[100], 100 * bs[3900]))


def ll(p, y):
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def rules(A, c, B):
    R, g = B[:, 0].astype(int), lambda n: A[B[:, 0].astype(int), c[n]]
    l10 = np.select([B[:, 2] == 2, B[:, 2] == 3, B[:, 2] == 4], [g('l10_2'), g('l10_3'), g('l10_4')], 0)
    return {'H1 high xG, few goals, +130 or longer': (B[:, 1] == 1) & (B[:, 2] == 1) & (g('xg_rank') <= 3) & (g('l10_g') < g('l10_xg')) & (B[:, 3] >= 2.3),
            'H2 shots against a soft defense': (B[:, 1] == 0) & (g('sa_rank') <= 8) & (l10 >= 0.6),
            'H3 power-play promotion, 1+ point': (B[:, 1] == 2) & (B[:, 2] == 1) & (g('pp3') - g('pp_l') >= 1) & (B[:, 3] >= 1.5)}


def outcome(A, c, B, shuffle=None):
    R = B[:, 0].astype(int)
    val = np.choose(B[:, 1].astype(int), [A[R, c['sog']], A[R, c['goals']], A[R, c['points']]])
    hit = val >= B[:, 2]
    if shuffle is not None:   # keep every price and its group, but hand the results around inside groups with nearly the same price
        key = B[:, 1] * 1e6 + np.round(logit(1 / B[:, 3]) * 10) * 10 + (B[:, 4] == 100)
        hit = hit.copy()
        for k in np.unique(key):
            m = np.flatnonzero(key == k)
            hit[m] = hit[shuffle.permutation(m)]
    return hit


def dev():
    A, c, B = offers()
    sea = A[:, c['season']]
    R = B[:, 0].astype(int)
    m = sea[R] == int(DEV[1])
    B = B[m]
    hit, day = outcome(A, c, B), A[B[:, 0].astype(int), c['day']]
    p = model_p(A, c, sea == int(DEV[0]), B)
    print('development: model learned on 2023-24, prices from 2024-25: %d offers' % len(B))
    show(A, c, B, p, hit)
    rng = np.random.default_rng(3)
    for k, v in rules(A, c, B).items():
        score(B, hit, day, v, k + ' (dev)', rng)


def show(A, c, B, p, hit):
    """is the model any good by itself, and does it add anything to the price?"""
    X0, X1 = blend_X(B, p, False), blend_X(B, p)
    day = A[B[:, 0].astype(int), c['day']]
    half = day < np.median(day)
    for a, b in ((half, ~half), (~half, half)):
        f0, f1 = glm(X0[a], hit[a].astype(float), 'logit'), glm(X1[a], hit[a].astype(float), 'logit')
        p0, p1 = sig(X0[b] @ f0), sig(X1[b] @ f1)
        for j, w in enumerate(('shots', 'goals', 'points')):
            q = B[b, 1] == j
            if q.sum() < 100:
                continue
            g = ll(p0[q], hit[b][q]) - ll(p1[q], hit[b][q])
            u = np.unique(day[b][q])
            s = np.array([g[day[b][q] == x].sum() for x in u])
            print('  %-7s %6d offers | log loss: model alone %.4f, price %.4f, blend %.4f, gain %.5f (%.1f standard errors), model weight %.2f'
                  % (w, q.sum(), ll(p[b][q], hit[b][q]).mean(), ll(p0[q], hit[b][q]).mean(), ll(p1[q], hit[b][q]).mean(), g.mean(), s.sum() / (np.sqrt(len(s)) * s.std() + 1e-9), f1[5 + j]))


def walk(A, c, B, hit):
    """blended chance for every test offer, each week using only earlier games. nan = no bet yet (fewer than 2,000 earlier prices from that book)"""
    R = B[:, 0].astype(int)
    sea, day = A[:, c['season']], A[R, c['day']]
    p = np.full(len(B), np.nan)
    # the model's own chance: refitted once a season on all earlier seasons
    for s in np.unique(sea[R]):
        if s > int(DEV[0]):
            m = sea[R] == s
            p[m] = model_p(A, c, sea < s, B[m])
    ok = ~np.isnan(p)
    out = np.full(len(B), np.nan)
    X = blend_X(B, np.where(ok, p, 0.5))
    test = ok & (sea[R] > int(DEV[1]))
    for w in np.unique(day[test] // 7):
        m = test & (day // 7 == w)
        old = ok & (day < w * 7)
        f = glm(X[old], hit[old].astype(float), 'logit', 5.0)
        for bk in (58, 100):
            if (old & (B[:, 4] == bk)).sum() >= 2000:
                q = m & (B[:, 4] == bk)
                out[q] = sig(X[q] @ f)
    return p, out


def test(shuffle=False):
    rng = np.random.default_rng(11)
    A, c, B = offers()
    hit = outcome(A, c, B, rng if shuffle else None)
    R = B[:, 0].astype(int)
    sea, day = A[R, c['season']], A[R, c['day']]
    p, q = walk(A, c, B, hit)
    print('PLACEBO: results shuffled' if shuffle else 'TEST, prices used: ' + SIDE)
    for s, nm in ((20252026, '2025-26 (ESPN BET)'), (20262027, '2026-27 so far (DraftKings)'), (None, 'both test seasons')):
        t = (sea == s) if s else (sea > int(DEV[1]))
        print(nm, '%d offers, %d nights' % (t.sum(), len(np.unique(day[t]))))
        if t.sum() < 100:
            continue
        score(B, hit, day, t, 'every offer (what the book keeps)', rng)
        for k, v in rules(A, c, B).items():
            score(B, hit, day, t & v, k, rng)
        bet = t & ~np.isnan(q) & (np.nan_to_num(q) * B[:, 3] - 1 >= 0.03)
        score(B, hit, day, bet, 'H4 model blended with the price, all', rng)
        for j, w in enumerate(('shots', 'goals', 'points')):
            score(B, hit, day, bet & (B[:, 1] == j), 'H4 ' + w, rng)
    t = (sea > int(DEV[1])) & ~np.isnan(q)
    print('does the model add to the price? (test seasons)')
    show(A, c, B[t], p[t], hit[t])


if __name__ == '__main__':
    {'build': build, 'check': check, 'dev': dev, 'test': test, 'placebo': lambda: test(True)}[sys.argv[1]]()
