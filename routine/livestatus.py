#!/usr/bin/env python3
"""Publish the stream watch to the page: data/live.json (Keith, Dec 7 2026).

  python3 routine/livestatus.py --run weekday|weekend [--cap /tmp/kc/cap] [--final] [--dry]

Reads the recorder's /tmp/kc/cap/status.json (routine/livecap.py refreshes it on every 2-minute check) and writes
data/live.json for the Picks tab ("last checked 5:32 PM · not live yet"):
  {"checked": ISO, "state": "waiting|live|ended|none", "started": ISO|null, "until": "21:30", "run": "weekday|weekend"}
Pushes only that file, and only when the state changed or the last push is 15+ minutes old (--final always pushes).
Never fails the run: any problem prints one "livestatus: ..." line and exits 0. Never prints the token.
"""
import argparse
import base64
import datetime
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, 'data', 'live.json')
EVERY = 15 * 60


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
    if not a.final and last.get('state') == state and now - last.get('at', 0) < EVERY:
        print('livestatus: %s, unchanged (last push %d min ago)' % (state, (now - last['at']) // 60))
        return

    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, separators=(',', ':'))
    if a.dry:
        print('livestatus: dry run:', json.dumps(out))
        os.makedirs(a.cap, exist_ok=True)
        json.dump({'state': state, 'at': now}, open(memo, 'w'))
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
    json.dump({'state': state, 'at': now}, open(memo, 'w'))


if __name__ == '__main__':
    try:
        main()
    except Exception as ex:                      # never break the routine over this
        print('livestatus:', str(ex)[:200].replace(os.environ.get('GITHUB_TOKEN', '@@none@@') or '@@none@@', '***'))
    sys.exit(0)
