#!/usr/bin/env python3
"""The Edge Finder's NFL model against 20 seasons of closing lines (Dec 12 2026).

  python routine/edge_hist.py [--from 2006] [--out data/edge_hist.json]

Same ratings, same blend and same gate as routine/edge.py, on nflverse's free game file (results, closing moneyline, spread,
total, starting QBs; github.com/nflverse/nfldata). Walk-forward: each week only knows earlier games (last season still counts a
little through the 70-day half-life). k is fitted on the first half of the years and tested on the second half.
Only closing lines exist for old seasons, so this says whether the model beats the CLOSE; it can't test the opening price.
Run by hand when the model changes; nothing else needs it.
"""
import csv
import datetime
import io
import json
import sys
import urllib.request

import edge

URL = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'


def rows(first):
    raw = urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read().decode('utf-8')
    f = lambda v: float(v) if v not in ('', 'NA', None) else None
    # the same club under its old city, so ratings carry over a move
    club = {'OAK': 'LV', 'SD': 'LAC', 'STL': 'LA'}
    out = []
    for r in csv.DictReader(io.StringIO(raw)):
        if int(r['season']) < first or f(r['home_score']) is None or f(r['spread_line']) is None or f(r['total_line']) is None:
            continue
        line = {'mlh': f(r['home_moneyline']), 'mla': f(r['away_moneyline']), 'sph': -f(r['spread_line']), 'spho': f(r['home_spread_odds']) or -110,
                'spao': f(r['away_spread_odds']) or -110, 'tot': f(r['total_line']), 'ov': f(r['over_odds']) or -110, 'un': f(r['under_odds']) or -110}
        # only who started is known here, not how he threw: every QB gets the league-average yards, which leaves the backup-QB flag
        qb = lambda s: {'qb': [r[s + '_qb_id'], r[s + '_qb_name'], 30.0, 30 * edge.NFL_YPA, 0.0, 0.0, 0.0]} if r[s + '_qb_id'] not in ('', 'NA') else {}
        out.append({'id': r['game_id'], 'date': r['gameday'], 'season': int(r['season']), 'home': club.get(r['home_team'], r['home_team']), 'away': club.get(r['away_team'], r['away_team']),
                    'hs': int(f(r['home_score'])), 'as': int(f(r['away_score'])), 'neutral': r['location'] == 'Neutral', 'open': line, 'close': line,
                    'lu': {'home': qb('home'), 'away': qb('away')}})
    return sorted(out, key=lambda g: g['date'])


def main():
    arg = lambda n, d: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
    games = rows(int(arg('--from', '2006')))
    print(len(games), 'games', games[0]['date'], 'to', games[-1]['date'])
    recs, resid, fh, ctx = [], [], [], None
    by = {}
    for g in games:
        by.setdefault(g['date'], []).append(g)
    prior = []
    for ds in sorted(by):
        asof = datetime.date.fromisoformat(ds)
        prior = [g for g in prior if (asof - datetime.date.fromisoformat(g['date'])).days <= 400]
        if sum(g['season'] == by[ds][0]['season'] for g in prior) >= edge.MIN_GAMES['nfl']:
            R = edge.fit('nfl', prior, asof)
            ctx = edge.Ctx('nfl', [g for g in prior if g['season'] == by[ds][0]['season']])
            sig = edge.sigmas('nfl', resid[-1500:])
            bm, bt = edge.fit_adj(fh[-1500:])
            for g in by[ds]:
                P0 = edge.Pred('nfl', R, g['home'], g['away'], g['neutral'], sig)
                if not P0.ok:
                    continue
                x, z = edge.features(ctx, g['home'], g['away'], ds, g['lu'])
                adj = (sum(a * b for a, b in zip(bm, x)) if bm else 0.0, sum(a * b for a, b in zip(bt, z)) if bt else 0.0)
                P = edge.Pred('nfl', R, g['home'], g['away'], g['neutral'], sig, adj)
                fh.append((x, (g['hs'] - g['as']) - P0.mm, z, (g['hs'] + g['as']) - P0.tt))
                for when in ('open', 'close'):      # the same closing line both times: evaluate() expects the two
                    for mk, side, line, price, pm, pr in edge.options(P, g[when]):
                        recs.append({'d': ds, 'gid': g['id'], 'when': when, 'mk': mk, 'side': side, 'line': line, 'price': price, 'pm': pm, 'pr': pr,
                                     'res': edge.settle(g, mk, side, line)})
                resid.append((P.mm, g['hs'] - g['as'], P.tt, g['hs'] + g['as']))
        prior += by[ds]
    ev = edge.evaluate('nfl', recs, resid, len(games))
    print('tested from', ev['split'], '| typical miss (margin, total):', ev['sigma'])
    for mk, m in ev['markets'].items():
        s = m['sim']['close']
        print('%-6s k %.2f | log loss: market %.4f, ratings alone %.4f, blend %.4f | gain %+.4f (SE %.4f) -> %s | bets %s: %s-%s, ROI %s'
              % (mk, m['k'], m['logloss_market'], m['logloss_ratings'], m['logloss_blend'], m['gain'], m['gain_se'], 'BEATS THE CLOSE' if m['adds_value'] else 'no edge',
                 s['bets'], s['won'], s['lost'], s['roi']))
    if '--out' in sys.argv:
        for m in ev['markets'].values():
            m['sim'] = m['sim']['close']
        json.dump(ev, open(arg('--out', ''), 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
