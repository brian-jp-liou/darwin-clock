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


def press_in_window(name, end, now, sleep, stop):
    """[O2 2026-11-23, RG-O2-CLOCKRETRY-1123] Press `name` once; on any error or a non-204 try again every 2 minutes until the press's
    last useful minute `end` or the job's own deadline `stop` (whichever is first). Returns 'pressed', 'already' or 'failed'.
    Example: GitHub answers 502 at 20:01 -> tries 20:03, 20:05 ... until 20:30; the chain lives on either way."""
    while True:
        try:
            if pressed_today(name, now(ET)):
                print(f'[clock] {name}: already pressed today', flush=True)
                return 'already'
            if press(name):
                return 'pressed'
        except Exception as e:
            print(f'[clock] {name}: try failed at {now(ET):%H:%M}: {e}', flush=True)
        if now(ET) + timedelta(minutes=2) > min(end, stop()):
            return 'failed'
        sleep(120)


def restart(test=''):
    """Hand over to a fresh job of this workflow (workflow_dispatch with this repository's own token: no schedule needed).
    3 tries, 60 seconds apart; False only when all fail (then the two morning schedules revive the chain)."""
    for i in range(3):
        try:
            s, _ = api('POST', f"https://api.github.com/repos/{os.environ['SELF_REPO']}/actions/workflows/clock.yml/dispatches",
                       os.environ['SELF_TOKEN'], {'ref': 'main', 'inputs': {'test': test}})
            print(f'[clock] restarted itself: HTTP {s}', flush=True)
            if s == 204:
                return True
        except Exception as e:
            print(f'[clock] restart try {i + 1} failed: {e}', flush=True)
        time.sleep(60)
    print('::error::restart failed 3 times; the morning schedules must revive the clock')
    return False


def next_press(t, done):
    """[CEO10 2026-11-22, FG-CEO10-FLOOR1-SILENT-1122] The next press at or after t (New York): (name, when, end).
    Monday-Friday only; a press whose last useful minute passed, or that this chain already made, is skipped."""
    for k in range(8):
        d = t if k == 0 else (t + timedelta(days=k)).replace(hour=0, minute=0, second=0, microsecond=0)
        if d.weekday() > 4:
            continue
        for name, at, last in PRESSES:
            when = d.replace(hour=at[0], minute=at[1], second=0, microsecond=0)
            end = d.replace(hour=last[0], minute=last[1], second=59, microsecond=0)
            if t <= end and (f'{d:%Y-%m-%d}', name) not in done:
                return name, when, end
    raise RuntimeError('no press within 8 days')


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
    # [CEO10 2026-11-22, FG-CEO10-FLOOR1-SILENT-1122] A chain that never ends: after the evening's presses (and over the
    # weekend) the job sleeps toward the next weekday press and hands over every 340 minutes. On NY Friday 2026-11-21 GitHub
    # dropped both morning schedules of this repository (and all 33 of the private floor-1 schedules): a clock that needs a
    # schedule every morning missed the trade. Now the schedules only revive a broken chain (the concurrency group keeps one).
    done = set()
    while True:
        t = now(ET)
        name, when, end = next_press(t, done)
        wait = (when - t).total_seconds()
        budget = LINK_S - (clock() - t0)
        if wait > budget:   # sleep what this job may, then hand over
            print(f'[clock] New York {t:%a %H:%M}: next press {name} {when:%a %H:%M}; sleeping {max(budget, 0) / 60:.0f} minutes, then restarting', flush=True)
            sleep(max(budget, 0))
            return 0 if restart() else 1
        if wait > 0:
            print(f'[clock] New York {t:%a %H:%M:%S}: waiting {wait / 60:.0f} minutes for {name}', flush=True)
            sleep(wait)
        done.add((f'{when:%Y-%m-%d}', name))
        r = press_in_window(name, end, now, sleep, lambda: now(ET) + timedelta(seconds=LINK_S - (clock() - t0)))
        if r == 'failed':
            print(f'::error::press {name} failed until {end:%H:%M} New York')   # keep the chain alive: the next evening still matters
        if r == 'pressed' and name == 'trade':
            try:
                keepalive(now(ET))
            except Exception as e:
                print(f'[clock] keepalive failed: {e}', flush=True)


if __name__ == '__main__':
    sys.exit(main())
