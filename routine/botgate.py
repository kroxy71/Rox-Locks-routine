#!/usr/bin/env python3
"""Rox Locks Computer: decide what this run does (Keith, Dec 5 2026).

  python3 routine/botgate.py [--now 2026-12-05T10:00:00-05:00] [--repo .]

The Computer waits for KingCap's (and the cappers') picks before it bets, up to a deadline (ET):
  Sat 11:00 AM, Sun 12:30 PM, Mon-Fri 6:00 PM.
Run slots (ET), from the routine's cron `0,30 10-12,17-18 * * *`:
  Mon-Fri: 11:00 grade; 17:00, 17:30, 18:00 check
  Sat:     10:00 grade + check; 10:30, 11:00 check
  Sun:     11:00 grade + check; 11:30, 12:00, 12:30 check
A manual run (outside every slot) with --manual is treated as a check slot.
Prints key=value lines; the last line is decision=SKIP|WAIT|GRADE|GO|DONE:
  SKIP  - not a slot today: stop now, no push
  WAIT  - already graded today, no KingCap picks yet, before the deadline: stop now, no push
  GRADE - grade earlier bets and publish (set waiting), then stop: no new bets yet
  GO    - grade (if not done today) and build today's card now
  DONE  - today's own bets are already placed: grade only if graded_today=no, else stop
Reads data/bot.json, data/history.json, data/cappers.json. Standard library only.
"""
import argparse
import datetime
import json
import os

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo('America/New_York')
except Exception:  # pragma: no cover
    ET = None

OWN = {'ml', 'parlay', 'prop', 'longshot'}
# weekday() Mon=0 .. Sun=6 -> (grade slots, check slots, deadline)
PLAN = {d: (['11:00'], ['17:00', '17:30', '18:00'], '18:00') for d in range(5)}
PLAN[5] = (['10:00'], ['10:00', '10:30', '11:00'], '11:00')
PLAN[6] = (['11:00'], ['11:00', '11:30', '12:00', '12:30'], '12:30')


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
    """nearest :00/:30 slot within 20 minutes after it (cloud starts can lag a few minutes)"""
    m = now.hour * 60 + now.minute
    base = m - m % 30
    return '%02d:%02d' % divmod(base, 60) if m - base <= 20 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--now', default='')
    ap.add_argument('--repo', default='.')
    ap.add_argument('--manual', action='store_true')
    a = ap.parse_args()
    now = to_et(a.now) if a.now else datetime.datetime.now(ET)
    today = now.date().isoformat()
    grade_slots, check_slots, dl = PLAN[now.weekday()]
    deadline = now.replace(hour=int(dl[:2]), minute=int(dl[3:]), second=0, microsecond=0)
    slot = slot_of(now)

    bot = load(os.path.join(a.repo, 'data', 'bot.json'), {})
    hist = load(os.path.join(a.repo, 'data', 'history.json'), [])
    cappers = load(os.path.join(a.repo, 'data', 'cappers.json'), {})
    kc = sum(1 for o in hist if o.get('d') == today)
    cp = sum(1 for b in cappers.get('bets') or [] if b.get('date') == today)
    own_today = sum(1 for b in bot.get('bets') or [] if b.get('date') == today and b.get('cat') in OWN)
    ga = bot.get('graded_at') or ''
    graded_today = bool(ga) and to_et(ga).date().isoformat() == today

    is_grade = slot in grade_slots
    is_check = slot in check_slots or a.manual
    if own_today:
        decision = 'DONE' if (is_grade or is_check) else 'SKIP'
    elif not (is_grade or is_check):
        decision = 'SKIP'
    elif is_check and (kc > 0 or now >= deadline - datetime.timedelta(minutes=1)):
        decision = 'GO'
    elif not graded_today:
        decision = 'GRADE'
    else:
        decision = 'WAIT'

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
