#!/usr/bin/env python3
"""Fetch every public data source once and print only what the picks need.

  python3 routine/gather.py fetch --sports nba,nhl [--date YYYY-MM-DD]
        pulls ESPN, SharpAPI (FanDuel/DraftKings), Polymarket, Kalshi, ProphetX, BettingPros and the scraped pages
        into /tmp/kc/g/ (cache) and writes /tmp/kc/g/games.json
  python3 routine/gather.py show picks.json
        prints one compact record per game that has a pick (lines, no-vig %, market and model %,
        page excerpts) and fills each pick's "game", "time", "line" and "sites" when they are empty
        (writes picks.json back, so render_picks.py can use it). Verdicts follow the routine rules.
  python3 routine/gather.py props "Player Name" [--sport nba]
        current FanDuel/DraftKings lines for one player (SharpAPI)

Standard library only. The SharpAPI key is read from $ODDS_API_KEY and only sent as a header; it is never printed.
"""
import argparse
import datetime
import gzip
import html as htmlmod
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
G = os.environ.get('KC_G', '/tmp/kc/g')
UA = {'User-Agent': 'Mozilla/5.0', 'Accept-Encoding': 'gzip'}
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/'
PATH = {'nfl': 'football/nfl', 'ncaaf': 'football/college-football', 'nba': 'basketball/nba', 'nhl': 'hockey/nhl',
        'mlb': 'baseball/mlb', 'ncaab': 'basketball/mens-college-basketball'}
EXTRA = {'ncaaf': '&groups=80&limit=300', 'ncaab': '&groups=50&limit=300'}
SHARP_LEAGUE = {'nfl': 'nfl', 'ncaaf': 'ncaaf', 'nba': 'nba', 'nhl': 'nhl', 'mlb': 'mlb', 'ncaab': 'ncaab'}
PM_TAG = {'nfl': 'nfl', 'ncaaf': 'cfb', 'nba': 'nba', 'nhl': 'nhl', 'mlb': 'mlb', 'ncaab': 'ncaa-basketball'}
KALSHI = {'nfl': 'KXNFLGAME', 'ncaaf': 'KXNCAAFGAME', 'nba': 'KXNBAGAME', 'nhl': 'KXNHLGAME', 'mlb': 'KXMLBGAME', 'ncaab': 'KXNCAAMBGAME'}
VI = {'nfl': 'nfl', 'ncaaf': 'college-football', 'nba': 'nba', 'nhl': 'nhl', 'mlb': 'mlb'}
TR = {'nfl': 'nfl', 'ncaaf': 'ncf', 'nba': 'nba'}
ROTO = {'nfl': 'football/lineups.php', 'ncaaf': 'cfootball/lineups.php', 'nba': 'basketball/nba-lineups.php',
        'nhl': 'hockey/nhl-lineups.php', 'mlb': 'baseball/daily-lineups.php'}
BP = {'nfl': 'nfl', 'nba': 'nba', 'nhl': 'nhl', 'mlb': 'mlb', 'ncaaf': 'ncaaf'}
BP_MARKETS = (('', 'spread'), ('moneyline/', 'ml'), ('total/', 'total'))
PX_TOURN = {'nfl': ('nfl',), 'ncaaf': ('college football', 'ncaa'), 'nba': ('nba',), 'nhl': ('nhl',), 'mlb': ('mlb',)}
SAO = {'nfl': 'nfl', 'ncaaf': 'ncaaf', 'nba': 'nba', 'nhl': 'nhl', 'mlb': 'mlb'}
STATS_PROP = {'pra': 'player_points_+_rebounds_+_assists', 'pr': 'player_points_+_rebounds', 'points': 'player_points',
              'rebounds': 'player_rebounds', 'assists': 'player_assists', 'threes': 'player_made_threes',
              'steals': 'player_steals', 'blocks': 'player_blocks'}


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9 ]', '', s).strip()


def nick(name):
    n = norm(name).split()
    return n[-1] if n else ''


def http(url, headers=None, timeout=25, text=True):
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get('Content-Encoding') == 'gzip':
            raw = gzip.decompress(raw)
    return raw.decode('utf-8', 'replace') if text else raw


def jget(url, headers=None, timeout=25):
    return json.loads(http(url, headers, timeout))


def cached(name, fn):
    os.makedirs(G, exist_ok=True)
    fp = os.path.join(G, name)
    if os.path.exists(fp) and time.time() - os.path.getmtime(fp) < 600:
        return open(fp, encoding='utf-8').read()
    try:
        s = fn()
    except Exception as ex:
        s = ''
        print('  (source failed: %s: %s)' % (name, str(ex)[:80]), file=sys.stderr)
    open(fp, 'w', encoding='utf-8').write(s or '')
    return s or ''


def strip_tags(h):
    h = re.sub(r'(?is)<(script|style).*?</\1>', ' ', h)
    h = re.sub(r'<[^>]+>', ' ', h)
    return re.sub(r'\s+', ' ', htmlmod.unescape(h))


# ---------------------------------------------------------------- odds math
def am2p(a):
    return 100.0 / (a + 100) if a > 0 else -a / (-a + 100.0)


def dec(a):
    return 1 + a / 100.0 if a > 0 else 1 + 100.0 / -a


def novig(a, b):
    pa, pb = am2p(a), am2p(b)
    return pa / (pa + pb), pb / (pa + pb)


def fmt_am(a):
    return ('%+d' % a) if a is not None else '?'


# ---------------------------------------------------------------- fetch
def espn_games(sp, date):
    d1 = date.strftime('%Y%m%d')
    d2 = (date + datetime.timedelta(days=1)).strftime('%Y%m%d')
    games = {}
    for dd in (d1, d2):
        raw = cached('espn_%s_%s.json' % (sp, dd), lambda dd=dd: http('%s%s/scoreboard?dates=%s%s' % (ESPN, PATH[sp], dd, EXTRA.get(sp, ''))))
        if not raw:
            continue
        for e in json.loads(raw).get('events', []):
            c = e['competitions'][0]
            comps = {x['homeAway']: x for x in c['competitors']}
            if 'home' not in comps or 'away' not in comps:
                continue
            o = (c.get('odds') or [{}])[0]
            games[e['id']] = {
                'sp': sp, 'id': e['id'], 'start': e['date'],
                'home': comps['home']['team']['displayName'], 'away': comps['away']['team']['displayName'],
                'home_abbr': comps['home']['team'].get('abbreviation', ''), 'away_abbr': comps['away']['team'].get('abbreviation', ''),
                'status': e['status']['type'].get('shortDetail', ''), 'state': e['status']['type'].get('state', ''),
                'tv': ','.join(b.get('names', [''])[0] for b in c.get('broadcasts', []) if b.get('names')),
                'espn_line': o.get('details'), 'espn_total': o.get('overUnder'), 'espn_provider': (o.get('provider') or {}).get('name'),
                'src': {}}
    return list(games.values())


def sharp_pull(sp, market):
    key = os.environ.get('ODDS_API_KEY', '')
    if not key:
        return []
    rows, cursor = [], None
    for _ in range(4):
        q = {'league': SHARP_LEAGUE[sp], 'sportsbook': 'fanduel,draftkings', 'market': market, 'limit': 200}
        if cursor:
            q['cursor'] = cursor
        url = 'https://api.sharpapi.io/api/v1/odds?' + urllib.parse.urlencode(q, safe=',')
        try:
            j = json.loads(http(url, {'X-API-Key': key}, 30))
        except urllib.error.HTTPError as ex:
            if ex.code == 429:
                time.sleep(60)
                continue
            break
        except Exception:
            break
        rows += j.get('data', [])
        pg = j.get('pagination') or {}
        cursor = pg.get('next_cursor')
        if not (pg.get('has_more') and cursor):
            break
        time.sleep(6)
    return rows


def attach_sharp(games, sp):
    rows = json.loads(cached('sharp_%s.json' % sp, lambda: json.dumps(sharp_pull(sp, 'main')))) if os.environ.get('ODDS_API_KEY') else []
    byk = {}
    for g in games:
        byk[(norm(g['home']), norm(g['away']))] = g
    for r in rows:
        g = byk.get((norm(r.get('home_team')), norm(r.get('away_team'))))
        if not g:
            continue
        book = 'fd' if r.get('sportsbook') == 'fanduel' else 'dk'
        mt, side, line, a = r.get('market_type'), r.get('selection_type'), r.get('line'), r.get('odds_american')
        if a is None or r.get('is_alternate_line'):
            continue
        s = g['src'].setdefault('lines', {}).setdefault(book, {})
        if mt == 'moneyline' and side in ('home', 'away'):
            s['ml_' + side] = a
        elif mt in ('point_spread', 'puck_line') and side in ('home', 'away'):
            s['sp_' + side] = [line, a]
        elif mt in ('total_points', 'total_goals') and side in ('over', 'under'):
            s['tot_' + side] = [line, a]


def attach_polymarket(games, sp):
    # only events ending in the slate's window: an unfiltered list is mostly season futures, which crowded out the games
    days = sorted(datetime.datetime.fromisoformat(g['start'].replace('Z', '+00:00')).astimezone(ET).date() for g in games)
    if not days:
        return
    lo, hi = days[0].isoformat(), (days[-1] + datetime.timedelta(days=2)).isoformat()

    def fetch_all():
        out = []
        for off in range(0, 500, 100):
            page = json.loads(http('https://gamma-api.polymarket.com/events?tag_slug=%s&closed=false&limit=100&offset=%d'
                                   '&end_date_min=%s&end_date_max=%s' % (PM_TAG[sp], off, lo, hi)))
            if not isinstance(page, list):
                break
            out += page
            if len(page) < 100:
                break
        return json.dumps(out)
    raw = cached('pm_%s.json' % sp, fetch_all)
    try:
        ev = json.loads(raw) if raw else []
    except Exception:
        ev = []
    for e in ev:
        for m in e.get('markets', [])[:1]:
            try:
                outs, prices = json.loads(m['outcomes']), [float(x) for x in json.loads(m['outcomePrices'])]
            except Exception:
                continue
            if len(outs) != 2:
                continue
            for g in games:
                # each team must match a DIFFERENT outcome ('Florida' must not stand for both South Florida and
                # Florida Atlantic); keep the event whose names match most closely
                fit = [(name_fit(o, g['home']), name_fit(o, g['away'])) for o in outs]
                for hi, ai in ((0, 1), (1, 0)):
                    sc = fit[hi][0] + fit[ai][1]
                    if fit[hi][0] and fit[ai][1] and sc > g.get('_pm_fit', 0):
                        g['_pm_fit'] = sc
                        g['src']['polymarket'] = {'home': round(prices[hi], 3), 'away': round(prices[ai], 3)}
    for g in games:
        g.pop('_pm_fit', None)


def name_fit(short, full):
    """How well a market's team name ('Florida', 'Trail Blazers', '76ers') fits an ESPN name ('Florida Gators'):
    0 = no match, else the share of the ESPN name it covers (an exact school or nickname match scores highest)."""
    a, b = norm(short), norm(full)
    if not a or not b:
        return 0
    if a == b:
        return 1.0
    bw = b.split()
    if b.startswith(a + ' ') and len(bw) - len(a.split()) <= 2:
        return len(a) / len(b)
    if b.endswith(' ' + a) or nick(full) == a:
        return 0.9 * len(a) / len(b) + 0.05
    return 0


def attach_kalshi(games, sp):
    """Kalshi game markets: one market per team ("Sacramento wins", ticker KXNBAGAME-26NOV25SACGSW-SAC), two per game.
    Pages through every open market, groups them by game, matches by the date in the ticker and by team (city) name.
    Price = midpoint of yes bid/ask (last trade when there is no quote)."""
    if sp not in KALSHI:
        return

    def fetch_all():
        out, cur = [], ''
        for _ in range(8):
            j = json.loads(http('https://api.elections.kalshi.com/trade-api/v2/markets?status=open&limit=200&series_ticker=%s%s'
                                % (KALSHI[sp], ('&cursor=' + urllib.parse.quote(cur)) if cur else '')))
            out += j.get('markets') or []
            cur = j.get('cursor') or ''
            if not cur:
                break
        return json.dumps(out)
    raw = cached('kalshi_%s.json' % sp, fetch_all)
    try:
        ms = json.loads(raw) if raw else []
    except Exception:
        ms = []
    if isinstance(ms, dict):
        ms = ms.get('markets', [])
    MON = {m: i for i, m in enumerate(['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'], 1)}
    events = {}
    for m in ms:
        t = m.get('ticker', '')
        ev = t.rsplit('-', 1)[0]
        d = re.search(r'-(\d\d)([A-Z]{3})(\d\d)', t)
        if not d or d.group(2) not in MON:
            continue
        day = '20%s-%02d-%s' % (d.group(1), MON[d.group(2)], d.group(3))

        def num(k):
            try:
                return float(m.get(k) or 0)
            except Exception:
                return 0.0
        bid, ask, last = num('yes_bid_dollars'), num('yes_ask_dollars'), num('last_price_dollars')
        p = (bid + ask) / 2 if bid > 0 and ask > 0 else last
        if p <= 0:
            continue
        events.setdefault(ev, {'day': day, 'teams': []})['teams'].append((m.get('yes_sub_title') or '', p))
    for e in events.values():
        if len(e['teams']) != 2:
            continue
        for g in games:
            gd = datetime.datetime.fromisoformat(g['start'].replace('Z', '+00:00')).astimezone(ET).strftime('%Y-%m-%d')
            if gd != e['day']:
                continue
            h = [p for n, p in e['teams'] if side_match(n, g, 'home')]
            a = [p for n, p in e['teams'] if side_match(n, g, 'away')]
            if len(h) == 1 and len(a) == 1 and not any(side_match(n, g, 'home') and side_match(n, g, 'away') for n, _ in e['teams']):
                tot = h[0] + a[0]
                g['src']['kalshi'] = {'home': round(h[0] / tot, 3), 'away': round(a[0] / tot, 3)}


def side_match(name, g, side):
    """True if a short team name ('Minnesota', 'Trail Blazers', 'Los Angeles Lakers') is the game's home/away team."""
    a, b = norm(name), norm(g[side])
    return bool(a) and (a == b or a in b or b in a or bool(nick(g[side]) and nick(g[side]) in a.split()))


def attach_bettingpros(games, sp):
    """BettingPros odds pages (only the games the page itself includes, often about five): its consensus line, the
    opening line, and its model's projection, cover probability, expected value and 1-5 bet rating for each side."""
    if sp not in BP:
        return
    for path, mk in BP_MARKETS:
        raw = cached('bp_%s_%s.html' % (sp, mk), lambda: http('https://www.bettingpros.com/%s/odds/%s' % (BP[sp], path)))
        for blob in re.findall(r'<script type="application/json" class="island-props">(.*?)</script>', raw or '', re.S):
            try:
                offers = json.loads(blob).get('offers') or []
            except Exception:
                continue
            for o in offers:
                parts = {pp['id']: ((pp.get('team') or {}).get('city', '') + ' ' + pp.get('name', '')).strip()
                         for pp in o.get('participants', [])}
                for g in games:
                    if not (any(side_match(n, g, 'home') for n in parts.values()) and any(side_match(n, g, 'away') for n in parts.values())):
                        continue
                    for sel in o.get('selections', []):
                        b0 = next((b for b in sel.get('books', []) if b.get('id') == 0), None)
                        ln = ((b0 or {}).get('lines') or [{}])[0]
                        m = ln.get('metrics') or {}
                        if mk == 'total':
                            side = (sel.get('selection') or sel.get('label') or '').lower()
                            if side not in ('over', 'under'):
                                continue
                        else:
                            nm = parts.get(sel.get('participant'), sel.get('label', ''))
                            side = 'home' if side_match(nm, g, 'home') else 'away' if side_match(nm, g, 'away') else None
                            if not side:
                                continue
                        rec = {'line': ln.get('line'), 'cost': ln.get('cost'), 'open': (sel.get('opening_line') or {}).get('line'),
                               'proj': m.get('projection'), 'cover_p': m.get('cover_probability'), 'ev': m.get('expected_value'),
                               'rating': m.get('bet_rating')}
                        g['src'].setdefault('bettingpros', {}).setdefault(mk, {})[side] = {k: v for k, v in rec.items() if v is not None}


def attach_prophetx(games, sp):
    """ProphetX prediction-exchange best prices from its home page (featured events only, about 20 across sports):
    moneyline no-vig win chances, stored like Polymarket/Kalshi."""
    raw = cached('prophetx.html', lambda: http('https://www.prophetx.co/'))
    t = (raw or '').replace('\\"', '"')
    events = {}
    for m in re.finditer(r'"name":"([^"]+?) at ([^"]+?)","displayName":"[^"]*","sport":\{"id":\d+,"name":"[^"]*"\},"tournament":\{"id":\d+,"name":"([^"]+)"', t):
        i = re.search(r'"id":(\d{8,}),"scheduled"', t[m.end():m.end() + 4000])
        if i:
            events[i.group(1)] = (m.group(1), m.group(2), m.group(3).lower())
    for m in re.finditer(r'"eventId":(\d+),"markets":\[\{"id":\d+,"name":"Moneyline".{0,200}?"selections":\[\[\{[^{}]*?"name":"([^"]+)"[^{}]*?"odds":(-?\d+).*?\],\[\{[^{}]*?"name":"([^"]+)"[^{}]*?"odds":(-?\d+)', t, re.S):
        ev = events.get(m.group(1))
        if not ev or not any(k in ev[2] for k in PX_TOURN.get(sp, ())):
            continue
        away, home = ev[0], ev[1]
        for g in games:
            if side_match(home, g, 'home') and side_match(away, g, 'away'):
                o = {m.group(2): int(m.group(3)), m.group(4): int(m.group(5))}
                h = next((v for k, v in o.items() if side_match(k, g, 'home')), None)
                a = next((v for k, v in o.items() if side_match(k, g, 'away')), None)
                if h is not None and a is not None:
                    ph, pa = novig(h, a)
                    g['src']['prophetx'] = {'home': round(ph, 3), 'away': round(pa, 3), 'ml_home': h, 'ml_away': a}


def attach_predictor(g):
    raw = cached('espn_sum_%s.json' % g['id'], lambda: http('%s%s/summary?event=%s' % (ESPN, PATH[g['sp']], g['id'])))
    if not raw:
        return
    j = json.loads(raw)
    pr = j.get('predictor')
    if pr:
        try:
            g['src']['espn_pred'] = {'home': float(pr['homeTeam']['gameProjection']) / 100, 'away': float(pr['awayTeam']['gameProjection']) / 100}
        except Exception:
            pass
    inj = []
    for t in j.get('injuries', []):
        for a in t.get('injuries', []):
            if a.get('status') in ('Out', 'Doubtful', 'Questionable', 'Day-To-Day'):
                inj.append('%s %s' % (a['athlete'].get('displayName'), a.get('status')))
    if inj:
        g['injuries'] = inj[:12]


# ---------------------------------------------------------------- injuries (ESPN, league-wide) and NHL starting goalies (DailyFaceoff)
INJ_OUT = ('out', 'doubtful', 'injured reserve', 'suspension', 'suspended')


def attach_injuries(games, sp):
    """g['src']['injuries'] = {'home': [{name, status, pos}], 'away': [...]} from ESPN's league injury report"""
    if sp not in PATH:
        return
    raw = cached('espn_inj_%s.json' % sp, lambda: http('%s%s/injuries' % (ESPN, PATH[sp])))
    if not raw:
        return
    try:
        teams = json.loads(raw).get('injuries', [])
    except Exception:
        return
    by = {}
    for t in teams:
        for a in t.get('injuries', []):
            ath = a.get('athlete') or {}
            if not a.get('status') or a.get('status') == 'Active':
                continue
            by.setdefault(norm(t.get('displayName') or ''), []).append(
                {'name': ath.get('displayName', ''), 'status': a.get('status', ''), 'pos': (ath.get('position') or {}).get('abbreviation', '')})
    for g in games:
        inj = {side: by[norm(g[side])] for side in ('home', 'away') if norm(g[side]) in by}
        if inj:
            g['src']['injuries'] = inj


def injury_status(games, sp, player):
    """ESPN injury status for a player in this sport's games ('' = not listed)"""
    n = norm(player)
    for g in games:
        if g['sp'] != sp:
            continue
        for lst in (g['src'].get('injuries') or {}).values():
            for a in lst:
                if norm(a['name']) == n:
                    return a['status']
    return ''


def is_out(status):
    return bool(status) and status.lower().startswith(INJ_OUT)


def attach_goalies(games, date):
    """g['src']['goalies'] = {'home': {name, status: Confirmed|Likely|Unconfirmed, sv, gaa, gp}, 'away': ...} for NHL games"""
    nhl = [g for g in games if g['sp'] == 'nhl']
    if not nhl:
        return
    for d in (date, date + datetime.timedelta(days=1)):
        raw = cached('dfo_goalies_%s.html' % d.isoformat(), lambda d=d: http('https://www.dailyfaceoff.com/starting-goalies/%s' % d.isoformat()))
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', raw or '', re.S)
        if not m:
            continue
        try:
            rows = json.loads(m.group(1))['props']['pageProps'].get('data') or []
        except Exception:
            continue
        for r in rows:
            for g in nhl:
                if g['src'].get('goalies') or team_match(r.get('homeTeamName') or '', g['home']) < 2 or team_match(r.get('awayTeamName') or '', g['away']) < 2:
                    continue
                gl = {}
                for side in ('home', 'away'):
                    if not r.get(side + 'GoalieName'):
                        continue
                    try:
                        sv = float(r.get(side + 'GoalieSavePercentage'))
                    except (TypeError, ValueError):
                        sv = None
                    gp = sum(int(r.get(side + k) or 0) for k in ('GoalieWins', 'GoalieLosses', 'GoalieOvertimeLosses'))
                    gl[side] = {'name': r[side + 'GoalieName'], 'status': r.get(side + 'NewsStrengthName') or 'Unconfirmed',
                                'sv': sv, 'gaa': r.get(side + 'GoalieGoalsAgainstAvg'), 'gp': gp}
                if gl:
                    g['src']['goalies'] = gl


LEAGUE_SV, SV_PRIOR = 0.900, 8   # a goalie's save % is pulled toward league average as if he had 8 more average games


def _sv(x):
    return (x['sv'] * x['gp'] + LEAGUE_SV * SV_PRIOR) / (x['gp'] + SV_PRIOR)


def goalie_adj(g, side):
    """NHL win-chance nudge for `side` from the two starting goalies (Confirmed/Likely only), capped at 3 points; (delta, text)"""
    gl = g['src'].get('goalies') or {}
    a, b = gl.get(side), gl.get('away' if side == 'home' else 'home')
    if not a or not b or a.get('sv') is None or b.get('sv') is None:
        return 0.0, ''
    if a['status'] not in ('Confirmed', 'Likely') or b['status'] not in ('Confirmed', 'Likely'):
        return 0.0, ''
    d = max(-0.03, min(0.03, 1.5 * (_sv(a) - _sv(b))))
    return d, 'goalies %s %.3f (%s) vs %s %.3f (%s) %+.1f pts' % (a['name'].split()[-1], a['sv'], a['status'], b['name'].split()[-1], b['sv'], b['status'], d * 100)


def goalie_total_adj(g, ou):
    """NHL over/under nudge from the two starters' save %, capped at 3 points; (delta for `ou`, text)"""
    gl = g['src'].get('goalies') or {}
    a, b = gl.get('home'), gl.get('away')
    if not a or not b or a.get('sv') is None or b.get('sv') is None or a['status'] not in ('Confirmed', 'Likely') or b['status'] not in ('Confirmed', 'Likely'):
        return 0.0, ''
    d = max(-0.03, min(0.03, 1.5 * (LEAGUE_SV - (_sv(a) + _sv(b)) / 2)))
    if ou == 'under':
        d = -d
    return d, 'goalies %s/%s %+.1f pts' % (a['name'].split()[-1], b['name'].split()[-1], d * 100)


PAGES = {
    'oddsshark': lambda sp: 'https://www.oddsshark.com/%s/computer-picks' % sp if sp in SAO else None,
    'scoresandodds': lambda sp: 'https://www.scoresandodds.com/%s' % SAO[sp] if sp in SAO else None,
    'vegasinsider': lambda sp: 'https://www.vegasinsider.com/%s/odds/las-vegas/' % VI[sp] if sp in VI else None,
    'teamrankings_ats': lambda sp: 'https://www.teamrankings.com/%s/trends/ats_trends/' % TR[sp] if sp in TR else None,
    'teamrankings_ou': lambda sp: 'https://www.teamrankings.com/%s/trends/ou_trends/' % TR[sp] if sp in TR else None,
    'rotowire': lambda sp: 'https://www.rotowire.com/%s' % ROTO[sp] if sp in ROTO else None,
}


def page_text(name, sp):
    u = PAGES[name](sp)
    if not u:
        return ''
    raw = cached('page_%s_%s.txt' % (name, sp), lambda: strip_tags(http(u, timeout=30)))
    return raw


def tr_rows(text, g):
    """TeamRankings trend tables: 'Golden State 8-6-0 57.1% ...' rows for the two teams."""
    out = []
    for name in (g['away'], g['home']):
        words = name.split()
        cands = [name, ' '.join(words[:-1]), words[-1], name.replace('Los Angeles', 'LA'), ' '.join(words[:-1]).replace('Los Angeles', 'LA')]
        for c in cands:
            if not c:
                continue
            m = re.search(r'(?<![A-Za-z])' + re.escape(c) + r'\s+(\d+-\d+-\d+)\s+([\d.]+%)', text)
            if m:
                out.append('%s %s %s' % (c, m.group(1), m.group(2)))
                break
    return '; '.join(out)


def excerpt(text, g, width=330, name=''):
    if not text:
        return ''
    if name.startswith('teamrankings'):
        r = tr_rows(text, g)
        return ('%s: %s' % ('ATS' if name.endswith('ats') else 'over/under', r)) if r else ''
    t = text
    hn, an = nick(g['home']), nick(g['away'])
    low = t.lower()
    best = None
    for m in re.finditer(re.escape(an), low):
        seg = low[max(0, m.start() - 250):m.start() + 450]
        if hn in seg:
            best = m.start()
            break
    if best is None:
        return ''
    return t[max(0, best - 60):best + width].strip()


def fetch(sports, date):
    os.makedirs(G, exist_ok=True)
    out = []
    for sp in sports:
        if sp not in PATH:
            continue
        games = [g for g in espn_games(sp, date)]
        attach_sharp(games, sp)
        attach_polymarket(games, sp)
        attach_kalshi(games, sp)
        attach_prophetx(games, sp)
        attach_bettingpros(games, sp)
        attach_injuries(games, sp)
        if sp == 'nhl':
            attach_goalies(games, date)
        for name in PAGES:
            txt = page_text(name, sp)
            if not txt:
                continue
            for g in games:
                ex = excerpt(txt, g, name=name)
                if ex:
                    g['src'].setdefault('pages', {})[name] = ex
        out += games
    json.dump(out, open(os.path.join(G, 'games.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('games:', len(out), 'by sport:', {s: sum(1 for g in out if g['sp'] == s) for s in sports})


# ---------------------------------------------------------------- show
def et(iso):
    d = datetime.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(ET)
    return d.strftime('%-I:%M %p ET') if sys.platform != 'win32' else d.strftime('%I:%M %p ET').lstrip('0')


def team_match(name, team):
    """3 = same name, 2 = school/city part (Toledo -> Toledo Rockets), 1 = nickname only (Rockets), 0 = no match"""
    n, t = norm(name), norm(team)
    if not n or not t:
        return 0
    if n == t:
        return 3
    if t.startswith(n + ' '):
        return 2
    if len(n.split()) == 1 and t.split()[-1] == n:
        return 1
    return 0


def side_of(g, team):
    h, a = team_match(team, g['home']), team_match(team, g['away'])
    if h == a:
        return None
    return 'home' if h > a else 'away'


def find_game(games, sp, names):
    names = [n for n in names if n]
    best = None
    for g in games:
        if g['sp'] != sp:
            continue
        hits = [max(team_match(n, g['home']), team_match(n, g['away'])) for n in names]
        if not any(hits):
            continue
        score = (sum(1 for h in hits if h), sum(hits))
        if best is None or score > best[0]:
            best = (score, g)
    return best[1] if best else None


def mkt_probs(g):
    ps = []
    for b in ('fd', 'dk'):
        s = (g['src'].get('lines') or {}).get(b) or {}
        if 'ml_home' in s and 'ml_away' in s:
            ps.append(novig(s['ml_home'], s['ml_away']))
    if not ps:
        return None
    return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)


def verdict(pa, pb):
    """pa = probability for KingCap's side, pb = other side."""
    if pa >= 0.55:
        return 'agrees'
    if pb >= 0.55:
        return 'disagrees'
    return 'neutral'


def sites_for(p, g):
    kc = p.get('kc') or {}
    t = kc.get('t')
    out = []
    side = None
    if t in ('ml', 'spread', 'h1ml'):
        side = side_of(g, kc.get('team', ''))
    src = g['src']
    if side:
        other = 'away' if side == 'home' else 'home'
        mp = mkt_probs(g)
        if mp:
            pa, pb = (mp[0], mp[1]) if side == 'home' else (mp[1], mp[0])
            out.append(['FD/DK no-vig', '%s %d%%' % (kc['team'], round(pa * 100)), verdict(pa, pb)])
        for key, label in (('polymarket', 'Polymarket'), ('kalshi', 'Kalshi'), ('prophetx', 'ProphetX'), ('espn_pred', 'ESPN predictor')):
            d = src.get(key)
            if d and side in d and other in d:
                out.append([label, '%s %d%%' % (kc['team'], round(d[side] * 100)), verdict(d[side], d[other])])
        bp = (src.get('bettingpros') or {}).get('spread' if t == 'spread' else 'ml') or {}
        if side in bp and 'cover_p' in bp[side]:
            c = bp[side]['cover_p']
            what = 'covers' if t == 'spread' else 'wins'
            out.append(['BettingPros', '%s %s %d%%%s' % (kc['team'], what, round(c * 100),
                                                          (', rated %s/5' % bp[side]['rating']) if bp[side].get('rating') else ''),
                        verdict(c, 1 - c)])
    elif t == 'total':
        line = kc.get('line')
        bpt = (src.get('bettingpros') or {}).get('total') or {}
        ou = kc.get('ou')
        if ou in bpt and 'cover_p' in bpt[ou]:
            c = bpt[ou]['cover_p']
            out.append(['BettingPros', '%s %s hits %d%%%s' % (ou, bpt[ou].get('line', ''), round(c * 100),
                                                            (', rated %s/5' % bpt[ou]['rating']) if bpt[ou].get('rating') else ''),
                        verdict(c, 1 - c)])
        for b, label in (('fd', 'FanDuel'), ('dk', 'DraftKings')):
            s = (src.get('lines') or {}).get(b) or {}
            if 'tot_over' in s:
                out.append([label + ' total', '%g' % s['tot_over'][0], 'neutral'])
                break
    return out


def show(path):
    picks = json.load(open(path, encoding='utf-8'))
    games = json.load(open(os.path.join(G, 'games.json'), encoding='utf-8'))
    seen = set()
    for p in picks.get('picks', []):
        kc = p.get('kc') or {}
        sp = (p['sp'] or '').lower()
        names = [kc.get('team'), kc.get('opp')] + list(kc.get('teams') or [])
        g = find_game(games, sp, names)
        if not g:
            continue
        if not p.get('game'):
            p['game'] = '%s @ %s' % (g['away'], g['home'])
        if not p.get('time'):
            p['time'] = et(g['start'])
        if not p.get('tv') and g.get('tv'):
            p['tv'] = g['tv']
        if g['state'] == 'in' or g['state'] == 'post':
            p.setdefault('status', g['status'])
        if sp in PATH and not g['src'].get('espn_pred') and g['id'] not in seen:
            attach_predictor(g)
        s = sites_for(p, g)
        if s and not p.get('sites'):
            p['sites'] = s
        if kc.get('player') and kc.get('t') in ('prop', 'atd', 'atg'):
            stt = injury_status(games, sp, kc['player'])
            if stt:
                print('INJURY: %s is listed %s on ESPN%s' % (kc['player'], stt, ' - do not bet this prop' if is_out(stt) else ''))
        if g['id'] in seen:
            continue
        seen.add(g['id'])
        L = g['src'].get('lines') or {}
        print('== %s: %s @ %s | %s | %s' % (sp.upper(), g['away'], g['home'], et(g['start']), g['status']))
        for b in ('fd', 'dk'):
            s_ = L.get(b)
            if s_:
                print('  %s ML %s/%s  spread %s/%s  total %s/%s' % (b.upper(), fmt_am(s_.get('ml_away')), fmt_am(s_.get('ml_home')),
                                                                   s_.get('sp_away'), s_.get('sp_home'), s_.get('tot_over'), s_.get('tot_under')))
        if g.get('espn_line'):
            print('  ESPN line: %s total %s (%s)' % (g['espn_line'], g.get('espn_total'), g.get('espn_provider')))
        if g['src'].get('bettingpros'):
            print('  bettingpros: ' + json.dumps(g['src']['bettingpros'], separators=(',', ':'))[:400])
        for k in ('polymarket', 'kalshi', 'prophetx', 'espn_pred'):
            if g['src'].get(k):
                print('  %s (away/home): %s/%s' % (k, g['src'][k].get('away'), g['src'][k].get('home')))
        if g.get('injuries'):
            print('  injuries: ' + '; '.join(g['injuries']))
        gl = g['src'].get('goalies')
        if gl:
            print('  goalies: ' + '; '.join('%s %s %s (sv %s)' % (k, v['name'], v['status'], v['sv']) for k, v in gl.items()))
        for k, v in (g['src'].get('pages') or {}).items():
            print('  [%s] %s' % (k, v[:330]))
    json.dump(picks, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    print('(auto-filled game, time, tv and sites on picks.json where empty; judge the [page] excerpts yourself and add them to sites)')


def props(player, sport, stat=None, line=None):
    key = os.environ.get('ODDS_API_KEY', '')
    if not key:
        print('no ODDS_API_KEY')
        return
    q = {'league': SHARP_LEAGUE[sport], 'sportsbook': 'fanduel,draftkings', 'market': 'props', 'player_name': player, 'limit': 100}
    j = json.loads(http('https://api.sharpapi.io/api/v1/odds?' + urllib.parse.urlencode(q, safe=','), {'X-API-Key': key}, 30))
    want = STATS_PROP.get(stat) if stat else None
    n = 0
    for r in j.get('data', []):
        if want and r.get('market_type') != want:
            continue
        if line is not None and r.get('line') is not None and abs(float(r['line']) - line) > 1e-9:
            continue
        print('%s %s %s %s line %s %s%s' % (r.get('sportsbook'), r.get('player_name'), r.get('market_type'), r.get('selection_type'),
                                            r.get('line'), fmt_am(r.get('odds_american')), ' (live)' if r.get('is_live') else ''))
        n += 1
    if not n:
        print('no match; markets seen: %s' % sorted({r.get('market_type') for r in j.get('data', [])}))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('fetch')
    f.add_argument('--sports', required=True)
    f.add_argument('--date', default='')
    s = sub.add_parser('show')
    s.add_argument('picks')
    pr = sub.add_parser('props')
    pr.add_argument('player')
    pr.add_argument('--sport', default='nba')
    pr.add_argument('--stat', default='')
    pr.add_argument('--line', type=float, default=None, help='only rows at this exact line')
    a = ap.parse_args()
    if a.cmd == 'fetch':
        date = datetime.date.fromisoformat(a.date) if a.date else datetime.datetime.now(ET).date()
        fetch([x.strip() for x in a.sports.split(',') if x.strip()], date)
    elif a.cmd == 'show':
        show(a.picks)
    else:
        props(a.player, a.sport, a.stat or None, a.line)


if __name__ == '__main__':
    main()
