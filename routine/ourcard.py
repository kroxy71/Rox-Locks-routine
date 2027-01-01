#!/usr/bin/env python3
"""Rox Locks Picks: our own picks card (Keith, Dec 29 2026).

  python3 routine/ourcard.py --repo . --out /tmp/kc/our [--day YYYY-MM-DD] [--nhl-day YYYY-MM-DD]

Reads the Sharp Sheet lists (sheet/data/<sport>_top10.json), our anytime goals (data/nhl_picks.json, the one goal list)
and the Value finder (sheet/data/value.json). Writes into --out:
  card.html   the "Our picks" email section (inline styles, works in Gmail)
  card.txt    the same as plain text
  card_kc.png   KingCap's picks (with --kc picks.json): by sport, his quote under each pick, leans on one card
  card_rl.png   our picks in the same layout, by sport (card_rl_2.png ... when one image would be too tall)
                Images need Pillow; without it there are none and the email still goes out.
  card.json   the picks used, with counts
NFL and college picks are ON TRIAL (Dec 29: 3-15 and 1-5; projection test pending) and are left out until they pass.
Prints 'picks N' (0 = nothing of ours today). Standard library + optional Pillow.
"""
import argparse
import datetime
import html
import json
import os

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo('America/New_York')
except Exception:  # pragma: no cover
    ET = None

SPORTS = ('nhl', 'nba')          # in the email; nfl / ncaaf join after they pass the season test
ON_TRIAL = ('nfl', 'ncaaf')
BOOK = {'draftkings': 'DraftKings', 'fanduel': 'FanDuel', 'betmgm': 'BetMGM', 'williamhill_us': 'Caesars', 'betrivers': 'BetRivers',
        'fanatics': 'Fanatics', 'espnbet': 'ESPN BET', 'betonlineag': 'BetOnline', 'lowvig': 'LowVig', 'pinnacle': 'Pinnacle'}
STAT = {'shots': 'shots on goal', 'pts': 'points', 'reb': 'rebounds', 'ast': 'assists', 'threes': 'made threes',
        'rush': 'rushing yards', 'rec': 'receiving yards', 'td': 'anytime TD', 'pass': 'passing yards', 'rr': 'rush + rec yards'}


def pname(p):
    """the row's name: the player, or for a game bet (Jan 1 2027: football moneylines / totals once they pass the backtest) the team or game"""
    if p.get('kind') == 'ml':
        return p.get('team', '')
    if p.get('kind') == 'total':
        return '%s @ %s' % (p.get('away', ''), p.get('home', ''))
    return p.get('name', '')
TIER = {'likely': 'MOST LIKELY', 'threes': 'THREES', 'value': 'VALUE', 'goal': 'ANYTIME GOAL'}
DISCLAIMER = 'For entertainment. 21+. No guarantee. Gamble responsibly: 1-800-GAMBLER.'
E = html.escape

# Arctic colours (the site's theme)
BG, PANEL, LINE, ICE, TEXT, MUTED, GOOD = '#0b1622', '#12233a', '#24405f', '#7fd3ff', '#eaf4ff', '#8fa8c2', '#5be3a4'


def load(path, default=None):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return default


def today_et():
    return datetime.datetime.now(ET).date().isoformat()


def bet_text(p):
    k, need = p.get('kind'), p.get('need')
    if k == 'goal':
        return 'Anytime goal'
    if k == 'td':
        return 'Anytime TD'
    if k == 'ml':
        return 'Moneyline (to win)'
    if k == 'total':
        return '%s %s points' % ('Over' if p.get('side') == 'over' else 'Under', p.get('line'))
    if isinstance(need, (int, float)):
        return 'Over %s %s' % (('%g' % (need - 0.5)), STAT.get(k, k))
    return STAT.get(k, k)


def reason(p):
    out = []
    r10 = p.get('r10')
    if r10 and r10[1]:
        out.append('%d of last %d' % (r10[0], r10[1]))
    rs = p.get('rs')
    if rs and rs[1]:
        out.append('%d of %d this season' % (rs[0], rs[1]))
    g10 = p.get('g10')
    if g10 and g10[1]:
        out.append('%d goals in last %d' % (g10[0], g10[1]))
    if p.get('xs') and p.get('kind') == 'shots':
        out.append('projected %.1f shots' % p['xs'])
    return ' \u00b7 '.join(out[:2])


def rec_line(label, n, hits, units):
    if not n:
        return None
    return '%s %d-%d, %+.1fu' % (label, hits, n - hits, units)


def goal_list(repo, day):
    """our anytime goals (one list since Dec 29): data/nhl_picks.json picks saved for day, and its record since 'from'"""
    d = load(os.path.join(repo, 'data', 'nhl_picks.json'), {}) or {}
    bets = d.get('bets') or []
    out = []
    for b in bets:
        if b.get('date') != day:
            continue
        name = b.get('title', '').replace(' anytime goal', '')
        lg = (b.get('legs') or [{}])[0].get('spec') or {}
        p = b.get('p')
        out.append({'sp': 'nhl', 'kind': 'goal', 'tier': 'goal', 'name': name, 'team': lg.get('team', ''),
                    'odds': b.get('last') or b.get('odds'), 'book': 'draftkings', 'p': p, 'res': b.get('res'), 'eid': b.get('eid'),
                    'why': (b.get('note') or '').split(' Last 5: ')[-1].split(' \u00b7 ')[0] if 'Last 5:' in (b.get('note') or '') else ''})
    w = l = 0
    units = 0.0
    for b in bets:
        if b.get('date', '') >= d.get('from', '') and b.get('res') in ('win', 'loss'):
            if b['res'] == 'win':
                w += 1
            else:
                l += 1
            units += (b.get('profit') or 0) / float(b.get('stake') or 10)
    return out, (w, l, units)


def build(repo, day, nhl_day=None):
    picks, recs = [], []
    for sp in SPORTS:
        d = load(os.path.join(repo, 'sheet', 'data', '%s_top10.json' % sp), {}) or {}
        want = nhl_day if (sp == 'nhl' and nhl_day) else day
        src = None
        if d.get('day') == want and d.get('picks'):
            src = d['picks']
        else:
            for n in d.get('nights') or []:
                if n.get('day') == want and n.get('picks'):
                    src = n['picks']
        for p in src or []:
            if p.get('kind') == 'goal':
                continue          # goals come from the one goal list
            picks.append(dict(p, sp=sp, name=pname(p)))
        t = (d.get('record') or {}).get('tot') or {}
        if sp == 'nhl':
            recs.append(rec_line('NHL shots picks', t.get('pick_shots_n'), t.get('pick_shots_hits', 0), t.get('pick_shots_profit', 0)))
        else:
            recs.append(rec_line(sp.upper() + ' picks', t.get('pick_n'), t.get('pick_hits', 0), t.get('pick_profit', 0)))
    goals, (gw, gl, gu) = goal_list(repo, nhl_day or day)
    picks += goals
    if gw + gl:
        recs.append('Anytime goals %d-%d, %+.1fu' % (gw, gl, gu))
    v = load(os.path.join(repo, 'sheet', 'data', 'value.json'), {}) or {}
    values = []
    if v.get('today') == day:
        for f in sorted((v.get('flags') or []) + (v.get('props') or []), key=lambda f: -(f.get('edge') or 0))[:3]:
            values.append(f)
    order = {'likely': 0, 'threes': 1, 'goal': 1, 'td': 1, 'value': 2}
    picks.sort(key=lambda p: (SPORTS.index(p['sp']) if p['sp'] in SPORTS else 9, order.get(p.get('tier'), 5), -(p.get('p') or 0)))
    return picks, values, [r for r in recs if r]


def odds_s(o):
    o = str(o or '')
    return o if o.startswith(('+', '-')) else ('+' + o if o else '')


def value_text(f):
    who = f.get('player') or f.get('team') or f.get('sel') or ''
    bet = f.get('bet') or f.get('label') or f.get('market') or ''
    return ('%s %s' % (who, bet)).strip(), odds_s(f.get('odds') or f.get('price')), BOOK.get(f.get('book'), f.get('book') or ''), f.get('edge')


def html_section(day, picks, values, recs):
    dt = datetime.date.fromisoformat(day)
    head = ("<div style='background:%s;border-radius:16px;padding:18px 16px;margin:18px 0;font-family:Segoe UI,Helvetica,Arial,sans-serif;color:%s'>"
            "<div style='font-size:12px;letter-spacing:2px;color:%s;font-weight:700'>ROX LOCKS \u00b7 OUR PICKS</div>"
            "<div style='font-size:22px;font-weight:800;margin:2px 0 12px'>%s</div>") % (BG, TEXT, ICE, E(dt.strftime('%A, %b ') + str(dt.day)))
    rows = []
    for p in picks:
        chance = '%d%%' % round(100 * p['p']) if p.get('p') else ''
        rows.append(
            "<div style='background:%s;border:1px solid %s;border-radius:12px;padding:10px 12px;margin:0 0 8px'>"
            "<div style='font-size:11px;font-weight:700;letter-spacing:1px;color:%s'>%s \u00b7 %s</div>"
            "<table role='presentation' width='100%%' style='border-collapse:collapse'><tr>"
            "<td style='font-size:17px;font-weight:700;color:%s;padding:2px 0'>%s <span style='color:%s;font-weight:400;font-size:13px'>%s</span></td>"
            "<td align='right' style='font-size:17px;font-weight:800;color:%s;white-space:nowrap'>%s</td></tr>"
            "<tr><td style='font-size:14px;color:%s'>%s</td><td align='right' style='font-size:12px;color:%s;white-space:nowrap'>%s</td></tr></table>"
            "<div style='font-size:12px;color:%s;margin-top:3px'>Our chance <b style='color:%s'>%s</b>%s</div></div>"
            % (PANEL, LINE, ICE, E(p['sp'].upper()), E(TIER.get(p.get('tier'), '')), TEXT, E(p.get('name', '')), MUTED,
               E(p.get('team', '') + (' vs ' + p['opp'] if p.get('opp') else '')), GOOD, E(odds_s(p.get('odds'))),
               TEXT, E(bet_text(p)), MUTED, E(BOOK.get(p.get('book'), p.get('book') or '')), MUTED, GOOD, chance,
               (' \u00b7 ' + E(p.get('why') or reason(p))) if (p.get('why') or reason(p)) else ''))
    if not rows:
        rows.append("<div style='color:%s;font-size:14px'>No picks of ours tonight: nothing passed our rules.</div>" % MUTED)
    val = ''
    if values:
        val = "<div style='font-size:12px;letter-spacing:2px;color:%s;font-weight:700;margin:14px 0 6px'>VALUE FINDER</div>" % ICE
        for f in values:
            t, o, b, e = value_text(f)
            val += ("<div style='font-size:14px;color:%s;margin:0 0 4px'>%s <b style='color:%s'>%s</b> %s%s</div>"
                    % (TEXT, E(t), GOOD, E(o), E(b), (' \u00b7 %+.1f%% vs fair' % (100 * e)) if e else ''))
    foot = ("<div style='border-top:1px solid %s;margin-top:12px;padding-top:8px;font-size:12px;color:%s'>%s%s</div></div>"
            % (LINE, MUTED, ('Record: ' + E(' \u00b7 '.join(recs)) + '<br>') if recs else '', E(DISCLAIMER)))
    return head + ''.join(rows) + val + foot


def text_section(day, picks, values, recs):
    L = ['OUR PICKS (Rox Locks)']
    for p in picks:
        L.append('[%s] %s: %s %s (%s %s), our chance %s%s' % (
            p['sp'].upper(), TIER.get(p.get('tier'), ''), p.get('name', ''), bet_text(p), odds_s(p.get('odds')),
            BOOK.get(p.get('book'), p.get('book') or ''), '%d%%' % round(100 * p['p']) if p.get('p') else '?',
            ('; ' + (p.get('why') or reason(p))) if (p.get('why') or reason(p)) else ''))
    if not picks:
        L.append('No picks of ours tonight: nothing passed our rules.')
    for pl in make_parlays(picks):
        L.append('Parlay (%s, %s, $%d pays %s): %s' % (pl['kind'], pl['odds'], pl['stake'], money(pl['pays']),
                 ' + '.join('%s %s' % (x['name'], x['bet']) for x in pl['legs'])))
    for f in values:
        t, o, b, e = value_text(f)
        L.append('Value finder: %s %s %s' % (t, o, b))
    if recs:
        L.append('Record: ' + ' | '.join(recs))
    L.append(DISCLAIMER)
    return '\n'.join(L)


def font(size, bold=False):
    from PIL import ImageFont
    names = (['segoeuib.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'] if bold else ['segoeui.ttf', 'arial.ttf', 'DejaVuSans.ttf'])
    for n in names:
        for d in ('', 'C:/Windows/Fonts/', '/usr/share/fonts/truetype/dejavu/'):
            try:
                return ImageFont.truetype(d + n, size)
            except Exception:
                pass
    return ImageFont.load_default()


CONV_COL = {'High': GOOD, 'Medium': '#ffd166', 'Low': MUTED}
CONV_WORD = {'High': 'HIGH', 'Medium': 'MEDIUM', 'Low': 'LOW'}
GOLD = '#ffc21a'
HIT_C, MISS_C = '#4ade80', '#ff6b6b'
RES = {'hit': (HIT_C, '#123a2a'), 'miss': (MISS_C, '#3d1a22'), 'push': (MUTED, PANEL)}
# one colour per sport, used for its section bar and every label in it
SP_COL = {'PARLAY': '#ffc21a', 'NFL': '#5b8cff', 'NCAAF': '#d9a066', 'NHL': '#53d8f0', 'NBA': '#ff8a3d', 'MLB': '#b07cff', 'NCAAB': '#f06292'}
SP_NAME = {'NFL': 'NFL', 'NCAAF': 'COLLEGE FOOTBALL', 'NHL': 'NHL', 'NBA': 'NBA', 'MLB': 'MLB', 'NCAAB': 'COLLEGE BASKETBALL'}
SP_ORDER = ['NFL', 'NCAAF', 'NBA', 'NHL', 'NCAAB', 'MLB']
BOOKS = ('FanDuel', 'DraftKings', 'BetMGM', 'Caesars', 'ESPN BET', 'Fanatics', 'BetRivers')
# Dec 31 (Keith): one section per sport AND card ("NHL - MOST SOG", "NHL - ANYTIME GOALS", "NBA - THREES" ...)
SEC_TITLE = {('NHL', 'likely'): 'MOST SOG', ('NHL', 'goal'): 'ANYTIME GOALS', ('NHL', 'value'): 'SOG VALUE',
             ('NBA', 'threes'): 'THREES', ('NBA', 'value'): 'VALUE BETS'}
NBA_STAT = {'pts': 'POINTS', 'reb': 'REBOUNDS', 'ast': 'ASSISTS', 'threes': 'THREES'}
FB_TITLE = {'likely': 'MOST LIKELY', 'td': 'ANYTIME TD', 'value': 'VALUE'}
STAKE = 20          # Dec 31 (Keith): every one of our bets shown as a simulated $20 bet
# how the bet stands out on our rows (Dec 31 test, Keith picks one): A = coloured pill, B = the bet first and big, C = tinted bar
STYLE = os.environ.get('RL_CARD_STYLE', 'A')   # Dec 31: Keith chose A, the bright pill


def sec_title(sp, tier, kinds=()):
    if sp == 'NBA' and tier == 'likely':
        ks = [NBA_STAT.get(k, str(k).upper()) for k in dict.fromkeys(kinds)] or ['POINTS']
        return ' & '.join(ks) if len(ks) <= 2 else 'POINTS, REBOUNDS & ASSISTS'
    if sp in ('NFL', 'NCAAF'):
        return FB_TITLE.get(tier, TIER.get(tier, ''))
    return SEC_TITLE.get((sp, tier)) or TIER.get(tier, '')


def dec_odds(odds):
    try:
        o = int(str(odds).replace('+', '').replace('\u2212', '-'))
    except (TypeError, ValueError):
        return None
    return 1 + o / 100.0 if o > 0 else 1 + 100.0 / -o if o < 0 else None


def money(x):
    x = round(x + 1e-9, 2)
    return ('$%d' % x) if abs(x - round(x)) < 0.005 else ('$%.2f' % x)


def pay20(odds):
    """what a $20 bet returns in total (stake + win) at these odds, e.g. -110 -> 38.18, +150 -> 50"""
    d = dec_odds(odds)
    return round(STAKE * d, 2) if d else None


def brand_font(size):
    """the eye-catching wordmark font: Anton (bundled), then Impact, Segoe UI Black, DejaVu bold"""
    from PIL import ImageFont
    # Anton (SIL Open Font License, routine/fonts/OFL.txt) ships with the repo, so the PC and the cloud routine draw the same
    for n in ('Anton-Regular.ttf', 'impact.ttf', 'seguibl.ttf', 'DejaVuSansCondensed-Bold.ttf'):
        for d in (os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts') + '/', '', 'C:/Windows/Fonts/', '/usr/share/fonts/truetype/dejavu/'):
            try:
                return ImageFont.truetype(d + n, size)
            except Exception:
                pass
    return font(size, True)


def short_game(g):
    """'Minnesota Timberwolves @ Denver Nuggets' -> 'Timberwolves @ Nuggets' (keeps short names as they are)"""
    if ' @ ' not in g or len(g) <= 26:
        return g
    return ' @ '.join(x.split()[-1] for x in g.split(' @ '))


def best_price(line):
    """'FanDuel +330, DraftKings +295 at 6:11 PM ET' -> ('+330', 'FanDuel'); the price that pays most"""
    import re
    best = None
    for book, o in re.findall(r'(%s)\s+([+-]\d{3,4})' % '|'.join(BOOKS), line or ''):
        n = int(o)
        dec = 1 + (n / 100.0 if n > 0 else 100.0 / -n)
        if best is None or dec > best[0]:
            best = (dec, o, book)
    return (best[1], best[2]) if best else ('', '')


def clean_quote(q):
    import re
    q = re.sub(r'\s*\[[\d:\-\u2013 ]+\]', '', q or '').strip()
    return ('KingCap: ' + q) if q else ''


def clean_ts(x):
    import re
    return re.sub(r'\s*\[[\d:\-\u2013 ]+\]', '', x or '').strip()


def kc_sections(picks):
    """KingCap's firm picks grouped by sport, High first inside each sport; a line or two of what he said under each"""
    order = {'High': 0, 'Medium': 1, 'Low': 2}
    groups = {}
    for p in picks:
        if p.get('lean'):
            continue
        conv = p.get('conf') or p.get('conv') or 'Medium'
        o, book = best_price(p.get('line', '') or p.get('live_odds', ''))
        sp = (p.get('sp') or '').upper()
        notes = [x for x in [clean_quote(p.get('quote'))] if x]
        if p.get('shown'):
            notes.append('Shown on his bet slip.')
        groups.setdefault(sp, []).append((order.get(conv, 1), {
            'label': (p.get('cat') or '').upper(), 'name': p.get('bet', ''),
            'sub': ' \u00b7 '.join(x for x in [short_game(p.get('game', '')), p.get('time', '')] if x),
            'notes': notes, 'right': o or 'No price', 'rcol': GOOD if o else MUTED, 'tag': CONV_WORD.get(conv, 'MEDIUM'),
            'tagcol': CONV_COL.get(conv, MUTED), 'rsub': book or 'no line given', 'rsubcol': MUTED}))
    return [{'sp': sp, 'rows': [r for _, r in sorted(groups[sp], key=lambda x: x[0])]}
            for sp in sorted(groups, key=lambda k: SP_ORDER.index(k) if k in SP_ORDER else 99)]


def our_sections(picks):
    """our picks, one section per sport and card (Dec 31): the game on the small top line, the player, the bet highlighted,
    the price with what a $20 bet pays under it"""
    out, kinds = {}, {}
    for p in picks:
        sp = p['sp'].upper()
        key = (sp, p.get('tier') or '')
        n1 = p.get('why') or reason(p)
        if p.get('kind') == 'goal' and n1:
            n1 = 'Last 5 games: ' + n1
        elif n1:
            n1 = 'Hit ' + n1
        n2 = ''
        if p.get('p') and not p.get('price') and p.get('odds'):
            d = dec_odds(p['odds'])
            if d:
                p = dict(p, price=1 / d)
        # Dec 31 (Keith): no "our chance vs the price" line any more; the chance is in the tag, the payout under the price
        opp = ((' @ ' if p.get('home') is False else ' vs ') + p['opp']) if p.get('opp') else ''
        pay = pay20(p.get('odds'))
        out.setdefault(key, []).append({'label': (p.get('team', '') + opp).strip(), 'name': p.get('name', ''), 'bet': bet_text(p),
                                        'team': p.get('team', ''), 'sub': '%s \u00b7 %s%s' % (bet_text(p), p.get('team', ''), opp),
                                        'notes': [x for x in (n1, n2) if x],
                                        'right': odds_s(p.get('odds')), 'rcol': GOOD,
                                        'rsub': ('$%d pays %s' % (STAKE, money(pay))) if pay else '', 'rsubcol': TEXT,
                                        'tag': ('%d%% CHANCE' % round(100 * p['p'])) if p.get('p') else '', 'tagcol': ICE})
        kinds.setdefault(key, []).append(p.get('kind'))
    keys = sorted(out, key=lambda k: (SP_ORDER.index(k[0]) if k[0] in SP_ORDER else 99, {'likely': 0, 'threes': 1, 'goal': 1, 'td': 1, 'value': 2}.get(k[1], 5)))
    return [{'sp': k[0], 'title': '%s - %s' % (SP_NAME.get(k[0], k[0]), sec_title(k[0], k[1], kinds[k])), 'rows': out[k]} for k in keys]


# ---------- pre-game sims (Jan 1 2027, Keith): one line per game we have picks on ----------
def sim_section(repo, day, picks, most=8):
    rows, seen = [], set()
    want = {(p.get('sp'), str(p.get('gid') or p.get('eid') or '')) for p in picks}
    for sp in SPORTS + ('nfl', 'ncaaf'):    # football's picks aren't in the email yet, but its game sims are (up to 4 a sport, soonest first)
        d = load(os.path.join(repo, 'sheet', 'data', '%s_top10.json' % sp), {}) or {}
        if d.get('day') != day:
            continue
        fb = sp in ('nfl', 'ncaaf') and sp not in SPORTS
        n_sp = 0
        for g in sorted(d.get('games') or [], key=lambda g: g.get('start') or ''):
            s_ = (g.get('gm') or {}).get('sim') if sp == 'nhl' else g.get('sim')
            gid = str(g.get('id') or g.get('gid') or '')
            if not s_ or not s_.get('story') or (sp, gid) in seen or (not fb and (sp, gid) not in want) or (fb and (n_sp >= 4 or g.get('state') == 'post')):
                continue
            n_sp += 1
            seen.add((sp, gid))
            bits = s_['story'].split(' \u00b7 ')
            rows.append({'label': '%s \u00b7 %s @ %s' % (sp.upper(), g.get('away', ''), g.get('home', '')), 'name': bits[0], 'bet': '',
                         'sub': ' \u00b7 '.join(bits[1:3]), 'notes': [' \u00b7 '.join(bits[3:])] if len(bits) > 3 else [],
                         'right': '', 'rcol': TEXT, 'rsub': '', 'rsubcol': TEXT, 'tag': 'SIM', 'tagcol': ICE})
    rows = rows[:most]
    return {'sp': 'SIM', 'title': 'GAME SIMS - WHAT OUR MODEL SEES', 'rows': rows} if rows else None


# ---------- parlays (Dec 31, Keith): two a night from our picks, a $20 bet each, graded the next morning ----------
def game_key(p):
    return '%s:%s' % (p.get('sp'), p.get('gid') or p.get('eid') or '-'.join(sorted(x for x in (p.get('team'), p.get('opp')) if x)) or p.get('name'))


def leg_of(p):
    return {'sp': p.get('sp'), 'name': p.get('name', ''), 'kind': p.get('kind'), 'need': p.get('need'), 'bet': bet_text(p),
            'team': p.get('team', ''), 'odds': odds_s(p.get('odds')), 'p': round(p['p'], 3), 'game': game_key(p), 'pid': p.get('pid')}


def make_parlays(picks):
    """SAFER 2-LEG: the two likeliest picks from different games. BIGGER 3-LEG: three picks from different games, each 30%+
    by our numbers, paying about +250 to +700 together, with the best our-chance x payout. Our chance treats the legs as independent (different games)."""
    import itertools
    c = [p for p in picks if p.get('p') and dec_odds(p.get('odds'))]
    out = []

    def pack(kind, legs):
        d, pr = 1.0, 1.0
        for x in legs:
            d *= dec_odds(x['odds'])
            pr *= x['p']
        am = ('+%d' % round((d - 1) * 100)) if d >= 2 else ('-%d' % round(100 / (d - 1)))
        return {'kind': kind, 'legs': [leg_of(x) for x in legs], 'odds': am, 'dec': round(d, 4), 'p': round(pr, 3),
                'pays': round(STAKE * d, 2), 'stake': STAKE}
    best = None
    for a, b in itertools.combinations(c, 2):
        if game_key(a) != game_key(b):
            sc = a['p'] * b['p']
            if best is None or sc > best[0]:
                best = (sc, [a, b])
    if best:
        out.append(pack('2-leg', best[1]))
    best = None
    for t in itertools.combinations([x for x in c if x['p'] >= 0.30], 3):
        if len({game_key(x) for x in t}) < 3:
            continue
        d = dec_odds(t[0]['odds']) * dec_odds(t[1]['odds']) * dec_odds(t[2]['odds'])
        if not 3.5 <= d <= 8.0:          # about +250 to +700: bigger, not a lottery ticket
            continue
        ev = t[0]['p'] * t[1]['p'] * t[2]['p'] * d
        if best is None or ev > best[0]:
            best = (ev, list(t))
    if best:
        out.append(pack('3-leg', best[1]))
    return out


PARLAY_NAME = {'2-leg': 'SAFER 2-LEG PARLAY', '3-leg': 'BIGGER 3-LEG PARLAY', 'yolo': 'YOLO PARLAY'}

# ---------- the YOLO parlay (Dec 31, Keith): our picks + KingCap's + the cappers', 6+ legs, +300 or more ----------
KC_STAT = {'shots': 'sog', 'pts': 'points', 'reb': 'rebounds', 'ast': 'assists', 'threes': 'threes', 'rec': 'recYds', 'rush': 'rushYds', 'pass': 'passYds'}
CAP_STAT = {'sog': 'sog', 'shots': 'sog', 'pts': 'points', 'points': 'points', 'reb': 'rebounds', 'rebounds': 'rebounds', 'ast': 'assists',
            'assists': 'assists', 'threes': 'threes', '3pm': 'threes', 'pra': 'pra', 'recyds': 'recYds', 'rushyds': 'rushYds', 'rec': 'rec',
            'passyds': 'passYds', 'pts_nhl': 'points'}
STAT_WORD = {'sog': 'shots on goal', 'points': 'points', 'rebounds': 'rebounds', 'assists': 'assists', 'threes': 'made threes', 'pra': 'pts+reb+ast',
             'recYds': 'receiving yards', 'rushYds': 'rushing yards', 'rec': 'receptions', 'passYds': 'passing yards'}


def _fold(x):
    import unicodedata
    return ''.join(ch for ch in unicodedata.normalize('NFKD', x or '').lower() if ch.isalnum() or ch == ' ').strip()


def _ykey(c):
    sp, spec = c['sp'], c['spec']
    who = _fold(spec.get('player') or spec.get('team') or c['name']).split()
    return (sp, who[-1] if who else '', spec.get('t'), spec.get('stat') or '')


def yolo_candidates(day, picks, kc_picks=None, cappers=None):
    """every bet for `day` with a price: ours (our model's chance), KingCap's and the active cappers' singles (the price's own
    chance, vig taken off, nudged by the capper's graded leg record). Bets several sources are on are merged and get a bonus."""
    C = []
    for p in picks:
        k = p.get('kind')
        if not p.get('p') or not dec_odds(p.get('odds')):
            continue
        if k == 'goal':
            spec = {'t': 'atg', 'player': p['name']}
        elif k == 'td':
            spec = {'t': 'atd', 'player': p['name']}
        elif KC_STAT.get(k) and p.get('need'):
            spec = {'t': 'prop', 'player': p['name'], 'stat': KC_STAT[k], 'ou': 'over', 'line': p['need'] - 0.5}
        else:
            continue
        C.append({'src': ['Rox Locks'], 'ours': True, 'sp': p['sp'], 'name': p['name'], 'bet': bet_text(p), 'odds': odds_s(p['odds']),
                  'p': float(p['p']), 'spec': spec, 'game': game_key(p)})
    for k in kc_picks or []:
        kc = k.get('kc') or {}
        o, _ = best_price(k.get('line', '') or k.get('live_odds', ''))
        if not kc.get('t') or not dec_odds(o) or k.get('lean'):
            continue
        nm = kc.get('player') or kc.get('team') or k.get('bet', '')
        bet = k.get('bet', '')
        if nm and bet.lower().startswith(nm.lower()):
            bet = bet[len(nm):].strip()
        C.append({'src': ['KingCap'], 'sp': (k.get('sp') or kc.get('sp') or '').lower(), 'name': nm, 'bet': bet or k.get('bet', ''),
                  'odds': o, 'p': 0.955 / dec_odds(o) * (1.04 if (k.get('conv') or k.get('conf')) == 'High' else 1.0),
                  'spec': dict(kc), 'game': ''})
    cj = cappers or {}
    active = {c for c, v in (cj.get('cappers') or {}).items() if not v.get('dropped')}
    form = {}
    for b in cj.get('bets') or []:
        for lg in b.get('legs') or []:
            if lg.get('res') in ('hit', 'miss'):
                f = form.setdefault(b['capper'], [0, 0])
                f[0] += lg['res'] == 'hit'
                f[1] += 1
    backers = {}
    for b in cj.get('bets') or []:
        if b.get('date') != day or b.get('capper') not in active:
            continue
        name = (cj['cappers'].get(b['capper']) or {}).get('name', b['capper'])
        for lg in b.get('legs') or []:
            sp_ = lg.get('spec') or {}
            sp = (sp_.get('sp') or '').lower()
            if sp_.get('k') == 'p' and CAP_STAT.get(str(sp_.get('stat', '')).lower()) and sp_.get('min'):
                spec = {'t': 'prop', 'player': sp_.get('player'), 'stat': CAP_STAT[str(sp_['stat']).lower()], 'ou': 'over', 'line': sp_['min'] - 0.5}
                if sp == 'nhl' and spec['stat'] == 'points' and 'goal' in lg.get('text', '').lower():
                    spec = {'t': 'atg', 'player': sp_.get('player')}
            elif sp_.get('k') == 'td' and sp_.get('players'):
                spec = {'t': 'atd', 'player': sp_['players'][0]}
            elif sp_.get('k') in ('g', 'goal') and (sp_.get('player') or sp_.get('players')):
                spec = {'t': 'atg', 'player': sp_.get('player') or sp_['players'][0]}
            else:
                continue
            if 'goal' in lg.get('text', '').lower() and sp == 'nhl' and spec['t'] == 'prop' and spec['stat'] == 'points':
                spec = {'t': 'atg', 'player': spec['player']}
            c = {'src': [name], 'sp': sp, 'name': spec['player'], 'spec': spec, 'game': ''}
            backers.setdefault(_ykey(c), set()).add(name)
            if len(b.get('legs') or []) == 1 and dec_odds(b.get('odds')):
                f = form.get(b['capper'], [0, 0])
                rate = (f[0] + 11.0) / (f[1] + 20.0)
                adj = min(1.08, max(0.92, (rate / 0.55) ** 0.5))
                txt = lg.get('text', '')
                bet = txt[len(spec['player']):].strip() if txt.lower().startswith(str(spec['player']).lower()) else txt
                C.append(dict(c, bet=bet, odds=odds_s(b['odds']), p=0.955 / dec_odds(b['odds']) * adj))
    merged = {}
    for c in C:
        k = _ykey(c)
        if k in merged:
            m = merged[k]
            m['src'] = list(dict.fromkeys(m['src'] + c['src']))
            if c.get('ours'):
                m.update({x: c[x] for x in ('p', 'bet', 'odds', 'spec', 'game', 'name')}, ours=True)
            elif not m.get('ours') and dec_odds(c['odds']) > dec_odds(m['odds']):
                m['odds'] = c['odds']
        else:
            merged[k] = dict(c)
    out = []
    for k, m in merged.items():
        allsrc = list(dict.fromkeys(m['src'] + sorted(backers.get(k, set()) - set(m['src']))))
        n = len(allsrc)
        m['backers'] = n
        m['src'] = allsrc
        m['score'] = min(0.97, m['p'] + 0.025 * min(n - 1, 3))
        out.append(m)
    return out


def make_yolo(day, picks, kc_picks=None, cappers=None, legs=6, most=8):
    """6+ legs, +300 or more: the likeliest bets of the day (agreement counts), one leg a player and a game, at least two of
    ours and two of KingCap's or the cappers' when there are that many"""
    C = sorted(yolo_candidates(day, picks, kc_picks, cappers), key=lambda c: -c['score'])
    take, players, games = [], set(), set()

    def ok(c):
        who = _ykey(c)[:2]
        return who not in players and not (c.get('game') and c['game'] in games)

    def add(c):
        take.append(c)
        players.add(_ykey(c)[:2])
        if c.get('game'):
            games.add(c['game'])
    for want, n in ((lambda c: c.get('ours'), 2), (lambda c: not c.get('ours'), 2)):
        for c in C:
            if sum(1 for t in take if want(t)) >= n:
                break
            if want(c) and ok(c) and c not in take:
                add(c)
    for c in C:
        if len(take) >= legs:
            break
        if c not in take and ok(c):
            add(c)
    d = 1.0
    for c in take:
        d *= dec_odds(c['odds'])
    for c in C:                       # still under +300: add the next likeliest legs, up to `most`
        if d >= 4.0 or len(take) >= most:
            break
        if c not in take and ok(c):
            add(c)
            d *= dec_odds(c['odds'])
    if len(take) < legs or d < 4.0:
        return None
    pr = 1.0
    for c in take:
        pr *= c['score']
    am = '+%d' % round((d - 1) * 100)
    return {'kind': 'yolo', 'odds': am, 'dec': round(d, 4), 'p': round(pr, 3), 'pays': round(STAKE * d, 2), 'stake': STAKE,
            'legs': [{'sp': c['sp'], 'name': c['name'], 'bet': c['bet'], 'odds': c['odds'], 'p': round(c['score'], 3), 'src': c['src'],
                      'backers': c['backers'], 'spec': c['spec'], 'kind': 'yolo', 'need': None} for c in take]}


def yolo_grade(day, pl, cache=None):
    """grades each leg from ESPN box scores with the KingCap tracker's grader (kctrack.py). Returns 'hit', 'miss' or None."""
    import sys as _s
    import tempfile
    old = list(_s.argv)
    try:
        _s.argv = ['kctrack', '-', cache or tempfile.mkdtemp(prefix='yolo_')]
        import kctrack
    finally:
        _s.argv = old
    res = []
    for lg in pl['legs']:
        r, _ = kctrack.grade(dict(lg['spec'], sp=lg['sp'], d=day))
        res.append(r)
    if 'LOSS' in res:
        return 'miss'
    if res and all(r in ('WIN', 'PUSH', 'VOID') for r in res) and 'WIN' in res:
        return 'hit'
    return None


def parlay_section(parlays, results=None):
    """the card section: one row per parlay, its legs listed, the combined price and what $20 pays (or won / lost)"""
    rows = []
    for i, pl in enumerate(parlays):
        st = (results or {}).get(i)
        r = {'label': PARLAY_NAME.get(pl['kind'], 'PARLAY') if pl['kind'] != 'yolo' else 'YOLO %d-LEG PARLAY (OURS + THE CAPPERS)' % len(pl['legs']),
             'name': '', 'legs': pl['legs'], 'wide': pl['kind'] == 'yolo',
             'right': pl['odds'], 'rcol': GOOD, 'rsub': '$%d pays %s' % (pl.get('stake', STAKE), money(pl['pays'])), 'rsubcol': TEXT,
             'tag': '%d%% CHANCE' % round(100 * pl['p']), 'tagcol': ICE, 'notes': []}
        if st in ('hit', 'miss'):
            _res_right(r, st)
            r['rsub'] = ('+' + money(pl['pays'] - pl.get('stake', STAKE))) if st == 'hit' else '\u2212$%d' % pl.get('stake', STAKE)
            r['rsubcol'] = HIT_C if st == 'hit' else MISS_C
            r['tag'] = '%s %s' % (pl['odds'], '%d-LEG' % len(pl['legs']))
            r['tagcol'] = HIT_C if st == 'hit' else MISS_C
        rows.append(r)
    return {'sp': 'PARLAY', 'title': 'ROX LOCKS PARLAYS - $%d EACH' % STAKE, 'rows': rows} if rows else None


def parlay_results(repo, day, parlays):
    """grade each parlay from its legs: our Sharp Sheet picks (hit) and our anytime goals (res). A leg not graded yet = pending."""
    hit = {}
    for sp in SPORTS:
        d = load(os.path.join(repo, 'sheet', 'data', '%s_top10.json' % sp), {}) or {}
        for n in (d.get('nights') or []) + ([d] if d.get('day') == day else []):
            if n.get('day') == day:
                for p in n.get('picks') or []:
                    if p.get('hit') is not None:
                        hit[(sp, pname(p), p.get('kind'), p.get('need'))] = bool(p['hit'])
    for b in (load(os.path.join(repo, 'data', 'nhl_picks.json'), {}) or {}).get('bets') or []:
        if b.get('date') == day and b.get('res') in ('win', 'loss'):
            hit[('nhl', b.get('title', '').replace(' anytime goal', ''), 'goal', 1)] = b['res'] == 'win'
    out = {}
    for i, pl in enumerate(parlays):
        if pl.get('kind') == 'yolo':
            try:
                r = yolo_grade(day, pl)
            except Exception:
                r = None
            if r:
                out[i] = r
            continue
        g = [hit.get((x['sp'], x['name'], x['kind'], x['need'] if x['kind'] != 'goal' else 1)) for x in pl['legs']]
        if any(v is False for v in g):
            out[i] = 'miss'
        elif g and all(v is True for v in g):
            out[i] = 'hit'
    return out


def saved_parlays(repo, day):
    """the parlays the picks email showed (data/our_parlays.json); if none were saved (an our-picks-only email), the same
    rule on that day's final picks"""
    for e in load(os.path.join(repo, 'data', 'our_parlays.json'), []) or []:
        if e.get('date') == day:
            return e.get('parlays') or []
    return make_parlays(build(repo, day)[0])


def units(odds, won):
    try:
        o = int(str(odds).replace('+', ''))
    except (TypeError, ValueError):
        return None
    return (o / 100.0 if o > 0 else 100.0 / -o) if won else -1.0


def res20(odds, won):
    """a $20 bet's result: '+$26.40' or '-$20'"""
    if not won:
        return '\u2212$%d' % STAKE
    p = pay20(odds)
    return ('+' + money(p - STAKE)) if p else ''


def _res_right(row, st):
    row['state'] = st
    row['right'] = {'hit': 'HIT', 'miss': 'MISS'}.get(st, 'PUSH')
    row['rcol'] = {'hit': HIT_C, 'miss': MISS_C}.get(st, MUTED)
    return row


def kc_result_sections(graded, kcpicks=None):
    """KingCap's graded picks for one day (render_results / kctrack fields: sp, t, conv, result or r, title, detail, cat),
    matched to that day's picks.json (bet, quote, line) when given"""
    import re
    order = {'hit': 0, 'miss': 1, 'push': 2}
    kp = kcpicks or []
    groups = {}
    for g in graded:
        res = (g.get('result') or g.get('r') or '').upper()
        st = {'WIN': 'hit', 'LOSS': 'miss', 'PUSH': 'push', 'VOID': 'push'}.get(res)
        if not st:
            continue
        name = g.get('title') or g.get('player') or g.get('team') or '/'.join(g.get('teams') or [])
        for t in g.get('teams') or []:   # 'New York Giants/Detroit Lions over 50.5' -> 'Giants/Lions over 50.5'
            if len(t.split()) > 1:
                name = name.replace(t, t.split()[-1])
        key = (g.get('player') or g.get('team') or '').lower() or (g.get('k', '').split('|')[4] if g.get('k', '').count('|') >= 4 else '').lower()
        m = next((p for p in kp if key and key.split('/')[0].split()[-1] in p.get('bet', '').lower()), None) if key else None
        if not m and g.get('k'):
            bits = [b for b in g['k'].split('|')[3:6] if b]
            m = next((p for p in kp if any(b.split('/')[0].split()[-1].lower() in p.get('bet', '').lower() for b in bits)), None)
        conv = g.get('conv') or (m or {}).get('conv') or 'Medium'
        o, book = best_price((m or {}).get('line', ''))
        notes = [x for x in [clean_quote((m or {}).get('quote'))] if x]
        sp = (g.get('sp') or (m or {}).get('sp') or '').upper()
        row = {'label': ((m or {}).get('cat') or g.get('cat') or '').upper(), 'name': (m or {}).get('bet') or name,
               'sub': ' \u00b7 '.join(x for x in [('Result: ' + g['detail']) if g.get('detail') else short_game((m or {}).get('game', '')),
                                                  (o + ' ' + book) if o else ''] if x),
               'notes': notes, 'tag': CONV_WORD.get(conv, 'MEDIUM'), 'tagcol': CONV_COL.get(conv, MUTED),
               'rsub': '', 'rsubcol': MUTED}
        if st == 'hit' and g.get('t') == 'atg':
            row['siren'] = True
        groups.setdefault(sp, []).append((order[st], _res_right(row, st)))
    secs = [{'sp': sp, 'rows': [x for _, x in sorted(groups[sp], key=lambda t: t[0])]}
            for sp in sorted(groups, key=lambda k: SP_ORDER.index(k) if k in SP_ORDER else 99)]
    rows = [x for sct in secs for x in sct['rows']]
    return secs, sum(x['state'] == 'hit' for x in rows), sum(x['state'] == 'miss' for x in rows)


def our_result_sections(repo, day):
    """our graded picks for one day: Sharp Sheet lists (hit / got) and our anytime goals (res)"""
    out, hits, miss, u, kinds = {}, 0, 0, 0.0, {}
    for sp in SPORTS:
        d = load(os.path.join(repo, 'sheet', 'data', '%s_top10.json' % sp), {}) or {}
        nights = (d.get('nights') or []) + ([d] if d.get('day') == day and not d.get('nights') else [])
        for n in nights:
            if n.get('day') != day:
                continue
            for p in n.get('picks') or []:
                if p.get('kind') == 'goal' or p.get('hit') is None:
                    continue
                p = dict(p, name=pname(p))
                st = 'hit' if p['hit'] else 'miss'
                un = units(p.get('odds'), p['hit'])
                hits += st == 'hit'
                miss += st == 'miss'
                u += un or 0
                need = p.get('need')
                got = p.get('got')
                n1 = ('Got %s %s (needed %s)' % (got, STAT.get(p.get('kind'), p.get('kind')), need)) if got is not None and need else \
                     ('Final %s' % got) if got is not None and p.get('kind') in ('ml', 'total') else ''
                n2 = 'Our chance was %d%%' % round(100 * p['p']) if p.get('p') else ''
                row = {'label': ('%s %s' % (odds_s(p.get('odds')), BOOK.get(p.get('book'), ''))).strip(), 'name': p.get('name', ''), 'bet': bet_text(p),
                       'sub': '%s \u00b7 %s %s' % (bet_text(p), odds_s(p.get('odds')), BOOK.get(p.get('book'), '')), 'notes': [x for x in (n1, n2) if x],
                       'tag': ('%+.2fu' % un) if un is not None else '', 'tagcol': HIT_C if st == 'hit' else MISS_C, 'rsub': res20(p.get('odds'), st == 'hit'),
                       'rsubcol': HIT_C if st == 'hit' else MISS_C}
                out.setdefault((sp.upper(), p.get('tier') or ''), []).append(_res_right(row, st))
                kinds.setdefault((sp.upper(), p.get('tier') or ''), []).append(p.get('kind'))
    g = load(os.path.join(repo, 'data', 'nhl_picks.json'), {}) or {}
    for b in g.get('bets') or []:
        if b.get('date') != day or b.get('res') not in ('win', 'loss'):
            continue
        st = 'hit' if b['res'] == 'win' else 'miss'
        un = (b.get('profit') or 0) / float(b.get('stake') or 10)
        hits += st == 'hit'
        miss += st == 'miss'
        u += un
        lg = (b.get('legs') or [{}])[0].get('spec') or {}
        row = {'label': '%s DraftKings' % odds_s(b.get('odds')), 'name': b.get('title', '').replace(' anytime goal', ''), 'bet': 'Anytime goal',
               'sub': 'Anytime goal \u00b7 %s \u00b7 %s DraftKings' % (lg.get('team', ''), odds_s(b.get('odds'))),
               'notes': ['Our chance was %d%%' % round(100 * b['p'])] if b.get('p') else [],
               'tag': '%+.2fu' % un, 'tagcol': HIT_C if st == 'hit' else MISS_C, 'rsub': res20(b.get('odds'), st == 'hit'),
               'rsubcol': HIT_C if st == 'hit' else MISS_C}
        if st == 'hit':
            row['siren'] = True
        out.setdefault(('NHL', 'goal'), []).append(_res_right(row, st))
        kinds.setdefault(('NHL', 'goal'), []).append('goal')
    keys = sorted(out, key=lambda k: (SP_ORDER.index(k[0]) if k[0] in SP_ORDER else 99, {'likely': 0, 'threes': 1, 'goal': 1, 'td': 1, 'value': 2}.get(k[1], 5)))
    secs = [{'sp': k[0], 'title': '%s - %s' % (SP_NAME.get(k[0], k[0]), sec_title(k[0], k[1], kinds[k])),
             'rows': sorted(out[k], key=lambda x: x['state'] != 'hit')} for k in keys]
    return secs, hits, miss, u


def fit(dr, text, f, w):
    """cut text to width w with an ellipsis"""
    if dr.textlength(text, font=f) <= w:
        return text
    while text and dr.textlength(text + '\u2026', font=f) > w:
        text = text[:-1]
    return text.rstrip() + '\u2026'


def wrap(dr, text, f, w, most=2):
    words, lines, cur = (text or '').split(), [], ''
    for wd in words:
        t = (cur + ' ' + wd).strip()
        if dr.textlength(t, font=f) <= w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    if len(lines) > most:
        lines = lines[:most]
        lines[-1] = fit(dr, lines[-1] + ' \u2026', f, w)
    return lines


# --- one layout for every card: 1080 wide, 50 px margins, the same header, section bars, rows and footer ---
# Dec 31 (Keith): fonts about 18% larger (cards are shown 400 px wide on phones), and the bet itself highlighted on our rows
W, M, PAD, RIGHT_W = 1080, 50, 30, 260
NOTE_H, BAR_H, GAP = 36, 64, 14
F_LABEL, F_NAME, F_SUB, F_NOTE, F_BET = 24, 42, 29, 27, 30


def _base_h(r):
    if r.get('legs') and r.get('wide'):          # the YOLO: legs under the price, the full width
        return 166 + 46 * len(r['legs']) + 6
    if r.get('legs'):
        return max(166, 62 + 48 * len(r['legs']) + 8)
    if r.get('bet') and STYLE in ('A', 'C'):
        return 168
    return 150


def _row_h(dr, r):
    n = sum(len(wrap(dr, x, font(F_NOTE), W - 2 * M - 2 * PAD - 10)) for x in r.get('notes', [])[:2])
    return _base_h(r) + (NOTE_H * min(n, 2) + 12 if n else 0)


def _header(dr, im, brand, sub, day):
    """KINGCAP (gold) or ROX LOCKS (ice) in the heavy wordmark, the card name beside it, the date under it, an accent line"""
    bf = brand_font(96)
    col = GOLD if brand == 'KINGCAP' else ICE
    dr.text((M, 34), brand, fill=col, font=bf)
    fs = font(44, True)          # Dec 31 (Keith): the card name ("PICK 1/3", "RESULTS 4-2") on the right edge of every card
    dr.text((W - M - dr.textlength(sub, font=fs), 74), sub, fill=TEXT, font=fs)
    dt = datetime.date.fromisoformat(day)
    dr.text((M, 152), dt.strftime('%A, %B ') + str(dt.day), fill=MUTED, font=font(34))
    dr.rectangle((M, 204, M + 140, 210), fill=col)
    dr.rectangle((M + 140, 207, W - M, 208), fill=LINE)
    return 236


def _section_bar(dr, y, sp, title=None):
    c = SP_COL.get(sp, ICE)
    dr.rounded_rectangle((M, y, W - M, y + BAR_H - 12), radius=12, fill=PANEL)
    dr.rounded_rectangle((M, y, M + 12, y + BAR_H - 12), radius=6, fill=c)
    dr.text((M + 30, y + 6), fit(dr, title or SP_NAME.get(sp, sp), font(34, True), W - 2 * M - 50), fill=c, font=font(34, True))
    return y + BAR_H


def _mix(a, b, t):
    a, b = a.lstrip('#'), b.lstrip('#')
    return tuple(round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4))


def _row(dr, y, r, sp):
    h = _row_h(dr, r)
    c = SP_COL.get(sp, ICE)
    stt = RES.get(r.get('state'))   # results cards: the whole row green (hit) or red (miss), like the site
    bg = stt[1] if stt else PANEL
    dr.rounded_rectangle((M, y, W - M, y + h), radius=18, fill=bg, outline=stt[0] if stt else LINE, width=3 if stt else 2)
    dr.rectangle((M + 2, y + 18, M + 6, y + h - 18), fill=stt[0] if stt else c)
    L = M + PAD
    room = W - M - PAD - RIGHT_W - L
    fl, fn, fs, fb = font(F_LABEL, True), font(F_NAME, True), font(F_SUB), font(F_BET, True)
    dr.text((L, y + 14), fit(dr, r.get('label', ''), fl, room), fill=c, font=fl)
    bet = r.get('bet')
    if r.get('legs'):                 # a parlay: one line a leg, the player, his bet in his sport's colour, the leg's price
        for i, lg in enumerate(r['legs']):
            ly = (y + 166 + 46 * i) if r.get('wide') else (y + 50 + 48 * i)
            room_ = (W - M - PAD - L) if r.get('wide') else room
            lc = SP_COL.get(str(lg.get('sp', '')).upper(), ICE)
            dr.ellipse((L, ly + 14, L + 12, ly + 26), fill=lc)
            nm = fit(dr, lg.get('name', ''), font(F_SUB, True), room_ - 40)
            dr.text((L + 24, ly), nm, fill=TEXT, font=font(F_SUB, True))
            x2 = L + 24 + dr.textlength(nm, font=font(F_SUB, True)) + 14
            src = ('  \u00b7 ' + '+'.join(lg['src'])) if lg.get('src') else ''
            bt = fit(dr, '%s  %s%s' % (lg.get('bet', ''), lg.get('odds', ''), src), font(26, True), max(60, L + room_ - x2))
            dr.text((x2, ly + 3), bt, fill=lc, font=font(26, True))
    if r.get('wide'):
        dr.text((L, y + 50), fit(dr, 'Our likeliest picks with the cappers\'', fs, room), fill=MUTED, font=fs)
        dr.text((L, y + 86), fit(dr, 'and KingCap\'s best bets tonight', fs, room), fill=MUTED, font=fs)
        dr.line((L, y + 156, W - M - PAD, y + 156), fill=LINE, width=1)
    if r.get('legs'):
        pass
    elif not bet:                     # KingCap's rows: the bet is already the big line
        dr.text((L, y + 42), fit(dr, r.get('name', ''), fn, room), fill=TEXT, font=fn)
        dr.text((L, y + 98), fit(dr, r.get('sub', ''), fs, room), fill=MUTED, font=fs)
    elif STYLE == 'B':                # the bet first, big and in the sport colour; the player under it
        dr.text((L, y + 42), fit(dr, bet, fn, room), fill=c, font=fn)
        dr.text((L, y + 98), fit(dr, r.get('name', ''), font(F_SUB, True), room), fill=TEXT, font=font(F_SUB, True))
    else:
        dr.text((L, y + 42), fit(dr, r.get('name', ''), fn, room), fill=TEXT, font=fn)
        t = fit(dr, bet.upper() if STYLE == 'A' else bet, fb, room - 36)
        tw = dr.textlength(t, font=fb)
        if STYLE == 'A':              # a bright pill in the sport colour, dark bold text
            dr.rounded_rectangle((L - 2, y + 100, L + tw + 30, y + 146), radius=23, fill=c)
            dr.text((L + 14, y + 106), t, fill='#0b1622', font=fb)
        else:                         # C: a tinted bar across the row, white bold text
            dr.rounded_rectangle((L - 2, y + 100, L + room, y + 146), radius=10, fill=_mix(bg, c, 0.30))
            dr.rectangle((L - 2, y + 100, L + 4, y + 146), fill=c)
            dr.text((L + 18, y + 106), t, fill='#ffffff', font=fb)
    # right column, the same on every row: a small tag (his confidence / our chance), the price, the $20 payout / book
    R = W - M - PAD
    tg = r.get('tag', '')
    if tg:                            # Dec 31 (Keith): the chance and the payout a bit larger
        ft = font(25, True)
        tw = dr.textlength(tg, font=ft)
        dr.rounded_rectangle((R - tw - 24, y + 10, R, y + 46), radius=18, outline=r.get('tagcol', MUTED), width=2)
        dr.text((R - tw - 12, y + 12), tg, fill=r.get('tagcol', MUTED), font=ft)
    o, rs = r.get('right', ''), r.get('rsub', '')
    big = o.startswith(('+', '-')) or r.get('state')
    fr = font(52, True) if big else font(34, True)
    ox = R - dr.textlength(o, font=fr)
    dr.text((ox, y + (48 if big else 58)), o, fill=r.get('rcol', GOOD), font=fr)
    if r.get('siren'):                # Jan 1 2027 (Keith): a police light beside an anytime-goal hit; it flashes in the GIF card
        _siren(dr, ox - 32 - 21 - 56, y + 78)
    if r.get('state') in ('hit', 'miss'):   # a drawn check / cross (fonts often lack the symbols)
        cx, cy, rr, col = ox - 32, y + 80, 21, r['rcol']
        dr.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=col, width=4)
        if r['state'] == 'hit':
            dr.line((cx - 10, cy + 1, cx - 2, cy + 9, cx + 11, cy - 8), fill=col, width=5, joint='curve')
        else:
            dr.line((cx - 8, cy - 8, cx + 8, cy + 8), fill=col, width=5)
            dr.line((cx - 8, cy + 8, cx + 8, cy - 8), fill=col, width=5)
    mine = r.get('bet') or r.get('legs')
    frs = font(30, True) if mine else font(25)
    dr.text((R - dr.textlength(rs, font=frs), y + (114 if mine else 114)), rs, fill=r.get('rsubcol', MUTED), font=frs)
    ny, nl = y + _base_h(r), 0
    if r.get('notes'):
        dr.line((L, ny - 6, W - M - PAD, ny - 6), fill=LINE, width=1)
    for note in r.get('notes', []):
        for ln in wrap(dr, note, font(F_NOTE), W - 2 * M - 2 * PAD - 10):
            if nl >= 2:
                break
            dr.text((L, ny + 2 + NOTE_H * nl), ln, fill='#c4d4e6', font=font(F_NOTE))
            nl += 1
    return y + h + GAP


SIREN_ON = [True]   # which frame draw_card is drawing (the GIF has the light on, then off)


def _siren(dr, cx, cy):
    """a police light centred on (cx, cy): red dome on a dark base; bright with a glow when on, dark red when off"""
    on = SIREN_ON[0]
    if on:
        for g, a in ((40, '#5a1010'), (32, '#8a1414')):
            dr.ellipse((cx - g, cy - g - 6, cx + g, cy + g - 6), fill=a)
    dome = '#ff2020' if on else '#4a0000'
    dr.pieslice((cx - 25, cy - 34, cx + 25, cy + 16), 180, 360, fill=dome)
    dr.rectangle((cx - 25, cy - 9, cx + 25, cy + 6), fill=dome)
    if on:
        dr.ellipse((cx - 13, cy - 25, cx - 2, cy - 14), fill='#ffd0d0')
    dr.rounded_rectangle((cx - 32, cy + 6, cx + 32, cy + 22), radius=5, fill='#222a33')


def _list_card(dr, y, title, items, col):
    """leans / mentions: one card, one bullet a line (wrapped)"""
    f = font(24)
    lines = []
    for it in items:
        for i, ln in enumerate(wrap(dr, it, f, W - 2 * M - 2 * PAD - 30, 3)):
            lines.append((i == 0, ln))
    h = 64 + 32 * len(lines) + 16
    dr.rounded_rectangle((M, y, W - M, y + h), radius=18, fill=PANEL, outline=LINE, width=2)
    dr.text((M + PAD, y + 16), title, fill=col, font=font(26, True))
    yy = y + 64
    for first, ln in lines:
        if first:
            dr.ellipse((M + PAD + 2, yy + 12, M + PAD + 12, yy + 22), fill=col)
        dr.text((M + PAD + 28, yy), ln, fill='#cfdcec', font=f)
        yy += 32
    return y + h + GAP


def dr0():
    from PIL import Image, ImageDraw
    return ImageDraw.Draw(Image.new('RGB', (10, 10)))


def _measure(sections, lists):
    from PIL import Image, ImageDraw
    dr = ImageDraw.Draw(Image.new('RGB', (10, 10)))
    h = 236
    for s in sections:
        h += BAR_H + sum(_row_h(dr, r) + GAP for r in s['rows'])
    for title, items in lists:
        n = sum(len(wrap(dr, it, font(24), W - 2 * M - 2 * PAD - 30, 3)) for it in items)
        h += 64 + 32 * n + 16 + GAP
    return h + 150


def draw_card(path, brand, sub, day, sections, lists, recs, empty='No picks today.'):
    lists = [(t, [clean_ts(x) for x in items]) for t, items in lists]
    """one card image: header, sport sections, optional list cards (leans), footer. Height fits the content."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return False
    H = max(600, _measure(sections, lists) - 40 + (40 * len(recs and wrap(dr0(), 'Record: ' + '  \u00b7  '.join(recs), font(26), W - 2 * M) or [])))
    if any(r.get('siren') for s in sections for r in s['rows']):
        # Jan 1 2027 (Keith): an anytime-goal hit on the card -> a 2-frame animated GIF (the light flashes; Gmail plays GIFs).
        # Too big (over 1 MB) -> the usual PNG with the light on.
        frames = []
        for on in (True, False):
            SIREN_ON[0] = on
            frames.append(_draw_one(H, brand, sub, day, sections, lists, recs, empty))
        SIREN_ON[0] = True
        gif = os.path.splitext(path)[0] + '.gif'
        try:
            save_gif(frames, gif)
            if os.path.getsize(gif) <= 1024 * 1024:
                return gif
            os.remove(gif)
        except Exception as e:  # pragma: no cover
            print('siren gif skipped:', e)
        save_small(frames[0], path)
        return path
    save_small(_draw_one(H, brand, sub, day, sections, lists, recs, empty), path)
    return path


def _draw_one(H, brand, sub, day, sections, lists, recs, empty):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (W, H), BG)
    dr = ImageDraw.Draw(im)
    y = _header(dr, im, brand, sub, day)
    for s in sections:
        y = _section_bar(dr, y, s['sp'], s.get('title'))
        for r in s['rows']:
            y = _row(dr, y, r, s['sp'])
    for title, items in lists:
        y = _list_card(dr, y, title, items, GOLD if brand == 'KINGCAP' else ICE)
    if not sections and not lists:
        dr.text((M, y + 20), empty, fill=MUTED, font=font(34))
    rl = wrap(dr, 'Record: ' + '  \u00b7  '.join(recs), font(26), W - 2 * M) if recs else []
    fy = H - 80 - 40 * len(rl)
    dr.line((M, fy, W - M, fy), fill=LINE, width=2)
    for i, ln in enumerate(rl):
        dr.text((M, fy + 16 + 38 * i), ln, fill=TEXT, font=font(26))
    dr.text((M, fy + 22 + 40 * len(rl)), DISCLAIMER, fill=MUTED, font=font(23))
    return im


def draw_paged(out, name, brand, sub, day, sections, lists, recs, most=2300):
    """splits by sport section when one image would pass `most` px tall: name.png, name_2.png ..."""
    pages, cur = [], []
    for s in sections:
        if cur and _measure(cur + [s], []) > most:
            pages.append(cur)
            cur = []
        cur.append(s)
    pages.append(cur)
    made = []
    for i, pg in enumerate(pages):
        last = i == len(pages) - 1
        fn = name + ('' if i == 0 else '_%d' % (i + 1)) + '.png'
        if sub == 'OUR PICKS':       # Dec 31 (Keith): ROX LOCKS ... PICK 1/3
            nm = 'PICKS' if len(pages) == 1 else 'PICK %d/%d' % (i + 1, len(pages))
        else:
            nm = sub + ('' if len(pages) == 1 else ' \u00b7 %d/%d' % (i + 1, len(pages)))
        wrote = draw_card(os.path.join(out, fn), brand, nm, day, pg,
                          lists if last else [], recs if last else [])
        if wrote:
            made.append(os.path.basename(wrote) if isinstance(wrote, str) else fn)
    return made


SITE = 'https://tinyurl.com/RoxLocks'


def save_gif(frames, path, ms=350):
    """frames -> looping GIF, 810 wide, one shared 256-colour palette (the same look as save_small's PNGs)"""
    from PIL import Image
    fr = [f.convert('RGB') for f in frames]
    if fr[0].width > 810:
        fr = [f.resize((810, round(f.height * 810 / f.width)), Image.LANCZOS) for f in fr]
    q0 = fr[0].quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    qs = [q0] + [f.quantize(palette=q0, dither=Image.Dither.NONE) for f in fr[1:]]
    qs[0].save(path, save_all=True, append_images=qs[1:], duration=ms, loop=0, disposal=1)


def save_small(im, path):
    """Dec 29 (Keith): phones asked to download the big cards. Save them 810 wide (still sharp at the 400 px they are shown,
    2x for phone screens) as 256-colour PNGs (FASTOCTREE keeps the sport colours exact): about 40% of the old size."""
    from PIL import Image
    im = im.convert('RGB')
    if im.width > 810:
        im = im.resize((810, round(im.height * 810 / im.width)), Image.LANCZOS)
    im.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, optimize=True)


def draw_site_card(path):
    """Dec 29 (Keith): an eye-catching banner for the website, linked to it in the email. Drawn on the cards' own canvas
    (1080 wide, same background, the same M margins as the card rows) so it lines up exactly with the cards under it."""
    from PIL import Image, ImageDraw
    w, h, top = W, 360, 28
    im = Image.new('RGB', (w, h), BG)
    x0, y0, x1, y1 = M, top, W - M, h - top
    pnl = Image.new('RGB', (x1 - x0, y1 - y0))
    pd = ImageDraw.Draw(pnl)
    for y in range(y1 - y0):   # deep navy to ice-blue glow
        t = y / (y1 - y0)
        pd.line([(0, y), (x1 - x0, y)], fill=(int(14 + 14 * t), int(30 + 38 * t), int(48 + 62 * t)))
    for x in range(-200, x1 - x0, 90):   # faint diagonal stripes
        pd.line([(x, y1 - y0), (x + 260, 0)], fill=(32, 62, 96), width=3)
    mask = Image.new('L', pnl.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pnl.size[0] - 1, pnl.size[1] - 1], radius=26, fill=255)
    im.paste(pnl, (x0, y0), mask)
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle([x0, y0, x1, y1], radius=26, outline=GOLD, width=4)
    L = M + PAD + 10
    fb = brand_font(92)
    dr.text((L, y0 + 22), 'ROX LOCKS', font=fb, fill=GOLD)
    tw = dr.textlength('ROX LOCKS', font=fb)
    dr.text((L + tw + 22, y0 + 58), 'LIVE', font=brand_font(42), fill=ICE)
    dr.text((L + 2, y0 + 136), 'Live scores  \u00b7  Picks tracker  \u00b7  Stats & projections', font=font(32, True), fill=TEXT)
    bx0, by0, bx1, by1 = L, y0 + 194, L + 440, y0 + 266
    dr.rounded_rectangle([bx0, by0, bx1, by1], radius=36, fill=GOLD)
    fbt = brand_font(38)
    lbl = 'OPEN THE WEBSITE  \u203a'
    lw = dr.textlength(lbl, font=fbt)
    dr.text(((bx0 + bx1 - lw) / 2, by0 + 13), lbl, font=fbt, fill='#13202B')
    fu = font(30, True)
    dr.text((x1 - PAD - 10 - dr.textlength('tinyurl.com/RoxLocks', font=fu), by0 + 18), 'tinyurl.com/RoxLocks', font=fu, fill=ICE)
    save_small(im, path)
    return path


def card_email(outdir, files, note=''):
    """the email body (Dec 29, Keith): the website button, then every card image in order (KingCap first, Rox Locks under it),
    shown 400 px wide. Writes outdir/attachments.json: [{"path", "filename", "cid"}] in the same order (cid:att0, att1 ...)."""
    site = None
    try:   # the website banner goes first, linked to the site; the plain button stays as the fallback
        site = os.path.basename(draw_site_card(os.path.join(outdir, 'card_site.png')))
    except Exception:
        site = None
    allf = ([site] if site else []) + list(files)
    att = [{'path': os.path.abspath(os.path.join(outdir, f)), 'filename': f, 'cid': 'att%d' % i,
            'mimeType': 'image/gif' if f.endswith('.gif') else 'image/png'} for i, f in enumerate(allf)]
    json.dump(att, open(os.path.join(outdir, 'attachments.json'), 'w', encoding='utf-8'), indent=1)
    # Dec 29 (Keith): the images were staggered in some mail apps (the linked banner sat differently from the plain images,
    # and the line breaks between them showed as spaces). Every image now sits in its own row of a one-column table, with no
    # whitespace between tags, so they stack in one straight column everywhere.
    IMG = ("<img src='cid:%s' width='400' alt='%s' style='width:400px;max-width:100%%;height:auto;display:block;border:0;"
           "outline:none;text-decoration:none;border-radius:12px'>")
    row = "<tr><td align='left' style='padding:0 0 12px 0;line-height:0;font-size:0'>%s</td></tr>"
    h = ["<table role='presentation' cellpadding='0' cellspacing='0' border='0' width='400' style='width:400px;max-width:100%;"
         "border-collapse:collapse;font-family:Arial,sans-serif'>"]
    if site:
        h.append(row % ("<a href='%s' class='rl-site-link' style='display:block;text-decoration:none;border:0'>%s</a>"
                        % (SITE, IMG % ('att0', 'Rox Locks website: live scores, picks tracker, stats. Tap to open.'))))
        att = att[1:]
    else:
        h.append("<tr><td align='left' style='padding:0 0 12px 0'><a href='%s' class='rl-site-link' style='display:inline-block;"
                 "background:#FFC21A;color:#13202B;text-decoration:none;font-weight:bold;font-size:14px;padding:9px 18px;"
                 "border-radius:8px;border:1px solid #E0A800'>Try out the website &#8250;</a></td></tr>" % SITE)
    if note:
        h.append("<tr><td align='left' style='padding:0 0 12px 0;font-size:13px;line-height:18px;color:#444'>%s</td></tr>" % E(note))
    for x in att:   # every card opens the website when tapped (a plain image opened the phone's viewer, which offered a download)
        h.append(row % ("<a href='%s' style='display:block;text-decoration:none;border:0'>%s</a>"
                        % (SITE, IMG % (x['cid'], E(os.path.splitext(x['filename'])[0].replace('_', ' '))))))
    h.append("<tr><td align='left' style='padding:2px 0 0 0;font-size:11px;line-height:15px;color:#777'>Tap any card to open the website. %s</td></tr></table>" % E(DISCLAIMER))
    return ''.join(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', default='.')
    ap.add_argument('--out', required=True)
    ap.add_argument('--day')
    ap.add_argument('--kc', help="KingCap's picks.json (render_picks.py format): drawn first as card_kc.png")
    ap.add_argument('--results', metavar='DAY', help='draw the results cards for DAY instead (card_kc_res.png, card_rl_res.png)')
    ap.add_argument('--kc-graded', help="KingCap's graded picks (kctrack graded.json list, or the site's data/graded.json)")
    ap.add_argument('--nhl-day', help='tests only: take the NHL picks and goals from this day')
    a = ap.parse_args()
    day = a.day or today_et()
    os.makedirs(a.out, exist_ok=True)
    if a.results:   # Dec 29 (Keith): the results email uses the same cards, each row green (hit) or red (miss)
        made, rd = [], a.results
        G = load(a.kc_graded, []) if a.kc_graded else []
        G = G.get('picks', []) if isinstance(G, dict) else G
        G = [g for g in G if g.get('d') == rd and not g.get('res')]
        kd = load(a.kc, {}) if a.kc else {}
        secs, w, l = kc_result_sections(G, (kd or {}).get('picks'))
        if secs:
            made += draw_paged(a.out, 'card_kc_res', 'KINGCAP', 'RESULTS %d-%d' % (w, l), rd, secs, [], [])
        secs, w2, l2, u = our_result_sections(a.repo, rd)
        pls = saved_parlays(a.repo, rd)
        ps = parlay_section(pls, parlay_results(a.repo, rd, pls))
        if ps and any(r.get('state') for r in ps['rows']):
            secs.append(dict(ps, rows=[r for r in ps['rows'] if r.get('state')]))
        if secs:
            made += draw_paged(a.out, 'card_rl_res', 'ROX LOCKS', 'RESULTS %d-%d' % (w2, l2), rd, secs, [], build(a.repo, day)[2])
        json.dump({'day': rd, 'kc': [w, l], 'ours': [w2, l2, round(u, 2)], 'png': made}, open(os.path.join(a.out, 'results.json'), 'w', encoding='utf-8'))
        print('results kc %d-%d ours %d-%d %+.2fu png %s' % (w, l, w2, l2, u, made))
        return
    picks, values, recs = build(a.repo, day, a.nhl_day)
    open(os.path.join(a.out, 'card.html'), 'w', encoding='utf-8').write(html_section(day, picks, values, recs))
    open(os.path.join(a.out, 'card.txt'), 'w', encoding='utf-8').write(text_section(day, picks, values, recs))
    made = []
    if a.kc:   # KingCap's picks first, the same layout (Dec 29, Keith: one organised look for the whole email)
        kd = load(a.kc, {}) or {}
        secs = kc_sections(kd.get('picks') or [])
        lists = [("LEANS & MENTIONS (no firm pick)", kd['leans'])] if kd.get('leans') else []
        if secs or lists:
            made += draw_paged(a.out, 'card_kc', 'KINGCAP', 'PICKS', kd.get('date') or day, secs, lists, [])
    secs = our_sections(picks)
    sm = sim_section(a.repo, day, picks)
    if sm:
        secs.append(sm)
    pls = make_parlays(picks)
    yo = make_yolo(day, picks, (load(a.kc, {}) or {}).get('picks') if a.kc else None, load(os.path.join(a.repo, 'data', 'cappers.json'), {}))
    if yo:
        pls.append(yo)
    ps = parlay_section(pls)
    if ps:
        secs.append(ps)
    json.dump({'date': day, 'parlays': pls}, open(os.path.join(a.out, 'parlays.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if secs:
        made += draw_paged(a.out, 'card_rl', 'ROX LOCKS', 'OUR PICKS', day, secs, [], recs)
    json.dump({'day': day, 'picks': picks, 'values': values, 'records': recs, 'png': made},
              open(os.path.join(a.out, 'card.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('picks', len(picks), 'png', made)


if __name__ == '__main__':
    main()
