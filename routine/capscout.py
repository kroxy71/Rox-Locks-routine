#!/usr/bin/env python3
"""Find possible new cappers (weekly; see the "Scouting" part of routine/CAPPERS.md). Dec 8 2026.

  python routine/capscout.py find   [--out DIR] [--dry]   leads -> DIR/candidates.json (+ 2 sample images each)
  python routine/capscout.py status                       trial cappers: days on trial, bets logged, what is due

Leads come from:
  - accounts the current cappers tag or mention (tallied for free by capfetch.py in data/capfetch_state.json)
  - X recent search for slip posts with images (X API, env X_BEARER_TOKEN; about 100 posts read = about $0.50)
  - Instagram top posts for a few betting hashtags (Apify, env APIFY_TOKEN)
The script only gathers and ranks leads. Claude then looks at the sample images and decides who goes on trial (at most
5 a week) by adding them to data/cappers.json with "trial": true, "since", "found". Tokens are never printed.
"""
import datetime
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capfetch import APIFY, CAP, REPO, STATE, X_API, arg, download, http, safe_err  # noqa: E402

BET = re.compile(r'parlay|slip|lock|\bsgp\b|\+\d{3,}|\bml\b|\bover\b|\bunder\b|anytime|\bunits?\b|\bu\b|cash(ed)?|tail|potd|play of the day', re.I)
PROMO = re.compile(r'promo|sign ?up|deposit|bonus bet|code\b|link in bio|discord|subscribe|vip|giveaway|dm (me|for)', re.I)
X_QUERY = '(parlay OR "my slip" OR "bet slip" OR potd OR "play of the day") has:images -is:retweet -is:reply lang:en'
TAGS = ['parlay', 'nbapicks', 'nflpicks', 'sportsbetting', 'nhlpicks']
TRIAL_DAYS, DECIDE_DAYS, MAX_NEW = 14, 7, 5


def known(d):
    s = set()
    for k, v in d['cappers'].items():
        s.add(('x' if v.get('site') == 'x' else 'ig') + ':' + v['handle'].lower())
    for h in d.get('scout_skip') or []:
        s.add(h.lower())
    return s


def find():
    out = os.path.abspath(arg('--out', os.path.join(REPO, 'scratch', 'capscout')))
    os.makedirs(out, exist_ok=True)
    d = json.load(open(CAP, encoding='utf-8'))
    try:
        state = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    skip, leads, report = known(d), {}, {}

    def lead(key, **kw):
        if key in skip:
            return None
        L = leads.setdefault(key, {'id': key, 'site': key.split(':')[0], 'handle': key.split(':', 1)[1], 'why': [], 'posts': [],
                                   'score': 0.0})
        for k, v in kw.items():
            if k == 'why' and v not in L['why']:
                L['why'].append(v)
        return L

    for key, t in (state.get('mentions') or {}).items():
        L = lead(key, why='tagged by ' + ', '.join(t['by']))
        if L:
            L['score'] += 3 * len(t['by']) + t['n']

    tok = os.environ.get('X_BEARER_TOKEN')
    if tok:
        q = {'query': X_QUERY, 'max_results': '100', 'sort_order': 'relevancy', 'tweet.fields': 'created_at,public_metrics,author_id',
             'expansions': 'author_id,attachments.media_keys', 'user.fields': 'username,public_metrics,description',
             'media.fields': 'url,type'}
        try:
            r = json.loads(http(X_API + '/tweets/search/recent?' + urllib.parse.urlencode(q), tok))
            users = {u['id']: u for u in (r.get('includes') or {}).get('users') or []}
            media = {m['media_key']: m for m in (r.get('includes') or {}).get('media') or []}
            for t in r.get('data') or []:
                u = users.get(t.get('author_id')) or {}
                if not u.get('username') or not BET.search(t.get('text', '')):
                    continue
                L = lead('x:' + u['username'].lower(), why='X search: slip posts')
                if not L:
                    continue
                m = t.get('public_metrics') or {}
                L['followers'] = (u.get('public_metrics') or {}).get('followers_count')
                L['bio'] = (u.get('description') or '')[:160]
                L['score'] += 2 + min(m.get('like_count', 0), 2000) / 200
                if PROMO.search(t.get('text', '') + ' ' + L['bio']):
                    L['promo'] = True
                imgs = [media[k]['url'] for k in (t.get('attachments') or {}).get('media_keys') or [] if media.get(k, {}).get('url')]
                L['posts'].append({'url': 'https://x.com/%s/status/%s' % (u['username'], t['id']), 'time': t.get('created_at'),
                                   'text': t.get('text', '')[:280], 'likes': m.get('like_count', 0), 'img': imgs[:1]})
            report['x'] = 'ok %d posts' % len(r.get('data') or [])
        except Exception as e:
            report['x'] = 'failed: ' + safe_err(e)
    else:
        report['x'] = 'skipped: X_BEARER_TOKEN not set'

    atok = os.environ.get('APIFY_TOKEN')
    if atok:
        inp = {'directUrls': ['https://www.instagram.com/explore/tags/%s/' % t for t in TAGS], 'resultsType': 'posts',
               'resultsLimit': 20, 'addParentData': False}
        try:
            items = json.loads(http(APIFY + '?timeout=240', atok, inp, timeout=300))
            for it in items if isinstance(items, list) else []:
                h = str(it.get('ownerUsername') or '').lower()
                cap = it.get('caption') or ''
                if not h or not BET.search(cap):
                    continue
                L = lead('ig:' + h, why='Instagram top posts #' + ' #'.join(t for t in TAGS if t in cap.lower())[:60])
                if not L:
                    continue
                L['score'] += 2 + min(it.get('likesCount') or 0, 2000) / 200
                if PROMO.search(cap):
                    L['promo'] = True
                L['posts'].append({'url': 'https://www.instagram.com/p/%s/' % it.get('shortCode'), 'time': it.get('timestamp'),
                                   'text': cap[:280], 'likes': it.get('likesCount'), 'img': [it.get('displayUrl')] if it.get('displayUrl') else []})
            report['instagram'] = 'ok %d posts' % (len(items) if isinstance(items, list) else 0)
        except Exception as e:
            report['instagram'] = 'failed: ' + safe_err(e)
    else:
        report['instagram'] = 'skipped: APIFY_TOKEN not set'

    ranked = sorted(leads.values(), key=lambda L: (-L['score'], L['id']))
    ranked = [L for L in ranked if L['posts'] or L['score'] >= 4][:15]
    for L in ranked:
        L['score'] = round(L['score'], 1)
        L['samples'] = []
        for n, p in enumerate([p for p in L['posts'] if p['img']][:2]):
            f = download(p['img'][0], os.path.join(out, L['site'] + '_' + L['handle'], 'sample_%d.jpg' % (n + 1)))
            if f:
                L['samples'].append(f)
    json.dump({'made': datetime.date.today().isoformat(), 'sources': report, 'max_new': MAX_NEW, 'leads': ranked},
              open(os.path.join(out, 'candidates.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for s, r in report.items():
        print('%s: %s' % (s, r))
    for L in ranked:
        print('%5.1f %-3s %-24s %s%s' % (L['score'], L['site'], L['handle'], '; '.join(L['why'])[:70], ' [promo?]' if L.get('promo') else ''))
    print('capscout: %d leads -> %s' % (len(ranked), os.path.join(out, 'candidates.json')))


def status():
    d = json.load(open(CAP, encoding='utf-8'))
    today = datetime.date.today()
    rows = []
    for k, v in d['cappers'].items():
        if not v.get('trial'):
            continue
        since = datetime.date.fromisoformat(v.get('since') or today.isoformat())
        days = (today - since).days
        bets = [b for b in d['bets'] if b['capper'] == k]
        due = 'decide (drop on %s if not approved)' % (since + datetime.timedelta(days=TRIAL_DAYS + DECIDE_DAYS)) if days >= TRIAL_DAYS else ''
        if days >= TRIAL_DAYS + DECIDE_DAYS:
            due = 'DROP: not approved in time'
        rows.append({'key': k, 'name': v.get('name', k), 'handle': v['handle'], 'site': v.get('site', 'ig'), 'since': since.isoformat(),
                     'days': days, 'bets': len(bets), 'bet_days': len({b['date'] for b in bets}), 'due': due, 'found': v.get('found', '')})
    print(json.dumps(rows, indent=1))


if __name__ == '__main__':
    {'find': find, 'status': status}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: (print(__doc__), sys.exit(2)))()
