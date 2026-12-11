#!/usr/bin/env python3
"""Edge Finder lineups: who actually played in each finished game of data/edge_games.json (ESPN box scores).

  python3 routine/edge_box.py

Adds g['lu'] = {'home': ..., 'away': ...} to every game that lacks it:
  NHL: {'g': [[id, name, shots against, goals against, minutes], ...]}  goalies, starter first (most minutes)
  NBA: {'p': [[id, minutes, pts, reb, ast], ...]}                        everyone who played
  NFL: {'qb': [id, name, attempts, yards, td, int, sacks]}               the passer with the most attempts
Standard library only; no key needed.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edge_data as D   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'edge_games.json')


def mins(s):
    try:
        if ':' in str(s):
            a, b = str(s).split(':')
            return int(a) + int(b) / 60
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def num(s):
    try:
        return float(str(s).split('/')[-1] if '/' in str(s) else s)
    except (TypeError, ValueError):
        return 0.0


def box(sp, gid):
    cat, lg = D.LG[sp]
    s = D.get('https://site.api.espn.com/apis/site/v2/sports/%s/%s/summary?event=%s' % (cat, lg, gid))
    teams = ((s or {}).get('boxscore') or {}).get('players') or []
    comp = (((s or {}).get('header') or {}).get('competitions') or [{}])[0]
    side_of = {c['team']['abbreviation']: c['homeAway'] for c in comp.get('competitors', []) if c.get('team')}
    out = {}
    for t in teams:
        side = side_of.get(t['team'].get('abbreviation'))
        if not side:
            continue
        cats = {c.get('name'): c for c in t.get('statistics', [])}
        if sp == 'nhl':
            gc = cats.get('goalies') or {}
            k = gc.get('labels') or gc.get('keys') or []
            rows = []
            for a in gc.get('athletes', []):
                v = dict(zip(k, a.get('stats') or []))
                rows.append([a['athlete'].get('id'), a['athlete'].get('displayName'), num(v.get('SA')), num(v.get('GA')), mins(v.get('TOI'))])
            rows.sort(key=lambda r: -r[4])
            out[side] = {'g': rows}
        elif sp == 'nba':
            c = next(iter(cats.values()), {}) if cats else {}
            k = c.get('labels') or c.get('keys') or []
            rows = []
            for a in c.get('athletes', []):
                if a.get('didNotPlay') or not a.get('stats'):
                    continue
                v = dict(zip(k, a['stats']))
                m = mins(v.get('MIN'))
                if m <= 0:
                    continue
                rows.append([a['athlete'].get('id'), round(m, 1), num(v.get('PTS')), num(v.get('REB')), num(v.get('AST'))])
            out[side] = {'p': rows}
        else:
            pc = cats.get('passing') or {}
            k = pc.get('labels') or pc.get('keys') or []
            best = None
            for a in pc.get('athletes', []):
                v = dict(zip(k, a.get('stats') or []))
                att = num(str(v.get('C/ATT', '0/0')).split('/')[-1])
                sk = num(str(v.get('SACKS', '0-0')).split('-')[0])
                row = [a['athlete'].get('id'), a['athlete'].get('displayName'), att, num(v.get('YDS')), num(v.get('TD')), num(v.get('INT')), sk]
                if not best or att > best[2]:
                    best = row
            out[side] = {'qb': best}
    return out if len(out) == 2 else None


def main():
    db = json.load(open(OUT, encoding='utf-8'))
    n = 0
    for sp in ('nfl', 'nba', 'nhl'):
        for g in db.get(sp, []):
            if g.get('lu'):
                continue
            lu = box(sp, g['id'])
            if lu:
                g['lu'] = lu
                n += 1
            time.sleep(0.1)
        print(sp, sum(1 for g in db.get(sp, []) if g.get('lu')), 'of', len(db.get(sp, [])), 'with lineups')
    tmp = OUT + '.tmp'
    json.dump(db, open(tmp, 'w', encoding='utf-8'), separators=(',', ':'))
    os.replace(tmp, OUT)
    print('added', n)


if __name__ == '__main__':
    main()
