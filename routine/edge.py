#!/usr/bin/env python3
"""Rox Locks "Edge Finder": an equation-driven model for NFL / NBA / NHL moneylines, spreads and totals,
with quarter-Kelly stakes on its own $1,000 paper bankroll (Keith, Dec 11 2026). Paper betting only.

  python3 routine/edge.py backtest            walk-forward test on data/edge_games.json -> data/edge_study.json
  python3 routine/edge.py bet [--dry]         today's bets (games not started) -> data/edge.json
  python3 routine/edge.py grade [--dry]       settle pending bets from ESPN finals -> data/edge.json
  python3 routine/edge.py auto                watch mode (Keith, Dec 11): run from the Rox Locks Computer routine.
                                              Mondays (once): refresh history + lineups, re-run the backtest.
                                              Every run: grade. Bets only if a market has passed the backtest AND it
                                              is the pre-game run (Mon-Fri 5 PM+, Sat 11 AM+, Sun 12 PM+ ET).

Run from the repo root. Refresh history first with `python3 routine/edge_data.py --days 3`.
Standard library only. Uses $ODDS_API_KEY (SharpAPI, FanDuel + DraftKings) when set, only as a header; never prints it.

The math, per game and market:
  market p  = no-vig chance from the books' two prices (FanDuel/DraftKings average)
  ratings p = this script's own model from this season's results only
                NBA/NFL: ridge ratings of point margin + points scored/allowed, Normal(margin), Normal(total)
                NHL: Poisson goals (attack/defence + home ice), regulation score grid, OT/shootout handled
  fair p    = market p + k * (ratings p - market p)     k fitted per sport and market in the backtest
              (k = 0 means the model adds nothing over the market for that sport, and it then never bets there)
  edge      = fair p * decimal odds - 1;  bet when edge >= 3% and ratings p is within 12 points of market p
  stake     = 1/4 Kelly: 0.25 * (b*p - q)/b * bankroll, at most 2% of bankroll per bet and 8% per day, $5 minimum
"""
import datetime
import json
import math
import os
import sys
import time
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GAMES = os.path.join(ROOT, 'data', 'edge_games.json')
STUDY = os.path.join(ROOT, 'data', 'edge_study.json')
OUT = os.path.join(ROOT, 'data', 'edge.json')
ET = ZoneInfo('America/New_York')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
LG = {'nfl': ('football', 'nfl'), 'nba': ('basketball', 'nba'), 'nhl': ('hockey', 'nhl')}
SPNAME = {'nfl': 'NFL', 'nba': 'NBA', 'nhl': 'NHL'}

BANKROLL0 = 1000.0
MIN_EDGE, MAX_GAP = 0.03, 0.12
KELLY, MAX_BET, MAX_DAY, MIN_STAKE = 0.25, 0.02, 0.08, 5
MIN_GAMES = {'nfl': 48, 'nba': 120, 'nhl': 150}     # league games played before the ratings are trusted
HALF_LIFE = {'nfl': 70.0, 'nba': 45.0, 'nhl': 60.0}  # days: older games count less
RIDGE = {'nfl': 2.0, 'nba': 4.0, 'nhl': 6.0}         # pulls team ratings toward average
KGRID = [i / 20 for i in range(0, 13)]               # k from 0 to 0.6
ROLL_DAYS = 35
NHL_OT_HOME = 0.52


# ---------------------------------------------------------------- odds helpers
def dec(a):
    a = float(a)
    return 1 + (a / 100 if a > 0 else 100 / -a)


def imp(a):
    return 1 / dec(a)


def novig(a, b):
    pa, pb = imp(a), imp(b)
    return pa / (pa + pb)


def to_am(p):
    p = min(max(p, 0.01), 0.99)
    return round(-100 * p / (1 - p)) if p >= 0.5 else round(100 * (1 - p) / p)


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def clip(p, lo=0.02, hi=0.98):
    return min(hi, max(lo, p))


# ---------------------------------------------------------------- ratings
def weights(games, asof, hl):
    out = []
    for g in games:
        age = (asof - datetime.date.fromisoformat(g['date'])).days
        out.append(0.5 ** (age / hl))
    return out


def fit_linear(sp, games, asof):
    """NBA/NFL. Margin: m = h + r[home] - r[away]. Points: pts = mu +/- h/2 + o[team] + d[opp]. Ridge, recency-weighted."""
    w = weights(games, asof, HALF_LIFE[sp])
    lam = RIDGE[sp]
    teams = sorted({g['home'] for g in games} | {g['away'] for g in games})
    r = {t: 0.0 for t in teams}
    o = {t: 0.0 for t in teams}
    d = {t: 0.0 for t in teams}
    h, hp = 2.0, 1.0
    mu = sum(wi * (g['hs'] + g['as']) for g, wi in zip(games, w)) / (2 * sum(w))
    for _ in range(30):
        num = den = 0.0
        for g, wi in zip(games, w):
            if not g.get('neutral'):
                num += wi * ((g['hs'] - g['as']) - r[g['home']] + r[g['away']])
                den += wi
        h = num / den if den else 0.0
        acc = {t: [0.0, lam] for t in teams}
        for g, wi in zip(games, w):
            hh = 0 if g.get('neutral') else h
            m = g['hs'] - g['as']
            acc[g['home']][0] += wi * (m - hh + r[g['away']])
            acc[g['home']][1] += wi
            acc[g['away']][0] += wi * (-(m - hh) + r[g['home']])
            acc[g['away']][1] += wi
        r = {t: acc[t][0] / acc[t][1] for t in teams}
        c = sum(r.values()) / len(r)
        r = {t: v - c for t, v in r.items()}
        # points
        num = den = 0.0
        for g, wi in zip(games, w):
            if not g.get('neutral'):
                num += wi * ((g['hs'] - mu - o[g['home']] - d[g['away']]) - (g['as'] - mu - o[g['away']] - d[g['home']]))
                den += 2 * wi
        hp = num / den if den else 0.0
        ao = {t: [0.0, lam] for t in teams}
        ad = {t: [0.0, lam] for t in teams}
        for g, wi in zip(games, w):
            hb = 0 if g.get('neutral') else hp
            ao[g['home']][0] += wi * (g['hs'] - mu - hb - d[g['away']]); ao[g['home']][1] += wi
            ao[g['away']][0] += wi * (g['as'] - mu + hb - d[g['home']]); ao[g['away']][1] += wi
        o = {t: ao[t][0] / ao[t][1] for t in teams}
        for g, wi in zip(games, w):
            hb = 0 if g.get('neutral') else hp
            ad[g['away']][0] += wi * (g['hs'] - mu - hb - o[g['home']]); ad[g['away']][1] += wi
            ad[g['home']][0] += wi * (g['as'] - mu + hb - o[g['away']]); ad[g['home']][1] += wi
        d = {t: ad[t][0] / ad[t][1] for t in teams}
    return {'kind': 'linear', 'h': h, 'r': r, 'o': o, 'd': d, 'mu': mu, 'hp': hp}


def nhl_reg(g):
    """regulation goals (an OT or shootout winner's extra goal removed)"""
    hs, as_ = g['hs'], g['as']
    if g.get('per', 3) > 3 and abs(hs - as_) == 1:
        if hs > as_:
            hs -= 1
        else:
            as_ -= 1
    return hs, as_


def fit_poisson(sp, games, asof):
    """NHL. log(goals) = mu + att[team] + dfn[opp] (+ hb at home); fitted on regulation goals with ridge-like shrinkage."""
    w = weights(games, asof, HALF_LIFE[sp])
    lam = RIDGE[sp]
    teams = sorted({g['home'] for g in games} | {g['away'] for g in games})
    att = {t: 0.0 for t in teams}
    dfn = {t: 0.0 for t in teams}
    reg = [nhl_reg(g) for g in games]
    tot = sum(wi * (a + b) for (a, b), wi in zip(reg, w))
    mu = math.log(tot / (2 * sum(w)))
    hb = 0.05
    for _ in range(40):
        # home bump
        gh = eh = ga = ea = 0.0
        for g, (a, b), wi in zip(games, reg, w):
            gh += wi * a; eh += wi * math.exp(mu + att[g['home']] + dfn[g['away']])
            ga += wi * b; ea += wi * math.exp(mu + att[g['away']] + dfn[g['home']])
        hb = 0.5 * (math.log(gh / eh) - math.log(ga / ea))
        mu += 0.5 * (math.log(gh / eh) + math.log(ga / ea))
        # attack
        fa = {t: [lam, lam] for t in teams}   # [goals + prior, expected + prior]
        for g, (a, b), wi in zip(games, reg, w):
            fa[g['home']][0] += wi * a; fa[g['home']][1] += wi * math.exp(mu + hb + att[g['home']] + dfn[g['away']] - att[g['home']])
            fa[g['away']][0] += wi * b; fa[g['away']][1] += wi * math.exp(mu - hb + att[g['away']] + dfn[g['home']] - att[g['away']])
        att = {t: math.log(fa[t][0] / fa[t][1]) for t in teams}
        fd = {t: [lam, lam] for t in teams}
        for g, (a, b), wi in zip(games, reg, w):
            fd[g['away']][0] += wi * a; fd[g['away']][1] += wi * math.exp(mu + hb + att[g['home']])
            fd[g['home']][0] += wi * b; fd[g['home']][1] += wi * math.exp(mu - hb + att[g['away']])
        dfn = {t: math.log(fd[t][0] / fd[t][1]) for t in teams}
    return {'kind': 'poisson', 'mu': mu, 'hb': hb, 'att': att, 'dfn': dfn}


def fit(sp, games, asof):
    return fit_poisson(sp, games, asof) if sp == 'nhl' else fit_linear(sp, games, asof)


# ---------------------------------------------------------------- lineup + rest inputs (Dec 11 v2)
# All of these are known before the game starts (injury reports, confirmed goalies, the starting QB).
LG_SV, SV_PRIOR_SHOTS = 0.900, 600          # NHL: a goalie's save % is pulled toward .900 as if he'd faced 600 more shots
NFL_YPA, YPA_PRIOR = 6.3, 120                # NFL: a QB's net yards/attempt pulled toward league 6.3 over 120 attempts


def team_hist(games):
    """team -> [(date, game, side)] in date order (finished games only)"""
    th = {}
    for g in games:
        th.setdefault(g['home'], []).append((g['date'], g, 'home'))
        th.setdefault(g['away'], []).append((g['date'], g, 'away'))
    return th


def rest_days(th, team, date):
    prev = [d for d, g, s in th.get(team, []) if d < date]
    if not prev:
        return 7
    return (datetime.date.fromisoformat(date) - datetime.date.fromisoformat(prev[-1])).days


def nba_missing(th, team, date, played_ids):
    """value of this team's regular players (15+ min in recent games) who aren't playing: pts + 1.2 reb + 1.5 ast per game"""
    recent = [(g, s) for d, g, s in th.get(team, []) if d < date and g.get('lu')][-12:]
    if len(recent) < 4:
        return 0.0
    agg = {}
    for g, s in recent:
        for pid, m, pts, reb, ast in g['lu'][s]['p']:
            a = agg.setdefault(pid, [0, 0.0, 0.0])
            a[0] += 1
            a[1] += m
            a[2] += pts + 1.2 * reb + 1.5 * ast
    miss = 0.0
    for pid, (n, m, v) in agg.items():
        if n >= max(3, len(recent) // 3) and m / n >= 15 and pid not in played_ids:
            miss += v / n
    return miss


def nhl_goalie_table(games):
    """goalie id -> [(date, shots, goals)]"""
    t = {}
    for g in games:
        for s in ('home', 'away'):
            for gid_, name, sa, ga, m in (g.get('lu') or {}).get(s, {}).get('g', []):
                t.setdefault(gid_, []).append((g['date'], sa, ga))
    return t


def goalie_sv(tbl, gid_, date):
    sa = sum(x[1] for x in tbl.get(gid_, []) if x[0] < date)
    ga = sum(x[2] for x in tbl.get(gid_, []) if x[0] < date)
    return (sa - ga + LG_SV * SV_PRIOR_SHOTS) / (sa + SV_PRIOR_SHOTS)


def team_sv(th, team, date, tbl):
    """the save % this team usually gets in net (shot-weighted over its earlier games)"""
    sa = ga = 0.0
    for d, g, s in th.get(team, []):
        if d < date and g.get('lu'):
            for gid_, name, a, b, m in g['lu'][s]['g']:
                sa += a
                ga += b
    return (sa - ga + LG_SV * SV_PRIOR_SHOTS) / (sa + SV_PRIOR_SHOTS)


def qb_table(games):
    t = {}
    for g in games:
        for s in ('home', 'away'):
            q = (g.get('lu') or {}).get(s, {}).get('qb')
            if q:
                t.setdefault(q[0], []).append((g['date'], q[2], q[3], q[6], q[4], q[5]))
    return t


def qb_ypa(tbl, qid, date):
    rows = [x for x in tbl.get(qid, []) if x[0] < date]
    att = sum(x[1] + x[3] for x in rows)
    ny = sum(x[2] - 7 * x[3] + 20 * x[4] - 45 * x[5] for x in rows)   # net yards with sacks, TD and INT weighted (ANY/A style)
    return (ny + NFL_YPA * YPA_PRIOR) / (att + YPA_PRIOR), att


def team_main_qb(th, team, date):
    cnt = {}
    for d, g, s in th.get(team, []):
        if d < date and g.get('lu') and g['lu'][s].get('qb'):
            q = g['lu'][s]['qb']
            cnt[q[0]] = cnt.get(q[0], 0) + q[2]
    return max(cnt, key=cnt.get) if cnt else None


class Ctx:
    """per-sport lookups built once from the finished games"""

    def __init__(self, sp, games):
        self.sp, self.th = sp, team_hist(games)
        self.gt = nhl_goalie_table(games) if sp == 'nhl' else None
        self.qt = qb_table(games) if sp == 'nfl' else None


def features(ctx, home, away, date, lu):
    """x = margin inputs (home minus away), z = total inputs; lu = this game's lineup {home:..., away:...} or None"""
    sp = ctx.sp
    rh, ra = rest_days(ctx.th, home, date), rest_days(ctx.th, away, date)
    b2b = lambda r: 1.0 if r <= 1 else 0.0
    if sp == 'nba':
        mh = nba_missing(ctx.th, home, date, {p[0] for p in lu['home']['p']}) if lu else 0.0
        ma = nba_missing(ctx.th, away, date, {p[0] for p in lu['away']['p']}) if lu else 0.0
        return [b2b(rh) - b2b(ra), (mh - ma) / 10], [b2b(rh) + b2b(ra), (mh + ma) / 10]
    if sp == 'nhl':
        def gs(side, team):
            if not lu or not lu[side]['g']:
                return 0.0
            return (goalie_sv(ctx.gt, lu[side]['g'][0][0], date) - team_sv(ctx.th, team, date, ctx.gt)) * 30
        gh, ga = gs('home', home), gs('away', away)
        return [b2b(rh) - b2b(ra), gh - ga], [b2b(rh) + b2b(ra), gh + ga]
    # nfl
    def qb(side, team):
        if not lu or not lu[side].get('qb'):
            return 0.0, 0.0
        q = lu[side]['qb'][0]
        main = team_main_qb(ctx.th, team, date)
        ypa, att = qb_ypa(ctx.qt, q, date)
        mypa = qb_ypa(ctx.qt, main, date)[0] if main else ypa
        return (1.0 if main and q != main else 0.0), ypa - mypa
    bh, dh = qb('home', home)
    ba, da = qb('away', away)
    short = lambda r: 1.0 if r < 6 else -1.0 if r >= 13 else 0.0
    return [short(rh) - short(ra), dh - da, bh - ba], [dh + da]


def ridge(X, y, lam=5.0):
    """small ridge regression without numpy (no intercept): solves (X'X + lam I) b = X'y"""
    n = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) + (lam if i == j else 0) for j in range(n)] for i in range(n)]
    v = [sum(r[i] * t for r, t in zip(X, y)) for i in range(n)]
    for i in range(n):   # Gauss-Jordan
        piv = A[i][i] or 1e-9
        for j in range(n):
            A[i][j] /= piv
        v[i] /= piv
        for k in range(n):
            if k != i:
                f = A[k][i]
                for j in range(n):
                    A[k][j] -= f * A[i][j]
                v[k] -= f * v[i]
    return v


def pois(lmb, n=13):
    out, p = [], math.exp(-lmb)
    for k in range(n):
        out.append(p)
        p *= lmb / (k + 1)
    return out


class Pred:
    """model chances for one game; all from the home side's point of view unless noted"""

    def __init__(self, sp, R, home, away, neutral=False, sig=None, adj=(0.0, 0.0)):
        self.sp, self.ok = sp, home in R.get('r', R.get('att', {})) and away in R.get('r', R.get('att', {}))
        if not self.ok:
            return
        if R['kind'] == 'linear':
            hh = 0 if neutral else R['h']
            hp = 0 if neutral else R['hp']
            self.mm = hh + R['r'][home] - R['r'][away] + adj[0]
            self.tt = 2 * R['mu'] + R['o'][home] + R['d'][away] + R['o'][away] + R['d'][home] + adj[1]
            self.sm, self.st = sig
        else:
            hb = 0 if neutral else R['hb']
            lh = math.exp(R['mu'] + hb + R['att'][home] + R['dfn'][away])
            la = math.exp(R['mu'] - hb + R['att'][away] + R['dfn'][home])
            lh, la = max(0.4, lh + (adj[1] + adj[0]) / 2), max(0.4, la + (adj[1] - adj[0]) / 2)
            ph, pa = pois(lh), pois(la)
            self.grid = [(i, j, ph[i] * pa[j]) for i in range(len(ph)) for j in range(len(pa))]
            s = sum(x[2] for x in self.grid)
            self.grid = [(i, j, p / s) for i, j, p in self.grid]
            self.mm, self.tt = lh - la, lh + la

    # final-score outcomes as (home margin, total, prob) for NHL; Normal for NBA/NFL
    def _nhl_finals(self):
        for i, j, p in self.grid:
            if i != j:
                yield i - j, i + j, p
            else:
                yield 1, i + j + 1, p * NHL_OT_HOME
                yield -1, i + j + 1, p * (1 - NHL_OT_HOME)

    def ml_home(self):
        if self.sp == 'nhl':
            return sum(p for m, t, p in self._nhl_finals() if m > 0)
        return phi(self.mm / self.sm)   # ties (NFL) are rare: ignored

    def cover_home(self, sph):
        """chance home covers its spread sph (e.g. -3.5), with pushes taken out: (win, push)"""
        if self.sp == 'nhl':
            win = sum(p for m, t, p in self._nhl_finals() if m + sph > 0)
            push = sum(p for m, t, p in self._nhl_finals() if m + sph == 0)
            return win, push
        x = -sph
        if float(x).is_integer():
            push = phi((x + 0.5 - self.mm) / self.sm) - phi((x - 0.5 - self.mm) / self.sm)
            return 1 - phi((x + 0.5 - self.mm) / self.sm), push
        return 1 - phi((x - self.mm) / self.sm), 0.0

    def over(self, line):
        if self.sp == 'nhl':
            win = sum(p for m, t, p in self._nhl_finals() if t > line)
            push = sum(p for m, t, p in self._nhl_finals() if t == line)
            return win, push
        if float(line).is_integer():
            push = phi((line + 0.5 - self.tt) / self.st) - phi((line - 0.5 - self.tt) / self.st)
            return 1 - phi((line + 0.5 - self.tt) / self.st), push
        return 1 - phi((line - self.tt) / self.st), 0.0


def no_push(win, push):
    """chance of winning given it isn't a push (what the price pays against)"""
    return win / (1 - push) if push < 1 else 0.5


# ---------------------------------------------------------------- markets for one game
def options(P, L):
    """every side we could bet from line block L: (market, side, label bits, price, market p, model p)"""
    out = []
    if L.get('mlh') and L.get('mla'):
        pm = novig(L['mlh'], L['mla'])
        pr = P.ml_home()
        out.append(('ml', 'home', None, L['mlh'], pm, pr))
        out.append(('ml', 'away', None, L['mla'], 1 - pm, 1 - pr))
    if L.get('sph') is not None and L.get('spho') and L.get('spao'):
        pm = novig(L['spho'], L['spao'])
        w, pu = P.cover_home(L['sph'])
        pr = no_push(w, pu)
        out.append(('spread', 'home', L['sph'], L['spho'], pm, pr))
        out.append(('spread', 'away', -L['sph'], L['spao'], 1 - pm, 1 - pr))
    if L.get('tot') and L.get('ov') and L.get('un'):
        pm = novig(L['ov'], L['un'])
        w, pu = P.over(L['tot'])
        pr = no_push(w, pu)
        out.append(('total', 'over', L['tot'], L['ov'], pm, pr))
        out.append(('total', 'under', L['tot'], L['un'], 1 - pm, 1 - pr))
    return out


def settle(g, mk, side, line):
    """'win' | 'loss' | 'push' for a finished game"""
    m, t = g['hs'] - g['as'], g['hs'] + g['as']
    if mk == 'ml':
        if m == 0:
            return 'push'
        return 'win' if (m > 0) == (side == 'home') else 'loss'
    if mk == 'spread':
        v = (m if side == 'home' else -m) + line
    else:
        v = (t - line) if side == 'over' else (line - t)
    return 'win' if v > 0 else 'loss' if v < 0 else 'push'


def kelly(p, a):
    b = dec(a) - 1
    return max(0.0, (b * p - (1 - p)) / b)


# ---------------------------------------------------------------- backtest
def sigmas(sp, rows):
    """residual spread of margin and total (out of sample) from rows [(pred margin, actual margin, pred total, actual total)]"""
    dflt = {'nba': (12.5, 18.5), 'nfl': (13.5, 10.5), 'nhl': (2.4, 2.3)}[sp]
    if len(rows) < 60:
        return dflt
    sm = math.sqrt(sum((a - b) ** 2 for a, b, _, _ in rows) / len(rows))
    st = math.sqrt(sum((c - d) ** 2 for _, _, c, d in rows) / len(rows))
    return sm, st


USE_LINEUPS = True
LIVE_LINEUPS = False   # bet() reads no lineups for today's games yet
ADJ_MIN = 60     # finished games with inputs before the lineup/rest weights are used


def fit_adj(fh):
    """walk-forward weights for the margin and total inputs, from earlier games' misses (ratings only)"""
    if len(fh) < ADJ_MIN:
        return None, None
    bm = ridge([r[0] for r in fh], [r[1] for r in fh])
    bt = ridge([r[2] for r in fh], [r[3] for r in fh])
    return bm, bt


def backtest():
    db = json.load(open(GAMES, encoding='utf-8'))
    study = {'built': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'sports': {}}
    for sp in ('nfl', 'nba', 'nhl'):
        games = [g for g in db.get(sp, []) if g.get('open') and g.get('close')]
        dates = sorted({g['date'] for g in games})
        recs, resid, fh = [], [], []
        ctx = Ctx(sp, games)
        for ds in dates:
            asof = datetime.date.fromisoformat(ds)
            prior = [g for g in games if g['date'] < ds]
            if len(prior) < MIN_GAMES[sp]:
                continue
            R = fit(sp, prior, asof)
            sig = sigmas(sp, resid)
            bm, bt = fit_adj(fh)
            for g in (x for x in games if x['date'] == ds):
                P0 = Pred(sp, R, g['home'], g['away'], g.get('neutral'), sig)
                if not P0.ok:
                    continue
                x, z = features(ctx, g['home'], g['away'], ds, g.get('lu'))
                adj = (sum(a * b for a, b in zip(bm, x)) if bm else 0.0, sum(a * b for a, b in zip(bt, z)) if bt else 0.0)
                P = Pred(sp, R, g['home'], g['away'], g.get('neutral'), sig, adj) if USE_LINEUPS else P0
                fh.append((x, (g['hs'] - g['as']) - P0.mm, z, (g['hs'] + g['as']) - P0.tt))
                for when in ('open', 'close'):
                    for mk, side, line, price, pm, pr in options(P, g[when]):
                        res = settle(g, mk, side, line)
                        recs.append({'d': ds, 'gid': g['id'], 'when': when, 'mk': mk, 'side': side, 'line': line,
                                     'price': price, 'pm': pm, 'pr': pr, 'res': res})
                resid.append((P.mm, g['hs'] - g['as'], P.tt, g['hs'] + g['as']))
        study['sports'][sp] = evaluate(sp, recs, resid, len(games))
        print(sp, json.dumps(study['sports'][sp]['summary']))
    json.dump(study, open(STUDY, 'w', encoding='utf-8'), indent=1)
    print('wrote', os.path.relpath(STUDY, ROOT))


def ll(p, y):
    p = clip(p, 0.01, 0.99)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def evaluate(sp, recs, resid, n_games):
    """fit k on the first half (by date), test everything on the second half; ROI betting at open and at close"""
    out = {'games': n_games, 'markets': {}, 'summary': {}}
    dates = sorted({r['d'] for r in recs})
    if not dates:
        out['summary'] = {'note': 'not enough games yet'}
        return out
    cut = dates[len(dates) // 2]
    burn = dates[len(dates) // 6]   # the first weeks of ratings are noisy: k is fitted on the stretch after that
    for mk in ('ml', 'spread', 'total'):
        rs = [r for r in recs if r['mk'] == mk and r['res'] != 'push' and r['side'] in ('home', 'over')]
        train = [r for r in rs if burn <= r['d'] < cut and r['when'] == 'open']
        test = [r for r in rs if r['d'] >= cut and r['when'] == 'open']
        if len(train) < 30 or len(test) < 30:
            continue
        y = lambda r: 1 if r['res'] == 'win' else 0
        best_k = min(KGRID, key=lambda k: sum(ll(r['pm'] + k * (r['pr'] - r['pm']), y(r)) for r in train))
        # rolling check: for each test day, k fitted only on the 35 days before it (what the live script does)
        roll = []
        for d in sorted({r['d'] for r in test}):
            d0 = (datetime.date.fromisoformat(d) - datetime.timedelta(days=ROLL_DAYS)).isoformat()
            win = [r for r in rs if d0 <= r['d'] < d and r['d'] >= burn and r['when'] == 'open']
            kk = min(KGRID, key=lambda k: sum(ll(r['pm'] + k * (r['pr'] - r['pm']), y(r)) for r in win)) if len(win) >= 30 else 0
            roll += [ll(r['pm'], y(r)) - ll(r['pm'] + kk * (r['pr'] - r['pm']), y(r)) for r in test if r['d'] == d]
        rmd = sum(roll) / len(roll)
        rse = math.sqrt(sum((x - rmd) ** 2 for x in roll) / (len(roll) - 1) / len(roll))
        m_ll = sum(ll(r['pm'], y(r)) for r in test) / len(test)
        r_ll = sum(ll(r['pr'], y(r)) for r in test) / len(test)
        b_ll = sum(ll(r['pm'] + best_k * (r['pr'] - r['pm']), y(r)) for r in test) / len(test)
        # is the blend's gain on the test half real? paired difference per game, must clear 2 standard errors
        dif = [ll(r['pm'], y(r)) - ll(r['pm'] + best_k * (r['pr'] - r['pm']), y(r)) for r in test]
        md = sum(dif) / len(dif)
        se = math.sqrt(sum((x - md) ** 2 for x in dif) / (len(dif) - 1) / len(dif)) if len(dif) > 1 else 1
        real = best_k > 0 and md > 2 * se
        # betting simulation on the test half with that k (flat 1 unit so the edge rule is judged, not the staking)
        sims = {}
        for when in ('open', 'close'):
            bets = []
            per_game = {}
            for r in recs:
                if r['mk'] != mk or r['when'] != when or r['d'] < cut:
                    continue
                p = r['pm'] + best_k * (r['pr'] - r['pm'])
                e = p * dec(r['price']) - 1
                if e >= MIN_EDGE and abs(r['pr'] - r['pm']) <= MAX_GAP:
                    if r['gid'] not in per_game or e > per_game[r['gid']][0]:
                        per_game[r['gid']] = (e, r, p)
            for e, r, p in per_game.values():
                prof = (dec(r['price']) - 1) if r['res'] == 'win' else -1 if r['res'] == 'loss' else 0
                bets.append((r, prof, e))
            n = len(bets)
            w = sum(1 for r, pf, e in bets if r['res'] == 'win')
            l_ = sum(1 for r, pf, e in bets if r['res'] == 'loss')
            pf = sum(x[1] for x in bets)
            clv = None
            if when == 'open' and bets:
                beat = tot = 0
                closes = {(r['gid'], r['mk'], r['side']): r for r in recs if r['when'] == 'close' and r['mk'] == mk}
                for r, _, _ in bets:
                    c = closes.get((r['gid'], r['mk'], r['side']))
                    if not c:
                        continue
                    tot += 1
                    if mk == 'ml':
                        beat += c['pm'] > r['pm'] + 0.002
                    elif c['line'] == r['line']:
                        beat += c['pm'] > r['pm'] + 0.002
                    else:   # the line moved: our number is better when we got more points
                        better = (c['line'] < r['line']) if mk == 'spread' else ((c['line'] > r['line']) if r['side'] == 'over' else (c['line'] < r['line']))
                        beat += better
                clv = round(beat / tot, 3) if tot else None
            sims[when] = {'bets': n, 'won': w, 'lost': l_, 'units': round(pf, 2), 'roi': round(pf / n, 3) if n else None, 'beat_close': clv,
                          'avg_edge': round(sum(x[2] for x in bets) / n, 3) if n else None}
        out['markets'][mk] = {'k': best_k, 'train': len(train), 'test': len(test), 'logloss_market': round(m_ll, 4),
                              'logloss_ratings': round(r_ll, 4), 'logloss_blend': round(b_ll, 4),
                              'gain': round(md, 4), 'gain_se': round(se, 4), 'roll_gain': round(rmd, 4), 'roll_se': round(rse, 4),
                              'adds_value': real, 'sim': sims}
    sm, st = sigmas(sp, resid)
    out['sigma'] = [round(sm, 2), round(st, 2)]
    out['summary'] = {mk: {'k': v['k'] if v['adds_value'] else 0, 'adds_value': v['adds_value'],
                           'open': v['sim']['open'], 'close': v['sim']['close']} for mk, v in out['markets'].items()}
    out['split'] = cut
    return out


# ---------------------------------------------------------------- live: today's games and prices
def get(url, headers=None, tries=3):
    for i in range(tries):
        try:
            h = {'User-Agent': UA, 'Accept': 'application/json'}
            h.update(headers or {})
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            if i == tries - 1:
                return None
            time.sleep(1.5 * (i + 1))


def today_games(sp, day):
    cat, lg = LG[sp]
    j = get('https://site.api.espn.com/apis/site/v2/sports/%s/%s/scoreboard?dates=%s&limit=200' % (cat, lg, day.strftime('%Y%m%d')))
    out = []
    for e in (j or {}).get('events', []):
        c = e['competitions'][0]
        cs = {x['homeAway']: x for x in c['competitors']}
        if 'home' not in cs or 'away' not in cs:
            continue
        start = datetime.datetime.fromisoformat(e['date'].replace('Z', '+00:00'))
        if start.astimezone(ET).date() != day:
            continue
        out.append({'sp': sp, 'id': e['id'], 'start': e['date'], 'startdt': start,
                    'state': (c.get('status') or e.get('status') or {}).get('type', {}).get('state', ''),
                    'home': cs['home']['team'].get('abbreviation', ''), 'away': cs['away']['team'].get('abbreviation', ''),
                    'hn': cs['home']['team'].get('displayName', ''), 'an': cs['away']['team'].get('displayName', ''),
                    'neutral': bool(c.get('neutralSite')), 'books': {}})
    return out


def espn_current(sp, g):
    """DraftKings' current lines from ESPN's core odds"""
    sys.path.insert(0, HERE)
    import edge_data as D
    cat, lg = LG[sp]
    j = get('https://sports.core.api.espn.com/v2/sports/%s/leagues/%s/events/%s/competitions/%s/odds' % (cat, lg, g['id'], g['id']))
    items = (j or {}).get('items') or []
    dk = next((o for o in items if 'draftkings' in str((o.get('provider') or {}).get('name', '')).lower()), None)
    if dk:
        L = D.lines(dk, 'current')
        if L.get('mlh'):
            g['books']['DraftKings'] = L


def sharp_lines(sp, games):
    """FanDuel + DraftKings from SharpAPI (main lines only) when ODDS_API_KEY is set"""
    if not os.environ.get('ODDS_API_KEY'):
        return
    sys.path.insert(0, HERE)
    try:
        import gather as G
        rows = G.sharp_pull(sp, 'main')
    except Exception:
        return
    byk = {(G.norm(g['hn']), G.norm(g['an'])): g for g in games}
    for r in rows:
        g = byk.get((G.norm(r.get('home_team')), G.norm(r.get('away_team'))))
        if not g or r.get('is_alternate_line') or r.get('odds_american') is None:
            continue
        book = 'FanDuel' if r.get('sportsbook') == 'fanduel' else 'DraftKings'
        L = g['books'].setdefault(book + '*', {})
        mt, side, line, a = r.get('market_type'), r.get('selection_type'), r.get('line'), r.get('odds_american')
        if mt == 'moneyline' and side in ('home', 'away'):
            L['mlh' if side == 'home' else 'mla'] = a
        elif mt in ('point_spread', 'puck_line') and side in ('home', 'away'):
            if side == 'home':
                L['sph'], L['spho'] = line, a
            else:
                L['spao'] = a
        elif mt in ('total_points', 'total_goals') and side in ('over', 'under'):
            L['tot'] = line
            L['ov' if side == 'over' else 'un'] = a
    for g in games:   # SharpAPI's copy wins over ESPN's for the same book (fresher)
        for b in ('FanDuel', 'DraftKings'):
            if b + '*' in g['books']:
                g['books'][b] = g['books'].pop(b + '*')


def load_out():
    try:
        return json.load(open(OUT, encoding='utf-8'))
    except Exception:
        return {'version': 1, 'start': BANKROLL0, 'bets': []}


def bankroll(E):
    return round(E.get('start', BANKROLL0) + sum(b.get('profit') or 0 for b in E['bets'] if b.get('status') in ('won', 'lost', 'push')), 2)


def summarize(E):
    s = [b for b in E['bets'] if b.get('status') in ('won', 'lost', 'push')]
    E['bankroll'] = bankroll(E)
    E['at_risk'] = round(sum(b['stake'] for b in E['bets'] if b.get('status') == 'pending'), 2)
    E['record'] = '%d-%d%s' % (sum(b['status'] == 'won' for b in s), sum(b['status'] == 'lost' for b in s),
                               ('-%d' % sum(b['status'] == 'push' for b in s)) if any(b['status'] == 'push' for b in s) else '')
    staked = sum(b['stake'] for b in s)
    E['roi'] = round(sum(b.get('profit') or 0 for b in s) / staked, 4) if staked else None
    c = [b for b in E['bets'] if b.get('clv') in ('beat', 'missed', 'even')]
    E['beat_close'] = round(sum(b['clv'] == 'beat' for b in c) / len(c), 3) if c else None
    E['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def team_name(g, side):
    return g['hn'] if side == 'home' else g['an']


def bet(dry=False):
    now = datetime.datetime.now(datetime.timezone.utc)
    day = now.astimezone(ET).date()
    db = json.load(open(GAMES, encoding='utf-8'))
    study = json.load(open(STUDY, encoding='utf-8'))
    E = load_out()
    have = {b.get('gid') for b in E['bets']}
    bank = bankroll(E)
    spent_today = sum(b['stake'] for b in E['bets'] if b.get('date') == day.isoformat())
    cands = []
    for sp in ('nfl', 'nba', 'nhl'):
        S = (study['sports'].get(sp) or {})
        ks = {mk: v.get('k', 0) for mk, v in (S.get('summary') or {}).items() if isinstance(v, dict)}
        if not any(ks.values()):
            print('%s: the model adds nothing over the market in the backtest, so no bets' % SPNAME[sp])
            continue
        hist = [g for g in db.get(sp, []) if g['date'] < day.isoformat()]
        if len(hist) < MIN_GAMES[sp]:
            continue
        games = [g for g in today_games(sp, day) if g['state'] == 'pre' and g['startdt'] > now + datetime.timedelta(minutes=10) and g['id'] not in have]
        if not games:
            continue
        for g in games:
            espn_current(sp, g)
        sharp_lines(sp, games)
        R = fit(sp, hist, day)
        sig = tuple(S.get('sigma') or sigmas(sp, []))
        for g in games:
            P = Pred(sp, R, g['home'], g['away'], g['neutral'], sig)
            if not P.ok or not g['books']:
                continue
            best = None
            for book, L in g['books'].items():
                for mk, side, line, price, pm, pr in options(P, L):
                    k = ks.get(mk, 0)
                    if not k:
                        continue
                    # market p from every book with the same line (averaged), not just this one
                    pms = [o[4] for b2, L2 in g['books'].items() for o in options(P, L2) if o[0] == mk and o[1] == side and o[2] == line]
                    pm_avg = sum(pms) / len(pms)
                    p = pm_avg + k * (pr - pm_avg)
                    e = p * dec(price) - 1
                    if e < MIN_EDGE or abs(pr - pm_avg) > MAX_GAP:
                        continue
                    f = kelly(p, price)
                    if not best or f > best['f']:
                        best = {'g': g, 'sp': sp, 'mk': mk, 'side': side, 'line': line, 'price': price, 'book': book,
                                'pm': pm_avg, 'pr': pr, 'p': p, 'e': e, 'f': f, 'k': k, 'nbooks': len(pms)}
            if best:
                cands.append(best)
    cands.sort(key=lambda c: -c['f'])
    room = max(0.0, MAX_DAY * bank - spent_today)
    new = []
    for c in cands:
        st = min(KELLY * c['f'] * bank, MAX_BET * bank, room)
        st = int(st)
        if st < MIN_STAKE:
            continue
        room -= st
        new.append(make_bet(c, st, day, now, len(E['bets']) + len(new) + 1))
    for b in new:
        print('%s %s | %s @ %s (%s) | %.0f%% to win (market %.0f%%, ratings %.0f%%) | fair %+d | edge %.1f%% | stake $%d' % (
            b['legs'][0]['sp'], b['legs'][0]['game'], b['legs'][0]['sel'], ('%+d' % b['odds']), b['book'], b['model_p'] * 100,
            b['mkt_p'] * 100, b['ratings_p'] * 100, b['fair'], b['edge'] * 100, b['stake']))
    print('%d new bets, $%d staked today (cap $%d), bankroll $%.2f' % (len(new), spent_today + sum(b['stake'] for b in new), MAX_DAY * bank, bank))
    if dry:
        return
    E['bets'] += new
    summarize(E)
    json.dump(E, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def make_bet(c, stake, day, now, n):
    g, sp, mk, side, line, price = c['g'], c['sp'], c['mk'], c['side'], c['line'], c['price']
    game = '%s @ %s' % (g['an'], g['hn'])
    if mk == 'total':
        team, opp = g['an'], g['hn']
        sel = '%s/%s %s %s' % (g['an'], g['hn'], side, ('%g' % line))
        title = '%s %s %g' % (game, side.capitalize(), line)
    else:
        team, opp = team_name(g, side), team_name(g, 'away' if side == 'home' else 'home')
        sel = team + (' ML' if mk == 'ml' else ' %+g' % line)
        title = sel
    leg = {'sp': SPNAME[sp], 'game': game, 'start': g['start'], 'status': 'pending', 'result': '', 'kind': mk, 'sel': sel,
           'team': team, 'opp': opp, 'odds': price, 'book': c['book'].replace('*', ''), 'model_p': round(c['p'], 4), 'implied_p': round(imp(price), 4)}
    if mk == 'spread':
        leg['line'] = line
    if mk == 'total':
        leg['ou'], leg['line'] = side, line
    to_win = round(stake * (dec(price) - 1), 2)
    ev = round(stake * c['e'], 2)
    why = ('Market %.0f%% (%d book%s, no vig), ratings %.0f%%, blended %.0f%% (k=%.2f). Price %+d pays %.2fx: edge %.1f%%. '
           '1/4 Kelly on $%.0f = $%d; expected profit $%.2f.') % (
        c['pm'] * 100, c['nbooks'], '' if c['nbooks'] == 1 else 's', c['pr'] * 100, c['p'] * 100, c['k'], price, dec(price),
        c['e'] * 100, bankroll_hint(c), stake, ev)
    return {'id': '%s-e%d' % (day.isoformat(), n), 'gid': g['id'], 'date': day.isoformat(),
            'placed': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'cat': 'edge', 'title': title, 'legs': [leg], 'odds': price,
            'book': leg['book'], 'stake': stake, 'to_win': to_win, 'model_p': round(c['p'], 4), 'mkt_p': round(c['pm'], 4),
            'ratings_p': round(c['pr'], 4), 'fair': to_am(c['p']), 'edge': round(c['e'], 4), 'kelly': round(c['f'], 4),
            'ev': ev, 'why': why, 'status': 'pending', 'profit': None, 'result': ''}


def bankroll_hint(c):
    return bankroll(load_out())


# ---------------------------------------------------------------- grading
def grade(dry=False):
    E = load_out()
    pend = [b for b in E['bets'] if b.get('status') == 'pending']
    if not pend:
        print('nothing pending')
        return
    cache = {}
    done = 0
    for b in pend:
        L = b['legs'][0]
        sp = L['sp'].lower()
        cat, lg = LG[sp]
        if b['gid'] not in cache:
            j = get('https://site.api.espn.com/apis/site/v2/sports/%s/%s/summary?event=%s' % (cat, lg, b['gid']))
            cache[b['gid']] = j
        j = cache[b['gid']]
        try:
            c = j['header']['competitions'][0]
            if c['status']['type']['state'] != 'post':
                continue
            cs = {x['homeAway']: x for x in c['competitors']}
            g = {'hs': int(float(cs['home']['score'])), 'as': int(float(cs['away']['score']))}
        except Exception:
            continue
        side = 'over' if L['kind'] == 'total' and L.get('ou') == 'over' else 'under' if L['kind'] == 'total' else (
            'home' if L['team'] == b['legs'][0]['game'].split(' @ ')[1] else 'away')
        res = settle(g, L['kind'], side, L.get('line'))
        b['status'] = {'win': 'won', 'loss': 'lost', 'push': 'push'}[res]
        b['profit'] = b['to_win'] if res == 'win' else -b['stake'] if res == 'loss' else 0
        b['result'] = '%s %d-%d %s' % (L['game'].split(' @ ')[0], g['as'], g['hs'], L['game'].split(' @ ')[1])
        L['status'], L['result'] = b['status'], b['result']
        done += 1
    summarize(E)
    print('graded %d of %d pending; record %s, bankroll $%.2f' % (done, len(pend), E['record'], E['bankroll']))
    if not dry:
        json.dump(E, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def passing():
    try:
        S = json.load(open(STUDY, encoding='utf-8'))['sports']
    except Exception:
        return []
    return [(sp, mk) for sp, v in S.items() for mk, m in (v.get('markets') or {}).items() if m.get('adds_value')]


def auto():
    import subprocess
    now = datetime.datetime.now(ET)
    try:
        built = datetime.datetime.fromisoformat(json.load(open(STUDY, encoding='utf-8'))['built'].replace('Z', '+00:00'))
    except Exception:
        built = None
    if now.weekday() == 0 and (not built or (datetime.datetime.now(datetime.timezone.utc) - built).days >= 5):
        print('Monday retest: refreshing history and lineups')
        subprocess.run([sys.executable, os.path.join(HERE, 'edge_data.py'), '--days', '9'], check=False)
        subprocess.run([sys.executable, os.path.join(HERE, 'edge_box.py')], check=False)
        backtest()
    ok = passing()
    print('markets that pass the backtest:', ', '.join('%s %s' % (SPNAME[a], b) for a, b in ok) or 'none (watch mode: no bets)')
    if os.path.exists(OUT):
        grade()
    pre = (now.weekday() < 5 and now.hour >= 17) or (now.weekday() == 5 and now.hour >= 11) or (now.weekday() == 6 and now.hour >= 12)
    if ok and pre:
        if not LIVE_LINEUPS:
            # the backtest uses lineups (goalies, missing players, QBs) that bet() can't read for today's games yet:
            # don't bet on a weaker model than the one that passed. Claude wires these up when this message appears.
            print('EDGE FINDER: a market passed the backtest, but live lineups are not wired into bet() yet - no bets placed')
            return
        bet()


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    dry = '--dry' in a
    {'backtest': lambda: backtest(), 'bet': lambda: bet(dry), 'grade': lambda: grade(dry), 'auto': auto}[a[0]]()


if __name__ == '__main__':
    main()
