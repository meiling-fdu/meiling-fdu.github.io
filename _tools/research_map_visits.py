"""Export one cumulative page count. Never write raw API data."""
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from http.client import HTTPException, IncompleteRead
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from visits import NoRedirect, ROOT, valid_count

PUBLIC = ROOT / 'assets/data/research-map-visits.json'
# GoatCounter trims trailing slashes before storage. Name filters are exact.
PAGE = '/synthetic-image-research-map/web'
LIMIT = 8 * 1024 * 1024


class Diagnostic(ValueError):
    """Only static categories may reach the workflow log."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class Decrease(Diagnostic):
    def __init__(self):
        super().__init__('COUNT_DECREASED')


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def page_count(data):
    if not isinstance(data, dict) or {'error', 'errors'} & data.keys():
        raise Diagnostic('INVALID_API_SCHEMA')
    if data.get('more') is not False or {'next', 'next_page', 'cursor', 'partial'} & data.keys():
        raise Diagnostic('INCOMPLETE_RESPONSE')
    if 'hits' not in data:
        raise Diagnostic('INVALID_API_SCHEMA')
    if data['hits'] is None or data['hits'] == []:
        raise Diagnostic('NO_MATCHING_MAP_PATH')
    if not isinstance(data['hits'], list):
        raise Diagnostic('INVALID_API_SCHEMA')
    matches = []
    other_page = False
    for row in data['hits']:
        if (not isinstance(row, dict) or not isinstance(row.get('path'), str) or
                type(row.get('event')) is not bool or not valid_count(row.get('count'))):
            raise Diagnostic('INVALID_API_SCHEMA')
        if row['event']:
            continue
        if row['path'] == PAGE:
            matches.append(row['count'])
        else:
            other_page = True
    if not matches:
        raise Diagnostic('UNEXPECTED_MAP_PATH' if other_page else 'NO_MATCHING_MAP_PATH')
    if len(matches) != 1:
        raise Diagnostic('INVALID_API_SCHEMA')
    return matches[0]


def http_failure(status):
    return Diagnostic({401: 'AUTHENTICATION_FAILED', 403: 'PERMISSION_DENIED',
                       429: 'RATE_LIMITED', 206: 'INCOMPLETE_RESPONSE'}.get(status, 'NETWORK_ERROR'))


def fetch(token, start):
    query = urlencode({'start': start + 'T00:00:00Z', 'path_by_name': 'true', 'include_paths': PAGE})
    request = Request('https://meilinger.goatcounter.com/api/v0/stats/hits?' + query, headers={
        'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'Accept': 'application/json'
    })
    try:
        with build_opener(NoRedirect()).open(request, timeout=20) as result:
            if result.status != 200:
                raise http_failure(result.status)
            if result.headers.get_content_type() != 'application/json':
                raise Diagnostic('INVALID_API_SCHEMA')
            raw = result.read(LIMIT + 1)
            if len(raw) > LIMIT or int(result.headers.get('Content-Length', len(raw))) != len(raw):
                raise Diagnostic('INCOMPLETE_RESPONSE')
            data = json.loads(raw, object_pairs_hook=unique_keys)
    except HTTPError as error:
        error.close()
        raise http_failure(error.code) from None
    except IncompleteRead:
        raise Diagnostic('INCOMPLETE_RESPONSE') from None
    except (OSError, HTTPException):
        raise Diagnostic('NETWORK_ERROR') from None
    except Diagnostic:
        raise
    except (ValueError, RecursionError):
        raise Diagnostic('INVALID_API_SCHEMA') from None
    return page_count(data)


def update(env, path=PUBLIC):
    code = env.get('GOATCOUNTER_SITE_CODE')
    token = env.get('GOATCOUNTER_API_TOKEN', '').strip()
    start = env.get('GOATCOUNTER_RESEARCH_MAP_START_DATE')
    if not (code and token and start):
        return 'MISSING_CONFIGURATION'
    try:
        if (code != 'meilinger' or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', start)
                or date.fromisoformat(start) > datetime.now(timezone.utc).date()):
            raise ValueError
    except ValueError:
        raise Diagnostic('INVALID_CONFIGURATION') from None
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
        raise Diagnostic('INVALID_API_SCHEMA')
    if previous and count < previous['count']:
        raise Decrease
    data = {'count': count, 'start': start}
    if data == previous:
        return 'VALID_COUNT_UNCHANGED'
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
    return 'VALID_COUNT_UPDATED'


def main():
    try:
        print(update(os.environ))
        return 0
    except Diagnostic as error:
        print(error.code, file=sys.stderr)
    except ValueError:
        print('INVALID_SNAPSHOT', file=sys.stderr)
    except Exception:
        # Never interpolate a response, exception, URL, token or private row.
        print('EXPORT_FAILED', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
