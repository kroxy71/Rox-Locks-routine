#!/usr/bin/env python3
"""Is another picks run already on this stream? (Dec 12 2026)  Run it once at the start of every stream run, before livecap.py.

  python3 routine/liveguard.py            scheduled run (weekday evening, weekend stream)
  python3 routine/liveguard.py --extra    LIVE NOW run (started by the site's Twitch check, or any time outside the schedule)

Reads data/live.json from the fresh clone; the run that is watching pushes it every 15-25 minutes. Prints one line:
GO ... or STOP ... . A scheduled run stops only when another run is recording ("live"), because two waiting windows may
overlap; a LIVE NOW run also stops when another run is waiting, since that one will catch the stream by itself.

QUICK ... (scheduled weekend runs only, Dec 12 2026): today's picks email is already out (data/emails.json), so check Twitch once
instead of waiting 75 minutes. See "Quick run" in PROCEDURE.md section C.
"""
import datetime
import json
import os
import sys
from zoneinfo import ZoneInfo

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRESH_MIN = 30
ET = ZoneInfo('America/New_York')


def bet_day(t):
    return (t.astimezone(ET) - datetime.timedelta(hours=4)).date()      # a betting day runs to 4 AM, like the page


def picks_out(emails, now):
    for e in emails if isinstance(emails, list) else []:
        try:
            if e['kind'] == 'picks' and bet_day(datetime.datetime.fromisoformat(e['sent'].replace('Z', '+00:00'))) == bet_day(now):
                return True
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return False


def decide(d, now, extra, emails=()):
    weekend = bet_day(now).weekday() >= 5
    if weekend and not extra and picks_out(emails, now):
        go = "QUICK: today's picks are already out, check Twitch once"
    else:
        go = 'GO'
    try:
        age = (now - datetime.datetime.fromisoformat(d['checked'].replace('Z', '+00:00'))).total_seconds() / 60
    except (KeyError, TypeError, ValueError, AttributeError):
        return go + ' (no usable stream status)'
    state = d.get('state')
    if age < FRESH_MIN and (state == 'live' or (extra and state == 'waiting')):
        return 'STOP: another run is already on it (%s, checked %d min ago)' % (state, age)
    return go + ' (last status: %s, %d min ago)' % (state, age)


def load(name, empty):
    try:
        return json.load(open(os.path.join(REPO, 'data', name), encoding='utf-8'))
    except (OSError, ValueError):
        return empty


if __name__ == '__main__':
    print(decide(load('live.json', {}), datetime.datetime.now(datetime.timezone.utc), '--extra' in sys.argv, load('emails.json', [])))
