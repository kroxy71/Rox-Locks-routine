#!/usr/bin/env python3
"""Rox Locks Computer: "Smart" paper bets (cat "smart") added to data/bot.json.

  python3 routine/smartbets.py /tmp/kc/picks.json [--dry]

Run from the clone (cwd = repo root) after `gather.py show` filled picks.json (publish.py --smart does this on the
Final/Update picks publish, never on an Early one). It blends KingCap's picks with the computer's own model:
  - every KingCap pick is priced by kcbets.candidate() (ML, spread, total, props)
  - the computer adds its own ML edges for tonight's games (market + Kalshi/Polymarket + ESPN, kcbets.model_ml)
  - a side both KingCap and the model like gets a bonus; a model side KingCap bet against gets a penalty
Bets, once per ET day ($25 each, $125 a day at most):
  - up to 3 singles: best scores with a real edge (>= 0.01)
  - up to 2 parlays (2 and 3 legs): legs the model makes >= 50% with edge >= -0.02, never two legs from one game
    (books price same-game legs together), each leg at its best FanDuel/DraftKings price
No price is ever invented. Standard library only. Never prints the SharpAPI key.
"""
import argparse
import datetime
import itertools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gather as G  # noqa: E402
import kcbets as K  # noqa: E402
import winline as WL  # noqa: E402  (Dec 11: every bet must win at least 1.5x its stake)

STAKE, MAX_DAY, MAX_SINGLES, MAX_PARLAYS = 25, 125, 3, 2
SINGLE_EDGE, LEG_P, LEG_EDGE = 0.01, 0.50, -0.02
AGREE, AGAINST = 0.02, -0.02


def american(d):
    return int(round((d - 1) * 100)) if d >= 2 else int(round(-100 / (d - 1)))


def game_key(leg):
    return leg['game'] + '|' + leg['start'][:10]


def own_ml(games, now, until):
    """the computer's own ML candidates: both sides of every game starting in the window"""
    out = []
    for g in games:
        if g.get('state') in ('in', 'post'):
            continue
        s = K.utc(g['start'])
        if not (now + datetime.timedelta(minutes=10) <= s <= until):
            continue
        if g['sp'] in G.PATH and 'espn_pred' not in g['src']:
            try:
                G.attach_predictor(g)
            except Exception:
                pass
        for side in ('home', 'away'):
            pr = K.best_price(g, 'ml_' + side)
            if not pr:
                continue
            mp, n, srcs = K.model_ml(g, side)
            if mp is None or n < 2:
                continue
            odds, book, _ = pr
            ip = G.am2p(odds)
            team, opp = g[side], g['away' if side == 'home' else 'home']
            leg = {'sp': K.SPN.get(g['sp'], g['sp'].upper()), 'kind': 'ml', 'game': '%s @ %s' % (g['away'], g['home']),
                   'start': g['start'], 'sel': '%s ML' % team, 'team': team, 'opp': opp, 'odds': int(odds), 'book': book,
                   'model_p': round(mp, 4), 'implied_p': round(ip, 4), 'status': 'pending', 'result': ''}
            out.append({'leg': leg, 'edge': mp - ip, 'score': mp - ip, 'srcs': srcs, 'kc': None})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('picks')
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    d = json.load(open(a.picks, encoding='utf-8'))
    games = json.load(open(os.path.join(G.G, 'games.json'), encoding='utf-8'))
    try:
        bot = json.load(open(K.BOT, encoding='utf-8'))
    except Exception:
        bot = {'version': 1, 'start': 1000, 'bankroll': 1000, 'bets': [], 'public': [], 'days': []}
    now = datetime.datetime.now(datetime.timezone.utc)
    today = now.astimezone(G.ET).date().isoformat()
    if any(b.get('cat') == 'smart' and b.get('date') == today for b in bot['bets']):
        print('smart bets: already built today, nothing added')
        return
    if float(bot.get('bankroll') or 0) < MAX_DAY:
        print('smart bets: bankroll under $%d, nothing added' % MAX_DAY)
        return
    # tonight = games up to 6 AM ET tomorrow
    et_now = now.astimezone(G.ET)
    until = (et_now + datetime.timedelta(days=1)).replace(hour=6, minute=0, second=0, microsecond=0).astimezone(datetime.timezone.utc)

    # 1. KingCap picks priced by the model
    kcs, skipped = [], 0
    for p in d.get('picks', []):
        if p.get('lean') or not p.get('kc'):
            continue
        try:
            c = K.candidate(p, games)
        except Exception:
            c = None
        if not c:
            skipped += 1
            continue
        s = K.utc(c['g']['start'])
        if s < now + datetime.timedelta(minutes=10) or s > until or c['g'].get('state') in ('in', 'post'):
            continue
        c['kc'] = c['conf']
        kcs.append(c)
    # KingCap's sides per game (ML/spread only) for agreement
    kc_side = {}
    for c in kcs:
        if c['leg']['kind'] in ('ml', 'spread'):
            kc_side.setdefault(game_key(c['leg']), set()).add(c['leg']['team'])

    # 2. the computer's own ML edges
    own = own_ml(games, now, until)
    for c in own:
        sides = kc_side.get(game_key(c['leg']))
        if sides:
            if c['leg']['team'] in sides:
                c['score'] += AGREE
                c['kc'] = 'agrees'
            else:
                c['score'] += AGAINST
                c['kc'] = 'against'
    for c in kcs:
        if c['leg']['kind'] in ('ml', 'spread'):
            mine = [o for o in own if game_key(o['leg']) == game_key(c['leg']) and o['leg']['team'] == c['leg']['team']]
            if mine and mine[0]['edge'] > 0:
                c['score'] += AGREE

    # one candidate per selection (a KingCap ML and the own ML on the same team: keep the better score)
    pool = {}
    for c in kcs + own:
        k = c['leg']['sel']
        if k not in pool or c['score'] > pool[k]['score']:
            pool[k] = c
    cands = sorted(pool.values(), key=lambda c: -c['score'])

    def why_src(c):
        if c.get('kc') in ('agrees',):
            return 'model pick, KingCap on the same side'
        if c.get('kc') == 'against':
            return 'model pick, KingCap on the other side'
        if c.get('kc'):
            return 'KingCap pick (%s), model agrees' % c['kc']
        return 'model pick'

    added, idx = [], sum(1 for b in bot['bets'] if b.get('date') == today)
    stamp = now.strftime('%Y-%m-%dT%H:%M:%SZ')

    def add(bet):
        nonlocal idx
        idx += 1
        bet.update(id='%s-s%d' % (today, idx), date=today, placed=stamp, cat='smart', stake=STAKE,
                   status='pending', profit=None, result='')
        bot['bets'].append(bet)
        added.append(bet)

    # 3. singles
    used = set()
    for c in cands:
        if sum(1 for b in added if len(b['legs']) == 1) >= MAX_SINGLES:
            break
        if c['edge'] < SINGLE_EDGE or game_key(c['leg']) in used or not WL.clears(c['leg']['odds']):
            continue
        leg = c['leg']
        dd = G.dec(leg['odds'])
        add({'title': 'Smart: %s' % leg['sel'], 'legs': [dict(leg)], 'odds': leg['odds'], 'book': leg['book'],
             'to_win': round(STAKE * (dd - 1), 2), 'model_p': leg['model_p'], 'edge': round(c['edge'], 4),
             'sources': '%s | %s' % (c['srcs'], why_src(c)),
             'why': 'Model %d%% vs %s %+d (%d%%): %s.' % (round(leg['model_p'] * 100), leg['book'], leg['odds'],
                                                        round(leg['implied_p'] * 100), why_src(c))})
        used.add(game_key(leg))

    # 4. parlays: best-EV 2-leg and 3-leg tickets from the top legs, one leg per game
    legs = [c for c in cands if c['leg']['model_p'] >= LEG_P and c['edge'] >= LEG_EDGE]
    seen, top = set(), []
    for c in legs:
        if game_key(c['leg']) in seen:
            continue
        seen.add(game_key(c['leg']))
        top.append(c)
        if len(top) >= 7:
            break
    tickets = []
    for n in (2, 3):
        best = None
        for combo in itertools.combinations(top, n):
            p = 1.0
            dd = 1.0
            for c in combo:
                p *= c['leg']['model_p']
                dd *= G.dec(c['leg']['odds'])
            ev = p * dd - 1
            if not WL.clears_dec(dd):
                continue
            if any(set(id(x) for x in combo) == set(id(x) for x in t[0]) for t in tickets):
                continue
            if tickets and len(set(id(x) for x in combo) & set(id(x) for x in tickets[0][0])) > 1:
                continue
            if best is None or ev > best[3]:
                best = (combo, p, dd, ev)
        if best:
            tickets.append(best)
    for combo, p, dd, ev in tickets[:MAX_PARLAYS]:
        lg = [dict(c['leg']) for c in combo]
        short = ' + '.join(x['team'] if x['kind'] == 'ml' else x['sel'] for x in lg)
        add({'title': '%d-leg Smart parlay: %s' % (len(lg), short), 'legs': lg, 'odds': american(dd),
             'book': lg[0]['book'] if len({x['book'] for x in lg}) == 1 else 'best price per leg',
             'to_win': round(STAKE * (dd - 1), 2), 'model_p': round(p, 4), 'edge': round(p - 1 / dd, 4),
             'sources': '; '.join('%s %d%% (%s)' % (x['leg']['sel'], round(x['leg']['model_p'] * 100), why_src(x)) for x in combo),
             'why': 'Model %d%% to hit vs %d%% priced in; expected value %+.0f%% of the stake.' % (round(p * 100), round(100 / dd), ev * 100)})

    bot['at_risk'] = sum(b['stake'] for b in bot['bets'] if b.get('status') == 'pending')
    bot['updated'] = stamp
    if not a.dry:
        with open(K.BOT, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(bot, f, ensure_ascii=False, indent=1)
    print('smart bets added: %d ($%d) from %d KingCap picks priced (%d could not be priced) and %d own ML sides%s' % (
        len(added), STAKE * len(added), len(kcs), skipped, len(own), ' [dry]' if a.dry else ''))
    for b in added:
        print('  $%d %s %+d edge %.3f | %s' % (b['stake'], b['title'], b['odds'], b['edge'], b['why']))


if __name__ == '__main__':
    try:
        main()
    except Exception as ex:
        print('smartbets failed:', str(ex)[:300])
        sys.exit(1)
