#!/usr/bin/env python3
"""Check fresh Sharp Sheet data and copy it into sheet/data, one sport at a time (Dec 11 2026).

  python3 sheet/publish.py /tmp/ss [--dry]

Each sport is checked on its own, so a problem in one never blocks the others (Dec 10-11: ESPN corrected 3 college
football player rows and that kept good NFL and NHL data off the page). Completed games never disappear, so games and
team_games may not shrink; player_games may shrink by up to 0.5% because ESPN corrects box scores.
A sport that fails keeps its old files and its old meta.json entry. Exit code 0 = at least one sport copied, 1 = none.
"""
import csv
import json
import os
import shutil
import sys

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
MUST = ('games', 'team_games', 'player_games', 'upcoming')
EXTRA = {'nfl': ['nfl_adv.csv'], 'nhl': ['nhl_skaters.csv', 'goalies.csv']}      # files that belong to one sport
SHARED = ['teams.csv', 'injuries.csv', 'dk_props.csv', 'dimers.csv', 'bpi.csv']  # all sports in one file
SLACK = 0.005


def rows(path):
    with open(path, encoding='utf-8', newline='') as f:
        return max(0, sum(1 for _ in csv.reader(f)) - 1)


def check(new, sp):
    for t in MUST:
        n = os.path.join(new, '%s_%s.csv' % (sp, t))
        o = os.path.join(DATA, '%s_%s.csv' % (sp, t))
        if not os.path.exists(n) or os.path.getsize(n) == 0:
            return '%s_%s.csv is missing or empty' % (sp, t)
        if t == 'upcoming' or not os.path.exists(o):
            continue
        a, b = rows(n), rows(o)
        if a < (b * (1 - SLACK) if t == 'player_games' else b):
            return '%s_%s.csv shrank from %d to %d rows' % (sp, t, b, a)
    return ''


def main():
    args = [a for a in sys.argv[1:] if a != '--dry']
    dry = '--dry' in sys.argv
    new = args[0]
    try:
        meta = json.load(open(os.path.join(new, 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError) as e:
        print('publish: meta.json unusable (%s), nothing copied' % e)
        return 1
    try:
        old = json.load(open(os.path.join(DATA, 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError):
        old = {}
    ok, copy = [], []
    for sp in [k for k, v in meta.items() if isinstance(v, dict) and 'games' in v]:
        bad = check(new, sp)
        if bad:
            print('publish: %s NOT published: %s' % (sp, bad))
            if sp in old:
                meta[sp] = old[sp]
            else:
                del meta[sp]
            continue
        ok.append(sp)
        copy += ['%s_%s.csv' % (sp, t) for t in MUST] + EXTRA.get(sp, [])
        print('publish: %s ok, %s games through %s' % (sp, meta[sp]['games'], meta[sp].get('last')))
    if not ok:
        print('publish: no sport passed, nothing copied')
        return 1
    for f in copy + SHARED:
        p = os.path.join(new, f)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            print('publish: %s missing, kept the old one' % f)
        elif not dry:
            shutil.copyfile(p, os.path.join(DATA, f))
    if not dry:
        with open(os.path.join(DATA, 'meta.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(meta, f, indent=1)
    print('publish: %s %s' % ('would copy' if dry else 'copied', ', '.join(ok)))
    if not dry:
        print('publish: ' + snapshot())
    return 0


def snapshot():
    """Dec 19 2026 (Keith): save this morning's Parlay-tab suggestions to sheet/data/suggest_log.json (sheet/snapshot.cjs,
    the same model.js code as the page) so the Accuracy tab can grade the lists really shown. Never stops the publish."""
    import subprocess
    node = shutil.which('node')
    if not node:
        return 'suggestions log skipped (no node)'
    try:
        r = subprocess.run([node, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snapshot.cjs'), DATA],
                           capture_output=True, text=True, timeout=300)
        return ((r.stdout or '') + (r.stderr or '')).strip()[-300:] or 'suggestions log: no output'
    except Exception as e:  # noqa: BLE001
        return 'suggestions log failed: %s' % str(e)[:120]


if __name__ == '__main__':
    sys.exit(main())
