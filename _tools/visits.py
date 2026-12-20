"""Export only the canonical homepage's cumulative session count."""
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'assets/data/homepage-visits.json'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Never forward the bearer token to a redirect target.
        return None


def valid_count(value):
    return type(value) is int and 0 <= value <= 2**53 - 1


def homepage_count(response):
    if not isinstance(response, dict) or not isinstance(response.get('hits'), list):
        raise ValueError
    if 'error' in response or 'errors' in response or response.get('more', False) is not False:
        raise ValueError
    rows = [hit for hit in response['hits']
            if hit.get('path') == '/' and hit.get('event') is False]
    if len(rows) != 1 or not valid_count(rows[0].get('count')):
        raise ValueError
    return rows[0]['count']


def fetch(code, token, start):
    query = urlencode({'start': start + 'T00:00:00Z', 'path_by_name': 'true', 'include_paths': '/'})
    request = Request(f'https://{code}.goatcounter.com/api/v0/stats/hits?{query}', headers={
        'Authorization': 'Bearer ' + token,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    })
    with build_opener(NoRedirect()).open(request, timeout=20) as result:
        if result.status != 200 or result.headers.get_content_type() != 'application/json':
            raise ValueError
        # One path's hourly series can span years. Never persist the series.
        return homepage_count(json.loads(result.read(8 * 1024 * 1024)))


def update(env, path=PUBLIC):
    code = env.get('GOATCOUNTER_SITE_CODE', '')
    token = env.get('GOATCOUNTER_API_TOKEN', '')
    start = env.get('GOATCOUNTER_START_DATE', '')
    if not (code and token.strip() and start):
        return 'Not configured. No request or file change.'
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', code):
        raise ValueError
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', start):
        raise ValueError
    if date.fromisoformat(start) > datetime.now(timezone.utc).date():
        raise ValueError
    if f'data-site-code="{code}"' not in (ROOT / 'index.html').read_text(encoding='utf8'):
        raise ValueError
    previous = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    if previous != {} and (set(previous) != {'count', 'start'} or
                           previous['start'] != start or not valid_count(previous['count'])):
        raise ValueError
    count = fetch(code, token, start)
    if not valid_count(count) or count < previous.get('count', 0):
        raise ValueError
    data = {'count': count, 'start': start}
    if previous == data:
        return 'No change.'
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
            tmp.chmod(0o644)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return 'Updated public visit total.'


def main():
    try:
        print(update(os.environ))
        return 0
    except Exception:
        # Exception messages and response bodies can contain sensitive data.
        print('Visit update failed. Check configuration and API availability.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
