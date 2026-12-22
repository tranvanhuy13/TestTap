"""Run built React UI with labeled synthetic APIs; no auth sessions or DB writes."""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'artifacts/study-rhythm-ui'


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    state = {'role': 'user'}
    checks, pictures = [], []
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT / 'frontend/dist'), **kwargs)

        def log_message(self, *args):
            pass

        def do_GET(self):
            path = urlparse(self.path).path
            if path == '/api/auth/me':
                payload = json.dumps({'user': {'id': 'synthetic-rhythm-ui', 'name': 'QA fixture',
                    'email': 'qa@example.test', 'role': state['role']}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
            elif path == '/api/me/statistics':
                payload = json.dumps({'submittedCount': 0, 'averageScore': None, 'totalSeconds': 0,
                    'totalQuestions': 0, 'correctCount': 0, 'incorrectCount': 0, 'unansweredCount': 0,
                    'availableSubjects': [], 'bySubject': [], 'recentAttempts': []}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
            elif path.startswith('/assets/') or path == '/favicon.svg':
                return super().do_GET()
            else:
                payload = (ROOT / 'frontend/dist/index.html').read_bytes()
                banner = '<div style="padding:10px 20px;background:#fff2cc;color:#493600;font:14px system-ui">UI TEST — API fixture, không đăng nhập thật, không có dữ liệu tài khoản thật</div>'
                payload = payload.replace(b'<body>', ('<body>' + banner).encode())
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'
    session = 'rhythm-evidence-' + uuid4().hex[:8]

    def call(*args):
        result = subprocess.run(['node', str(browser), '--session', session, '--json', *args],
            capture_output=True, encoding='utf-8', timeout=60, env={**os.environ, 'NO_PROXY': '127.0.0.1,localhost'})
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        result = json.loads(result.stdout)
        if not result['success']:
            raise AssertionError(result.get('error'))
        return result.get('data', {})

    def evaluate(code):
        return call('eval', code).get('result')

    def wait_text(text):
        call('wait', '--fn', f'document.body.innerText.includes({json.dumps(text)})')

    def picture(name, width, height, status):
        path = OUTPUT / (name + '.png')
        evaluate('window.scrollTo(0, 0)')
        call('screenshot', str(path), '--full')
        pictures.append({'file': path.name, 'viewport': f'{width}x{height}', 'state': status})

    def assert_no_overflow():
        assert evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Page overflows horizontally'

    def populated():
        call('select', '.rhythm-demo select', 'populated')
        wait_text('Lịch học của bạn')

    outcome = {'mode': 'synthetic-api-fixtures-no-auth-sessions', 'revision': revision,
               'checks': checks, 'screenshots': pictures}
    try:
        base = f'http://127.0.0.1:{server.server_port}'
        call('set', 'viewport', '1440', '1000')
        call('open', base + '/progress?view=rhythm')
        wait_text('Xem bản minh họa')
        call('snapshot', '-i')
        assert not evaluate("!!document.querySelector('.rhythm-metrics')")
        picture('rhythm-unavailable-1440', 1440, 1000, 'API unavailable, mock not enabled')
        checks.append('No invented account statistics before explicit mock opt-in')
        evaluate("window.__sawLoading=false; window.__loadingObserver=new MutationObserver(()=>{if(document.querySelector('.report-loading'))window.__sawLoading=true}); window.__loadingObserver.observe(document.body,{childList:true,subtree:true})")
        call('click', '.rhythm-unavailable button')
        wait_text('Lịch học của bạn')
        assert evaluate('window.__sawLoading'), 'Loading placeholder was not observed'
        evaluate('window.__loadingObserver.disconnect()')
        assert evaluate("document.querySelectorAll('.rhythm-metrics>div').length === 4")
        assert evaluate("document.querySelector('.rhythm-day-time').textContent.includes('35 phút')")
        assert evaluate("document.querySelector('.rhythm-details').textContent.includes('1 bài hoàn thành hợp lệ · 1 bài đang làm')")
        assert evaluate("document.querySelector('.rhythm-duet').textContent.includes('Sắp ra mắt')")
        assert_no_overflow()
        picture('rhythm-populated-1440', 1440, 1000, 'User UI fixture, populated explicit mock')
        checks.append('Loading, four metrics, today 35 minutes, completed/in-progress split, Duet upcoming')

        # Roving focus follows calendar order; Enter/Space selects instead of just focusing.
        active = '.rhythm-year-view .rhythm-heat button[tabindex="0"]'
        call('focus', active)
        before = evaluate('document.activeElement.getAttribute("aria-label")')
        call('press', 'ArrowUp')
        after = evaluate('document.activeElement.getAttribute("aria-label")')
        assert before != after
        call('press', 'Enter')
        assert evaluate('document.activeElement.getAttribute("aria-pressed") === "true"')
        assert evaluate("document.querySelector('.rhythm-day-time').textContent.includes('25 phút')")
        assert evaluate("document.querySelector('.rhythm-details').textContent.includes('0 bài hoàn thành hợp lệ · 1 bài đang làm')")
        call('press', 'Home')
        call('press', 'Space')
        assert evaluate('document.activeElement.getAttribute("aria-pressed") === "true"')
        call('press', 'End')
        call('press', 'ArrowLeft')
        call('press', 'ArrowRight')
        assert evaluate("document.querySelectorAll('.rhythm-year-view .rhythm-heat button[tabindex=\"0\"]').length === 1")
        assert evaluate("Array.from(document.querySelectorAll('.rhythm-year-view .rhythm-heat button:disabled')).every(b=>b.tabIndex===-1)")
        checks.append('Keyboard arrows/Home/End, Enter/Space selection, unfinished-only day and future-day disabling')

        call('set', 'viewport', '1280', '900')
        assert_no_overflow()
        picture('rhythm-populated-1280', 1280, 900, 'Desktop, selected calendar day')
        call('set', 'viewport', '390', '844')
        assert evaluate("getComputedStyle(document.querySelector('.rhythm-year-view')).display === 'none'")
        assert evaluate("getComputedStyle(document.querySelector('.rhythm-quarter-view')).display !== 'none'")
        assert_no_overflow()
        picture('rhythm-populated-390', 390, 844, 'Mobile quarter calendar, populated mock')
        call('select', '.rhythm-quarter select', '1')
        assert evaluate("document.querySelector('.rhythm-quarter-view .rhythm-heat').children.length < 100")
        call('snapshot', '-i')
        call('tap', '.rhythm-quarter-view .rhythm-heat button:not(:disabled)')
        assert evaluate("document.querySelector('.rhythm-quarter-view .rhythm-heat button[aria-pressed=true]') !== null")
        call('select', '.rhythm-calendar-heading label:not(.rhythm-quarter) select', str(int(evaluate('document.querySelector(".rhythm-calendar-heading select").value')) - 1))
        assert_no_overflow()
        picture('rhythm-quarter-390', 390, 844, 'Mobile, previous year and first quarter, tap selection')
        checks.append('Desktop 1440/1280, mobile 390, no horizontal overflow, year/quarter changes and tap selection')

        call('select', '.rhythm-demo select', 'empty')
        wait_text('Mỗi bài hoàn thành là một bước tiến')
        assert evaluate("Array.from(document.querySelectorAll('.rhythm-metrics strong')).every(e=>/^0 /.test(e.textContent))")
        assert_no_overflow()
        picture('rhythm-empty-390', 390, 844, 'Mobile empty mock state with zero metrics')
        call('select', '.rhythm-demo select', 'error')
        wait_text('Lỗi tải dữ liệu minh họa')
        call('snapshot', '-i')
        picture('rhythm-error-390', 390, 844, 'Mobile simulated load error')
        call('find', 'role', 'button', 'click', '--name', 'Thử lại')
        wait_text('Lỗi tải dữ liệu minh họa')
        populated()
        checks.append('Empty metrics, error, retry while error fixture remains active, recovery to populated')

        call('click', '.rhythm-demo button')
        wait_text('Xem bản minh họa')
        assert not evaluate("!!document.querySelector('.rhythm-metrics')")
        call('click', '.rhythm-tabs a:first-child')
        wait_text('Chưa có kết quả trong khoảng này')
        assert evaluate("!!document.querySelector('.report-filters')")
        checks.append('Closing mock removes statistics; Overview tab and existing filters still work')

        state['role'] = 'admin'
        call('set', 'viewport', '1440', '1000')
        call('open', base + '/progress?view=rhythm')
        wait_text('Xem bản minh họa')
        assert evaluate("!!document.querySelector('a[href=\"/admin/crawl\"]')")
        call('click', '.rhythm-unavailable button')
        wait_text('Lịch học của bạn')
        picture('rhythm-admin-1440', 1440, 1000, 'Admin UI fixture only; no real Google session')
        checks.append('Same personal rhythm UI with synthetic admin role and preserved Crawl navigation')
        errors = call('errors').get('errors', [])
        assert not errors, errors
        outcome['status'] = 'passed'
        print(f'PASS: {len(checks)} UI groups, {len(pictures)} screenshots; revision {revision}')
    except Exception as error:
        outcome.update(status='failed', error=str(error))
        raise
    finally:
        (OUTPUT / 'results.json').write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding='utf-8')
        try:
            call('close')
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
