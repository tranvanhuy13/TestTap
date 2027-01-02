"""Built FE + real FastAPI/SQLAlchemy on isolated QA data, never production auth."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import socket
import time
from uuid import uuid4

import httpx
import uvicorn
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "backend/tests"), str(ROOT)]
from app.core.auth import digest
from app.db.database import AdminAudit, Attempt, AuthSession, ExamVersion, User, UserControl, database
from app.exams.importer import publish
from app.main import create_app
from app.db.migrations import migrate
from test_api import fixture


def main():
    output = ROOT / 'artifacts/admin-management'
    output.mkdir(parents=True, exist_ok=True)
    url = os.environ.get('TEST_DATABASE_URL', '').strip()
    if not url:
        raise RuntimeError('TEST_DATABASE_URL is required for integrated admin management acceptance.')
    engine, factory = database(url)
    migrate(engine)
    admin_id, member_id, admin_token, member_token = [str(uuid4()) for _ in range(4)]
    title = 'QA quản trị ' + member_id[:8]
    package = fixture()
    package['exam']['id'] = 'qa-admin-' + member_id
    from app.exams.importer import content_hash
    package['review']['reviewed_content_sha256'] = content_hash(package)
    version_id = publish(factory, package)
    with factory.begin() as session:
        session.add_all([User(id=admin_id, google_sub=admin_id, name='Admin API fixture', email='admin-api-qa@gmail.com'),
                         User(id=member_id, google_sub=member_id, name=title, email='member-api-qa@example.test')])
        session.flush()
        session.add_all([AuthSession(token_hash=digest(admin_token), user_id=admin_id, expires_at=time.time()+600),
                         AuthSession(token_hash=digest(member_token), user_id=member_id, expires_at=time.time()+600)])
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    os.environ['APP_ORIGIN'] = origin
    os.environ['ADMIN_GOOGLE_EMAILS'] = 'admin-api-qa@gmail.com'
    app = create_app(factory, secure_cookie=False)
    page = (ROOT / 'frontend/dist/index.html').read_text(encoding='utf-8').replace('<body>', '<body><p style="background:#fff5db;padding:10px;text-align:center">QA tích hợp FastAPI/DB thật, dữ liệu tổng hợp; không đăng nhập Google thật</p>')

    @app.get('/__qa/start')
    def qa_start():
        response = RedirectResponse('/admin/members')
        response.set_cookie('testtap_auth', admin_token, httponly=True, samesite='strict')
        return response

    @app.get('/admin/{path:path}')
    def spa(path: str):
        return HTMLResponse(page)

    app.mount('/assets', StaticFiles(directory=ROOT / 'frontend/dist/assets'), name='qa-assets')
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    session_name = 'admin-api-' + member_id[:8]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'

    def call(*args):
        result = subprocess.run(['node', str(browser), '--session', session_name, '--json', *args], capture_output=True, text=True, encoding='utf-8', timeout=60, env={**os.environ, 'NO_PROXY': '127.0.0.1,localhost'})
        if result.returncode:
            raise AssertionError(result.stderr or result.stdout)
        data = json.loads(result.stdout)
        if not data.get('success'):
            raise AssertionError(data)
        return data.get('data', {})

    checks = []
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        with httpx.Client(base_url=origin, cookies={'testtap_auth': member_token}, headers={'Origin': origin}) as learner:
            attempt_id = learner.post('/api/attempts', json={'examId': package['exam']['id']}).json()['id']
            q = package['questions'][0]
            learner.put(f'/api/attempts/{attempt_id}/answers', json={'questionId': q['id'], 'optionId': q['answer']}).raise_for_status()
            expected = learner.post(f'/api/attempts/{attempt_id}/submit').json()
            pending = learner.post('/api/attempts', json={'examId': package['exam']['id']}).json()['id']
            call('set', 'viewport', '1440', '1050')
            call('open', origin + '/__qa/start')
            call('wait', '.admin-search input')
            call('fill', '.admin-search input', member_id)
            call('click', '.admin-filters form button')
            call('wait', '--fn', f"document.querySelector('tbody')?.textContent.includes({json.dumps(title)})")
            call('screenshot', str(output / 'members-real-api.png'))
            checks.append('FE filtered members from the real API/database')
            call('click', 'tbody .admin-text-button')
            call('wait', '.admin-profile-heading')
            call('screenshot', str(output / 'profile-real-api.png'))
            checks.append('Profile contains persisted member statistics and attempts')
            call('click', '.admin-management button')
            call('fill', '.admin-reason textarea', 'Khóa tổng hợp để kiểm thử tích hợp quản trị')
            call('click', '.admin-dialog form button[type=submit]')
            call('wait', '--fn', "document.querySelector('.admin-profile-heading')?.textContent.includes('Đã khóa')")
            assert learner.get('/api/auth/me').json()['user'] is None
            checks.append('FE status mutation persisted and revoked the member session')
            call('press', 'Escape')
            call('click', '.admin-sidebar a[href="/admin/activity"]')
            call('wait', '.admin-audit-entry')
            call('screenshot', str(output / 'audit-real-api.png'))
            with httpx.Client(base_url=origin, cookies={'testtap_auth': admin_token}) as admin:
                audit = admin.get('/api/admin/audit').json()
                assert any(e['target']['id'] == member_id for e in audit['items'])
                assert admin.get(f'/api/admin/attempts/{attempt_id}').json()['result'] == expected
                active = admin.get(f'/api/admin/attempts/{pending}').json()
                assert active['result'] is None and active['attempt']['score'] is None
            checks.append('Audit persisted; submitted result unchanged; pending answers remain private')
            call('set', 'viewport', '390', '844')
            call('screenshot', str(output / 'audit-real-api-mobile.png'))
            assert call('eval', 'document.documentElement.scrollWidth <= innerWidth')['result']
            checks.append('Mobile 390 px fits without horizontal page overflow')
        (output / 'report.json').write_text(json.dumps({'database': engine.dialect.name, 'checks': checks, 'source': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()}, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'PASS: {len(checks)} integrated admin groups on {engine.dialect.name}; no synthetic API adapter')
    finally:
        try:
            call('close')
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            with factory.begin() as session:
                session.execute(delete(AdminAudit).where(AdminAudit.actor_id == admin_id))
                session.execute(delete(Attempt).where(Attempt.version_id == version_id))
                session.execute(delete(AuthSession).where(AuthSession.user_id.in_([admin_id, member_id])))
                session.execute(delete(UserControl).where(UserControl.user_id.in_([admin_id, member_id])))
                session.execute(delete(User).where(User.id.in_([admin_id, member_id])))
                session.execute(delete(ExamVersion).where(ExamVersion.id == version_id))
            engine.dispose()


if __name__ == '__main__':
    main()
