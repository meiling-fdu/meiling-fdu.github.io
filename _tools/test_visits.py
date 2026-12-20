"""Local fixtures only. No network or repository data writes."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import visits as v


def response(count):
    return {'hits': [
        {'path': 'blog-profile', 'event': True, 'count': 50},
        {'path': '/', 'event': True, 'count': 99},
        {'path': '/index.html', 'event': False, 'count': 77},
        {'path': '/synthetic-image-research-map/', 'event': False, 'count': 20},
        {'path': '/', 'event': False, 'count': count, 'stats': ['private']}],
        'total': 90000, 'more': False}


class VisitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        (directory / 'index.html').write_text('<script data-site-code="unit-test"></script>')
        self.file = directory / 'visits.json'
        self.file.write_text('{"count": 42, "start": "2025-01-01"}')
        self.env = dict(GOATCOUNTER_SITE_CODE='unit-test', GOATCOUNTER_API_TOKEN='fixture',
                        GOATCOUNTER_START_DATE='2025-01-01')
        root = patch.object(v, 'ROOT', directory)
        root.start()
        self.addCleanup(root.stop)
        mock = patch.object(v, 'build_opener')
        self.opener = mock.start()
        self.addCleanup(mock.stop)
        self.result = self.opener.return_value.open.return_value.__enter__.return_value
        self.result.headers.get_content_type.return_value = 'application/json'
        self.result.status = 200
        self.result.read.return_value = json.dumps(response(120)).encode()

    def test_request_and_public_fields(self):
        v.update(self.env, self.file)
        self.assertEqual(json.loads(self.file.read_text()), {'count': 120, 'start': '2025-01-01'})
        req = self.opener.return_value.open.call_args.args[0]
        parts = urlparse(req.full_url)
        self.assertEqual(parts.netloc, 'unit-test.goatcounter.com')
        self.assertEqual(parts.path, '/api/v0/stats/hits')
        self.assertEqual(parse_qs(parts.query), {'include_paths': ['/'], 'path_by_name': ['true'],
                                                'start': ['2025-01-01T00:00:00Z']})
        self.assertEqual(req.get_header('Authorization'), 'Bearer fixture')
        self.assertIn('No change', v.update(self.env, self.file))
        self.assertIsNone(v.NoRedirect().redirect_request(None))

    def test_incomplete_config_skips_request(self):
        for key in self.env:
            self.assertIn('Not configured', v.update(dict(self.env, **{key: ''}), self.file))
        for code in ['invalid.site', 'other-site', 'test@host', 'https://bad.test']:
            with self.assertRaises(ValueError):
                v.update(dict(self.env, GOATCOUNTER_SITE_CODE=code), self.file)
        for start in ['2025-02-30', '20250101', '2999-01-01', '2025-03-01']:
            with self.assertRaises(ValueError):
                v.update(dict(self.env, GOATCOUNTER_START_DATE=start), self.file)
        self.opener.assert_not_called()

    def test_invalid_or_incomplete_responses(self):
        before = self.file.read_bytes()
        hits = response(90)['hits']
        for value in [None, {}, {'hits': []}, {'hits': hits[:-1]}, {'hits': hits * 2},
                      {'hits': [{'path': '/', 'count': 90}]}, dict(response(90), more=True),
                      dict(response(90), error='private'),
                      *(response(x) for x in [True, -1, 0, 41, None, 1.5, '123', 2**53])]:
            self.result.read.return_value = json.dumps(value).encode()
            with self.assertRaises(ValueError):
                v.update(self.env, self.file)
            self.assertEqual(self.file.read_bytes(), before)

    def test_first_valid_zero(self):
        self.file.write_text('{}')
        self.result.read.return_value = json.dumps(response(0)).encode()
        v.update(self.env, self.file)
        self.assertEqual(json.loads(self.file.read_text())['count'], 0)

    def test_network_and_write_failures(self):
        before = self.file.read_bytes()
        for status in (401, 403, 429, 503):
            self.result.status = status
            with self.assertRaises(ValueError):
                v.update(self.env, self.file)
        self.result.status = 200
        with patch('os.replace', side_effect=OSError), self.assertRaises(OSError):
            v.update(self.env, self.file)
        self.result.read.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            v.update(self.env, self.file)
        self.assertEqual(before, self.file.read_bytes())

    def test_logs_do_not_echo_exceptions(self):
        output = StringIO()
        with patch.object(v, 'update', side_effect=ValueError('private fixture')), \
                redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(v.main(), 1)
        self.assertNotIn('private', output.getvalue())
        self.assertNotIn('fixture', output.getvalue())
