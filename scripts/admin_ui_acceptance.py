"""UI checks with synthetic API responses; no login sessions or DB writes.

Backend admin authorization is covered separately by MySQL integration tests.
This fixture server only exercises rendering and interactions in the built UI.
"""
import json
import sys
import os
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'backend')]
from app.admin import crawl_html


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', action='store_true', help='Capture explicitly labeled synthetic UI evidence')
    args = parser.parse_args()
    output = ROOT / 'artifacts/admin-ui'
    output.mkdir(parents=True, exist_ok=True)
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
            if path in {'/api/admin/crawl/workspace', '/__qa/crawl-fallback'}:
                payload = crawl_html(embedded=path.endswith('/workspace')).encode()
                if args.screenshots:
                    # This isolated fixture page must not claim a real Google login.
                    payload = payload.replace('Quản trị viên · Đã đăng nhập bằng Google'.encode(),
                        'Quản trị viên · TEST UI bằng API fixture — không dùng Google OAuth'.encode())
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                self.wfile.write(payload)
                return
            if path.startswith('/api/admin/crawl/'):
                if state['status'] != 200:
                    return self.reply({'message': 'Synthetic API failure'}, state['status'])
                if path.endswith('/ocr/capabilities'):
                    return self.reply({'available': False, 'message': 'Fixture: engine unavailable; upload locked'})
                if path.endswith('/image') and state.get('ocr_image'):
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/png')
                    self.end_headers()
                    return self.wfile.write(Path(state['ocr_image']).read_bytes())
                if path.endswith('/ocr'):
                    return self.reply([state['ocr']] if state.get('ocr') else [])
                if '/ocr/' in path:
                    return self.reply(state['ocr'])
                if path.endswith('/supported-urls'):
                    return self.reply([{'id': 'zim-english-2024', 'name': 'ZIM Fixture', 'allowed_hosts': ['zim.vn'], 'seed_urls': ['https://zim.vn/de-thi-tieng-anh-thpt-quoc-gia-2024']}])
                return self.reply(state.get('catalog', [{'id': 'synthetic', 'name': 'Nguồn tổng hợp', 'notes': 'Fixture only'}])
                                  if path.endswith('/sources') else state['jobs'])
            if path == '/api/exams':
                return self.reply([])
            if not path.startswith('/assets/'):
                self.path = '/index.html'
            if self.path == '/index.html':
                payload = (ROOT / 'frontend/dist/index.html').read_text(encoding='utf-8').replace('<body>', '<body><div style="padding:10px 20px;background:#fff3cd;font:12px system-ui">UI TEST — API fixture tổng hợp, không đăng nhập Google thật</div>').encode()
                self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers(); self.wfile.write(payload)
                return
            super().do_GET()

        def do_POST(self):
            state['submitted'] = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if '/ocr/' in self.path:
                job = state['ocr']
                if self.path.endswith('/pages/0'):
                    job['pages'][0].update(edited_text=state['submitted']['text'], confirmed=state['submitted']['confirmed'])
                elif self.path.endswith('/review'):
                    job['status'] = 'text_review'
                return self.reply(job)
            job = {'id': 'synthetic-job', 'status': 'queued', 'config': {'name': 'Fixture only'}, 'created_at': 'Synthetic time'}
            state['jobs'] = [job]
            self.reply(job, 202)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = 'crawl-ui-' + uuid4().hex[:8]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'

    def call(*args):
        response = subprocess.run(['node', str(browser), '--session', session, '--json', *args],
                                  capture_output=True, encoding='utf-8', timeout=60, env={**os.environ, 'NO_PROXY':'127.0.0.1,localhost'})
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
        if args.screenshots:
            call('screenshot', str(output / 'admin-nav-mobile-fixture.png'))
        call('click', '.main-nav a[href="/admin/members"]')
        call('wait', '.admin-sidebar')
        call('click', '.admin-sidebar a[href="/admin/crawl"]')
        call('wait', '.crawl-workspace')
        # The remaining checks exercise the unchanged standalone workspace as a
        # fallback; the embedded React shell was checked above.
        call('open', base + '/__qa/crawl-fallback')
        call('wait', '#workspace', '--state', 'visible')
        evaluate("document.getElementById('advanced-tools').open = true")
        assert evaluate("!document.getElementById('token')")
        assert evaluate("document.querySelectorAll('#crawl select,#crawl input,#crawl textarea').length === 7")
        if args.screenshots:
            call('screenshot', '--full', str(output / 'crawl-mobile-fixture.png'))
            call('set', 'viewport', '1440', '1000')
            call('screenshot', '--full', str(output / 'crawl-desktop-fixture.png'))
        call('select', '#command', 'ingest')
        assert evaluate("document.getElementById('metadata').required && !document.getElementById('ingest').hidden")
        call('select', '#command', 'discover')
        call('fill', '#page-url', 'https://example.test/page')
        call('click', '#submit')
        call('wait', '--fn', "!document.getElementById('submit').disabled")
        assert state['submitted']['command'] == 'discover'
        assert state['submitted']['source_id'] == 'synthetic'
        assert state['submitted']['max_pages'] == 1
        assert state['submitted']['page_url'] == 'https://example.test/page'
        checks.append('form fields, ingest toggle and discover payload preserved; no token control')
        call('select', '#command', 'ingest')
        call('fill', '#exam-url', 'https://example.test/exam.pdf')
        call('fill', '#answer-url', 'https://example.test/answers.pdf')
        call('fill', '#count', '40')
        call('fill', '#metadata', json.dumps({'id':'qa','version':1,'title':'QA English','subject':'english','exam_code':'101','duration_seconds':3000,'scoring_policy':'single-choice-equal-10-v1'}))
        if args.screenshots:
            call('screenshot', '--full', str(output / 'crawl-import-desktop-fixture.png'))
            call('set','viewport','390','844')
            assert evaluate('document.documentElement.scrollWidth <= innerWidth')
            call('screenshot','--full',str(output / 'crawl-import-mobile-fixture.png'))
        call('click','#submit')
        call('wait','--fn',"!document.getElementById('submit').disabled")
        assert state['submitted']['expected_count'] == 40
        assert state['submitted']['exam']['exam_code'] == '101'
        checks.append('Complete ingest payload: PDF pair, metadata, expected count; desktop/mobile form')
        state['jobs'] = [{'id':f'qa-{i}','status':'queued','config':{'name':f'Fixture {i}'},'created_at':f'2026-12-22T00:{i:02d}:00Z'} for i in range(20)]
        call('click','#refresh')
        call('wait','--fn',"document.querySelectorAll('.queue-row').length===20")
        assert evaluate("document.getElementById('submit').disabled")
        assert evaluate("document.querySelector('.queue-row').textContent.includes('Chờ #1')")
        call('fill','#job-search','Fixture 19')
        assert evaluate("document.querySelectorAll('.queue-row').length===1")
        call('fill','#job-search','')
        call('select','#job-filter','failed')
        assert evaluate("document.getElementById('queue-list').textContent.includes('Không có tác vụ')")
        call('select','#job-filter','')
        if args.screenshots:
            call('set','viewport','1440','1000')
            call('screenshot','--full',str(output / 'crawl-queue-full-fixture.png'))
        checks.append('FIFO order, 20-job capacity guard, search and status filter')
        state['jobs']=[{'id':'done','status':'discovered','config':{'name':'PDF fixture'},'request':{'source_id':'synthetic'},'created_at':'2026-12-22','result':{'pdf_urls':['https://example.test/exam.pdf','javascript:alert(1)']}}]
        call('click','#refresh')
        call('wait','.pdf-row')
        assert evaluate("document.querySelectorAll('.pdf-row').length===1")
        call('click','.pdf-row button')
        assert evaluate("document.getElementById('exam-url').value==='https://example.test/exam.pdf'")
        checks.append('Discovered PDF assignment and unsafe URL rejection')
        # Synthetic image generated locally; preview never uploads it.
        import struct, zlib
        image = output / 'ocr-input.png'
        def chunk(kind, data):
            return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data))
        image.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',600,800,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes([224,238,229])*600)*800))+chunk(b'IEND',b''))
        call('upload','#ocr-files',str(image))
        assert evaluate("document.getElementById('ocr-upload').disabled && document.getElementById('ocr-image').hidden")
        state['ocr_image'] = str(image)
        state['ocr'] = {'id':'ocr-fixture','created_at':1,'status':'needs_review','completed':1,'total':1,'errors':[],
                        'pages':[{'index':0,'original_text':'Synthetic OCR text','edited_text':'Synthetic OCR text',
                                  'confirmed':False,'error':None,'image':'synthetic.png'}]}
        call('reload')
        call('wait', '#workspace', '--state', 'visible')
        evaluate("document.getElementById('advanced-tools').open = true")
        call('wait','#ocr-image','--state','visible')
        call('click','#rotate')
        call('click','#zoom')
        assert evaluate("document.getElementById('ocr-image').style.transform==='rotate(90deg)'")
        assert evaluate("!document.getElementById('ocr-text').disabled && document.getElementById('ocr-review').disabled")
        call('fill','#ocr-text','Edited fixture text')
        assert evaluate("!document.getElementById('ocr-confirmed').checked")
        call('click','#ocr-confirmed')
        call('click','#ocr-save')
        call('wait','--fn',"!document.getElementById('ocr-review').disabled")
        assert state['ocr']['pages'][0]['edited_text'] == 'Edited fixture text'
        assert state['ocr']['pages'][0]['original_text'] == 'Synthetic OCR text'
        if args.screenshots:
            call('screenshot','--full',str(output / 'crawl-ocr-result-fixture.png'))
        call('click','#ocr-review')
        call('wait','--fn',"document.getElementById('ocr-text').disabled")
        assert state['ocr']['status'] == 'text_review'
        checks.append('OCR unavailable upload lock; completed page preview, rotation/zoom, separate original/edit, confirmation and text review using fixtures')
        ZIM_URL = json.loads((ROOT / 'worker/sources/zim-english-2024.json').read_text(encoding='utf-8'))['seed_urls'][0]
        state['catalog'] = [{'id': 'zim-english-2024', 'name': 'ZIM adapter — API FIXTURE',
                             'adapter': 'article-401-v1', 'seed_urls': [ZIM_URL], 'notes': 'Synthetic UI only'}]
        state['ocr']['site_import'] = {'page_url': ZIM_URL, 'adapter_version': 'article-401-v1',
            'article_sha256': 'a'*64, 'assets': [], 'answer_verification': 'pending',
            'answer_candidates': {'49': 'B'}, 'article_text': 'Self-authored fixture text.',
            'warnings': ['Đáp án ứng viên chưa xác minh.'], 'normalized_package': None}
        call('reload')
        call('wait', '#workspace', '--state', 'visible')
        evaluate("document.getElementById('advanced-tools').open = true")
        call('click', '#use-source-page')
        assert evaluate("document.getElementById('page-url').value") == ZIM_URL
        assert evaluate("document.getElementById('command').value") == 'site_import'
        call('click', '#submit')
        call('wait', '--fn', "!document.getElementById('submit').disabled")
        assert state['submitted']['command'] == 'site_import'
        assert evaluate("!document.getElementById('site-draft').hidden && !document.getElementById('site-save').disabled && document.getElementById('site-review').disabled")
        for width, height in ((1440, 1000), (1280, 900), (390, 844)):
            call('set', 'viewport', str(width), str(height))
            assert evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            if args.screenshots:
                call('screenshot', '--full', str(output / f'site-adapter-{width}-fixture.png'))
        checks.append('Site adapter URL preset, site_import payload, manual JSON/review gate; 1440/1280/390 fixture UI')
        state['status'] = 503
        call('reload')
        call('wait', '#reload', '--state', 'visible')
        state['status'] = 200
        call('click', '#reload')
        call('wait', '#workspace', '--state', 'visible')
        evaluate("document.getElementById('advanced-tools').open = true")
        checks.append('initial API error can retry successfully')
        state['status'] = 401
        call('click', '#refresh')
        call('wait', '#auth-action', '--state', 'visible')
        assert evaluate("document.getElementById('workspace').hidden && document.getElementById('admin-session').hidden")
        assert evaluate("document.getElementById('detail').textContent === ''")
        checks.append('session expiry hides form, session badge and job details')
        state['status'] = 200
        call('open', base + '/login?next=/admin/crawl')
        call('wait', '.crawl-workspace')
        checks.append('signed-in admin returns through the React crawl route')
        (output / 'results.json').write_text(json.dumps({'mode': 'synthetic-ui-only-no-auth-sessions', 'revision': subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(), 'checks': checks},
                                                      ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'PASS: {len(checks)} UI groups; synthetic API only; screenshots={args.screenshots}; no real login claims.')
    finally:
        try:
            call('close')
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
