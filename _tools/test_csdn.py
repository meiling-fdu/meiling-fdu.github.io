import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree.ElementTree import ParseError

import csdn as c


def archive(count=30):
    return [dict(id=str(i), url=c.BASE + str(i), title=None, published=None, available=True)
            for i in range(1, count + 1)]


def feed(count=20):
    items = ''.join(
        f'<item><title>T{i}</title><link>{c.BASE}{i}?source=test</link>'
        '<pubDate>Fri, 11 Dec 2026 03:34:12 +0800</pubDate></item>'
        for i in range(2, count + 2))
    return f'<rss><channel><link>{c.HOME}</link>{items}</channel></rss>'


class ArchiveTests(unittest.TestCase):
    def test_rolling_window(self):
        rows = archive(20)
        rows[1]['available'] = False
        incoming = c.parse_feed(feed())
        self.assertEqual(c.merge(rows, incoming), 1)
        self.assertEqual(rows[0], archive(1)[0])
        self.assertFalse(rows[1]['available'])
        self.assertEqual(rows[-1]['published'], '2026-12-10T19:34:12Z')
        snapshot = json.dumps(rows)
        self.assertEqual(c.merge(rows, incoming), 0)
        self.assertEqual(snapshot, json.dumps(rows))
        c.merge(rows, {'21': (None, None), '20': ('updated', '2026-12-15T00:00:00Z')})
        self.assertEqual(rows[-1]['title'], 'T21')
        self.assertEqual(rows[-2]['published'], '2026-12-10T19:34:12Z')

    def test_bad_input_preserves_file(self):
        with TemporaryDirectory() as directory, patch('sys.argv', ['csdn', 'sync']):
            path = Path(directory) / 'index.json'
            original = json.dumps(archive())
            path.write_text(original)
            for result in [(503, ''), (200, ''), (0, ''), (521, ''), (200, '<rss>'), (200, feed(0)), (200, feed(19)),
                           (200, feed().replace(c.BASE, 'https://example.com/')),
                           (200, feed().replace(c.BASE+'21', c.BASE+'20'))]:
                with patch.object(c, 'INDEX', path), patch.object(c, 'request', return_value=result):
                    with self.assertRaises((ValueError, ParseError)):
                        c.main()
                    self.assertEqual(path.read_text(), original)

    def test_duplicate_and_missing_metadata(self):
        duplicate = '<item><link>' + c.BASE + '2</link></item>'
        text = feed().replace('</channel>', duplicate + '</channel>')
        parsed = c.parse_feed(text.replace(' +0800', ''))
        self.assertEqual(len(parsed), 20)
        self.assertEqual(parsed['2'], ('T2', '2026-12-10T19:34:12Z'))

    def test_atomic_write(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'archive.json'
            c.write_json(path, archive())
            with patch('os.replace', side_effect=OSError):
                c.write_json(path, archive())  # unchanged file requires no replace
                with self.assertRaises(OSError):
                    c.write_json(path, archive(31))
            self.assertEqual(json.loads(path.read_text()), archive())
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_archive_validation(self):
        for rows in [[], archive() * 2, [dict(archive()[0], url=c.BASE + '2')],
                     [dict(archive()[0], available='true')]]:
            with self.assertRaises(ValueError):
                c.validate(rows)

    @patch('time.sleep')
    def test_reconcile(self, sleep):
        rows = archive(20)
        def page(part):
            return 200, json.dumps({'data': {'total': 21, 'list': [
                {'articleId': p['id'], 'url': p['url'], 'title': 'Recovered'} for p in part]}})
        with patch.object(c, 'request', side_effect=[page(rows), page(archive(21)[20:])]):
            self.assertEqual(c.reconcile(rows), 1)
        self.assertIsNone(rows[-1]['published'])

    @patch('time.sleep')
    def test_network_backoff(self, sleep):
        with patch.object(c, 'urlopen', side_effect=TimeoutError):
            self.assertEqual(c.request(c.RSS), (0, ''))
        self.assertEqual([x.args[0] for x in sleep.call_args_list], [3, 6])


class LinkTests(unittest.TestCase):
    def test_classification(self):
        url = c.BASE + '1'
        for status in (403, 429, 521, 500, 0):
            self.assertEqual(c.classify(status, '<title>文章已删除</title>', url), 'unknown')
        for status in (404, 410):
            self.assertEqual(c.classify(status, '', url), 'missing')
            for page in ('CAPTCHA', '访问受限', 'Verify that you are human', 'cf-chl-token',
                         'Checking your browser', '请完成验证码', 'Robot check'):
                self.assertEqual(c.classify(status, page, url), 'unknown')
        self.assertEqual(c.classify(200, '<title>文章已删除</title>', url), 'missing')
        self.assertEqual(c.classify(200, '<p>文章不存在</p>', url), 'unknown')
        self.assertEqual(c.classify(200, url + '<div id="content_views">', url), 'healthy')

    @patch('csdn.report')
    @patch('time.sleep')
    @patch('csdn.request', return_value=(521, ''))
    def test_persistent_cursor_across_weekly_blocks(self, request, sleep, report):
        rows = archive(221)
        with TemporaryDirectory() as directory, patch('sys.argv', ['csdn', 'check']):
            index = Path(directory) / 'archive.json'
            state = Path(directory) / 'diagnostics.json'
            c.write_json(index, rows)
            c.write_json(state, {'next_id': None, 'suspects': {}})
            initial = index.read_bytes()
            for week in range(23):
                env = {'GITHUB_EVENT_NAME': 'schedule', 'GITHUB_RUN_ID': str(week + 1)}
                with patch.dict('os.environ', env), patch.object(c, 'INDEX', index), \
                        patch.object(c, 'STATE', state), patch('builtins.print'):
                    c.main()
                self.assertEqual(index.read_bytes(), initial)
                saved = json.loads(state.read_text())
                self.assertFalse(saved['suspects'])
                self.assertEqual(saved['next_id'], rows[10 * (week + 1) % len(rows)]['id'])
            probes = [call.args[0] for call in request.call_args_list]
            self.assertEqual(probes, [p['url'] for p in rows + rows[:9]])
            self.assertEqual(sleep.call_count, 230)

    @patch('time.sleep')
    def test_resume_after_append_and_reset(self, sleep):
        rows = archive(12)
        state = {'next_id': '11', 'suspects': {}}
        c.merge(rows, {'13': ('New', None)})
        with patch('csdn.request', side_effect=lambda url: (200, url + '<div id="content_views">')):
            results = c.scan(rows, state)
        self.assertEqual(list(results), [p['id'] for p in rows[10:] + rows[:10]])
        self.assertIsNone(state['next_id'])
        self.assertEqual(set(results.values()), {'healthy'})

    @patch('time.sleep')
    def test_no_retry_on_521(self, sleep):
        from urllib.error import HTTPError
        url = c.BASE + '1'
        with patch.object(c, 'urlopen', side_effect=HTTPError(url, 521, '', {}, None)) as op:
            self.assertEqual(c.request(url), (521, ''))
            op.assert_called_once()
        sleep.assert_not_called()

    def test_scheduled_confirmation_and_recovery(self):
        rows, suspects = archive(), {}
        results = {row['id']: 'healthy' for row in rows}
        results['1'] = 'missing'
        for run, day in [(None, 0), ('a', 1), ('a', 8), (None, 9), ('b', 2)]:
            self.assertEqual(c.review(rows, suspects, results, run, day * 86400), ([], []))
        self.assertEqual(c.review(rows, suspects, results, 'c', 10 * 86400), (['1'], []))
        self.assertFalse(rows[0]['available'])
        results['1'] = 'unknown'
        c.review(rows, suspects, results, 'd', 11 * 86400)
        self.assertFalse(rows[0]['available'])
        results['1'] = 'healthy'
        self.assertEqual(c.review(rows, suspects, results, None, 0), ([], ['1']))
        self.assertTrue(rows[0]['available'])

    def test_mass_failure_and_poor_coverage(self):
        for results in [{'1': 'missing'}, {str(i): 'missing' if i <= 3 else 'healthy'
                                           for i in range(1, 31)}]:
            rows, suspects = archive(), {}
            c.review(rows, suspects, results, 'a', 0)
            c.review(rows, suspects, results, 'b', 8 * 86400)
            self.assertTrue(all(p['available'] for p in rows))
