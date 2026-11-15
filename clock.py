#!/usr/bin/env python3
"""DARWIN clock - presses floor 1 of the private DARWIN repository at exact New York times, using GitHub Actions only
(manager 2026-11-15, ruling 136: "only GitHub Actions", "only US Eastern time", "all order work inside the maintenance hour;
download the data before it").
  17:05 New York (Monday-Friday) -> workflow_dispatch floor1-alpaca-daily.yml with clock=data  (the close is saved before 20:00)
  20:01 New York (Monday-Friday) -> workflow_dispatch floor1-alpaca-daily.yml with clock=trade (orders inside 20:00-20:55)
GitHub starts schedules hours late, so this job starts early and WAITS here. This repository is public, so the waiting costs no
minutes of the private repository. Before GitHub's 6-hour job limit the job restarts itself (workflow_dispatch with its own token).
A press that already happened today is never repeated. No press at all -> the private repository falls back to its own schedule
(card OPS-5), unchanged.
TEST=data presses DATA once now (on a weekend the private gate answers NO: nothing is downloaded and nothing is traded).
TEST=manual waits for the next 20:00:30 New York (any day) and presses one MANUAL run there (the driver trades inside 20:00-20:55).
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
WORKFLOW = 'floor1-alpaca-daily.yml'
PRESSES = (('data', (17, 5), (19, 59)), ('trade', (20, 1), (20, 30)))   # name, press time, last useful minute (New York)
LINK_S = 340 * 60   # restart well before GitHub's 360-minute job limit


def api(method, url, token, body=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                                          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'darwin-clock'})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return r.status, (json.loads(raw) if raw else None)


def pressed_today(name, now):
    """True when the private repository already has a run named ...clock=<name> since 16:00 New York today."""
    since = now.replace(hour=16, minute=0, second=0, microsecond=0).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    _, d = api('GET', f"https://api.github.com/repos/{os.environ['TARGET']}/actions/workflows/{WORKFLOW}/runs?per_page=50&created=%3E%3D{since}",
               os.environ['TOKEN'])
    return any((r.get('display_title') or '').endswith(f'clock={name}') for r in (d or {}).get('workflow_runs', []))


def press(name):
    s, _ = api('POST', f"https://api.github.com/repos/{os.environ['TARGET']}/actions/workflows/{WORKFLOW}/dispatches",
               os.environ['TOKEN'], {'ref': 'main', 'inputs': {'clock': '0' if name == 'manual' else name}})
    print(f'[clock] pressed {name}: HTTP {s}', flush=True)
    return s == 204


def restart(test=''):
    s, _ = api('POST', f"https://api.github.com/repos/{os.environ['SELF_REPO']}/actions/workflows/clock.yml/dispatches",
               os.environ['SELF_TOKEN'], {'ref': 'main', 'inputs': {'test': test}})
    print(f'[clock] restarted itself: HTTP {s}', flush=True)


def keepalive(t):
    """GitHub turns off the schedules of a public repository after 60 days without a commit: once a month, after the TRADE press,
    write the month into heartbeat.txt (one small commit)."""
    url = f"https://api.github.com/repos/{os.environ['SELF_REPO']}/contents/heartbeat.txt"
    try:
        _, d = api('GET', url, os.environ['SELF_TOKEN'])
        sha, old = d.get('sha'), __import__('base64').b64decode(d.get('content', '')).decode().strip()
    except Exception:
        sha, old = None, ''
    month = f'{t:%Y-%m}'
    if old != month:
        body = {'message': f'heartbeat {month}', 'content': __import__('base64').b64encode(month.encode()).decode()}
        if sha:
            body['sha'] = sha
        s, _ = api('PUT', url, os.environ['SELF_TOKEN'], body)
        print(f'[clock] heartbeat {month}: HTTP {s}', flush=True)


def main(now=datetime.now, sleep=time.sleep, clock=time.time):
    t0 = clock()
    if os.environ.get('TEST', '') == 'data':
        return 0 if press('data') else 1
    if os.environ.get('TEST', '') == 'manual':   # one manual run at the next 20:00:30 New York, any day
        t = now(ET)
        when = t.replace(hour=20, minute=0, second=30, microsecond=0)
        if t > t.replace(hour=20, minute=40, second=0, microsecond=0):
            when += timedelta(days=1)
        wait = (when - t).total_seconds()
        budget = LINK_S - (clock() - t0)
        if wait > budget:
            print(f'[clock] New York {t:%a %H:%M}: the manual press at {when:%a %H:%M} is beyond this job; sleeping {budget / 60:.0f} minutes, then restarting', flush=True)
            sleep(budget)
            restart('manual')
            return 0
        if wait > 0:
            print(f'[clock] New York {t:%a %H:%M:%S}: waiting {wait / 60:.0f} minutes for the manual press', flush=True)
            sleep(wait)
        if pressed_today('0', now(ET)):
            print('[clock] manual: already pressed this evening')
            return 0
        return 0 if press('manual') else 1
    if now(ET).weekday() > 4:
        print(f'[clock] New York {now(ET):%a %H:%M}: weekend, nothing to press')
        return 0
    for name, at, last in PRESSES:
        t = now(ET)
        when = t.replace(hour=at[0], minute=at[1], second=0, microsecond=0)
        end = t.replace(hour=last[0], minute=last[1], second=59, microsecond=0)
        if t > end:
            print(f'[clock] {name}: New York {t:%H:%M} is after {last[0]}:{last[1]:02d}; skipped')
            continue
        wait = (when - t).total_seconds()
        if wait > 0:
            budget = LINK_S - (clock() - t0)
            if wait > budget:   # sleep what this job may, then hand over (never a loop of empty restarts)
                print(f'[clock] New York {t:%H:%M}: {name} at {at[0]}:{at[1]:02d} is beyond this job; sleeping {budget / 60:.0f} minutes, then restarting', flush=True)
                sleep(budget)
                restart()
                return 0
            print(f'[clock] New York {t:%H:%M:%S}: waiting {wait / 60:.0f} minutes for {name}', flush=True)
            sleep(wait)
        if pressed_today(name, now(ET)):
            print(f'[clock] {name}: already pressed today')
            continue
        if not (press(name) or (sleep(30) or press(name))):
            print(f'::error::press {name} failed twice')
            return 1
        if name == 'trade':
            keepalive(now(ET))
    return 0


if __name__ == '__main__':
    sys.exit(main())
