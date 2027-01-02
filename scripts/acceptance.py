"""Guest browser acceptance against real FastAPI/MySQL; never fakes Google login."""
import argparse
import copy
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from backend.app.db.database import Attempt, Base, ExamVersion, database
from backend.app.exams.importer import content_hash, publish


def command(args, **kwargs):
    result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True,
                            text=True, encoding='utf-8', timeout=90, **kwargs)
    if result.returncode:
        # Never include environment values or authenticated response bodies in errors.
        raise RuntimeError(f'Command failed: {Path(str(args[0])).name}: {result.stderr[-1500:]}')
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lighthouse', action='store_true')
    args = parser.parse_args()
    url = os.environ.get('TEST_DATABASE_URL', '')
    config = make_url(url)
    if config.drivername not in {'mysql+pymysql', 'postgresql', 'postgresql+psycopg', 'postgres'} or not re.search(r'(^|_)(test|qa)(_|$)', config.database or ''):
        parser.error('TEST_DATABASE_URL must be a dedicated PostgreSQL or MySQL database with test/qa in its name.')
    for port in (8103, 4173):
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1', port)) == 0:
                parser.error(f'QA port {port} is occupied; existing service was left untouched.')
    output = ROOT/'artifacts/acceptance'
    output.mkdir(parents=True, exist_ok=True)
    (output/'summary.json').unlink(missing_ok=True)
    browser = ROOT/'frontend/node_modules/agent-browser/bin/agent-browser.js'
    session_name = 'testtap-e2e-' + uuid4().hex[:10]
    def browser_call(*operands):
        value = json.loads(command(['node', browser, '--session', session_name, '--json', *operands]))
        if not value.get('success'):
            raise AssertionError(value.get('error'))
        return value.get('data', {})
    def evaluate(expression):
        return browser_call('eval', expression)['result']
    def wait(expression):
        browser_call('wait', '--fn', expression)
    def click_text(label):
        tree = browser_call('snapshot', '-i')['snapshot']
        pattern = rf'- button "{re.escape(label)}".*?\[ref=(e\d+)\]'
        match = re.search(pattern, tree)
        if not match:
            raise AssertionError(f'Visible button not found: {label}')
        browser_call('click', '@' + match.group(1))
    engine, factory = database(url)
    processes, files, exam_ids = [], [], []
    passed = []
    env = {**os.environ, 'DATABASE_URL': url, 'APP_ORIGIN': 'http://127.0.0.1:4173',
           'COOKIE_SECURE': 'false', 'TESTTAP_API_URL': 'http://127.0.0.1:8103',
           'TESTTAP_API_MODE': '', 'GOOGLE_CLIENT_ID': '', 'GOOGLE_CLIENT_SECRET': '',
           'GOOGLE_REDIRECT_URI': ''}
    try:
        Base.metadata.create_all(engine)
        source = json.loads((ROOT/'contracts/examples/english-import.sample.json').read_text(encoding='utf-8'))
        source['questions'] = source['questions'][:1]
        source['source'].update(rights_status='approved', original_sha256='a'*64,
                                rights_evidence='Repository original synthetic fixture; QA only.')
        source['questions'][0]['explanation']['status'] = 'approved'
        source['review'].update(status='approved', reviewer='Synthetic QA fixture')
        for mode, seconds in [('normal', 300), ('expiry', 5)]:
            package = copy.deepcopy(source)
            eid = 'qa-e2e-' + uuid4().hex
            exam_ids.append(eid)
            package['exam'].update(id=eid, title=f'QA acceptance {mode}', duration_seconds=seconds,
                                   scoring_policy='single-choice-equal-10-v1')
            package['review']['reviewed_content_sha256'] = content_hash(package)
            publish(factory, package)
        for name, argv, cwd in [
            ('api', [sys.executable, '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1',
                     '--port', '8103', '--no-access-log'], ROOT),
            ('web', ['node', 'scripts/dev.mjs', '--preview'], ROOT/'frontend'),
        ]:
            log = (output/f'{name}.log').open('w', encoding='utf-8')
            files.append(log)
            processes.append(subprocess.Popen(argv, cwd=cwd, env=env, stdout=log, stderr=log))
        for endpoint in ('http://127.0.0.1:8103/api/exams', 'http://127.0.0.1:4173'):
            for _ in range(100):
                if any(p.poll() is not None for p in processes):
                    raise RuntimeError('QA server exited; inspect artifacts/acceptance logs locally.')
                try:
                    with urlopen(endpoint, timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.2)
            else:
                raise TimeoutError('QA service did not become ready')
        base = 'http://127.0.0.1:4173'
        browser_call('open', base)
        browser_call('set', 'viewport', '1440', '1000')
        wait("!!document.querySelector('article.exam-card')")
        browser_call('screenshot', str(output/'library-1440.png'))
        browser_call('set', 'viewport', '1280', '900')
        browser_call('screenshot', str(output/'library-1280.png'))
        browser_call('set', 'viewport', '1440', '1000')
        browser_call('open', base+'/exams/'+exam_ids[0])
        wait("Array.from(document.querySelectorAll('button')).some(b=>b.textContent.includes('Bắt đầu làm bài'))")
        click_text('Bắt đầu làm bài')
        wait("location.pathname.startsWith('/attempts/') && !!document.querySelector('input[type=radio]')")
        attempt_path = evaluate('location.pathname')
        assert evaluate("(async()=>{const t=await (await fetch('/api'+location.pathname)).text();return !t.includes('correctOption')&&!t.includes('explanation')})()")
        passed.append('guest-start-and-no-answer-leak')
        browser_call('check', 'input[type=radio][value=B]')
        wait("document.querySelector('input[value=B]').checked && document.body.innerText.includes('Các lựa chọn đã được lưu.')")
        browser_call('reload')
        wait("!!document.querySelector('input[value=B]:checked')")
        passed.append('save-and-reload')
        click_text('Nộp bài')
        wait("!!document.querySelector('dialog[open]')")
        click_text('Nộp bài ngay')
        wait("location.pathname.startsWith('/results/') && document.body.innerText.includes('Điểm:')")
        assert evaluate("document.body.innerText.includes('Điểm: 10 / 10')")
        assert evaluate(f"(async()=>{{const a=await(await fetch('/api{attempt_path}/submit',{{method:'POST'}})).json();const b=await(await fetch('/api{attempt_path}/result')).json();return JSON.stringify(a)===JSON.stringify(b)}})()")
        passed.append('submit-score-and-idempotency')
        browser_call('screenshot', str(output/'guest-results-1440.png'))
        browser_call('open', base+'/history')
        wait("location.pathname==='/login' && document.body.innerText.includes('Đăng ký / Đăng nhập')")
        passed.append('account-route-redirects-guest')
        browser_call('set', 'viewport', '390', '844')
        assert evaluate('document.documentElement.scrollWidth <= innerWidth')
        browser_call('screenshot', str(output/'login-390.png'))
        passed.append('mobile-login-no-horizontal-overflow')
        browser_call('open', base+'/exams/'+exam_ids[1])
        wait("Array.from(document.querySelectorAll('button')).some(b=>b.textContent.includes('Bắt đầu làm bài'))")
        click_text('Bắt đầu làm bài')
        wait("location.pathname.startsWith('/results/') && document.body.innerText.includes('Điểm:')")
        assert evaluate("document.body.innerText.includes('Điểm: 0 / 10')")
        passed.append('timer-expiry-opens-server-result')
        errors = browser_call('errors').get('errors', [])
        assert not errors, 'Browser JavaScript errors found'
        if args.lighthouse:
            # Lighthouse owns its own fresh Chrome process, separate from the user's login session.
            lighthouse = ROOT/'frontend/node_modules/lighthouse/cli/index.js'
            runs = []
            for index in range(3):
                dest = output/f'lighthouse-{index}.json'
                command(['node', lighthouse, base, '--quiet', '--preset=desktop', '--chrome-flags=--headless',
                         '--only-categories=performance,accessibility,best-practices,seo',
                         '--output=json', '--output-path='+str(dest)])
                report = json.loads(dest.read_text(encoding='utf-8'))
                if report.get('runtimeError'):
                    raise RuntimeError('Lighthouse reported a runtime error')
                runs.append({k: round(v['score']*100) for k,v in report['categories'].items()})
            (output/'lighthouse-summary.json').write_text(json.dumps(runs, indent=2), encoding='utf-8')
            passed.append('three-desktop-lighthouse-reports')
        summary = {'passed': passed, 'database': 'dedicated MySQL QA',
                   'google_real_login': 'not tested; no synthetic Google session',
                   'base_revision': command(['git', 'rev-parse', 'HEAD']).strip(),
                   'working_tree_dirty': bool(command(['git', 'status', '--porcelain']).strip())}
        (output/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps(summary, ensure_ascii=True))
    finally:
        try:
            browser_call('close')
        except Exception:
            pass
        for process in reversed(processes):
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        for handle in files:
            handle.close()
        with factory.begin() as session:
            versions = list(session.scalars(select(ExamVersion.id).where(ExamVersion.exam_id.in_(exam_ids))))
            session.execute(delete(Attempt).where(Attempt.version_id.in_(versions)))
            session.execute(delete(ExamVersion).where(ExamVersion.exam_id.in_(exam_ids)))
        engine.dispose()


if __name__ == '__main__':
    main()
