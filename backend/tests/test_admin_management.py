import os
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete, select

from app.core.auth import digest
from app.db.database import AdminAudit, Attempt, AuthSession, User, UserControl
import test_api


class AdminManagementTests(test_api.ApiTests):
    def setUp(self):
        super().setUp()
        self.admin_id, self.member_id = str(uuid4()), str(uuid4())
        self.admin_token, self.member_token = str(uuid4()), str(uuid4())
        self.env = patch.dict(os.environ, ADMIN_GOOGLE_EMAILS="admin-qa@gmail.com", APP_ORIGIN="http://127.0.0.1:5173")
        self.env.start()
        self.addCleanup(self.env.stop)
        with self.factory.begin() as session:
            session.add_all([User(id=self.admin_id, google_sub=self.admin_id, name="Admin QA", email="admin-qa@gmail.com"),
                             User(id=self.member_id, google_sub=self.member_id, name="Thành viên QA", email="member@example.test")])
            session.flush()
            session.add_all([AuthSession(token_hash=digest(self.admin_token), user_id=self.admin_id, expires_at=self.now + 600),
                             AuthSession(token_hash=digest(self.member_token), user_id=self.member_id, expires_at=self.now + 600)])
        self.client.cookies.set("testtap_auth", self.admin_token)

    def tearDown(self):
        with self.factory.begin() as session:
            session.execute(delete(AdminAudit).where(AdminAudit.actor_id == self.admin_id))
            session.execute(delete(Attempt).where(Attempt.version_id == self.version_id))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_([self.admin_id, self.member_id])))
            session.execute(delete(UserControl).where(UserControl.user_id.in_([self.admin_id, self.member_id])))
            session.execute(delete(User).where(User.id.in_([self.admin_id, self.member_id])))
        super().tearDown()

    def change(self, status="locked", expected="active", user_id=None, **kwargs):
        return self.client.patch(f"/api/admin/users/{user_id or self.member_id}/status", json={"status": status, "expectedStatus": expected, "reason": "Lý do tổng hợp để kiểm tra"}, headers={"Origin": "http://127.0.0.1:5173"}, **kwargs)

    def test_management_access_requires_admin(self):
        paths = ["/api/admin/users", f"/api/admin/users/{self.member_id}", "/api/admin/attempts", "/api/admin/attempts/missing", "/api/admin/audit"]
        for token, expected in [(self.member_token, 403), ("missing", 401)]:
            self.client.cookies.set("testtap_auth", token)
            for path in paths:
                self.assertEqual(self.client.get(path).status_code, expected)
            self.assertEqual(self.change().status_code, expected)

    def test_list_contract_filters_and_missing_dates(self):
        payload = self.client.get("/api/admin/users", params={"q": self.member_id}).json()
        self.assertEqual(payload["total"], 1)
        member = payload["items"][0]
        self.assertEqual(member["status"], "active")
        self.assertIsNone(member["joinedAt"])
        self.assertIsNone(member["averageScore"])
        self.assertEqual(self.client.get("/api/admin/users?limit=0").status_code, 422)
        self.assertEqual(self.client.get("/api/admin/users?sort=unsafe").status_code, 422)
        self.assertEqual(self.client.get("/api/admin/users?q=%25").json()["total"], 0)

    def test_lock_is_atomic_revokes_sessions_and_conflicts_on_repeat(self):
        self.assertEqual(self.change().status_code, 200)
        self.assertEqual(self.change().status_code, 409)
        with self.factory() as session:
            self.assertEqual(session.get(UserControl, self.member_id).status, "locked")
            self.assertIsNone(session.get(AuthSession, digest(self.member_token)))
        audit = self.client.get("/api/admin/audit").json()["items"]
        self.assertEqual(sum(e["target"]["id"] == self.member_id for e in audit), 1)
        self.assertEqual(self.change("active", "locked").status_code, 200)
        self.client.cookies.set("testtap_auth", self.member_token)
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])

    def test_cannot_lock_self_or_other_admin(self):
        self.assertEqual(self.change(user_id=self.admin_id).status_code, 403)
        with self.factory.begin() as session:
            session.get(User, self.member_id).email = "admin-qa@gmail.com"
        self.assertEqual(self.change().status_code, 403)

    def test_status_requires_origin_and_nonblank_reason(self):
        url = f"/api/admin/users/{self.member_id}/status"
        body = {"status": "locked", "expectedStatus": "active", "reason": " " * 20}
        self.assertEqual(self.client.patch(url, json=body, headers={"Origin": "http://127.0.0.1:5173"}).status_code, 422)
        body["reason"] = "Lý do tổng hợp hợp lệ"
        self.assertEqual(self.client.patch(url, json=body).status_code, 403)
        self.assertEqual(self.client.patch(url, json=body, headers={"Origin": "https://other.test"}).status_code, 403)

    def test_expired_and_zero_score_filters_match_details(self):
        self.client.cookies.set('testtap_auth', self.member_token)
        attempt_id = self.start()
        self.now += self.package['exam']['duration_seconds'] + 1
        self.client.post(f'/api/attempts/{attempt_id}/submit')
        self.client.cookies.set('testtap_auth', self.admin_token)
        detail = self.client.get(f'/api/admin/attempts/{attempt_id}').json()
        self.assertEqual(detail['attempt']['status'], 'expired')
        self.assertEqual(detail['attempt']['score'], 0)
        query = {'userId': self.member_id, 'status': 'expired', 'sort': 'score'}
        self.assertEqual(self.client.get('/api/admin/attempts', params=query).json()['total'], 1)
        query['status'] = 'submitted'
        self.assertEqual(self.client.get('/api/admin/attempts', params=query).json()['total'], 0)

    def test_concurrent_status_changes_mysql(self):
        if self.engine.dialect.name != 'mysql':
            self.skipTest('MySQL required for row-lock concurrency')
        from concurrent.futures import ThreadPoolExecutor
        from fastapi.testclient import TestClient
        def lock(_):
            with TestClient(self.app) as client:
                client.cookies.set('testtap_auth', self.admin_token)
                return client.patch(f'/api/admin/users/{self.member_id}/status', headers={'Origin': 'http://127.0.0.1:5173'},
                                    json={'status': 'locked', 'expectedStatus': 'active', 'reason': 'Concurrent synthetic lock QA'}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lock, range(2))), [200, 409])

    def test_account_results_and_no_early_answers_or_guest_access(self):
        self.client.cookies.set("testtap_auth", self.member_token)
        attempt_id = self.start()
        self.client.cookies.set("testtap_auth", self.admin_token)
        detail = self.client.get(f"/api/admin/attempts/{attempt_id}").json()
        self.assertIsNone(detail["result"])
        self.assertIsNone(detail["attempt"]["score"])
        self.assertNotIn("questions", detail["attempt"])
        self.client.cookies.set("testtap_auth", self.member_token)
        original = self.client.post(f"/api/attempts/{attempt_id}/submit").json()
        self.client.cookies.set("testtap_auth", self.admin_token)
        detail = self.client.get(f"/api/admin/attempts/{attempt_id}").json()
        self.assertEqual(detail["result"], original)
        payload = self.client.get("/api/admin/attempts", params={"userId": self.member_id}).json()
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["items"][0]["status"], "submitted")
        profile = self.client.get(f"/api/admin/users/{self.member_id}").json()
        self.assertEqual(profile["member"]["completedCount"], 1)
        self.client.cookies.delete("testtap_auth")
        guest_id = self.start()
        self.client.cookies.set("testtap_auth", self.admin_token)
        self.assertEqual(self.client.get(f"/api/admin/attempts/{guest_id}").status_code, 404)
