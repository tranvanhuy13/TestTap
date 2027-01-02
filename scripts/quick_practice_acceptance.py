"""Guest quick-practice browser acceptance on real FastAPI and an isolated QA database."""
import copy
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

import httpx
import uvicorn
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'backend/tests'), str(ROOT)]
from app.db.database import Attempt, ExamVersion, database
from app.exams.importer import content_hash, publish
from app.main import create_app
from app.db.migrations import migrate
from test_api import fixture


def main():
    output = ROOT / 'artifacts/quick-practice'
    output.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.TemporaryDirectory(prefix='testtap-quick-qa-')
    url = os.environ.get('TEST_DATABASE_URL', '').strip()
    if not url:
        raise ValueError('TEST_DATABASE_URL is required and must name a dedicated PostgreSQL or MySQL test/qa database.')
    config = make_url(url)
    if config.drivername not in {'mysql+pymysql', 'postgresql', 'postgresql+psycopg', 'postgres'} or not re.search(r'(^|_)(test|qa)(_|$)', config.database or ''):
        raise ValueError('TEST_DATABASE_URL must name a dedicated PostgreSQL or MySQL test/qa database.')
    engine, factory = database(url)
    migrate(engine)
    exam_id = 'qa-quick-' + uuid4().hex
    package = fixture()
    package['exam'].update(id=exam_id, title='Luyện nhanh · Đề Tiếng Anh tổng hợp QA', duration_seconds=3000,
                           practice={'shuffle_questions': True, 'shuffle_options': True})
    template = copy.deepcopy(package['questions'][0])
    package['passages'] = []
    package['questions'] = []
    for index in range(40):
        question = copy.deepcopy(template)
        question.update(id=f'q{index + 1}', passage_id=None,
                        stem=f'Choose the matching number for item {index + 1}.')
        for option_index, option in enumerate(question['options']):
            option['text'] = f'Number {index + option_index + 1}'
        question['answer'] = question['options'][index % len(question['options'])]['id']
        question.pop('accepted_answers', None)
        question['explanation'].update(status='approved', why_correct='Đối chiếu số trong câu hỏi theo đáp án đã duyệt.',
                                       alternatives={}, evidence='Câu tổng hợp tự biên soạn để kiểm thử lựa chọn và chấm điểm.')
        package['questions'].append(question)
    package['review']['reviewed_content_sha256'] = content_hash(package)
    publish(factory, package)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    old_origin = os.environ.get('APP_ORIGIN')
    os.environ['APP_ORIGIN'] = origin
    app = create_app(factory, secure_cookie=False)
    page = (ROOT / 'frontend/dist/index.html').read_text(encoding='utf-8')
    app.mount('/assets', StaticFiles(directory=ROOT / 'frontend/dist/assets'), name='quick-qa-assets')

    @app.get('/{path:path}')
    def spa(path: str):
        return HTMLResponse(page)

    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    session_name = 'quick-qa-' + uuid4().hex[:10]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'
    passed = []

    def call(*args):
        result = subprocess.run(['node', str(browser), '--session', session_name, '--json', *map(str, args)],
                                capture_output=True, text=True, encoding='utf-8', timeout=60,
                                env={**os.environ, 'NO_PROXY': '127.0.0.1,localhost'})
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        value = json.loads(result.stdout)
        if not value.get('success'):
            raise AssertionError(value.get('error'))
        return value.get('data', {})

    def evaluate(expression):
        return call('eval', expression)['result']

    def wait(expression):
        call('wait', '--fn', expression)

    def button(label):
        snapshot = call('snapshot', '-i')['snapshot']
        match = re.search(rf'- button "{re.escape(label)}".*?\[ref=(e\d+)\]', snapshot)
        if not match:
            raise AssertionError(f'Button not present: {label}')
        call('click', '@' + match.group(1))

    try:
        for _ in range(100):
            try:
                if httpx.get(origin + '/api/health/live', timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.1)
        else:
            raise TimeoutError('FastAPI QA did not start.')
        call('open', origin + '/exams/' + exam_id)
        wait("!!document.querySelector('input[name=practice-duration][value=full]')")
        for width, height in [(1440, 1000), (1280, 900), (390, 844)]:
            call('set', 'viewport', width, height)
            call('check', 'input[name=practice-duration][value="20"]')
            wait("document.querySelector('.practice-preview').textContent.includes('16/40')")
            assert evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Overflow at {width}'
            call('screenshot', output / f'configuration-{width}.png', '--full')
        passed.append('configuration-three-viewports-no-overflow')
        call('set', 'viewport', 1440, 1000)
        evaluate("document.querySelector('input[name=practice-duration][value=full]').focus()")
        call('press', 'ArrowRight')
        assert evaluate("document.activeElement.matches('input[name=practice-duration][value=\"10\"]') && document.activeElement.checked")
        passed.append('native-radio-arrow-key-selection')
        for minutes, count in [(10, 8), (15, 12), (20, 16), (30, 24)]:
            call('check', f'input[name=practice-duration][value="{minutes}"]')
            wait(f"document.querySelector('.practice-preview').textContent.includes('{count}/40')")
            created = evaluate(f"(async()=>{{const r=await fetch('/api/attempts',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({json.dumps({'examId': exam_id, 'mode': 'quick', 'durationMinutes': minutes, 'expectedVersion': 1})})}});return {{status:r.status,body:await r.json()}}}})()")
            assert created['status'] == 201 and len(created['body']['questions']) == count
            assert created['body']['practice']['durationSeconds'] == minutes * 60
        passed.append('all-proportional-presets-preview')
        call('check', 'input[name=practice-duration][value="10"]')
        button('Bắt đầu luyện nhanh')
        wait("location.pathname.startsWith('/attempts/') && !!document.querySelector('.answer-options input')")
        path = evaluate('location.pathname')
        attempt = evaluate("(async()=>await(await fetch('/api'+location.pathname)).json())()")
        assert len(attempt['questions']) == 8
        assert attempt['practice']['mode'] == 'quick' and attempt['practice']['durationSeconds'] == 600
        assert 'correctOption' not in json.dumps(attempt) and 'explanation' not in json.dumps(attempt)
        assert len({q['id'] for q in attempt['questions']}) == 8
        assert evaluate("document.querySelector('.completion-label').textContent.includes('0/8')")
        assert evaluate("[...document.querySelectorAll('.option-letter')].map(e=>e.textContent).join('')==='ABCD'")
        passed.append('guest-start-subset-timer-and-private-answer-key')
        # Save using the visible UI, then verify both answers and permutations survive reload.
        first = attempt['questions'][0]
        correct = next(q['answer'] for q in package['questions'] if q['id'] == first['id'])
        call('check', f'.answer-options input[value="{correct}"]')
        wait("document.body.innerText.includes('Các lựa chọn đã được lưu.')")
        call('reload')
        wait("!!document.querySelector('.answer-options input:checked')")
        restored = evaluate("(async()=>await(await fetch('/api'+location.pathname)).json())()")
        assert restored['questions'] == attempt['questions']
        assert restored['answers'][first['id']] == correct
        assert restored['startedAt'] == attempt['startedAt'] and restored['endsAt'] == attempt['endsAt']
        call('screenshot', output / 'attempt-1440.png', '--full')
        passed.append('visible-save-and-reload-stable-permutations-deadline')
        # Exercise the same real endpoints for remaining selected questions; keys stay in QA harness.
        answers = {q['id']: q['answer'] for q in package['questions']}
        for question in attempt['questions'][1:]:
            response = evaluate(f"(async()=>{{const r=await fetch('/api{path}/answers',{{method:'PUT',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({json.dumps({'questionId': question['id'], 'optionId': answers[question['id']]})})}});return r.status}})()")
            assert response == 200
        call('reload')
        wait("document.querySelector('.completion-label')?.textContent.includes('8/8')")
        button('Nộp bài')
        wait("!!document.querySelector('dialog[open]')")
        button('Nộp bài ngay')
        wait("location.pathname.startsWith('/results/') && document.body.innerText.includes('Điểm:')")
        result = evaluate(f"(async()=>await(await fetch('/api{path}/result')).json())()")
        assert result['score'] == 10 and result['correct'] == 8 and result['unanswered'] == 0
        assert [q['options'] for q in result['questions']] == [q['options'] for q in attempt['questions']]
        again = evaluate(f"(async()=>await(await fetch('/api{path}/submit',{{method:'POST'}})).json())()")
        assert again == result
        call('screenshot', output / 'result-1440.png', '--full')
        passed.append('shuffled-answer-grading-review-and-idempotent-submit')
        errors = call('errors').get('errors', [])
        assert not errors, 'Browser JavaScript errors found.'
        summary = {'passed': passed, 'database': f'dedicated {engine.dialect.name} QA',
                   'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                   'working_tree_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip()),
                   'fixture': '40 original synthetic independent questions; 50 minutes; guest only',
                   'google_real_login': 'not tested'}
        (output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(summary, ensure_ascii=True))
    finally:
        try:
            call('close')
        except Exception:
            pass
        server.should_exit = True
        thread.join(timeout=10)
        with factory.begin() as session:
            versions = list(session.scalars(select(ExamVersion.id).where(ExamVersion.exam_id == exam_id)))
            session.execute(delete(Attempt).where(Attempt.version_id.in_(versions)))
            session.execute(delete(ExamVersion).where(ExamVersion.exam_id == exam_id))
        engine.dispose()
        temporary.cleanup()
        if old_origin is None:
            os.environ.pop('APP_ORIGIN', None)
        else:
            os.environ['APP_ORIGIN'] = old_origin


if __name__ == '__main__':
    main()
