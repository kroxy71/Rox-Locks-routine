#!/usr/bin/env python3
"""Add newly collected capper bets to data/cappers.json (see routine/CAPPERS.md).

  python routine/capadd.py <new_bets.json> [--dry]

new_bets.json = a list of bets: {capper, post, date (ET game date), title, odds ("+499" or null), stake (number or null),
legs: [{text, spec?}], note?}. Bets already in the file (same capper + post + title) are skipped. Each new bet gets
res "pending", profit null and live true (the page grades it from ESPN); legs without a spec get res "nograde".
"""
import datetime
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = os.path.join(REPO, 'data', 'cappers.json')
KINDS = {'p', 'pu', 'ml', 'spread', 'total', 'td', 'ttotal', 'margin', 'first'}
STATS = {'pts', 'reb', 'ast', 'pra', 'pr', 'pa', 'ra', 'stl', 'blk', 'threes', 'sog', 'atg', 'hpts', 'rec', 'recyds', 'rushyds',
         'passyds', 'rushrecyds', 'passrushyds', 'passtd', 'longrec', 'td',
         'sv', 'bs', 'patt', 'pcmp', 'dd', 'td3', 'ppp'}
PER_STATS = {'NFL': {'passyds', 'recyds', 'rushyds', 'rushrecyds', 'rec'}, 'NCAAF': {'passyds', 'recyds', 'rushyds', 'rushrecyds', 'rec'},
             'NBA': {'pts'}, 'NCAAB': {'pts'}, 'WNBA': {'pts'}}   # props the page can grade for one quarter (spec "per")
TEAM_STATS = {'sog'}   # team-stat spreads (NHL shots on goal)
SPORTS = {'NFL', 'NCAAF', 'NBA', 'NCAAB', 'NHL', 'MLB', 'WNBA'}


def check(b, caps):
    errs = []
    if b.get('capper') not in caps:
        errs.append('unknown capper %r (add it to cappers first)' % b.get('capper'))
    for k in ('post', 'date', 'title'):
        if not b.get(k):
            errs.append('missing ' + k)
    try:
        datetime.date.fromisoformat(b.get('date', ''))
    except ValueError:
        errs.append('date must be YYYY-MM-DD')
    if not b.get('legs'):
        errs.append('no legs')
    for i, l in enumerate(b.get('legs') or []):
        s = l.get('spec')
        if not l.get('text'):
            errs.append('leg %d has no text' % (i + 1))
        if not s:
            continue
        if s.get('k') not in KINDS or s.get('sp') not in SPORTS:
            errs.append('leg %d: bad k/sp %r' % (i + 1, s))
        if s.get('k') in ('p', 'pu') and (not s.get('player') or s.get('stat') not in STATS):
            errs.append('leg %d: player/stat %r' % (i + 1, s))
        if s.get('k') == 'p' and not isinstance(s.get('min'), (int, float)):
            errs.append('leg %d: p needs a numeric min (over 18.5 -> min 19)' % (i + 1))
        if s.get('k') == 'pu' and not isinstance(s.get('line'), (int, float)):
            errs.append('leg %d: pu needs a numeric line' % (i + 1))
        if s.get('k') in ('ml', 'spread', 'ttotal', 'margin') and not s.get('team'):
            errs.append('leg %d: needs team' % (i + 1))
        if s.get('k') == 'total' and not (s.get('a') and s.get('b') and s.get('ou') in ('over', 'under')):
            errs.append('leg %d: total needs a, b, ou, line' % (i + 1))
        if s.get('k') == 'ttotal' and not (s.get('ou') in ('over', 'under') and isinstance(s.get('line'), (int, float))):
            errs.append('leg %d: ttotal needs ou and a numeric line' % (i + 1))
        if s.get('k') == 'margin' and not (isinstance(s.get('min'), (int, float)) and isinstance(s.get('max'), (int, float, type(None)))):
            errs.append('leg %d: margin needs a numeric min (and max, unless it is open-ended)' % (i + 1))
        if s.get('k') == 'first' and not (s.get('sp') == 'NHL' and s.get('player')):
            errs.append('leg %d: first (first goal of the game) is NHL only and needs player' % (i + 1))
        if s.get('per') is not None:
            per = s.get('per')
            if s.get('k') in ('p', 'pu'):
                if s.get('stat') not in PER_STATS.get(s.get('sp'), set()) or not (per in (1, 2, 3, 4) or (per == 'each' and s.get('sp') in ('NBA', 'NCAAB', 'WNBA'))):
                    errs.append('leg %d: per (one quarter) works for NFL pass/rec/rush yds + rec and basketball pts; per 1-4 or "each" (basketball)' % (i + 1))
            elif s.get('k') == 'total':
                if per not in (1, 2, 3, 4):
                    errs.append('leg %d: total per must be 1-4' % (i + 1))
            else:
                errs.append('leg %d: per only goes on p, pu or total' % (i + 1))
        if s.get('k') == 'spread' and s.get('stat') is not None and (s.get('stat') not in TEAM_STATS or s.get('sp') != 'NHL'):
            errs.append('leg %d: a team-stat spread is NHL shots only (stat "sog")' % (i + 1))
        if s.get('stat') == 'ppp' and s.get('sp') != 'NHL':
            errs.append('leg %d: ppp (power-play points) is NHL only' % (i + 1))
        if s.get('stat') in ('dd', 'td3') and (s.get('k') != 'p' or s.get('min') != 1):
            errs.append('leg %d: dd / td3 is always k "p" with min 1' % (i + 1))
    return errs


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    new = json.load(open(sys.argv[1], encoding='utf-8'))
    d = json.load(open(CAP, encoding='utf-8'))
    have = {(b['capper'], b['post'], b['title']) for b in d['bets']}
    bad, add = 0, []
    for b in new:
        e = check(b, d['cappers'])
        if e:
            bad += 1
            print('SKIPPED %s / %s: %s' % (b.get('capper'), b.get('title'), '; '.join(e)))
            continue
        if (b['capper'], b['post'], b['title']) in have:
            continue
        for l in b['legs']:
            l.setdefault('res', 'pending' if l.get('spec') else 'nograde')
        b.update(res='pending', profit=None, live=True)
        add.append(b)
        have.add((b['capper'], b['post'], b['title']))
    if add:
        d['bets'] += add
        d['to'] = max([d['to']] + [b['date'] for b in add])
        d['updated'] = datetime.date.today().isoformat()
        d['loaded'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')   # the page's "Picks loaded" time
    if '--dry' not in sys.argv:
        open(CAP, 'w', encoding='utf-8', newline='\n').write(json.dumps(d, ensure_ascii=False, separators=(',', ':')))
    by = {}
    for b in add:
        by[b['capper']] = by.get(b['capper'], 0) + 1
    print('cappers: added %d bets %s, skipped %d bad, file now %d bets%s' % (len(add), by, bad, len(d['bets']), ' [dry]' if '--dry' in sys.argv else ''))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
