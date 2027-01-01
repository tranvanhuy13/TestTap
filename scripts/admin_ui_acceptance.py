"""UI checks with synthetic API responses; no login sessions or DB writes.

Backend admin authorization is covered separately by MySQL integration tests.
This fixture server only exercises rendering and interactions in the built UI.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import threading
import zlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'backend')]
from app.admin.crawl import crawl_html


def synthetic_preview_result(title='QA English 2025', code='MH-2025'):
    pkg = {
        'schema_version': '0.1.0',
        'exam': {
            'id': 'qa-synthetic-2025',
            'version': 1,
            'title': title,
            'subject': 'english',
            'exam_code': code,
            'duration_seconds': 3000,
            'scoring_policy': 'single-choice-equal-10-v1',
        },
        'source': {
            'id': 'government-english-2025-sample',
            'kind': 'permission_granted',
            'reference': 'https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm',
            'rights_status': 'pending',
            'rights_evidence': 'Fixture',
            'original_sha256': 'a' * 64,
        },
        'passages': [
            {'id': 'p1', 'text': 'Synthetic reading passage used strictly for UI verification.', 'source_pages': [1]}
        ],
        'questions': [
            {
                'id': 'q1',
                'type': 'single_choice',
                'stem': 'What is tested by this synthetic item?',
                'passage_id': 'p1',
                'source_pages': [1],
                'answer_pages': [1],
                'options': [
                    {'id': 'A', 'text': 'Option A'},
                    {'id': 'B', 'text': 'Option B'},
                    {'id': 'C', 'text': 'Option C'},
                    {'id': 'D', 'text': 'Option D'},
                ],
                'answer': 'B',
                'explanation': {'status': 'approved', 'why_correct': 'Đáp án chính thức: B.', 'alternatives': {}, 'evidence': 'Fixture'},
            }
        ],
        'review': {'status': 'needs_review', 'reviewer': None, 'reviewed_content_sha256': None, 'notes': 'Fixture'},
    }
    return {
        'package': pkg,
        'summary': {'question_count': 1, 'answered_count': 1, 'missing_answers': [], 'invalid_options': [], 'passages_count': 1, 'duration_seconds': 3000, 'exam_code': code},
        'warnings': [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', action='store_true', help='Capture explicitly labeled synthetic UI evidence')
    args = parser.parse_args()
    output = ROOT / 'artifacts/admin-ui'
    output.mkdir(parents=True, exist_ok=True)
    OFFICIAL_URL = 'https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm'
    state = {
        'role': None,
        'status': 200,
        'submitted': None,
        'chunks': 0,
        'published': None,
        'task_polls': 0,
    }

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
            if path in {'/api/admin/crawl/workspace', '/__qa/crawl-fallback'}:
                payload = crawl_html(embedded=path.endswith('/workspace')).encode()
                if args.screenshots:
                    payload = payload.replace(
                        'Quản trị viên · Đã đăng nhập bằng Google'.encode(),
                        'Quản trị viên · TEST UI bằng API fixture — không dùng Google OAuth'.encode(),
                    )
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(payload)
                return
            if path.startswith('/api/admin/crawl/'):
                if state['status'] != 200:
                    return self.reply({'detail': 'Synthetic API failure'}, state['status'])
                if path.endswith('/supported-urls'):
                    return self.reply([
                        {
                            'id': 'government-english-2025-sample',
                            'name': 'Báo Chính phủ — Đề tham khảo Tiếng Anh THPT từ 2025 (CT 2018)',
                            'allowed_hosts': ['xaydungchinhsach.chinhphu.vn', 'xdcs.cdnchinhphu.vn'],
                            'seed_urls': [OFFICIAL_URL],
                        }
                    ])
                if '/analyze-tasks/' in path:
                    state['task_polls'] += 1
                    if state['task_polls'] == 1:
                        return self.reply({'task_id': 'a' * 32, 'status': 'running', 'stage': 'Đang OCR đề thi…', 'progress': 65})
                    return self.reply({
                        'task_id': 'a' * 32,
                        'status': 'done',
                        'stage': 'Hoàn tất phân tích đề thi.',
                        'progress': 100,
                        'result': synthetic_preview_result(),
                    })
                return self.reply([])
            if path == '/api/exams':
                return self.reply([])
            if not path.startswith('/assets/'):
                self.path = '/index.html'
            if self.path == '/index.html':
                payload = (ROOT / 'frontend/dist/index.html').read_text(encoding='utf-8').replace(
                    '<body>',
                    '<body><div style="padding:10px 20px;background:#fff3cd;font:12px system-ui">UI TEST — API fixture tổng hợp, không đăng nhập Google thật</div>',
                ).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(payload)
                return
            super().do_GET()

        def do_POST(self):
            path = urlparse(self.path).path
            length = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(length)) if length else {}
            state['submitted'] = body
            if state['status'] != 200:
                return self.reply({'detail': 'Synthetic API failure'}, state['status'])
            if path.endswith('/analyze-url'):
                state['task_polls'] = 0
                return self.reply({'task_id': 'a' * 32, 'status': 'running', 'stage': 'Đang tải trang…', 'progress': 10}, 202)
            if path.endswith('/analyze-sessions'):
                state['chunks'] = 0
                return self.reply({'session_id': 'b' * 32}, 201)
            if path.endswith('/chunks'):
                state['chunks'] += 1
                return self.reply({'ok': True, 'bytes': 128})
            if path.endswith('/start'):
                state['task_polls'] = 0
                return self.reply({'task_id': 'a' * 32, 'status': 'running', 'stage': 'Đang OCR…', 'progress': 20}, 202)
            if path.endswith('/publish'):
                pkg = json.loads(body['text'])
                state['published'] = pkg
                return self.reply({
                    'version_id': 'v1',
                    'exam_id': pkg['exam']['id'],
                    'version': 1,
                    'title': pkg['exam']['title'],
                    'question_count': len(pkg['questions']),
                }, 201)
            return self.reply({'ok': True})

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = 'crawl-ui-' + uuid4().hex[:8]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'

    def call(*args):
        response = subprocess.run(
            ['node', str(browser), '--session', session, '--json', *args],
            capture_output=True, encoding='utf-8', timeout=60,
            env={**os.environ, 'NO_PROXY': '127.0.0.1,localhost'},
        )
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
        call('set', 'viewport', '1440', '1000')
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
            links = evaluate("document.querySelectorAll('.main-nav a[href=\"/admin/members\"]').length")
            assert links == (1 if role == 'admin' else 0), (role, links)
            if args.screenshots and role == 'admin':
                call('screenshot', str(output / 'admin-nav-desktop-fixture.png'))
            call('click', '.header-actions button')
            call('wait', 'dialog[open]')
            links = evaluate("document.querySelectorAll('.main-nav a[href=\"/admin/members\"], dialog a[href=\"/admin/members\"]').length")
            assert links == (2 if role == 'admin' else 0), (role, links)
            if args.screenshots and role == 'admin':
                call('screenshot', 'dialog[open]', str(output / 'admin-account-fixture.png'))
            if role == 'admin':
                evaluate('window.__qaShell = true')
                call('click', 'dialog a[href="/admin/members"]')
                call('wait', '.admin-sidebar')
                call('click', '.admin-sidebar a[href="/admin/crawl"]')
                call('wait', '.crawl-workspace')
                call('wait', '--fn', "document.querySelector('.crawl-workspace').contentDocument?.getElementById('workspace')?.hidden === false")
                assert evaluate("window.__qaShell === true && document.querySelectorAll('.site-header').length === 1 && document.querySelector('.main-nav a[aria-current=page]').textContent === 'Quản trị'")
                assert evaluate("getComputedStyle(document.querySelector('.crawl-workspace').contentDocument.querySelector('header')).display === 'none'")
                assert evaluate("document.querySelectorAll('main#main').length === 1 && !!document.querySelector('.admin-sidebar a[href=\"/admin/crawl\"][aria-current=page]') && !document.querySelector('.admin-brand')")
                if args.screenshots:
                    call('screenshot', '--full', str(output / 'crawl-react-shell-1440-fixture.png'))
                    call('set', 'viewport', '390', '844')
                    assert evaluate('document.documentElement.scrollWidth <= innerWidth')
                    call('screenshot', '--full', str(output / 'crawl-react-shell-390-fixture.png'))
                    call('set', 'viewport', '1440', '1000')
                call('click', '.main-nav a[href="/history"]')
                call('wait', '--fn', "location.pathname === '/history'")
                assert evaluate("window.__qaShell === true && !document.querySelector('.crawl-workspace')")
                checks.append('Crawl shares the persistent React header, has one active tab, and navigates to history without document reload; desktop/mobile shell')
                call('open', base)
                call('wait', '--fn', "document.querySelector('.header-actions button')?.textContent === 'QA fixture'")
            call('press', 'Escape')
            checks.append(f'{role or "guest"}: admin links gated in header and account menu')

        for width, height in ((1440, 1000), (1280, 900), (390, 844)):
            call('set', 'viewport', str(width), str(height))
            assert evaluate('document.documentElement.scrollWidth <= window.innerWidth'), width
        checks.append('admin header fits 1440, 1280 and 390 px')

        # Streamlined 2-step /admin/crawl UI checks (no legacy advanced-tools).
        call('set', 'viewport', '1440', '1000')
        call('open', base + '/__qa/crawl-fallback')
        call('wait', '#workspace', '--state', 'visible')
        assert evaluate("!document.getElementById('token') && !document.getElementById('advanced-tools')")
        assert evaluate("!!document.getElementById('quick-url-preset') && !!document.getElementById('quick-publish-btn')")
        checks.append('clean 2-step crawl UI rendered without token or legacy advanced-tools')

        # Unsupported URL rejected client-side and submit stays locked.
        call('fill', '#quick-url', 'https://unsupported.example.com/bad')
        assert evaluate("!document.getElementById('quick-url-error').hidden && document.getElementById('quick-url-submit').disabled")
        # Selecting supported preset unlocks submit and runs async analyze + polling -> preview -> 1-click publish.
        call('select', '#quick-url-preset', 'government-english-2025-sample')
        assert evaluate("document.getElementById('quick-url').value === " + json.dumps(OFFICIAL_URL))
        assert evaluate("document.getElementById('quick-url-error').hidden && !document.getElementById('quick-url-submit').disabled")
        call('click', '#quick-url-submit')
        call('wait', '#quick-preview', '--state', 'visible')
        assert state['submitted']['async_mode'] is True
        assert evaluate("document.querySelectorAll('.preview-card').length === 1")
        # Edit inline answer from B -> C and publish in 1 click.
        call('select', '.preview-q-head select', 'C')
        call('wait', '--fn', "!document.getElementById('quick-publish-btn').disabled")
        call('click', '#quick-publish-btn')
        call('wait', '--fn', "document.getElementById('quick-publish-feedback').textContent.includes('Đã xuất bản')")
        assert state['published']['questions'][0]['answer'] == 'C'
        checks.append('supported URL validation, async analyze polling, visual preview, inline answer edit and 1-click publish')

        # Switch to separate Exam/Answer Image Upload tab and verify chunked upload flow.
        call('click', '#tab-images')
        assert evaluate("!document.getElementById('quick-images-panel').hidden && document.getElementById('quick-img-submit').disabled")
        image = output / 'synthetic-exam.png'
        def chunk(kind, data):
            return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))
        image.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 64, 64, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress((b'\0' + bytes([224, 238, 229]) * 64) * 64)) + chunk(b'IEND', b''))
        call('upload', '#quick-exam-files', str(image))
        call('upload', '#quick-answer-files', str(image))
        assert evaluate("!document.getElementById('quick-img-submit').disabled")
        call('click', '#quick-img-submit')
        call('wait', '--fn', "document.getElementById('quick-status').textContent.includes('Phân tích xong')")
        assert state['chunks'] == 2
        checks.append('separate exam & answer image upload uses chunked session API and renders preview')

        for width, height in ((1440, 1000), (1280, 900), (390, 844)):
            call('set', 'viewport', str(width), str(height))
            assert evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            if args.screenshots:
                call('screenshot', '--full', str(output / f'crawl-clean-{width}-fixture.png'))
        checks.append('clean 2-step crawl UI fits 1440, 1280 and 390 px without horizontal overflow')

        # 503 initial error can retry cleanly.
        state['status'] = 503
        call('reload')
        call('wait', '#reload', '--state', 'visible')
        state['status'] = 200
        call('click', '#reload')
        call('wait', '#workspace', '--state', 'visible')
        checks.append('initial API error can retry successfully')

        # 401 session expiry hides workspace and session badge.
        state['status'] = 401
        call('select', '#quick-url-preset', 'government-english-2025-sample')
        call('click', '#quick-url-submit')
        call('wait', '#auth-action', '--state', 'visible')
        assert evaluate("document.getElementById('workspace').hidden && document.getElementById('admin-session').hidden")
        checks.append('session expiry hides workspace and session badge')

        state['status'] = 200
        call('open', base + '/login?next=/admin/crawl')
        call('wait', '.crawl-workspace')
        checks.append('signed-in admin returns through the React crawl route')

        (output / 'results.json').write_text(
            json.dumps({
                'mode': 'synthetic-ui-only-no-auth-sessions',
                'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                'checks': checks,
            }, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        print(f'PASS: {len(checks)} UI groups; synthetic API only; screenshots={args.screenshots}; no real login claims.')
    finally:
        try:
            call('close')
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
