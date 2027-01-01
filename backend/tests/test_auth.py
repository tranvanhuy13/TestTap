import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.core.auth import digest, verify_google
from app.db.database import Attempt, AuthSession, OAuthTransaction, User, UserControl
from app.db.migrations import migrate
import test_api


class AuthTests(test_api.ApiTests):
    def setUp(self):
        super().setUp()
        self.subject = str(uuid4())
        self.states = []
        self.env = patch.dict(os.environ, GOOGLE_CLIENT_ID="test-client", GOOGLE_CLIENT_SECRET="synthetic",
                              GOOGLE_REDIRECT_URI="http://127.0.0.1:5173/api/auth/google/callback")
        self.env.start()
        self.addCleanup(self.env.stop)

    def tearDown(self):
        with self.factory.begin() as session:
            session.execute(delete(Attempt).where(Attempt.version_id == self.version_id))
            users = list(session.scalars(select(User.id).where(User.google_sub.in_(
                [self.subject, self.subject + "-other"]))))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_(users)))
            session.execute(delete(User).where(User.id.in_(users)))
            session.execute(delete(OAuthTransaction).where(OAuthTransaction.state_hash.in_(self.states)))
        super().tearDown()

    def flow(self, client=None, return_to="/history"):
        client = client or self.client
        response = client.get("/api/auth/google/start", params={"returnTo": return_to}, follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        params = parse_qs(urlparse(response.headers["location"]).query)
        self.states.append(digest(params["state"][0]))
        self.assertEqual(params["code_challenge_method"], ["S256"])
        return params

    def login(self, client=None, subject=None, email="synthetic@example.test"):
        client = client or self.client
        params = self.flow(client)
        with patch("app.core.auth.verify_google", return_value={"sub": subject or self.subject,
                   "email": email, "name": "Test learner"}):
            response = client.get("/api/auth/google/callback", params={
                "state": params["state"][0], "code": "synthetic"}, follow_redirects=False)
        self.assertEqual(response.headers["location"], "/history")
        return response

    def test_admin_role_uses_exact_verified_gmail_and_refreshes_identity(self):
        with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS=' Admin@gmail.com , '):
            self.login(email='admin@gmail.com')
            first = self.client.get('/api/auth/me').json()['user']
            self.assertEqual(first['role'], 'admin')
            self.login(email='admin+alias@gmail.com')
            second = self.client.get('/api/auth/me').json()['user']
            self.assertEqual(first['id'], second['id'])
            self.assertEqual(second['role'], 'user')
            self.assertEqual(self.client.get('/api/admin/crawl/jobs').status_code, 403)
        with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS=''):
            self.assertEqual(self.client.get('/api/auth/me').json()['user']['role'], 'user')

    def test_admin_return_destination_is_allowlisted(self):
        params = self.flow(return_to='/admin/crawl')
        with self.factory() as session:
            tx = session.get(OAuthTransaction, digest(params['state'][0]))
            self.assertEqual(tx.return_to, '/admin/crawl')

    def test_locked_account_cannot_use_session_or_create_new_google_session(self):
        self.login()
        with self.factory.begin() as session:
            user = session.scalar(select(User).where(User.google_sub == self.subject))
            session.get(UserControl, user.id).status = 'locked'
            user_id = user.id
        self.assertIsNone(self.client.get('/api/auth/me').json()['user'])
        params = self.flow()
        with patch('app.core.auth.verify_google', return_value={'sub': self.subject, 'email': 'synthetic@example.test', 'name': 'Test learner'}):
            response = self.client.get('/api/auth/google/callback', params={'state': params['state'][0], 'code': 'synthetic'}, follow_redirects=False)
        self.assertIn('auth=failed', response.headers['location'])
        with self.factory() as session:
            self.assertEqual(len(session.scalars(select(AuthSession).where(AuthSession.user_id == user_id)).all()), 1)

    def test_account_history_and_guest_not_claimed(self):
        guest_id = self.start()
        self.client.post(f"/api/attempts/{guest_id}/submit")
        self.assertEqual(self.client.get("/api/me/attempts").status_code, 401)
        self.assertEqual(self.client.get("/api/me/statistics").status_code, 401)
        response = self.login()
        self.assertIn("httponly", response.headers.get_list("set-cookie")[-1].lower())
        self.assertEqual(self.client.get("/api/me/attempts").json()["total"], 0)
        aid = self.start()
        self.assertTrue(self.client.get(f"/api/attempts/{aid}").json()["accountOwned"])
        self.client.post(f"/api/attempts/{aid}/submit")
        self.assertEqual(self.client.get("/api/me/attempts").json()["total"], 1)
        self.assertEqual(self.client.get("/api/me/statistics").json()["submittedCount"], 1)
        stats = self.client.get("/api/me/statistics").json()
        self.assertEqual(stats["recentAttempts"][0]["id"], aid)
        self.assertEqual(stats["bySubject"][0]["submittedCount"], 1)
        with TestClient(self.app) as other:
            self.login(other, self.subject + "-other")
            for method, suffix in [("GET", ""), ("GET", "/result"), ("POST", "/submit")]:
                self.assertEqual(other.request(method, f"/api/attempts/{aid}{suffix}").status_code, 404)
            self.assertEqual(other.put(f"/api/attempts/{aid}/answers", json={
                "questionId": "q1", "optionId": "B"}).status_code, 404)
            self.assertEqual(other.get("/api/me/attempts").json()["total"], 0)
            self.assertEqual(other.get("/api/me/statistics").json()["recentAttempts"], [])
        with TestClient(self.app) as guest:
            guest.cookies.set("testtap_session", self.client.cookies.get("testtap_session"))
            self.assertEqual(guest.get(f"/api/attempts/{aid}").status_code, 404)
            self.assertEqual(guest.get(f"/api/attempts/{guest_id}/result").status_code, 200)

    def test_report_filters_boundaries_and_pagination(self):
        from datetime import datetime, timezone
        import copy
        self.now = datetime(2026, 12, 18, 5, tzinfo=timezone.utc).timestamp()
        self.login()
        aid = self.start()
        self.client.post(f"/api/attempts/{aid}/submit")
        with self.factory.begin() as session:
            original = session.get(Attempt, aid)
            owner = original.user_id
            for index, submitted in enumerate([
                "2026-12-11T16:59:59Z",  # 23:59:59 on Dec 11, outside 7 days
                "2026-12-11T17:00:00.100000Z",  # midnight Dec 12, included
                "2026-11-18T17:00:00Z",  # midnight Nov 19, included in 30 days
            ]):
                result = copy.deepcopy(original.result)
                result.update(id=str(uuid4()), submittedAt=submitted, score=index * 5,
                              correct=0, incorrect=1, unanswered=0)
                result["exam"]["title"] = "Report 100%_fixture"
                result["exam"]["subject"] = "math"
                session.add(Attempt(id=result["id"], owner_hash=original.owner_hash, user_id=owner,
                                    version_id=self.version_id, started_at=self.now - 100,
                                    ends_at=self.now + 100, answers={}, result=result))
        stats = self.client.get("/api/me/statistics?period=7d").json()
        self.assertEqual(stats["submittedCount"], 2)
        self.assertEqual(stats["incorrectCount"], 1)
        self.assertEqual(stats["unansweredCount"], 1)
        self.assertEqual(stats["availableSubjects"], ["english", "math"])
        history = self.client.get("/api/me/attempts?period=7d&subject=math&search=100%25_&limit=1").json()
        self.assertEqual(history["total"], 1)
        self.assertEqual(history["items"][0]["submittedAt"], "2026-12-11T17:00:00.100000Z")
        self.assertEqual(self.client.get("/api/me/attempts?search=100X").json()["total"], 0)
        self.assertEqual(self.client.get("/api/me/statistics?period=30d").json()["submittedCount"], 4)
        empty = self.client.get("/api/me/statistics?subject=unknown").json()
        self.assertEqual(empty["submittedCount"], 0)
        self.assertIsNone(empty["averageScore"])
        self.assertEqual(empty["recentAttempts"], [])
        for endpoint in ["/api/me/statistics?period=bad", "/api/me/attempts?period=bad",
                         "/api/me/attempts?search=" + "a" * 201]:
            self.assertEqual(self.client.get(endpoint).status_code, 422)
        full = self.client.get("/api/me/attempts?limit=1&offset=1").json()
        self.assertEqual(full["total"], 4)
        self.assertEqual(len(full["items"]), 1)
        self.assertNotEqual(full["items"][0]["id"], aid)

    def test_report_expiry_repeat_submission_and_zero_score(self):
        from app.exams.service import expire_attempts
        self.login()
        pending = self.start()
        self.assertEqual(self.client.get("/api/me/statistics").json()["submittedCount"], 0)
        self.now += 301
        expire_attempts(self.factory, self.now)
        first = self.client.get("/api/me/statistics").json()
        self.assertEqual(first["submittedCount"], 1)
        self.assertEqual(first["averageScore"], 0)
        self.assertEqual(first["unansweredCount"], 1)
        self.client.post(f"/api/attempts/{pending}/submit")
        self.assertEqual(self.client.get("/api/me/statistics").json(), first)
        self.client.post(f"/api/attempts/{self.start()}/submit")
        self.assertEqual(self.client.get("/api/me/statistics").json()["submittedCount"], 2)

    def test_callback_failure_logs_only_safe_categories(self):
        import httpx
        params = self.flow()
        request = httpx.Request("POST", "https://oauth2.googleapis.com/token?code=PRIVATE_CODE")
        response = httpx.Response(400, request=request, json={
            "error": "invalid_grant", "error_description": "PRIVATE_DETAILS"})
        failure = httpx.HTTPStatusError("PRIVATE_EXCEPTION", request=request, response=response)
        with patch("app.core.auth.verify_google", side_effect=failure), self.assertLogs(
                "uvicorn.error.testtap.auth", level="WARNING") as logs:
            result = self.client.get("/api/auth/google/callback", params={
                "state": params["state"][0], "code": "PRIVATE_CODE"}, follow_redirects=False)
        self.assertEqual(result.headers["location"], "/?auth=failed")
        output = "\n".join(logs.output)
        self.assertIn("token_exchange_rejected", output)
        self.assertIn("invalid_grant", output)
        self.assertNotIn("PRIVATE", output)
        self.assertNotIn(params["state"][0], output)
        params = self.flow()
        with patch("app.core.auth.verify_google", side_effect=jwt.ImmatureSignatureError("PRIVATE_CLAIMS")), self.assertLogs(
                "uvicorn.error.testtap.auth", level="WARNING") as logs:
            self.client.get("/api/auth/google/callback", params={
                "state": params["state"][0], "code": "PRIVATE_CODE"}, follow_redirects=False)
        output = "\n".join(logs.output)
        self.assertIn("ImmatureSignatureError", output)
        self.assertNotIn("PRIVATE", output)

    def test_logout_expiry_and_csrf(self):
        self.login()
        token = self.client.cookies.get("testtap_auth")
        aid = self.start()
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 403)
        self.assertEqual(self.client.post("/api/auth/logout", headers={"Origin": "https://evil.test"}).status_code, 403)
        self.assertEqual(self.client.post("/api/auth/logout", headers={
            "Origin": "http://127.0.0.1:5173"}).status_code, 200)
        self.client.cookies.set("testtap_auth", token)
        self.assertIsNone(self.client.get("/api/auth/me").json()["user"])
        self.assertEqual(self.client.get(f"/api/attempts/{aid}").status_code, 404)
        self.assertEqual(self.client.post("/api/attempts", json={
            "examId": self.package["exam"]["id"]}).status_code, 401)
        self.client.cookies.clear()
        self.login()
        self.now += 7 * 86400
        self.assertEqual(self.client.get("/api/me/attempts").status_code, 401)

    def test_state_browser_binding_replay_cancel_and_expiry(self):
        params = self.flow(return_to="//evil.test")
        query = {"state": params["state"][0], "code": "synthetic"}
        with TestClient(self.app) as other, patch("app.core.auth.verify_google") as verify:
            self.assertEqual(other.get("/api/auth/google/callback", params=query,
                follow_redirects=False).headers["location"], "/?auth=failed")
            verify.assert_not_called()
        with self.factory() as session:
            self.assertEqual(session.get(OAuthTransaction, digest(query["state"])).return_to, "/")
        with patch("app.core.auth.verify_google", side_effect=ValueError("invalid")) as verify:
            for _ in range(2):
                self.client.get("/api/auth/google/callback", params=query, follow_redirects=False)
            self.assertEqual(verify.call_count, 1)
        params = self.flow()
        with patch("app.core.auth.verify_google") as verify:
            self.client.get("/api/auth/google/callback", params={
                "state": params["state"][0], "error": "access_denied"}, follow_redirects=False)
            verify.assert_not_called()
        params = self.flow()
        self.now += 601
        with patch("app.core.auth.verify_google") as verify:
            self.client.get("/api/auth/google/callback", params={
                "state": params["state"][0], "code": "x"}, follow_redirects=False)
            verify.assert_not_called()

    def test_repeat_identity_and_rotation(self):
        self.login()
        first = self.client.get("/api/auth/me").json()
        old = self.client.cookies.get("testtap_auth")
        self.login()
        self.assertEqual(first, self.client.get("/api/auth/me").json())
        with self.factory() as session:
            self.assertIsNone(session.get(AuthSession, digest(old)))
        self.assertEqual(self.client.get("/api/me/attempts?limit=101").status_code, 422)

    def test_json_start_and_missing_configuration(self):
        response = self.client.get("/api/auth/google/start?redirect=false")
        self.assertEqual(response.status_code, 200)
        self.states.append(digest(parse_qs(urlparse(response.json()["url"]).query)["state"][0]))
        self.assertTrue(response.json()["url"].startswith("https://accounts.google.com/"))
        with patch.dict(os.environ, GOOGLE_CLIENT_ID=""):
            self.assertEqual(self.client.get("/api/auth/google/start?redirect=false").status_code, 503)

    @unittest.skipUnless(os.environ.get("TEST_DATABASE_URL", "").startswith("mysql"), "Cần MySQL để kiểm tra đăng nhập đồng thời")
    def test_concurrent_first_login_mysql(self):
        from concurrent.futures import ThreadPoolExecutor
        clients = [TestClient(self.app) for _ in range(2)]
        try:
            flows = [self.flow(client) for client in clients]
            def callback(index):
                return clients[index].get("/api/auth/google/callback", params={
                    "state": flows[index]["state"][0], "code": "synthetic"}, follow_redirects=False)
            with patch("app.core.auth.verify_google", return_value={"sub": self.subject,
                       "email": "test@example.test", "name": "Test"}), ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(callback, range(2)))
            self.assertTrue(all(response.headers["location"] == "/history" for response in responses))
            self.assertEqual(clients[0].get("/api/auth/me").json(), clients[1].get("/api/auth/me").json())
        finally:
            for client in clients:
                client.close()


class TokenTests(unittest.TestCase):
    def test_signed_tokens_and_invalid_claims(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = int(time.time())
        claims = {"sub": "123", "aud": "client", "iss": "https://accounts.google.com", "exp": now+600,
                  "iat": now, "nonce": "expected", "email_verified": True, "email": "test@example.test"}
        with patch.dict(os.environ, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="test",
                        GOOGLE_REDIRECT_URI="http://localhost/callback"), patch("app.core.auth.httpx.Client") as http, \
                patch("app.core.auth.KEYS.get_signing_key_from_jwt") as jwks:
            jwks.return_value.key = key.public_key()
            response = http.return_value.__enter__.return_value.post.return_value
            def verify(payload, signing_key=key):
                response.json.return_value = {"id_token": jwt.encode(payload, signing_key, algorithm="RS256")}
                return verify_google("test-code", "expected", "verifier")
            self.assertEqual(verify(claims)["sub"], "123")
            for field, value in [("aud", "evil"), ("iss", "evil"), ("exp", now-1), ("iat", now+120),
                                 ("nonce", "wrong"), ("email_verified", False), ("azp", "evil")]:
                with self.subTest(field=field), self.assertRaises((jwt.PyJWTError, ValueError)):
                    verify({**claims, field: value})
            with self.assertRaises(jwt.PyJWTError):
                verify(claims, rsa.generate_private_key(public_exponent=65537, key_size=2048))

    def test_upgrade_preserves_guest_rows(self):
        from app.db.database import database
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            engine, _ = database(f"sqlite:///{temp}/upgrade.sqlite")
            try:
                with engine.begin() as connection:
                    connection.execute(text("CREATE TABLE attempts (id VARCHAR(36) PRIMARY KEY, owner_hash VARCHAR(64), version_id VARCHAR(36), started_at DOUBLE, ends_at DOUBLE)"))
                    connection.execute(text("INSERT INTO attempts (id, owner_hash) VALUES ('old', 'guest-hash')"))
                migrate(engine)
                migrate(engine)
                with engine.connect() as connection:
                    self.assertEqual(connection.execute(text("SELECT owner_hash, user_id FROM attempts")).one(),
                                     ("guest-hash", None))
            finally:
                engine.dispose()
