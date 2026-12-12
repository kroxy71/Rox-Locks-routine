#!/usr/bin/env python3
"""Is another picks run already on this stream? (Dec 12 2026)  Run it once at the start of every stream run, before livecap.py.

  python3 routine/liveguard.py            scheduled run (weekday evening, weekend stream)
  python3 routine/liveguard.py --extra    LIVE NOW run (started by the site's Twitch check, or any time outside the schedule)

Reads data/live.json from the fresh clone; the run that is watching pushes it every 15-25 minutes. Prints one line:
GO ... or STOP ... . A scheduled run stops only when another run is recording ("live"), because two waiting windows may
overlap; a LIVE NOW run also stops when another run is waiting, since that one will catch the stream by itself.
"""
import datetime
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRESH_MIN = 30


def decide(d, now, extra):
    try:
        age = (now - datetime.datetime.fromisoformat(d['checked'].replace('Z', '+00:00'))).total_seconds() / 60
    except (KeyError, TypeError, ValueError, AttributeError):
        return 'GO (no usable stream status)'
    state = d.get('state')
    if age < FRESH_MIN and (state == 'live' or (extra and state == 'waiting')):
        return 'STOP: another run is already on it (%s, checked %d min ago)' % (state, age)
    return 'GO (last status: %s, %d min ago)' % (state, age)


if __name__ == '__main__':
    try:
        doc = json.load(open(os.path.join(REPO, 'data', 'live.json'), encoding='utf-8'))
    except (OSError, ValueError):
        doc = {}
    print(decide(doc, datetime.datetime.now(datetime.timezone.utc), '--extra' in sys.argv))
