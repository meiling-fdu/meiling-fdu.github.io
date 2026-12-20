"""Loopback-only preview. All comparison data stays outside the public site."""
import argparse
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class PreviewServer(ThreadingHTTPServer):
    request_queue_size = 64


class Preview(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    previous_css = None
    previous_html = None

    def memory_response(self, data, mime):
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        return io.BytesIO(data)

    def send_head(self):
        path = unquote(urlsplit(self.path).path)
        show_counter = not path.startswith(('/previous/', '/counter-off/'))
        if path.startswith('/counter-off/'):
            path = path.removeprefix('/counter-off')
        elif path.startswith('/previous/') and self.previous_css is not None:
            path = path.removeprefix('/previous')
            if path in ('/', '/index.html') and self.previous_html:
                return self.memory_response(self.previous_html, 'text/html; charset=utf-8')
            if path == '/stylesheet.css':
                return self.memory_response(self.previous_css, 'text/css')
        elif path.startswith('/gold/'):
            path = path.removeprefix('/gold')
            if path == '/assets/data/csdn-posts.json':
                posts = json.loads((ROOT / path[1:]).read_text())
                now = datetime.now(timezone.utc)
                eligible = [post for post in posts if post['available']]
                for post in eligible:
                    post['published'] = None
                for days, post in enumerate(eligible[-5:], 1):
                    post['published'] = (now - timedelta(days=days)).isoformat()
                return self.memory_response(json.dumps(posts).encode(), 'application/json')
        if path == '/assets/data/homepage-visits.json':
            # Only the local server invents a total and illustrative start month.
            sample = {'count': 1248, 'start': '2026-12-01'} if show_counter else {}
            return self.memory_response(json.dumps(sample).encode(), 'application/json')
        if path == '/':
            path = '/index.html'
        file = (ROOT / path.lstrip('/')).resolve()
        if not (file in (ROOT / 'index.html', ROOT / 'stylesheet.css') or
                ROOT / 'assets' in file.parents and file.is_file()):
            self.send_error(404)
            return None
        self.path = path
        return super().send_head()

    def translate_path(self, path):
        # Use the same decoded path that passed the check above.
        return str(ROOT / path.lstrip('/'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--previous-css', type=Path)
    parser.add_argument('--previous-html', type=Path)
    args = parser.parse_args()
    if args.previous_html:
        Preview.previous_html = args.previous_html.read_bytes()
    if args.previous_css:
        Preview.previous_css = args.previous_css.read_bytes()
    PreviewServer(('127.0.0.1', 8037), Preview).serve_forever()
