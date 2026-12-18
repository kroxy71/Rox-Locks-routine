#!/usr/bin/env python3
"""The win line (Keith, Dec 11 2026): no paper bet is placed unless it wins at least MIN_WIN times its stake.

$25 must win $37.50 or more and $50 must win $75 or more, which is American odds of +150 or longer.

  python3 routine/winline.py [data/bot.json] [--base FILE] [--dry]

Checks the bets this run added (ids that are not in the committed data/bot.json; --base compares with another file).
Every one under the line is dropped, with the public comparison bets of games no other bet uses any more, and at_risk is
recomputed. Bets placed before this run are never touched. kcbets.py and smartbets.py import clears() for the same rule.
"""
import argparse
import json
import os
import subprocess

# Dec 18 2026 (Keith): the win line is OFF. Since Dec 11 it kept favorites, KingCap bets and most parlays out and
# left mostly long-odds NHL goal props (3-30, -$690). 0 lets every price through; set 1.5 again to turn it back on.
MIN_WIN = 0
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def win_x(odds):
    """profit per $1 staked at American odds"""
    odds = float(odds)
    return odds / 100.0 if odds > 0 else 100.0 / -odds


def clears(odds):
    return win_x(odds) >= MIN_WIN - 1e-9


def clears_dec(dec):
    """the same test for decimal odds (parlays)"""
    return dec - 1 >= MIN_WIN - 1e-9


def ok(bet):
    """odds decide; a to_win that does not reach the line fails too (rounding tolerance 1 cent)"""
    try:
        return clears(bet['odds']) and float(bet['to_win']) >= MIN_WIN * float(bet['stake']) - 0.011
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return False


def teams(x):
    return frozenset((x.get('game') or '').split(' @ ')) if ' @ ' in (x.get('game') or '') else x.get('game')


def committed():
    try:
        out = subprocess.run(['git', '-C', REPO, 'show', 'HEAD:data/bot.json'], capture_output=True, check=True).stdout
        return json.loads(out.decode('utf-8'))
    except Exception as e:
        raise SystemExit('winline: cannot read the committed data/bot.json (%s); nothing checked' % e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bot', nargs='?', default=os.path.join(REPO, 'data', 'bot.json'))
    ap.add_argument('--base')
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    bot = json.load(open(a.bot, encoding='utf-8'))
    base = json.load(open(a.base, encoding='utf-8')) if a.base else committed()
    old = {b.get('id') for b in base.get('bets', [])}
    old_pub = {b.get('id') for b in base.get('public', [])}
    new = [b for b in bot['bets'] if b.get('id') not in old and b.get('status') == 'pending']
    bad = [b for b in new if not ok(b)]
    for b in bad:
        print('  DROPPED $%s to win $%s (%s) %s' % (b.get('stake'), b.get('to_win'), b.get('odds'), b.get('title')))
    pub = 0
    if bad:
        drop = {id(b) for b in bad}
        lost = {(b.get('date'), teams(l)) for b in bad for l in b.get('legs', [])}
        bot['bets'] = [b for b in bot['bets'] if id(b) not in drop]
        used = {(b.get('date'), teams(l)) for b in bot['bets'] for l in b.get('legs', [])}
        keep = [p for p in bot.get('public', []) if p.get('id') in old_pub or (p.get('date'), teams(p)) not in lost - used]
        pub = len(bot.get('public', [])) - len(keep)
        bot['public'] = keep
        bot['at_risk'] = sum(b.get('stake') or 0 for b in bot['bets'] if b.get('status') == 'pending')
        if not a.dry:
            with open(a.bot, 'w', encoding='utf-8', newline='\n') as f:
                json.dump(bot, f, ensure_ascii=False, indent=1)
    print('winline: %d new bets, %d clear %.1fx the stake, %d dropped (and %d public bets)%s' % (
        len(new), len(new) - len(bad), MIN_WIN, len(bad), pub, ' [dry]' if a.dry else ''))


if __name__ == '__main__':
    main()
