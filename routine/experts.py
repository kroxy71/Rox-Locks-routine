#!/usr/bin/env python3
"""Rox Locks Computer: the "Experts" model input (Keith, Dec 5 2026).

  python3 routine/experts.py --date YYYY-MM-DD [--games /tmp/bot/g/games.json] [--out /tmp/bot/g/experts.json]

Run from the clone (cwd = repo root). Reads today's KingCap picks (data/history.json, written by the picks
routine) and today's capper bets (data/cappers.json) and scores who backed what:
  - KingCap pick: High 1.5, Medium 1, Low 0.5 (parlay legs he spoke or slipped count 0.5)
  - capper: 1 per single, 1 per parlay leg
  - ML and spread picks back a team; totals back over/under; player picks (TD, goal, props) back the player.
A side's net = its backing minus the backing of the other side. The Computer turns net into a probability
(STEP 5: p = clip(0.5 + 0.05*net, 0.30, 0.70), weight 10%). Nothing here is a price; standard library only.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gather as G  # noqa: E402

CONV = {'high': 1.5, 'medium': 1.0, 'low': 0.5}
SPMAP = {'nfl': 'nfl', 'ncaaf': 'ncaaf', 'nba': 'nba', 'ncaab': 'ncaab', 'nhl': 'nhl', 'mlb': 'mlb'}
STATS = {'pts': 'points', 'reb': 'rebounds', 'ast': 'assists', 'stl': 'steals', 'blk': 'blocks',
         'recyds': 'recYds', 'rushyds': 'rushYds', 'passyds': 'passYds'}


def load(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return default


def picks_for(date, hist, cappers):
    """flat list of {who, w, sp, kind, team, opp, teams, ou, player, stat}"""
    out = []
    names = {k: v.get('name', k) for k, v in (cappers.get('cappers') or {}).items()}

    def kc(o, w, who):
        t = o.get('t')
        sp = SPMAP.get((o.get('sp') or '').lower(), (o.get('sp') or '').lower())
        base = {'who': who, 'w': w, 'sp': sp}
        if t in ('ml', 'spread', 'h1spread'):
            out.append(dict(base, kind='team', team=o.get('team'), opp=o.get('opp')))
        elif t in ('total', 'h1total') and o.get('ou') in ('over', 'under'):
            out.append(dict(base, kind='total', teams=list(o.get('teams') or []), ou=o['ou']))
        elif t in ('atd', 'atg'):
            out.append(dict(base, kind=t, player=o.get('player'), team=o.get('team')))
        elif t == 'prop' and o.get('player'):
            out.append(dict(base, kind='prop', player=o['player'], team=o.get('team'), stat=o.get('stat'),
                            ou=o.get('ou') or 'over'))

    for o in hist:
        if o.get('d') != date:
            continue
        if o.get('t') == 'parlay':
            for lg in o.get('legs') or []:
                lg = dict(lg)
                lg.setdefault('sp', o.get('sp'))
                kc(lg, 0.5, 'KingCap')
        else:
            kc(o, CONV.get((o.get('conv') or 'medium').lower(), 1.0), 'KingCap (%s)' % (o.get('conv') or 'Medium'))

    trial = {k for k, v in (cappers.get('cappers') or {}).items() if v.get('trial') or v.get('dropped')}
    for b in cappers.get('bets') or []:
        if b.get('date') != date or b.get('capper') in trial:  # Dec 8: cappers on tryout don't move the Computer
            continue
        who = names.get(b.get('capper'), b.get('capper'))
        for lg in b.get('legs') or []:
            s = lg.get('spec') or {}
            if s.get('per') or s.get('stat') == 'ppp' or (s.get('k') == 'spread' and s.get('stat')):
                continue  # Dec 21: one quarter/period, power-play points, team shots: not a full-game side, total or prop
            k = s.get('k')
            sp = (s.get('sp') or '').lower()
            base = {'who': who, 'w': 1.0, 'sp': sp}
            if k in ('ml', 'spread') and s.get('team'):
                out.append(dict(base, kind='team', team=s['team'], opp=None))
            elif k == 'total' and s.get('ou') in ('over', 'under'):
                out.append(dict(base, kind='total', teams=[s.get('a'), s.get('b')], ou=s['ou']))
            elif k == 'td':
                for p in s.get('players') or []:
                    out.append(dict(base, kind='atd', player=p, team=None))
            elif k in ('p', 'pu') and s.get('player'):
                if s.get('stat') == 'atg':
                    out.append(dict(base, kind='atg', player=s['player'], team=None))
                else:
                    out.append(dict(base, kind='prop', player=s['player'], team=None,
                                    stat=STATS.get(s.get('stat'), s.get('stat')), ou='under' if k == 'pu' else 'over'))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', required=True)
    ap.add_argument('--games', default='')
    ap.add_argument('--out', default='/tmp/bot/g/experts.json')
    ap.add_argument('--repo', default='.')
    a = ap.parse_args()

    hist = load(os.path.join(a.repo, 'data', 'history.json'), [])
    cappers = load(os.path.join(a.repo, 'data', 'cappers.json'), {})
    games = load(a.games, []) if a.games else []
    if isinstance(games, dict):
        games = games.get('games', [])
    picks = picks_for(a.date, hist, cappers)

    sides, totals, players, unmatched = {}, {}, {}, []
    seen = set()  # one vote per expert per selection (a capper repeating a leg in two parlays counts once)

    def first(*k):
        if k in seen:
            return False
        seen.add(k)
        return True

    for p in picks:
        if p['kind'] == 'team':
            g = G.find_game(games, p['sp'], [p.get('team'), p.get('opp')]) if games else None
            side = G.side_of(g, p['team']) if g else None
            if g and side:
                key = '%s @ %s' % (g['away'], g['home'])
                if not first(p['who'], key, side):
                    continue
                r = sides.setdefault(key, {'game': key, 'sp': g['sp'], 'start': g.get('start'), 'home': g['home'],
                                           'away': g['away'], 'home_net': 0.0, 'by': []})
                r['home_net'] += p['w'] if side == 'home' else -p['w']
                r['by'].append('%s on %s' % (p['who'], g[side]))
            else:
                unmatched.append('%s: %s %s' % (p['who'], p['sp'].upper(), p.get('team')))
                if not games:  # no games.json: keep by team name
                    r = sides.setdefault(p['team'], {'game': None, 'sp': p['sp'], 'team': p['team'], 'net': 0.0, 'by': []})
                    r['net'] += p['w']
                    r['by'].append(p['who'])
        elif p['kind'] == 'total':
            t = [x for x in p['teams'] if x]
            g = G.find_game(games, p['sp'], t) if games else None
            key = '%s @ %s' % (g['away'], g['home']) if g else ' / '.join(t)
            if not first(p['who'], key, p['ou']):
                continue
            r = totals.setdefault(key, {'game': key, 'sp': p['sp'], 'over_net': 0.0, 'by': []})
            r['over_net'] += p['w'] if p['ou'] == 'over' else -p['w']
            r['by'].append('%s %s' % (p['who'], p['ou']))
        else:
            name = p.get('player') or ''
            key = '%s|%s|%s|%s' % (G.norm(name), p['kind'], p.get('stat') or '', p.get('ou') or '')
            if not first(p['who'], key):
                continue
            r = players.setdefault(key, {'player': name, 'sp': p['sp'], 'kind': p['kind'], 'stat': p.get('stat'),
                                         'ou': p.get('ou'), 'net': 0.0, 'by': []})
            r['net'] += p['w']
            r['by'].append(p['who'])

    for r in sides.values():
        if 'home_net' in r:
            r['away_net'] = -r['home_net']
    res = {'date': a.date, 'kingcap': sum(1 for o in hist if o.get('d') == a.date),
           'cappers': sum(1 for b in cappers.get('bets') or [] if b.get('date') == a.date),
           'sides': list(sides.values()), 'totals': list(totals.values()), 'players': list(players.values()),
           'unmatched': unmatched}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('experts: kingcap picks %d, capper bets %d -> %d game sides, %d totals, %d players, %d unmatched'
          % (res['kingcap'], res['cappers'], len(res['sides']), len(res['totals']), len(res['players']), len(unmatched)))


if __name__ == '__main__':
    main()
