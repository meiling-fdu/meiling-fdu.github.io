"""Maintain the local CSDN archive using only the Python standard library."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'assets/data/csdn-posts.json'
STATE = ROOT / '.github/csdn-suspects.json'
OWNER = 'qq_36332660'
HOME = 'https://blog.csdn.net/' + OWNER
BASE = HOME + '/article/details/'
RSS = f'https://rss.csdn.net/{OWNER}/rss/map'
CST = timezone(timedelta(hours=8))
UTC = timezone.utc


def article_id(url):
    match = re.fullmatch(re.escape(BASE) + r'([1-9][0-9]{0,15})/?(?:[?#].*)?', url)
    if not match:
        raise ValueError('Unexpected article URL or owner')
    return match[1]


def validate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('Empty or malformed archive')
    seen = set()
    for row in rows:
        pid = article_id(row['url'])
        if pid in seen or row['id'] != pid or row['url'] != BASE + pid:
            raise ValueError('Duplicate ID or noncanonical URL')
        if type(row['available']) is not bool or not isinstance(row['title'], (str, type(None))):
            raise ValueError('Invalid metadata')
        if row['published'] is not None:
            datetime.strptime(row['published'], '%Y-%m-%dT%H:%M:%SZ')
        seen.add(pid)


def write_json(path, data):
    if path == INDEX:
        validate(data)
    if path.exists() and json.loads(path.read_text(encoding='utf8')) == data:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf8') as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
            tmp.chmod(0o644)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def request(url):
    """Read a bounded response. Never accept redirects as proof of a post's status."""
    req = Request(url, headers={'User-Agent': 'MeilingHomepage/1.0 (+https://meiling-fdu.github.io/)'})
    for attempt in range(3):
        try:
            try:
                response = urlopen(req, timeout=12)
            except HTTPError as error:
                response = error
            with response:
                if response.geturl() != url:
                    return 0, ''
                status = response.code
                text = response.read(1_000_000).decode('utf8', 'replace')
        except (OSError, HTTPException):
            status, text = 0, ''
        if status in (403, 521) or (0 < status < 500 and status != 429) or attempt == 2:
            return status, text
        time.sleep((30 if status == 429 else 3) * 2 ** attempt)


def parse_feed(text):
    if '<!DOCTYPE' in text.upper():
        raise ValueError('Unexpected XML declaration')
    root = ElementTree.fromstring(text)
    if root.tag != 'rss' or root.findtext('channel/link', '').rstrip('/') != HOME:
        raise ValueError('Unexpected RSS source')
    found = {}
    for item in root.findall('channel/item'):
        pid = article_id(item.findtext('link', '').strip())
        if item.findtext('author', OWNER).strip() != OWNER:
            raise ValueError('Unexpected author')
        date = item.findtext('pubDate', '').strip()
        if date:
            dt = parsedate_to_datetime(date)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=CST)
            date = dt.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
        old_title, old_date = found.get(pid, (None, None))
        found[pid] = (item.findtext('title', '').strip() or old_title, old_date or date or None)
    # The account's RSS 2.0 feed has a rolling window of 20 distinct items.
    if len(found) < 20:
        raise ValueError('RSS window incomplete, keeping previous archive')
    return found


def merge(rows, incoming):
    existing = {p['id']: p for p in rows}
    for pid, (title, date) in incoming.items():
        if pid not in existing:
            rows.append(dict(id=pid, url=BASE + pid, title=title, published=date, available=True))
        else:
            row = existing[pid]
            row['title'] = title or row['title']
            row['published'] = row['published'] or date
    validate(rows)
    return len(rows) - len(existing)


def reconcile(rows):
    """Optional deeper lookback via the public, paginated author listing."""
    found = {}
    for page in range(1, 31):
        time.sleep(2)
        url = ('https://blog.csdn.net/community/home-api/v1/get-business-list'
               f'?page={page}&size=20&businessType=blog&username={OWNER}')
        status, text = request(url)
        if status != 200:
            raise ValueError(f'Listing unavailable (HTTP {status})')
        data = json.loads(text)['data']
        for item in data['list']:
            pid = article_id(item['url'])
            if str(item['articleId']) != pid:
                raise ValueError('Listing ID mismatch')
            # Do not infer publication time from a listing's update time.
            found[pid] = (item.get('title') or None, None)
        if len(found) >= int(data['total']) > 0:
            existing = {p['id'] for p in rows}
            if len(found.keys() & existing) < len(rows) * .8:
                raise ValueError('Unexpected listing coverage')
            return merge(rows, {k: v for k, v in found.items() if k not in existing})
        if not data['list']:
            break
    raise ValueError('Incomplete listing')


def classify(status, text, url):
    if status not in (200, 404, 410):
        return 'unknown'
    title = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
    title = title[1].strip() if title else ''
    if re.search(r'captcha|安全验证|访问过于频繁|滑块验证|verify (that )?you are human|'
                 r'just a moment|access denied|人机验证|__jsl_clearance|验证码|'
                 r'cf-chl-|challenge-platform|checking your browser|enable javascript and cookies|'
                 r'anti[- ]?bot|robot check|访问受限', text, re.I):
        return 'unknown'
    body = re.search(r'id=["\']content_views["\']', text)
    if body:
        return 'healthy' if status == 200 and url in text else 'unknown'
    if status in (404, 410) or re.fullmatch(
            r'(?:文章已删除|该文章已被删除|文章不存在|该博客已被删除)(?:\s*[-_]\s*CSDN博客)?', title):
        return 'missing'
    return 'unknown'


def scan(rows, state):
    """Resume at the next unchecked ID, even if the RSS merge appended new rows."""
    results = {}
    blocked = 0
    start = next((i for i, row in enumerate(rows) if row['id'] == state['next_id']), 0)
    # Leave time for retries, state persistence and the save step before job timeout.
    deadline = time.monotonic() + 70 * 60
    for offset in range(len(rows)):
        row = rows[(start + offset) % len(rows)]
        if blocked >= 10 or time.monotonic() >= deadline:
            state['next_id'] = row['id']
            report(f'Scan paused after {len(results)} probes. Next ID {row["id"]}.')
            break
        time.sleep(2)
        status, text = request(row['url'])
        result = classify(status, text, row['url'])
        results[row['id']] = result
        blocked = blocked + 1 if result == 'unknown' else 0
    else:
        state['next_id'] = None
    return results


def review(rows, suspects, results, run_id, now):
    """Only independent scheduled runs at least six days apart can confirm loss."""
    candidates = []
    recovered = []
    for row in rows:
        pid = row['id']
        result = results.get(pid)
        if result == 'healthy':
            suspects.pop(pid, None)
            if not row['available']:
                row['available'] = True
                recovered.append(pid)
        elif result == 'missing' and row['available'] and run_id:
            previous = suspects.get(pid)
            if not previous:
                suspects[pid] = {'run': run_id, 'time': now}
            elif previous['run'] != run_id and now - previous['time'] >= 6 * 86400:
                candidates.append(row)
    # Refuse bulk changes or decisions based on poor site-wide coverage.
    missing = list(results.values()).count('missing')
    healthy = list(results.values()).count('healthy')
    if (missing > max(1, len(rows) // 20) or healthy < len(rows) * .8 or
            sum(not p['available'] for p in rows) + len(candidates) > max(1, len(rows) // 10)):
        candidates = []
        print('Coverage or loss safeguard active. No links disabled.')
    for row in candidates:
        row['available'] = False
        suspects.pop(row['id'], None)
    return [p['id'] for p in candidates], recovered


def report(message):
    print(message)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
            print(message, file=f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['sync', 'check'])
    parser.add_argument('--reconcile', action='store_true')
    args = parser.parse_args()
    rows = json.loads(INDEX.read_text(encoding='utf8'))
    validate(rows)
    if args.mode == 'sync':
        status, text = request(RSS)
        if status != 200:
            raise ValueError(f'RSS unavailable (HTTP {status})')
        incoming = parse_feed(text)
        added = merge(rows, incoming)
        if args.reconcile:
            try:
                added += reconcile(rows)
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                report(f'Optional archive listing skipped ({error}). RSS retained.')
        write_json(INDEX, rows)
        report(f'RSS items {len(incoming)} · Newly discovered {added} · Archive {len(rows)}')
    else:
        state = json.loads(STATE.read_text())
        results = scan(rows, state)
        run = os.getenv('GITHUB_RUN_ID') if os.getenv('GITHUB_EVENT_NAME') == 'schedule' else None
        disabled, recovered = review(rows, state['suspects'], results, run, int(time.time()))
        write_json(INDEX, rows)
        write_json(STATE, state)
        healthy = list(results.values()).count('healthy')
        missing = [k for k, v in results.items() if v == 'missing']
        unknown = len(results) - healthy - len(missing)
        report(f'Healthy {healthy} · Suspicious {len(missing)} · Inconclusive {unknown} · '
               f'Deferred {len(rows) - len(results)} · '
               f'Newly disabled {len(disabled)} · Disabled total {sum(not p["available"] for p in rows)} · '
               f'Recovered {len(recovered)}')
        for label, ids in [('Suspicious', missing), ('Disabled', disabled), ('Recovered', recovered)]:
            if ids:
                report(f'{label} IDs — {", ".join(ids[:20])}')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, ElementTree.ParseError, OSError, KeyError, TypeError) as error:
        report(f'Archive maintenance failed — {error}')
        raise
