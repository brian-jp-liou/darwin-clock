#!/usr/bin/env python3
"""DARWIN clock - presses floor 1 of the private DARWIN repository at exact New York times, using GitHub Actions only
(manager 2026-11-15, ruling 136: "only GitHub Actions", "only US Eastern time", "all order work inside the maintenance hour;
download the data before it").
  17:05 New York (Monday-Friday) -> workflow_dispatch floor1-alpaca-daily.yml with clock=data  (the close is saved before 20:00)
  20:01 New York (Monday-Friday) -> workflow_dispatch floor1-alpaca-daily.yml with clock=trade (orders inside 20:00-20:55)
  08:05 New York (Monday-Friday) -> workflow_dispatch floor1-alpaca-daily.yml with clock=recover (ASK 239: the gate sends last
        evening's plan before the 09:30 opening auction only when last evening has no FRESH run; otherwise it answers NO)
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
# name, press time, last useful minute, start of 'already pressed today' (New York). In time order: next_press walks them in this order.
# [O 2026-12-14, ASK 239] recover: the private gate takes it from 08:00 to 09:15; the last try is 09:00, so a slow runner still starts
# its gate before 09:15. Before: GitHub delivered no floor-1 schedule inside 08:00-09:15 from 12-08 to 12-14, so a missed evening was
# never recovered (one missed night at 1e8: -11.62%, RG-H-MISS-NIGHT-1208).
PRESSES = (('recover', (8, 5), (9, 0), (7, 0)), ('arm', (14, 40), (15, 59), (14, 0)), ('data', (17, 5), (19, 59), (14, 0)),
           ('trade', (20, 1), (20, 30), (14, 0)))
OURS_ONLY = ('arm',)   # an older driver takes arm as a trade press and waits 5 hours: only ours gets it. [O 2026-12-16] recover goes to the Dutch repository too: every driver from 20261211 knows it (its gate answers NO when last evening traded)
LINK_S = 330 * 60   # restart well before GitHub's 360-minute job limit
RESTART_UNTIL = 355 * 60   # [O 2026-12-16] keep trying to hand over until here (12-04: the chain broke and a 5.5-hour-late schedule revived it)
WARN_DAYS = 14      # [O2 2026-11-23, ASK 54 step 3] warn when a dispatch token ends in 14 days or fewer
LAST_HEADERS = {}   # headers of the newest API answer (the token's end date rides on every answer)


def targets():
    """[O2 2026-11-23, ASK 54 step 4, RG-O2-CLOCK345-1123] (name, repository, token, workflow) of every repository this clock presses:
    ours always; the Dutch one only when the variable DUTCH_TARGET and the secret DUTCH_DISPATCH_TOKEN are both set (changing their
    repository = changing that one variable). Example: DUTCH_TARGET=nl-owner/darwin-nl -> each press goes to both."""
    t = [('ours', os.environ['TARGET'], os.environ['TOKEN'], WORKFLOW)]
    if os.environ.get('DUTCH_TARGET') and os.environ.get('DUTCH_TOKEN'):
        t.append(('dutch', os.environ['DUTCH_TARGET'], os.environ['DUTCH_TOKEN'], os.environ.get('DUTCH_WORKFLOW') or WORKFLOW))
    return t


def presses():
    """The ARM press (14:40, tells floor 1 the clock is alive today) only when the variable CLOCK_ARM is 1: switch it on after the
    driver that knows `arm` is shipped (RG-CEO11-CLOCKARM-1122: an older driver takes arm as a trade press and waits 5 hours)."""
    return tuple(p for p in PRESSES if p[0] != 'arm' or os.environ.get('CLOCK_ARM') == '1')


def api(method, url, token, body=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                                          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'darwin-clock'})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        LAST_HEADERS.clear(); LAST_HEADERS.update(dict(r.headers.items()))
        return r.status, (json.loads(raw) if raw else None)


def pressed_today(name, now, tg=None):
    """True when the target repository already has a run named ...clock=<name> since 14:00 New York today (the ARM press is 14:40);
    for recover since 07:00 New York today (the RECOVER press is 08:05)."""
    _, repo, token, wf = tg or targets()[0]
    h, m = next((p[3] for p in PRESSES if p[0] == name), (14, 0))
    since = now.replace(hour=h, minute=m, second=0, microsecond=0).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    _, d = api('GET', f"https://api.github.com/repos/{repo}/actions/workflows/{wf}/runs?per_page=50&created=%3E%3D{since}", token)
    return any((r.get('display_title') or '').endswith(f'clock={name}') for r in (d or {}).get('workflow_runs', []))


def press(name, tg=None):
    who, repo, token, wf = tg or targets()[0]
    s, _ = api('POST', f"https://api.github.com/repos/{repo}/actions/workflows/{wf}/dispatches",
               token, {'ref': 'main', 'inputs': {'clock': '0' if name == 'manual' else name}})
    print(f'[clock] pressed {name} ({who}): HTTP {s}', flush=True)
    return s == 204


def days_left(headers, today):
    """[CEO11 RG-CEO11-TOKENEXP-1122, moved in by O2] Days until the token ends, from the header github-authentication-token-expiration
    (any case); None when GitHub sent no date. Example: '2026-12-03 10:00:00 UTC' on 2026-11-23 -> 10."""
    v = next((str(x) for k, x in (headers or {}).items() if k.lower() == 'github-authentication-token-expiration'), '')
    m = __import__('re').search(r'(\d{4}-\d{2}-\d{2})', v)
    return (datetime.strptime(m.group(1), '%Y-%m-%d').date() - today).days if m else None


def expiry_check(who, headers, today):
    """[O2 2026-11-23, ASK 54 step 3] Called once an evening, after the TRADE press: 14 days or fewer left -> one ::warning:: line and one
    comment on the open issue 'clock token ends soon' of this repository (opened on the first warning; GitHub mails the owner).
    Returns the warning ('' when fine). A failing comment never stops the clock."""
    n = days_left(headers, today)
    print(f"[TOKEN] {who}: {'no end date in the answer' if n is None else f'ends in {n} days'}", flush=True)   # [O 2026-12-16] every evening, as evidence
    if n is None or n > WARN_DAYS:
        return ''
    secret = 'DARWIN_DISPATCH_TOKEN' if who == 'ours' else 'DUTCH_DISPATCH_TOKEN'
    line = (f'[TOKEN] {secret} ends in {n} days (New York {today.isoformat()}): make a new fine-grained token (Actions read and write, '
            f'that one repository only) and save it as the secret {secret} of this repository')
    print(f'::warning::{line}', flush=True)
    try:
        base, tok = f"https://api.github.com/repos/{os.environ['SELF_REPO']}/issues", os.environ['SELF_TOKEN']
        _, d = api('GET', f'{base}?state=open&per_page=100', tok)
        num = next((i['number'] for i in (d or []) if i.get('title') == 'clock token ends soon'), None)
        if num is None:
            _, i = api('POST', base, tok, {'title': 'clock token ends soon', 'body': line})
            print(f"[clock] token issue opened: #{(i or {}).get('number')}", flush=True)
        else:
            s, _ = api('POST', f'{base}/{num}/comments', tok, {'body': line})
            print(f'[clock] token comment on #{num}: HTTP {s}', flush=True)
    except Exception as e:
        print(f'[clock] token comment failed: {e}', flush=True)
    return line


def press_in_window(name, end, now, sleep, stop):
    """[O2 2026-11-23, RG-O2-CLOCKRETRY-1123, RG-O2-CLOCK345-1123] Press `name` on every target; a target that errs or answers non-204
    is tried again every 2 minutes (all targets in one round, so a failing Dutch repository never delays ours) until the press's last
    useful minute `end` or the job's own deadline `stop`. Returns {target name: 'pressed'|'already'|'failed'}; after a TRADE press each
    target's token end date is checked. Example: GitHub answers 502 at 20:01 -> tries 20:03, 20:05 ... until 20:30."""
    out, todo = {}, targets()[:1] if name in OURS_ONLY else targets()   # ARM only to ours: an older driver takes arm as a trade press
    while True:
        for tg in list(todo):
            try:
                if pressed_today(name, now(ET), tg):
                    print(f'[clock] {name} ({tg[0]}): already pressed today', flush=True)
                    out[tg[0]] = 'already'
                elif press(name, tg):
                    out[tg[0]] = 'pressed'
                    if name == 'trade':
                        expiry_check(tg[0], LAST_HEADERS, now(ET).date())
                else:
                    continue
                todo.remove(tg)
            except Exception as e:
                print(f'[clock] {name} ({tg[0]}): try failed at {now(ET):%H:%M}: {e}', flush=True)
        if not todo:
            return out
        if now(ET) + timedelta(minutes=2) > min(end, stop()):
            out.update({tg[0]: 'failed' for tg in todo})
            return out
        sleep(120)


def restart(test='', tries=3):
    """Hand over to a fresh job of this workflow (workflow_dispatch with this repository's own token: no schedule needed).
    `tries` tries, 60 seconds apart (main gives every minute left before RESTART_UNTIL); False only when all fail (then a schedule,
    every 2 hours, revives the chain)."""
    for i in range(max(1, tries)):
        try:
            s, _ = api('POST', f"https://api.github.com/repos/{os.environ['SELF_REPO']}/actions/workflows/clock.yml/dispatches",
                       os.environ['SELF_TOKEN'], {'ref': 'main', 'inputs': {'test': test}})
            print(f'[clock] restarted itself: HTTP {s}', flush=True)
            if s == 204:
                return True
        except Exception as e:
            print(f'[clock] restart try {i + 1} failed: {e}', flush=True)
        time.sleep(60)
    print(f'::error::restart failed {max(1, tries)} times; a schedule (every 2 hours) must revive the clock')
    return False


def next_press(t, done):
    """[CEO10 2026-11-22, FG-CEO10-FLOOR1-SILENT-1122] The next press at or after t (New York): (name, when, end).
    Monday-Friday only; a press whose last useful minute passed, or that this chain already made, is skipped."""
    for k in range(8):
        d = t if k == 0 else (t + timedelta(days=k)).replace(hour=0, minute=0, second=0, microsecond=0)
        if d.weekday() > 4:
            continue
        for name, at, last, _ in presses():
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
            return 0 if restart(tries=int((RESTART_UNTIL - (clock() - t0)) // 60)) else 1
        if wait > 0:
            print(f'[clock] New York {t:%a %H:%M:%S}: waiting {wait / 60:.0f} minutes for {name}', flush=True)
            sleep(wait)
        done.add((f'{when:%Y-%m-%d}', name))
        r = press_in_window(name, end, now, sleep, lambda: now(ET) + timedelta(seconds=LINK_S - (clock() - t0)))
        for who in [k for k, v in r.items() if v == 'failed']:
            print(f'::error::press {name} ({who}) failed until {end:%H:%M} New York')   # keep the chain alive: the next evening still matters
        if r.get('ours') == 'pressed' and name == 'trade':
            try:
                keepalive(now(ET))
            except Exception as e:
                print(f'[clock] keepalive failed: {e}', flush=True)


if __name__ == '__main__':
    sys.exit(main())
