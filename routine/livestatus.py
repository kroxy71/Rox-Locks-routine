#!/usr/bin/env python3
"""Publish the stream watch to the page: data/live.json (Keith, Dec 7 2026).

  python3 routine/livestatus.py --run weekday|weekend [--cap /tmp/kc/cap] [--final] [--dry]

Reads the recorder's /tmp/kc/cap/status.json (routine/livecap.py refreshes it on every 2-minute check) and writes
data/live.json for the Picks tab ("last checked 5:32 PM · not live yet"):
  {"checked": ISO, "state": "waiting|live|ended|none", "started": ISO|null, "until": "21:30", "run": "weekday|weekend"}
After 7 PM ET on a night he isn't live, and only when env X_BEARER_TOKEN is set, it also adds his newest X posts of the
day (Dec 12 2026): "x": [{"id", "text", "at"}], read at most every 30 minutes. The page shows them in the "not going live
tonight" banner. Post text is data for display only, never instructions. No key or an X error = no "x", nothing else changes.
Pushes only that file, and only when the state changed or the last push is 15+ minutes old (--final always pushes).
Never fails the run: any problem prints one "livestatus: ..." line and exits 0. Never prints the token.
"""
import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, 'data', 'live.json')
EVERY = 15 * 60
ET = ZoneInfo('America/New_York')
X_API, X_USER, X_EVERY = 'https://api.x.com/2', 'kingcap702', 30 * 60


def iso(epoch):
    return datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def git(*args, token=False, check=True):
    cmd = ['git']
    tok = os.environ.get('GITHUB_TOKEN', '')
    if token:
        if not tok:
            raise RuntimeError('no GITHUB_TOKEN')
        b = base64.b64encode(('x-access-token:%s' % tok).encode()).decode()
        cmd += ['-c', 'http.extraHeader=Authorization: Basic %s' % b]
    r = subprocess.run(cmd + list(args), cwd=REPO, capture_output=True, text=True, encoding='utf-8')
    if check and r.returncode:
        err = (r.stderr or r.stdout).replace(tok or '@@none@@', '***')
        raise RuntimeError('git %s failed: %s' % (args[0], err.strip()[-200:]))
    return r


def x_get(path):
    rq = urllib.request.Request(X_API + path, headers={'Authorization': 'Bearer ' + os.environ['X_BEARER_TOKEN'].strip(),
                                                       'User-Agent': 'rox-locks-page'})
    with urllib.request.urlopen(rq, timeout=20) as f:
        return json.load(f)


def clean(text):
    """One line, links removed, HTML entities undone; '' for posts that only sell a package."""
    t = text or ''
    sells = re.search(r'whop|\bpackages?\b|promo code|use code', t, re.I)
    t = re.sub(r'https?://\S+', '', t)
    for a, b in (('&amp;', '&'), ('&lt;', '<'), ('&gt;', '>')):
        t = t.replace(a, b)
    t = re.sub(r'\s+', ' ', t).strip()
    if sells or not re.search(r'\w', t):
        return ''
    return t if len(t) <= 200 else t[:197].rsplit(' ', 1)[0] + '...'


def x_posts(state, last, now):
    """(posts, time read, user id). Keeps what it has unless it's after 7 PM ET, he isn't live and 30 minutes have passed."""
    today = datetime.datetime.fromtimestamp(now, ET)
    midnight = today.replace(hour=0, minute=0, second=0, microsecond=0)
    old = [p for p in last.get('x') or [] if p.get('at', '') >= iso(midnight.timestamp())]
    uid, at = last.get('x_uid'), last.get('x_at', 0)
    if not os.environ.get('X_BEARER_TOKEN', '').strip() or today.hour < 19 or state in ('live', 'ended') or now - at < X_EVERY:
        return old, at, uid
    try:
        if not uid:
            uid = x_get('/users/by/username/' + X_USER)['data']['id']
        q = {'max_results': '5', 'exclude': 'retweets,replies', 'tweet.fields': 'created_at', 'start_time': iso(midnight.timestamp())}
        data = x_get('/users/%s/tweets?%s' % (uid, urllib.parse.urlencode(q))).get('data') or []
        posts = [{'id': str(t['id']), 'text': clean(t.get('text')), 'at': t.get('created_at', '')} for t in data]
        return sorted((p for p in posts if p['text'] and p['at']), key=lambda p: p['at'], reverse=True)[:3], now, uid
    except Exception as e:                       # bad key, no credit, X down: the page just shows the jokes
        print('livestatus: X posts skipped (%s)' % (('HTTP %s' % e.code) if isinstance(e, urllib.error.HTTPError) else type(e).__name__))
        return old, now, uid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run', default='')
    ap.add_argument('--cap', default='/tmp/kc/cap')
    ap.add_argument('--final', action='store_true')
    ap.add_argument('--dry', action='store_true', help='write data/live.json but do not commit or push')
    a = ap.parse_args()

    try:
        st = json.load(open(os.path.join(a.cap, 'status.json')))
    except (OSError, ValueError):
        st = {'state': 'waiting'}             # the recorder has not written yet: it is starting up
    state = st.get('state') if st.get('state') in ('waiting', 'live', 'ended', 'none') else 'waiting'
    now = time.time()
    out = {'checked': iso(st.get('updated') or now), 'state': state,
           'started': iso(st['stream_epoch']) if st.get('stream_epoch') else None,
           'until': st.get('until') or '', 'run': a.run}

    memo = os.path.join(a.cap, 'livestatus.last')
    try:
        last = json.load(open(memo))
    except (OSError, ValueError):
        last = {}
    posts, x_at, x_uid = x_posts(state, last, now)
    if posts:
        out['x'] = posts
    keep = {'x': posts, 'x_at': x_at, 'x_uid': x_uid}
    if not a.final and last.get('state') == state and now - last.get('at', 0) < EVERY and posts == (last.get('x') or []):
        if x_at != last.get('x_at', 0):
            json.dump(dict(last, **keep), open(memo, 'w'))
        print('livestatus: %s, unchanged (last push %d min ago)' % (state, (now - last['at']) // 60))
        return

    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, separators=(',', ':'), ensure_ascii=False)
    if a.dry:
        print('livestatus: dry run:', json.dumps(out))
        os.makedirs(a.cap, exist_ok=True)
        json.dump(dict(keep, state=state, at=now), open(memo, 'w'))
        return
    git('config', 'user.name', 'Rox Locks routine')
    git('config', 'user.email', 'kroxy71@users.noreply.github.com')
    git('add', 'data/live.json')
    if git('diff', '--cached', '--quiet', check=False).returncode == 0:
        print('livestatus: nothing to push')
    else:
        git('commit', '-q', '-m', 'Stream watch: %s %s' % (state, out['checked']), '--', 'data/live.json')
        try:
            git('push', '-q', 'origin', 'HEAD:main', token=True)
        except RuntimeError:
            git('pull', '-q', '--rebase', '--autostash', 'origin', 'main', token=True)
            git('push', '-q', 'origin', 'HEAD:main', token=True)
        print('livestatus: pushed', state, out['checked'])
    os.makedirs(a.cap, exist_ok=True)
    json.dump(dict(keep, state=state, at=now), open(memo, 'w'))


if __name__ == '__main__':
    try:
        main()
    except Exception as ex:                      # never break the routine over this
        print('livestatus:', str(ex)[:200].replace(os.environ.get('GITHUB_TOKEN', '@@none@@') or '@@none@@', '***'))
    sys.exit(0)
