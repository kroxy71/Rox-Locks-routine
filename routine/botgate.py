#!/usr/bin/env python3
"""Rox Locks Computer: decide what this run does (Keith, Dec 5 2026).

  python3 routine/botgate.py [--now 2026-12-05T10:00:00-05:00] [--repo .] [--manual] [--poll]

The Computer waits for KingCap's (and the cappers') picks before it bets, up to a deadline (ET):
  Sat 11:00 AM, Sun 12:30 PM, Mon-Fri 6:00 PM.
Run slots (ET), from the routine's cron `0 10,11,12,17,18 * * *` (routines must be at least 1 hour apart):
  Mon-Fri: 11:00 grade; 17:00, 18:00 check
  Sat:     10:00 grade + check; 11:00 check
  Sun:     11:00 grade + check; 12:00 check (polls the repo until the 12:30 deadline)
A run Keith starts by hand outside the slots: --manual (treated as a check slot).
Prints key=value lines; the last line is decision=SKIP|WAIT|POLL|GRADE|GO|DONE:
  SKIP  - not a slot today: stop now, no push
  WAIT  - already graded today, no KingCap picks yet, deadline more than 35 minutes away: stop now, no push
  POLL  - like WAIT but the deadline is at most 35 minutes away: run again with --poll, which pulls the repo
          every 5 minutes until KingCap's picks arrive or the deadline passes, then prints decision=GO
  GRADE - grade earlier bets and publish (set waiting), then stop: no new bets yet
  GO    - grade (if not done today) and build today's card now
  DONE  - today's own bets are already placed: grade only if graded_today=no, else stop
Reads data/bot.json, data/history.json, data/cappers.json. Standard library only.
"""
import argparse
import datetime
import json
import os
import subprocess
import time

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo('America/New_York')
except Exception:  # pragma: no cover
    ET = None

OWN = {'ml', 'parlay', 'prop', 'longshot'}
# weekday() Mon=0 .. Sun=6 -> (grade slots, check slots, deadline)
PLAN = {d: (['11:00'], ['17:00', '18:00'], '18:00') for d in range(5)}
PLAN[5] = (['10:00'], ['10:00', '11:00'], '11:00')
PLAN[6] = (['11:00'], ['11:00', '12:00'], '12:30')
POLL_MIN, POLL_EVERY = 35, 300


def load(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return default


def to_et(s):
    d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    if d.tzinfo is None:
        d = d.replace(tzinfo=ET)
    return d.astimezone(ET)


def slot_of(now):
    """the hour's :00 slot, up to 45 minutes after it (the scheduler adds a fixed offset, 7 minutes for this routine)"""
    return '%02d:00' % now.hour if now.minute <= 45 else None


def state(repo, now):
    today = now.date().isoformat()
    bot = load(os.path.join(repo, 'data', 'bot.json'), {})
    hist = load(os.path.join(repo, 'data', 'history.json'), [])
    cappers = load(os.path.join(repo, 'data', 'cappers.json'), {})
    kc = sum(1 for o in hist if o.get('d') == today)
    cp = sum(1 for b in cappers.get('bets') or [] if b.get('date') == today)
    own = sum(1 for b in bot.get('bets') or [] if b.get('date') == today and b.get('cat') in OWN)
    ga = bot.get('graded_at') or ''
    graded = bool(ga) and to_et(ga).date().isoformat() == today
    return kc, cp, own, graded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--now', default='')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--manual', action='store_true')
    ap.add_argument('--poll', action='store_true')
    a = ap.parse_args()
    now = to_et(a.now) if a.now else datetime.datetime.now(ET)
    grade_slots, check_slots, dl = PLAN[now.weekday()]
    deadline = now.replace(hour=int(dl[:2]), minute=int(dl[3:]), second=0, microsecond=0)
    slot = slot_of(now)
    kc, cp, own_today, graded_today = state(a.repo, now)

    is_grade = slot in grade_slots
    is_check = slot in check_slots or a.manual
    near = deadline - now <= datetime.timedelta(minutes=POLL_MIN)
    if own_today:
        decision = 'DONE' if (is_grade or is_check) else 'SKIP'
    elif not (is_grade or is_check):
        decision = 'SKIP'
    elif is_check and (kc > 0 or now >= deadline - datetime.timedelta(minutes=1)):
        decision = 'GO'
    elif is_check and near and now < deadline:
        decision = 'POLL'  # the GO that follows grades too when graded_today=no
    elif not graded_today:
        decision = 'GRADE'
    else:
        decision = 'WAIT'

    if a.poll and decision == 'POLL':
        while True:
            left = (deadline - datetime.datetime.now(ET)).total_seconds()
            if left <= 0:
                break
            time.sleep(min(POLL_EVERY, left))
            subprocess.run(['git', '-C', a.repo, 'pull', '-q', '--ff-only'], check=False)
            kc, cp, own_today, graded_today = state(a.repo, now)
            print('poll %s kingcap=%d cappers=%d' % (datetime.datetime.now(ET).strftime('%H:%M'), kc, cp), flush=True)
            if kc > 0 or own_today:
                break
        decision = 'DONE' if own_today else 'GO'

    print('now_et=%s' % now.strftime('%a %Y-%m-%d %H:%M'))
    print('slot=%s' % (slot or 'none'))
    print('deadline=%s ET (%s)' % (deadline.strftime('%a %I:%M %p'), deadline.astimezone(datetime.timezone.utc)
                                     .strftime('%Y-%m-%dT%H:%M:%SZ')))
    print('kingcap=%d' % kc)
    print('cappers=%d' % cp)
    print('own_bets_today=%d' % own_today)
    print('graded_today=%s' % ('yes' if graded_today else 'no'))
    print('decision=%s' % decision)


if __name__ == '__main__':
    main()
