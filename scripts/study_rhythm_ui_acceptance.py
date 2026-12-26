"""Run built React UI with labeled synthetic APIs; no auth sessions or DB writes."""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlparse, parse_qs
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'artifacts/study-rhythm-ui'


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    state = {'role': 'user', 'scenario': 'populated', 'expired': False, 'heartbeats': []}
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
                payload = json.dumps({'user': None if state['expired'] else {'id': 'synthetic-rhythm-ui', 'name': 'QA fixture',
                    'email': 'qa@example.test', 'role': state['role']}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
            elif path == '/api/me/study-rhythm':
                time.sleep(.4)
                scenario = state['scenario']
                if scenario in {'error', 'expired'}:
                    if scenario == 'expired':
                        state['expired'] = True
                    self.send_response(401 if scenario == 'expired' else 503)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps({'message': 'Phiên đã hết hạn' if scenario == 'expired' else 'Lỗi tải Nhịp học thử nghiệm'}).encode())
                    return
                year = int(parse_qs(urlparse(self.path).query).get('year', ['2026'])[0])
                activity = lambda id, seconds, status, valid: {'id': id, 'title': 'QA bài luyện ' + id, 'activeSeconds': seconds, 'status': status, 'validCompletion': valid}
                days = [] if scenario == 'empty' else [
                    {'date':'2026-12-21', 'activities':[activity('unfinished',1500,'in-progress',False)]},
                    {'date':'2026-12-22', 'activities':[activity('completed',1800,'completed',True),activity('active',300,'in-progress',False)]}]
                if scenario != 'empty' and year == 2025:
                    days.append({'date':'2025-12-22','activities':[activity('previous-year',1800,'completed',True)]})
                payload = json.dumps({'source':'server', 'today':'2026-12-22', 'year':year,
                    'availableYears':[2026,2025,2024], 'days':days,
                    'summary':{'weekStart':'2026-12-21','weekDays':['2026-12-21','2026-12-22','2026-12-23','2026-12-24','2026-12-25','2026-12-26','2026-12-27'],
                               'learned':0 if scenario == 'empty' else 1,'streak':0 if scenario == 'empty' else 1,'best':0 if scenario == 'empty' else 4}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
            elif path == '/api/attempts/qa-active':
                from datetime import datetime, timedelta, timezone
                now = datetime.now(timezone.utc)
                payload = json.dumps({'id':'qa-active', 'accountOwned':True, 'submitted':False,
                    'startedAt':now.isoformat(), 'endsAt':(now+timedelta(minutes=15)).isoformat(), 'serverNow':now.isoformat(),
                    'answers':{}, 'passage':'Nội dung tổng hợp để kiểm tra đo thời gian.',
                    'exam':{'id':'qa','title':'QA đo thời gian chủ động','category':'reading','source':'Synthetic QA'},
                    'questions':[{'id':'q1','stem':'Chọn một đáp án để kiểm tra tương tác.','options':[{'id':'A','text':'Lựa chọn A'},{'id':'B','text':'Lựa chọn B'}]}]}).encode()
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

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
            if self.path == '/api/attempts/qa-active/study-heartbeat':
                state['heartbeats'].append(body)
                payload = {'accepted':True, 'creditedSeconds':body['activeSeconds']}
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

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
        assert evaluate("""(() => {
          const calendar = document.querySelector('.rhythm-heat-calendar');
          const grid = document.querySelector('.rhythm-month-grid');
          if (!calendar || !grid) return false;
          const bounds = calendar.getBoundingClientRect();
          return calendar.scrollWidth <= calendar.clientWidth && grid.scrollWidth <= grid.clientWidth + 1
            && [...document.querySelectorAll('[data-date]')].every(button => {
              const box = button.getBoundingClientRect();
              return box.width > 0 && box.height > 0 && box.left >= bounds.left && box.right <= bounds.right + 1;
            });
        })()"""), 'Every calendar day must fit without a horizontal scrollbar or clipped months'
        assert evaluate("[...document.querySelectorAll('.rhythm-month h3')].every(h => /^Th(?:áng)? \\d{1,2}$/.test(h.innerText))"), 'Month headings must omit years'

    def populated():
        state['scenario'] = 'populated'
        call('open', base + '/progress?view=rhythm')
        wait_text('Lịch học của bạn')

    outcome = {'mode': 'synthetic-api-fixtures-no-auth-sessions', 'revision': revision,
               'checks': checks, 'screenshots': pictures}
    try:
        base = f'http://127.0.0.1:{server.server_port}'
        call('set', 'viewport', '1440', '1000')
        call('open', base + '/progress?view=rhythm')
        wait_text('Lịch học của bạn')
        call('snapshot', '-i')
        assert not evaluate("!!document.querySelector('.rhythm-demo')")
        checks.append('Real API adapter by default; synthetic API fixture banner labels test evidence')
        assert evaluate("document.querySelectorAll('.rhythm-metrics>div').length === 4")
        assert evaluate("document.querySelector('.rhythm-day-time').textContent.includes('35 phút')")
        assert evaluate("document.querySelector('.rhythm-details').textContent.includes('1 bài hoàn thành hợp lệ · 1 bài đang làm')")
        assert evaluate("document.querySelector('.rhythm-duet').textContent.includes('Sắp ra mắt')")
        assert_no_overflow()
        assert evaluate("document.querySelector('[data-date=\"2025-12-22\"]').classList.contains('heat-level-3')")
        assert evaluate("document.querySelectorAll('[data-date]').length === 366")
        picture('rhythm-populated-1440', 1440, 1000, 'User UI fixture, real API adapter')
        checks.append('Loading, four metrics, today 35 minutes, completed/in-progress split, Duet upcoming')

        # Roving focus follows calendar order; Enter/Space selects instead of just focusing.
        active = '.rhythm-month-days button[tabindex="0"]'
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
        assert evaluate("document.querySelectorAll('.rhythm-month-days button[tabindex=\"0\"]').length === 1")
        assert evaluate("Array.from(document.querySelectorAll('.rhythm-month-days button:disabled')).every(b=>b.tabIndex===-1)")
        checks.append('Keyboard arrows/Home/End, Enter/Space selection, unfinished-only day and future-day disabling')

        call('set', 'viewport', '1280', '900')
        assert_no_overflow()
        picture('rhythm-populated-1280', 1280, 900, 'Desktop, selected calendar day')
        call('set', 'viewport', '390', '844')
        assert evaluate("document.querySelectorAll('[data-date]').length === 366")
        assert_no_overflow()
        picture('rhythm-current-390', 390, 844, 'Mobile full calendar, wrapped months, no horizontal scroll')
        call('select', '.rhythm-calendar-heading select', '2024')
        wait_text('2024-01-01')
        assert evaluate("document.querySelectorAll('[data-date]').length === 366 && !!document.querySelector('[data-date=\"2024-02-29\"]')")
        call('snapshot', '-i')
        call('tap', '.rhythm-month-days button:not(:disabled)')
        assert evaluate("!!document.querySelector('.rhythm-month-days button[aria-pressed=true]')")
        assert_no_overflow()
        picture('rhythm-leap-390', 390, 844, 'Mobile full leap year, tap selection')
        call('set', 'viewport', '1440', '1000')
        for year, count in [('2025',365), ('2026',365)]:
            call('select', '.rhythm-calendar-heading select', year)
            wait_text(year+'-01-01')
            assert evaluate(f"document.querySelectorAll('[data-date]').length === {count}")
        assert evaluate("Array.from(document.querySelectorAll('[data-date]:disabled')).length === 9")
        picture('rhythm-year-2026-1440',1440,1000,'Full 2026 with future days preserved')
        call('set', 'viewport', '390', '844')
        checks.append('Current 366 days, leap 2024 366, 2025/2026 365; mobile full calendar and tap')

        state['scenario'] = 'empty'
        call('open', base + '/progress?view=rhythm')
        wait_text('Mỗi bài hoàn thành là một bước tiến')
        assert evaluate("Array.from(document.querySelectorAll('.rhythm-metrics strong')).every(e=>/^0 /.test(e.textContent))")
        assert_no_overflow()
        assert evaluate("document.querySelectorAll('[data-date]').length === 366")
        picture('rhythm-empty-390', 390, 844, 'Mobile empty mock state with zero metrics')
        state['scenario'] = 'error'
        call('open', base + '/progress?view=rhythm')
        wait_text('Lỗi tải Nhịp học thử nghiệm')
        call('snapshot', '-i')
        picture('rhythm-error-390', 390, 844, 'Mobile simulated load error')
        call('find', 'role', 'button', 'click', '--name', 'Thử lại')
        wait_text('Lỗi tải Nhịp học thử nghiệm')
        populated()
        checks.append('Empty metrics, error, retry while error fixture remains active, recovery to populated')

        wait_text('Chưa có kết quả trong khoảng này')
        assert evaluate("!!document.querySelector('.report-filters')")
        assert evaluate("!document.querySelector('.rhythm-tabs')")
        assert evaluate("document.querySelector('.rhythm-calendar').getBoundingClientRect().top < document.querySelector('.progress-overview-title').getBoundingClientRect().top")
        assert evaluate("document.querySelectorAll('.rhythm-weekday-axis span').length === 7 && document.querySelector('.rhythm-calendar-heading select').selectedOptions[0].textContent === 'Hiện tại'")
        checks.append('Combined overview keeps filters below the compact heatmap; month-only headings, weekday axis and all dates visible without horizontal scrolling')

        assert evaluate("!document.querySelector('.main-nav a[href=\"/admin/members\"]')")
        state['role'] = 'admin'
        call('set', 'viewport', '1440', '1000')
        call('open', base + '/progress?view=rhythm')
        wait_text('Lịch học của bạn')
        assert evaluate("!!document.querySelector('.main-nav a[href=\"/admin/members\"]')")
        wait_text('Lịch học của bạn')
        picture('rhythm-admin-1440', 1440, 1000, 'Admin UI fixture only; no real Google session')
        call('click', '.main-nav a[href="/admin/members"]')
        call('wait', '.admin-sidebar')
        assert evaluate("!!document.querySelector('.admin-sidebar a[href=\"/admin/crawl\"]') && document.querySelector('.main-nav a[aria-current=page]')?.textContent === 'Quản trị'")
        call('click', '.main-nav a[href="/progress"]')
        wait_text('Lịch học của bạn')
        checks.append('Ordinary users lack admin navigation; synthetic admin reaches Crawl through the admin sidebar and returns to personal rhythm')
        call('open', base + '/attempts/qa-active')
        wait_text('QA đo thời gian chủ động')
        call('wait', '5500')
        assert not state['heartbeats'], 'Opening practice must not record time'
        call('click', '.mark-button')
        call('wait', '5500')
        assert any(x['activeSeconds'] > 0 for x in state['heartbeats']), 'Interaction should record time'
        picture('rhythm-active-practice-1440', 1440, 1000, 'Synthetic API account attempt, trusted interaction starts heartbeat')
        # Advance the monotonic QA clock to exercise the actual effect's idle branch.
        evaluate("window.__qaNow=performance.now.bind(performance); Object.defineProperty(performance,'now',{value:()=>window.__qaNow()+61000,configurable:true})")
        call('wait', '5500')
        assert state['heartbeats'][-1]['release'], 'Idle must release the lease'
        before = len(state['heartbeats'])
        call('wait', '5500')
        assert len(state['heartbeats']) == before, 'Idle should stop heartbeats'
        retired = state['heartbeats'][-1]['stream']
        call('click', '.mark-button')
        call('wait', '5500')
        assert state['heartbeats'][-1]['stream'] != retired, 'Resuming must acquire a fresh stream'
        assert state['heartbeats'][-1]['activeSeconds'] > 0, 'Resuming should record time again'
        checks.append('Practice opening records nothing; interaction starts; simulated 61s idle releases and stops')
        state['scenario'] = 'expired'
        call('open', base + '/progress?view=rhythm')
        wait_text('Đăng ký / Đăng nhập')
        assert not evaluate("!!document.querySelector('.rhythm-metrics')")
        picture('rhythm-expired-1440', 1440, 1000, 'API 401 clears private rhythm and opens sign-in')
        checks.append('Expired session does not retain personal statistics')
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
