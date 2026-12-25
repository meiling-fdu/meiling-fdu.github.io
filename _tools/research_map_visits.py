"""Export one cumulative page count. Never write raw API data."""
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from visits import NoRedirect, ROOT, valid_count

PUBLIC = ROOT / 'assets/data/research-map-visits.json'
PAGE = '/synthetic-image-research-map/web/'
LIMIT = 8 * 1024 * 1024


class Decrease(ValueError):
    """Keep the previous count until the discrepancy has been investigated."""


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def page_count(data):
    if (not isinstance(data, dict) or data.get('more') is not False or
            not isinstance(data.get('hits'), list) or
            {'error', 'errors', 'next', 'next_page', 'cursor', 'partial'} & data.keys()):
        raise ValueError
    matches = []
    for row in data['hits']:
        if (not isinstance(row, dict) or not isinstance(row.get('path'), str) or
                type(row.get('event')) is not bool or not valid_count(row.get('count'))):
            raise ValueError
        if row['path'] == PAGE and row['event'] is False:
            matches.append(row['count'])
    if len(matches) != 1:
        raise ValueError
    return matches[0]


def fetch(token, start):
    query = urlencode({'start': start + 'T00:00:00Z', 'path_by_name': 'true', 'include_paths': PAGE})
    request = Request('https://meilinger.goatcounter.com/api/v0/stats/hits?' + query, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'Accept': 'application/json'
    })
    with build_opener(NoRedirect()).open(request, timeout=20) as result:
        if result.status != 200 or result.headers.get_content_type() != 'application/json':
            raise ValueError
        raw = result.read(LIMIT + 1)
        if len(raw) > LIMIT or int(result.headers.get('Content-Length', len(raw))) != len(raw):
            raise ValueError
        return page_count(json.loads(raw, object_pairs_hook=unique_keys))


def update(env, path=PUBLIC):
    code = env.get('GOATCOUNTER_SITE_CODE')
    token = env.get('GOATCOUNTER_API_TOKEN', '').strip()
    start = env.get('GOATCOUNTER_RESEARCH_MAP_START_DATE')
    if not (code and token and start):
        return 'Not configured. No request or file change.'
    if (code != 'meilinger' or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', start)
            or date.fromisoformat(start) > datetime.now(timezone.utc).date()):
        raise ValueError
    previous = None
    if path.is_symlink():
        raise ValueError
    if path.exists():
        previous = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
        if (not isinstance(previous, dict) or set(previous) != {'count', 'start'}
                or previous['start'] != start or not valid_count(previous['count'])):
            raise ValueError
    count = fetch(token, start)
    if not valid_count(count):
        raise ValueError
    if previous and count < previous['count']:
        raise Decrease
    data = {'count': count, 'start': start}
    if data == previous:
        return 'No change.'
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(data, out)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
            tmp.chmod(0o644)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return 'Updated map visit total.'


def main():
    try:
        print(update(os.environ))
        return 0
    except Decrease:
        print('Map visits decreased. Previous total retained.', file=sys.stderr)
    except Exception:
        print('Map visits unavailable. Check configuration and API response.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
