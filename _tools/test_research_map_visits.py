"""Offline fixtures. Only temporary aggregate files may be written."""
from contextlib import redirect_stderr
from email.message import Message
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import research_map_visits as m

DATE = '2023-04-05'
ENV = dict(GOATCOUNTER_API_TOKEN='private-fixture', GOATCOUNTER_SITE_CODE='meilinger',
           GOATCOUNTER_RESEARCH_MAP_START_DATE=DATE, GOATCOUNTER_START_DATE='2020-01-01')
ROW = {'path': '/synthetic-image-research-map/web', 'event': False, 'count': 8}
DATA = {'hits': [ROW, dict(ROW, path='/', count=400),
                 dict(ROW, path='research-map', event=True, count=70),
                 dict(ROW, path='code-research-map', event=True, count=90)],
        'total': 9000, 'more': False}


class Visits(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'aggregate.json'
        mock = patch.object(m, 'build_opener')
        self.opener = mock.start()
        self.addCleanup(mock.stop)

    def reply(self, raw=json.dumps(DATA).encode(), status=200):
        response = BytesIO(raw)
        response.status = status
        response.headers = Message()
        response.headers['Content-Type'] = 'application/json'
        self.opener.return_value.open.return_value = response
        return response

    def test_exact_request_and_output(self):
        self.reply()
        self.assertEqual(m.update(ENV, self.path), 'VALID_COUNT_UPDATED')
        request, = self.opener.return_value.open.call_args.args
        parts = urlsplit(request.full_url)
        self.assertEqual(request.get_method(), 'GET')
        self.assertEqual((parts.scheme, parts.netloc, parts.path),
                         ('https', 'meilinger.goatcounter.com', '/api/v0/stats/hits'))
        self.assertEqual(parse_qs(parts.query), {'path_by_name': ['true'],
                         'include_paths': [ROW['path']], 'start': [DATE+'T00:00:00Z']})
        self.assertEqual(request.get_header('Authorization'), 'Bearer private-fixture')
        self.assertEqual(self.opener.return_value.open.call_args.kwargs, {'timeout': 20})
        self.assertIsNone(self.opener.call_args.args[0].redirect_request())
        self.assertEqual(self.path.read_text(), '{"count": 8, "start": "2023-04-05"}\n')
        self.reply()
        with patch.object(m.os, 'replace') as replace:
            self.assertEqual(m.update(ENV, self.path), 'VALID_COUNT_UNCHANGED')
            replace.assert_not_called()

    def test_missing_config(self):
        for key in ENV.keys() - {'GOATCOUNTER_START_DATE'}:
            result = m.update({k: v for k, v in ENV.items() if k != key}, self.path)
            self.assertEqual(result, 'MISSING_CONFIGURATION')
        for value in ('2023-02-29', '2023-1-01', '2999-01-01'):
            with self.assertRaises(ValueError):
                m.update(dict(ENV, GOATCOUNTER_RESEARCH_MAP_START_DATE=value), self.path)
        with self.assertRaises(ValueError):
            m.update(dict(ENV, GOATCOUNTER_SITE_CODE='other'), self.path)
        self.opener.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_invalid_results(self):
        for data in [None, {}, {'hits':[ROW]}, dict(DATA, more=True), dict(DATA, error='private'),
                     dict(DATA, next='page'), dict(DATA, hits=DATA['hits'][1:]),
                     dict(DATA, hits=[ROW, ROW]), dict(DATA, hits=[dict(ROW, event=True)]),
                     dict(DATA, hits=[None]), dict(DATA, hits=[dict(ROW, path=m.PAGE[:-1])]),
                     *[dict(DATA, hits=[dict(ROW, count=n)]) for n in (True, -1, 2**53, 1.5)]]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                m.page_count(data)

    def test_transport(self):
        for status, code in [(401, 'AUTHENTICATION_FAILED'), (403, 'PERMISSION_DENIED'),
                             (429, 'RATE_LIMITED'), (206, 'INCOMPLETE_RESPONSE')]:
            self.reply(status=status)
            with self.assertRaisesRegex(m.Diagnostic, '^'+code+'$'):
                m.update(ENV, self.path)
        for status in (302, 401, 403, 500):
            self.reply(status=status)
            with self.assertRaises(ValueError):
                m.update(ENV, self.path)
        for raw in (b'{', b'{"hits":[],"hits":[]}', b' '*(m.LIMIT+1)):
            self.reply(raw)
            with self.assertRaises(ValueError):
                m.update(ENV, self.path)
        self.reply().headers['Content-Length'] = '4000'
        with self.assertRaisesRegex(m.Diagnostic, '^INCOMPLETE_RESPONSE$'):
            m.update(ENV, self.path)
        self.assertFalse(self.path.exists())

    def test_zero_decrease_and_atomic_failure(self):
        self.reply(json.dumps(dict(DATA, hits=[dict(ROW, count=0)])).encode())
        m.update(ENV, self.path)
        self.assertEqual(json.loads(self.path.read_text())['count'], 0)
        self.reply()
        m.update(ENV, self.path)
        saved = self.path.read_bytes()
        with patch.object(m, 'fetch', return_value=0), self.assertRaises(m.Decrease):
            m.update(ENV, self.path)
        with patch.object(m, 'fetch', return_value=9), patch.object(m.os, 'replace', side_effect=OSError):
            with self.assertRaises(OSError):
                m.update(ENV, self.path)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(saved, self.path.read_bytes())
        self.path.write_text('{}')
        with self.assertRaises(ValueError):
            m.update(ENV, self.path)

    def test_no_sensitive_logs(self):
        with patch.object(m, 'update', side_effect=RuntimeError('private-fixture')), redirect_stderr(StringIO()) as err:
            self.assertEqual(m.main(), 1)
            self.assertNotIn('private-fixture', err.getvalue())

    def test_exact_map_path_and_diagnostics(self):
        for code, data in [
            ('NO_MATCHING_MAP_PATH', dict(DATA, hits=[])),
            ('NO_MATCHING_MAP_PATH', dict(DATA, hits=None)),
            ('NO_MATCHING_MAP_PATH', dict(DATA, hits=DATA['hits'][2:])),
            ('NO_MATCHING_MAP_PATH', dict(DATA, hits=[dict(ROW, event=True)])),
            ('UNEXPECTED_MAP_PATH', dict(DATA, hits=[dict(ROW, path=m.PAGE+'/')])),
            ('UNEXPECTED_MAP_PATH', dict(DATA, hits=DATA['hits'][1:])),
            ('INVALID_API_SCHEMA', dict(DATA, hits=[dict(ROW, event=0)])),
            ('INVALID_API_SCHEMA', dict(DATA, hits=[ROW, ROW])),
            ('INVALID_API_SCHEMA', dict(DATA, hits=[dict(ROW, count=True)])),
            ('INCOMPLETE_RESPONSE', dict(DATA, more=True)),
            ('INCOMPLETE_RESPONSE', {'hits': [ROW]}),
        ]:
            with self.subTest(code=code), self.assertRaisesRegex(m.Diagnostic, '^'+code+'$'):
                m.page_count(data)
        self.assertEqual(m.page_count(DATA), 8)

    def test_network_errors_are_sanitized_and_preserve_snapshot(self):
        self.reply()
        m.update(ENV, self.path)
        saved = self.path.read_bytes()
        for status, code in [(401, 'AUTHENTICATION_FAILED'), (403, 'PERMISSION_DENIED'),
                             (429, 'RATE_LIMITED'), (503, 'NETWORK_ERROR'),
                             (302, 'NETWORK_ERROR'), (206, 'INCOMPLETE_RESPONSE'),
                             (None, 'NETWORK_ERROR')]:
            error = HTTPError('private-url', status, 'private-fixture', {}, None) if status else URLError('private')
            self.opener.return_value.open.side_effect = error
            original = m.update
            with patch.object(m, 'update', side_effect=lambda _: original(ENV, self.path)), redirect_stderr(StringIO()) as log:
                self.assertEqual(m.main(), 1)
                self.assertEqual(log.getvalue().strip(), code)
            self.assertEqual(saved, self.path.read_bytes())

    def test_configuration_and_decrease_categories(self):
        with self.assertRaisesRegex(m.Diagnostic, '^INVALID_CONFIGURATION$'):
            m.update(dict(ENV, GOATCOUNTER_RESEARCH_MAP_START_DATE='2023-02-29'), self.path)
        self.reply()
        m.update(ENV, self.path)
        with patch.object(m, 'fetch', return_value=7), self.assertRaisesRegex(m.Decrease, '^COUNT_DECREASED$'):
            m.update(ENV, self.path)
