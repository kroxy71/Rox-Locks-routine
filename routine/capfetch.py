#!/usr/bin/env python3
"""Fetch the cappers' new posts without a browser (see routine/CAPPERS.md). Dec 8 2026.

  python routine/capfetch.py [--out DIR] [--days 3] [--only key,key] [--dry]

X: official X API v2 (pay-per-use), env X_BEARER_TOKEN. Only posts newer than the last pull (data/capfetch_state.json)
are read, so each pull costs a few cents.
Instagram: Apify's apify/instagram-scraper actor, env APIFY_TOKEN.

Writes DIR/posts.json = [{capper, name, site, post, url, time, text, images: [local paths], reply_to}] and downloads every
image into DIR/<capper>/. Posts already in data/cappers.json are left out. The state file is only updated without --dry;
commit it with the bets. Tokens are sent in headers and never printed. Each source fails on its own: the others still run.
Exit 0 when at least one source worked.
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = os.path.join(REPO, 'data', 'cappers.json')
STATE = os.path.join(REPO, 'data', 'capfetch_state.json')
UA = 'roxlocks-capfetch/1.0'
X_API = 'https://api.x.com/2'
APIFY = 'https://api.apify.com/v2/acts/apify~instagram-scraper/run-sync-get-dataset-items'


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def http(url, token=None, data=None, timeout=60):
    h = {'User-Agent': UA}
    if token:
        h['Authorization'] = 'Bearer ' + token
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        h['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def safe_err(e):
    """Error text without anything that could hold a token."""
    if isinstance(e, urllib.error.HTTPError):
        try:
            detail = json.loads(e.read().decode('utf-8', 'replace'))
            detail = detail.get('title') or detail.get('detail') or (detail.get('error') or {}).get('message') or ''
        except Exception:
            detail = ''
        return 'HTTP %d %s' % (e.code, str(detail)[:120])
    return type(e).__name__ + ': ' + str(e)[:120]


def download(url, path):
    try:
        data = http(url, timeout=60)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(data)
        return path
    except Exception as e:
        print('  image failed (%s)' % safe_err(e))
        return None


def tally(state, site, handle, by):
    """Accounts the cappers tag or mention: leads for routine/capscout.py."""
    if not handle:
        return
    t = state.setdefault('mentions', {}).setdefault(site + ':' + str(handle).lower().lstrip('@'), {'n': 0, 'by': []})
    t['n'] += 1
    if by not in t['by']:
        t['by'].append(by)


def fetch_x(caps, state, out, since_dt, report):
    tok = os.environ.get('X_BEARER_TOKEN')
    if not tok:
        report['x'] = 'skipped: X_BEARER_TOKEN not set'
        return []
    xs = {k: v for k, v in caps.items() if v.get('site') == 'x'}
    if not xs:
        return []
    ids = state.setdefault('x_ids', {})
    need = [v['handle'] for k, v in xs.items() if v['handle'].lower() not in ids]
    try:
        for i in range(0, len(need), 100):
            r = json.loads(http(X_API + '/users/by?usernames=' + ','.join(need[i:i + 100]), tok))
            for u in r.get('data') or []:
                ids[u['username'].lower()] = u['id']
            for e in r.get('errors') or []:
                print('  X: %s: %s' % (e.get('value'), e.get('title') or e.get('detail')))
    except Exception as e:
        report['x'] = 'failed looking up handles: ' + safe_err(e)
        return []
    posts, ok, bad = [], 0, []
    last = state.setdefault('x_last', {})
    for k, v in xs.items():
        uid = ids.get(v['handle'].lower())
        if not uid:
            bad.append(k + ' (handle not found)')
            continue
        q = {'max_results': '20', 'tweet.fields': 'created_at,conversation_id,in_reply_to_user_id,referenced_tweets,entities',
             'expansions': 'attachments.media_keys', 'media.fields': 'url,preview_image_url,type', 'exclude': 'retweets'}
        if last.get(k):
            q['since_id'] = last[k]
        else:
            q['start_time'] = since_dt.strftime('%Y-%m-%dT%H:%M:%SZ')
        try:
            r = json.loads(http(X_API + '/users/%s/tweets?%s' % (uid, urllib.parse.urlencode(q)), tok))
        except Exception as e:
            bad.append('%s (%s)' % (k, safe_err(e)))
            continue
        ok += 1
        media = {m['media_key']: m for m in (r.get('includes') or {}).get('media') or []}
        tw = r.get('data') or []
        if tw:
            last[k] = max(tw, key=lambda t: int(t['id']))['id']
        for t in tw:
            imgs = []
            for n, mk in enumerate((t.get('attachments') or {}).get('media_keys') or []):
                m = media.get(mk) or {}
                u = m.get('url') or m.get('preview_image_url')
                if u:
                    u += ('&' if '?' in u else '?') + 'name=large' if 'pbs.twimg.com/media' in u else ''
                    p = download(u, os.path.join(out, k, '%s_%d.jpg' % (t['id'], n + 1)))
                    if p:
                        imgs.append(p)
            ref = [x['id'] for x in t.get('referenced_tweets') or [] if x.get('type') == 'replied_to']
            for m in (t.get('entities') or {}).get('mentions') or []:
                tally(state, 'x', m.get('username'), k)
            posts.append({'capper': k, 'name': v.get('name', k), 'site': 'x', 'post': t['id'],
                          'url': 'https://x.com/%s/status/%s' % (v['handle'], t['id']), 'time': t.get('created_at'),
                          'text': t.get('text', ''), 'images': imgs, 'reply_to': ref[0] if ref else None})
        time.sleep(0.3)
    report['x'] = 'ok %d handles, %d new posts' % (ok, len(posts)) + ('; failed: ' + ', '.join(bad) if bad else '')
    return posts


def fetch_ig(caps, state, out, since_dt, report):
    tok = os.environ.get('APIFY_TOKEN')
    if not tok:
        report['instagram'] = 'skipped: APIFY_TOKEN not set'
        return []
    igs = {k: v for k, v in caps.items() if v.get('site', 'ig') != 'x'}
    if not igs:
        return []
    last = state.setdefault('ig_last', {})
    oldest = min([last.get(k) or since_dt.strftime('%Y-%m-%dT%H:%M:%SZ') for k in igs])
    inp = {'directUrls': ['https://www.instagram.com/%s/' % v['handle'] for v in igs.values()],
           'resultsType': 'posts', 'resultsLimit': 12, 'onlyPostsNewerThan': oldest[:10], 'addParentData': False}
    try:
        items = json.loads(http(APIFY + '?timeout=240', tok, inp, timeout=300))
    except Exception as e:
        report['instagram'] = 'failed: ' + safe_err(e)
        return []
    if isinstance(items, dict):
        report['instagram'] = 'failed: ' + str(items.get('error') or items)[:150]
        return []
    by_handle = {v['handle'].lower(): k for k, v in igs.items()}
    posts = []
    for it in items:
        if it.get('error'):
            print('  Instagram: %s' % str(it.get('error'))[:120])
            continue
        k = by_handle.get(str(it.get('ownerUsername') or '').lower())
        ts = it.get('timestamp') or ''
        if not k or not it.get('shortCode') or (last.get(k) and ts <= last[k]):
            continue
        for m in list(it.get('mentions') or []) + [u.get('username') for u in it.get('taggedUsers') or [] if isinstance(u, dict)]:
            tally(state, 'ig', m, k)
        urls = [c.get('displayUrl') for c in it.get('childPosts') or [] if c.get('displayUrl')] or it.get('images') or [it.get('displayUrl')]
        imgs = [p for n, u in enumerate([u for u in urls if u][:10])
                for p in [download(u, os.path.join(out, k, '%s_%d.jpg' % (it['shortCode'], n + 1)))] if p]
        posts.append({'capper': k, 'name': igs[k].get('name', k), 'site': 'ig', 'post': it['shortCode'],
                      'url': 'https://www.instagram.com/p/%s/' % it['shortCode'], 'time': ts, 'text': it.get('caption') or '',
                      'images': imgs, 'reply_to': None, 'type': it.get('type')})
    for p in posts:
        last[p['capper']] = max(last.get(p['capper']) or '', p['time'])
    report['instagram'] = 'ok %d handles, %d new posts' % (len(igs), len(posts))
    return posts


def main():
    out = os.path.abspath(arg('--out', os.path.join(REPO, 'scratch', 'capposts')))
    days = float(arg('--days', '3'))
    only = set(filter(None, (arg('--only') or '').split(',')))
    d = json.load(open(CAP, encoding='utf-8'))
    caps = {k: v for k, v in d['cappers'].items() if not v.get('dropped') and (not only or k in only)}
    have = {(b['capper'], str(b['post'])) for b in d['bets']}
    try:
        state = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    since_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    os.makedirs(out, exist_ok=True)
    report = {}
    posts = fetch_x(caps, state, out, since_dt, report) + fetch_ig(caps, state, out, since_dt, report)
    posts = [p for p in posts if (p['capper'], p['post']) not in have]
    posts.sort(key=lambda p: (p['capper'], p['time'] or ''))
    json.dump(posts, open(os.path.join(out, 'posts.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    state['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if '--dry' not in sys.argv:
        open(STATE, 'w', encoding='utf-8', newline='\n').write(json.dumps(state, indent=1, sort_keys=True))
    by = {}
    for p in posts:
        by[p['capper']] = by.get(p['capper'], 0) + 1
    for s, r in report.items():
        print('%s: %s' % (s, r))
    print('capfetch: %d new posts %s, %d images -> %s%s' % (len(posts), by, sum(len(p['images']) for p in posts),
          os.path.join(out, 'posts.json'), ' [dry]' if '--dry' in sys.argv else ''))
    sys.exit(0 if any(r.startswith('ok') for r in report.values()) else 1)


if __name__ == '__main__':
    main()
