#!/usr/bin/env python3
"""Closing line value for the Rox Locks Computer's paper bets (data/bot.json).

  python3 routine/clv.py [--dry] [--days 10]

For every ml / spread / total leg whose game has started and that has no closing line yet, read DraftKings' closing
line from ESPN (sports.core.api.espn.com .../competitions/<id>/odds, "close") and mark the leg:
  leg.close = {"odds": -155, "line": -1.5 or null, "book": "DraftKings"}
  leg.clv   = "beat" | "even" | "missed"   (beat = the bet got a better number than the close)
Same line: compare prices. Different line: the better line wins (more points on a spread, a lower over / higher under).
Each bet then gets bet.clv from its priced legs (more beat than missed = beat). Props have no ESPN close and are skipped.
Standard library only.
"""
import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gather as G  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.join(os.path.dirname(HERE), 'data', 'bot.json')
SPORT = {'NFL': 'nfl', 'NCAAF': 'ncaaf', 'NBA': 'nba', 'NHL': 'nhl', 'MLB': 'mlb', 'NCAAB': 'ncaab'}


def num(v):
    if isinstance(v, dict):
        v = v.get('american', v.get('value'))
    if v in (None, '', 'EVEN', 'even'):
        return 100 if v in ('EVEN', 'even') else None
    try:
        return float(str(v).replace('+', ''))
    except ValueError:
        return None


def close_odds(sp, eid):
    sport, league = G.PATH[sp].split('/')
    raw = G.cached('espn_odds_%s.json' % eid, lambda: G.http('https://sports.core.api.espn.com/v2/sports/%s/leagues/%s/events/%s/competitions/%s/odds'
                                                            % (sport, league, eid, eid)))
    if not raw:
        return None
    items = json.loads(raw).get('items') or []
    items = [i for i in items if i.get('close')] or items
    if not items:
        return None
    dk = [i for i in items if 'draftkings' in ((i.get('provider') or {}).get('name') or '').lower()]
    return (dk or items)[0]


def grade(bet_odds, bet_line, c_odds, c_line, better_line_is):
    """better_line_is: +1 when a higher line is better for the bettor, -1 when lower, 0 for moneyline"""
    if c_odds is None:
        return None
    if better_line_is and bet_line is not None and c_line is not None and abs(bet_line - c_line) > 1e-9:
        return 'beat' if (bet_line - c_line) * better_line_is > 0 else 'missed'
    a, b = G.dec(bet_odds), G.dec(c_odds)
    if abs(a - b) < 1e-9:
        return 'even'
    return 'beat' if a > b else 'missed'


def leg_clv(leg, games_cache):
    sp = SPORT.get(leg.get('sp'))
    if not sp or leg.get('kind') not in ('ml', 'spread', 'total') or sp not in G.PATH:
        return False
    start = datetime.datetime.fromisoformat(leg['start'].replace('Z', '+00:00'))
    if start > datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=15):
        return False                      # not started yet: the line has not closed
    day = start.astimezone(G.ET).date()
    key = (sp, day)
    if key not in games_cache:
        games_cache[key] = G.espn_games(sp, day)
    names = [leg.get('team'), leg.get('opp')]
    if ' @ ' in (leg.get('game') or ''):
        names = leg['game'].split(' @ ')
    g = G.find_game(games_cache[key], sp, names)
    if not g:
        return False
    item = close_odds(sp, g['id'])
    if not item:
        return False
    book = (item.get('provider') or {}).get('name') or 'ESPN'
    if leg['kind'] == 'total':
        c = item.get('close') or {}
        ou = leg.get('ou', 'over')
        c_odds, c_line = num(c.get(ou)), num(c.get('total'))
        res = grade(leg['odds'], leg.get('line'), c_odds, c_line, -1 if ou == 'over' else 1)
    else:
        side = G.side_of(g, leg.get('team') or '')
        if not side:
            return False
        c = (item.get(side + 'TeamOdds') or {}).get('close') or {}
        if leg['kind'] == 'ml':
            c_odds, c_line = num(c.get('moneyLine')), None
            res = grade(leg['odds'], None, c_odds, None, 0)
        else:
            c_odds, c_line = num(c.get('spread')), num(c.get('pointSpread'))
            res = grade(leg['odds'], leg.get('line'), c_odds, c_line, 1)
    if res is None:
        return False
    leg['close'] = {'odds': int(c_odds), 'line': c_line, 'book': book}
    leg['clv'] = res
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--days', type=int, default=10, help='only bets placed in the last N days')
    a = ap.parse_args()
    bot = json.load(open(BOT, encoding='utf-8'))
    since = (datetime.datetime.now(G.ET).date() - datetime.timedelta(days=a.days)).isoformat()
    cache, n_legs, n_bets = {}, 0, 0
    for b in bot.get('bets', []):
        if str(b.get('date', '')) < since:
            continue
        changed = False
        for leg in b.get('legs') or []:
            if 'clv' in leg:
                continue
            try:
                if leg_clv(leg, cache):
                    n_legs += 1
                    changed = True
            except Exception as ex:
                print('  clv skip %s: %s' % (leg.get('sel'), str(ex)[:80]))
        priced = [l['clv'] for l in b.get('legs') or [] if l.get('clv')]
        if changed and priced:
            w, l_ = priced.count('beat'), priced.count('missed')
            b['clv'] = 'beat' if w > l_ else 'missed' if l_ > w else 'even'
            n_bets += 1
    if not a.dry:
        with open(BOT, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(bot, f, ensure_ascii=False, indent=1)
    allb = [b for b in bot.get('bets', []) if b.get('clv')]
    print('closing lines: %d legs, %d bets updated; all time beat %d, even %d, missed %d%s' % (
        n_legs, n_bets, sum(b['clv'] == 'beat' for b in allb), sum(b['clv'] == 'even' for b in allb), sum(b['clv'] == 'missed' for b in allb),
        ' [dry]' if a.dry else ''))


if __name__ == '__main__':
    try:
        main()
    except Exception as ex:
        print('clv failed:', str(ex)[:300])
        sys.exit(1)
