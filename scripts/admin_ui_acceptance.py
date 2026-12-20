"""UI checks with synthetic API responses; no login sessions, screenshots or DB writes.

Backend admin authorization is covered separately by MySQL integration tests.
This fixture server only exercises rendering and interactions in the built UI.
"""
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def main():
    state = {"role": None, "status": 200, "jobs": [], "submitted": None}

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT / 'frontend/dist'), **kwargs)

        def log_message(self, *args):
            pass

        def reply(self, value, status=200):
            payload = json.dumps(value).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            path = urlparse(self.path).path
            if path == '/api/auth/me':
                return self.reply({'user': None if state['role'] is None else {
                    'id': 'synthetic-ui', 'name': 'QA fixture', 'email': 'qa@example.test', 'role': state['role']}})
            if path.startswith('/api/admin/crawl/'):
                if state['status'] != 200:
                    return self.reply({'message': 'Synthetic API failure'}, state['status'])
                return self.reply([{'id': 'synthetic', 'name': 'Nguồn tổng hợp', 'notes': 'Fixture only'}]
                                  if path.endswith('/sources') else state['jobs'])
            if path == '/api/exams':
                return self.reply([])
            if path == '/admin/crawl':
                payload = (ROOT / 'backend/app/admin_crawl.html').read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(payload)
                return
            if not path.startswith('/assets/'):
                self.path = '/index.html'
            super().do_GET()

        def do_POST(self):
            state['submitted'] = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            job = {'id': 'synthetic-job', 'status': 'queued', 'config': {'name': 'Fixture only'}, 'created_at': 'Synthetic time'}
            state['jobs'] = [job]
            self.reply(job, 202)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = 'crawl-ui-' + uuid4().hex[:8]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'

    def call(*args):
        response = subprocess.run(['node', str(browser), '--session', session, '--json', *args],
                                  capture_output=True, encoding='utf-8', timeout=60)
        if response.returncode:
            raise AssertionError(response.stderr or response.stdout)
        result = json.loads(response.stdout)
        if not result['success']:
            raise AssertionError(result.get('error'))
        return result.get('data', {})

    def evaluate(code):
        return call('eval', code).get('result')

    base = f'http://127.0.0.1:{server.server_port}'
    checks = []
    try:
        call('open', base + '/login?next=/admin/crawl')
        call('wait', '.google-signin')
        assert evaluate("document.querySelector('.login-card h1').textContent === 'Đăng ký / Đăng nhập'")
        assert evaluate("document.querySelector('.google-signin').textContent.includes('Tiếp tục với Google')")
        checks.append('existing guest Google login UI remains in place for the admin destination')
        for role in (None, 'user', 'admin'):
            state['role'] = role
            call('open', base)
            call('wait', '--fn', "document.querySelector('.header-actions button')?.textContent === " +
                 json.dumps('Đăng nhập' if role is None else 'QA fixture'))
            links = evaluate("document.querySelectorAll('a[href=\"/admin/crawl\"]').length")
            assert links == (1 if role == 'admin' else 0), (role, links)
            call('click', '.header-actions button')
            call('wait', 'dialog[open]')
            links = evaluate("document.querySelectorAll('a[href=\"/admin/crawl\"]').length")
            assert links == (2 if role == 'admin' else 0), (role, links)
            call('press', 'Escape')
            checks.append(f'{role or "guest"}: admin links gated in header and account menu')
        for width, height in ((1440, 1000), (1280, 900), (390, 844)):
            call('set', 'viewport', str(width), str(height))
            assert evaluate('document.documentElement.scrollWidth <= window.innerWidth'), width
        checks.append('admin header fits 1440, 1280 and 390 px')
        call('click', 'nav a[href="/admin/crawl"]')
        call('wait', '#workspace', '--state', 'visible')
        assert evaluate("!document.getElementById('token')")
        assert evaluate("document.querySelectorAll('#crawl select,#crawl input,#crawl textarea').length === 8")
        call('select', '#command', 'ingest')
        assert evaluate("document.getElementById('metadata').required && !document.getElementById('ingest').hidden")
        call('select', '#command', 'discover')
        call('fill', '#rights', 'Synthetic test permission evidence')
        call('click', '#submit')
        call('wait', '--fn', "!document.getElementById('submit').disabled")
        assert state['submitted']['command'] == 'discover'
        assert state['submitted']['source_id'] == 'synthetic'
        assert state['submitted']['max_pages'] == 10
        checks.append('form fields, ingest toggle and discover payload preserved; no token control')
        state['status'] = 503
        call('reload')
        call('wait', '#reload', '--state', 'visible')
        state['status'] = 200
        call('click', '#reload')
        call('wait', '#workspace', '--state', 'visible')
        checks.append('initial API error can retry successfully')
        state['status'] = 401
        call('click', '#refresh')
        call('wait', '#auth-action', '--state', 'visible')
        assert evaluate("document.getElementById('workspace').hidden && document.getElementById('admin-session').hidden")
        assert evaluate("document.getElementById('detail').textContent === ''")
        checks.append('session expiry hides form, session badge and job details')
        state['status'] = 200
        call('open', base + '/login?next=/admin/crawl')
        call('wait', '#workspace', '--state', 'visible')
        checks.append('signed-in admin returns to server-rendered crawl via full navigation')
        output = ROOT / 'artifacts/admin-ui'
        output.mkdir(parents=True, exist_ok=True)
        (output / 'results.json').write_text(json.dumps({'mode': 'synthetic-ui-only-no-auth-sessions', 'checks': checks},
                                                      ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'PASS: {len(checks)} UI groups; synthetic API only; no screenshots or real login claims.')
    finally:
        try:
            call('close')
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
