"""Tests for retry-wrong attempts and the account Wrong-Question Notebook."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.auth import digest
from app.core.operations import RequestLimiter
from app.db.database import Attempt, AuthSession, Base, ExamVersion, User, WithdrawnExam, database
from app.exams.catalog import withdraw_exam
from app.exams.importer import content_hash, publish
from app.exams.wrong_questions import (
    build_retry_configuration,
    extract_wrong_question_ids,
    retry_duration_seconds,
)
from app.main import create_app


FORBIDDEN_SECRET_KEYS = {
    "answer",
    "correctOption",
    "correctOptions",
    "accepted_answers",
    "explanation",
    "alternatives",
    "evidence",
}


def find_forbidden_keys(payload, path=""):
    found = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            full = f"{path}.{key}" if path else key
            if key in FORBIDDEN_SECRET_KEYS:
                found.append(full)
            found.extend(find_forbidden_keys(value, full))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            found.extend(find_forbidden_keys(item, f"{path}[{idx}]"))
    return found


def make_exam_package(
    exam_id=None,
    *,
    subject="english",
    category="reading",
    title="Đề ôn luyện tổng hợp",
    count=10,
    duration_seconds=1200,
    with_passages=False,
    question_prefix="q",
    version=1,
):
    base = json.loads(
        (Path(__file__).resolve().parents[2] / "contracts/examples/english-import.sample.json")
        .read_text(encoding="utf-8")
    )
    template = base["questions"][0]
    base["questions"] = []
    base["passages"] = []
    if with_passages:
        base["passages"] = [
            {"id": "p1", "text": "Đoạn văn số 1 cho nhóm câu đầu.", "source_pages": [1]},
            {"id": "p2", "text": "Đoạn văn số 2 cho nhóm câu sau.", "source_pages": [1]},
        ]
    for index in range(count):
        q = copy.deepcopy(template)
        passage_id = ("p1" if index < count // 2 else "p2") if with_passages else None
        q.update(
            id=f"{question_prefix}{index + 1}",
            passage_id=passage_id,
            stem=f"Câu hỏi mẫu {index + 1} của {title}",
            answer="A",
        )
        q["explanation"].update(
            status="approved",
            why_correct="Giải thích mẫu nội bộ không được lộ trước khi nộp.",
            alternatives={
                opt["id"]: f"Phương án {opt['id']} chưa phù hợp."
                for opt in q["options"]
                if opt["id"] != "A"
            },
        )
        base["questions"].append(q)
    base["exam"].update(
        id=exam_id or f"wrong-nb-{uuid4()}",
        title=title,
        subject=subject,
        category=category,
        version=version,
        duration_seconds=duration_seconds,
        scoring_policy="single-choice-equal-10-v1",
        practice={"shuffle_questions": True, "shuffle_options": True},
    )
    base["source"].update(rights_status="approved", original_sha256="b" * 64)
    base["review"].update(status="approved", reviewer="Synthetic reviewer")
    base["review"]["reviewed_content_sha256"] = content_hash(base)
    return base


class WrongQuestionsUnitTests(unittest.TestCase):
    def test_retry_duration_proportional_rounded_and_bounded(self):
        # 40 questions, 3000s (50m) -> 1 wrong = 75s -> min 120s (2m)
        self.assertEqual(retry_duration_seconds(3000, 1, 40), 120)
        # 40 questions, 3000s -> 4 wrong = 300s (5m)
        self.assertEqual(retry_duration_seconds(3000, 4, 40), 300)
        # 40 questions, 3000s -> 40 wrong = 3000s (capped at original)
        self.assertEqual(retry_duration_seconds(3000, 40, 40), 3000)
        # Short exam < 120s does not exceed original duration
        self.assertEqual(retry_duration_seconds(90, 1, 2), 90)
        # Rounded to clean multiple of 60s
        self.assertEqual(retry_duration_seconds(1200, 3, 10) % 60, 0)
        self.assertEqual(retry_duration_seconds(1200, 3, 10), 360)

    def test_extract_wrong_question_ids_includes_wrong_and_unanswered(self):
        result = {
            "questions": [
                {"id": "q1", "isCorrect": True, "chosenOption": "A"},
                {"id": "q2", "isCorrect": False, "chosenOption": "B"},
                {"id": "q3", "isCorrect": False, "chosenOption": None},
                {"id": "q2", "isCorrect": False, "chosenOption": "C"},
            ]
        }
        self.assertEqual(extract_wrong_question_ids(result), ["q2", "q3"])

    def test_build_retry_configuration_shape(self):
        pkg = make_exam_package(count=10, duration_seconds=1200)
        version = ExamVersion(id="v1", exam_id=pkg["exam"]["id"], version=1, subject="english", content=pkg)
        cfg = build_retry_configuration(version, ["q2", "q5", "q9"], source_attempt_id="att-1")
        self.assertEqual(cfg["algorithm"], "retry-wrong-v1")
        self.assertEqual(cfg["mode"], "retry_wrong")
        self.assertEqual(cfg["sourceAttemptId"], "att-1")
        self.assertEqual(cfg["durationSeconds"], 360)
        self.assertEqual(cfg["originalQuestionCount"], 10)
        self.assertEqual(cfg["questionIds"], ["q2", "q5", "q9"])
        self.assertFalse(cfg["shuffleQuestions"])
        self.assertFalse(cfg["shuffleOptions"])
        self.assertEqual(set(cfg["optionIds"].keys()), {"q2", "q5", "q9"})
        self.assertEqual(cfg["optionIds"]["q2"], [o["id"] for o in pkg["questions"][1]["options"]])


class WrongQuestionsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(
            os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{self.temp.name}/wrong.sqlite"
        )
        Base.metadata.create_all(self.engine)
        self.now = 1_700_000_000.0
        self.limiter = RequestLimiter(limits={"attempts": 50, "oauth": 10, "admin": 60, "feedback": 20})
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False, limiter=self.limiter)
        self.created_exam_ids = []
        self.created_user_ids = []

    def tearDown(self):
        with self.factory.begin() as session:
            if self.created_exam_ids:
                version_ids = list(
                    session.scalars(
                        ExamVersion.__table__.select().with_only_columns(ExamVersion.id).where(
                            ExamVersion.exam_id.in_(self.created_exam_ids)
                        )
                    )
                )
                if version_ids:
                    session.execute(delete(Attempt).where(Attempt.version_id.in_(version_ids)))
                session.execute(delete(WithdrawnExam).where(WithdrawnExam.exam_id.in_(self.created_exam_ids)))
                session.execute(delete(ExamVersion).where(ExamVersion.exam_id.in_(self.created_exam_ids)))
            if self.created_user_ids:
                session.execute(delete(AuthSession).where(AuthSession.user_id.in_(self.created_user_ids)))
                session.execute(delete(User).where(User.id.in_(self.created_user_ids)))
        self.engine.dispose()
        self.temp.cleanup()

    def publish_exam(self, **kwargs):
        pkg = make_exam_package(**kwargs)
        version_id = publish(self.factory, pkg)
        if pkg["exam"]["id"] not in self.created_exam_ids:
            self.created_exam_ids.append(pkg["exam"]["id"])
        return pkg, version_id

    def create_user_client(self, label="user"):
        user_id = str(uuid4())
        token = f"tok-{uuid4().hex}"
        with self.factory.begin() as session:
            session.add(
                User(
                    id=user_id,
                    google_sub=f"sub-{user_id}",
                    name=f"Learner {label}",
                    email=f"{label}-{user_id[:6]}@example.test",
                )
            )
            session.flush()
            session.add(AuthSession(token_hash=digest(token), user_id=user_id, expires_at=self.now + 86400))
        self.created_user_ids.append(user_id)
        client = TestClient(self.app)
        client.cookies.set("testtap_auth", token)
        self.addCleanup(client.close)
        return client, user_id, token

    def new_guest_client(self):
        client = TestClient(self.app)
        self.addCleanup(client.close)
        return client

    def start_and_submit(self, client, exam_id, answers_map):
        start = client.post("/api/attempts", json={"examId": exam_id})
        self.assertEqual(start.status_code, 201, start.text)
        attempt = start.json()
        for qid, opt in answers_map.items():
            save = client.put(f"/api/attempts/{attempt['id']}/answers", json={"questionId": qid, "optionId": opt})
            self.assertEqual(save.status_code, 200, save.text)
        self.now += 30
        submit = client.post(f"/api/attempts/{attempt['id']}/submit")
        self.assertEqual(submit.status_code, 200, submit.text)
        return attempt["id"], submit.json()

    def test_guest_retry_wrong_flow_and_no_answer_leak(self):
        pkg, _ = self.publish_exam(count=5, duration_seconds=600, with_passages=True)
        guest = self.new_guest_client()

        # q1 right (A), q2 wrong (B), q3 right (A), q4/q5 unanswered
        att_id, res = self.start_and_submit(guest, pkg["exam"]["id"], {"q1": "A", "q2": "B", "q3": "A"})
        self.assertEqual(res["correct"], 2)
        self.assertEqual(res["incorrect"], 1)
        self.assertEqual(res["unanswered"], 2)

        retry = guest.post(f"/api/attempts/{att_id}/retry-wrong")
        self.assertEqual(retry.status_code, 201, retry.text)
        retry_attempt = retry.json()
        self.assertEqual([q["id"] for q in retry_attempt["questions"]], ["q2", "q4", "q5"])
        self.assertEqual(retry_attempt["practice"]["mode"], "retry_wrong")
        self.assertEqual(retry_attempt["practice"]["selectedQuestionCount"], 3)
        self.assertEqual(retry_attempt["practice"]["originalQuestionCount"], 5)
        self.assertEqual(retry_attempt["practice"]["durationSeconds"], 360)
        self.assertFalse(retry_attempt["practice"]["shuffleQuestions"])
        self.assertFalse(retry_attempt["practice"]["shuffleOptions"])
        self.assertFalse(retry_attempt["accountOwned"])
        self.assertEqual(find_forbidden_keys(retry_attempt), [])

        # Guest can load, answer and submit the focused retry attempt.
        loaded = guest.get(f"/api/attempts/{retry_attempt['id']}")
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(find_forbidden_keys(loaded.json()), [])
        # Answering a question NOT in the retry subset is rejected.
        bad_save = guest.put(
            f"/api/attempts/{retry_attempt['id']}/answers",
            json={"questionId": "q1", "optionId": "A"},
        )
        self.assertEqual(bad_save.status_code, 400)
        for qid in ("q2", "q4", "q5"):
            ok = guest.put(
                f"/api/attempts/{retry_attempt['id']}/answers",
                json={"questionId": qid, "optionId": "A"},
            )
            self.assertEqual(ok.status_code, 200)
        self.now += 20
        graded = guest.post(f"/api/attempts/{retry_attempt['id']}/submit")
        self.assertEqual(graded.status_code, 200)
        graded_json = graded.json()
        self.assertEqual(graded_json["correct"], 3)
        self.assertEqual(graded_json["practice"]["mode"], "retry_wrong")
        # Retrying a 100% retry attempt returns 422.
        perfect = guest.post(f"/api/attempts/{retry_attempt['id']}/retry-wrong")
        self.assertEqual(perfect.status_code, 422)
        self.assertEqual(perfect.json()["message"], "Bạn đã trả lời đúng tất cả câu trong lượt này.")

    def test_unsubmitted_409_perfect_422_and_cross_owner_404(self):
        pkg, _ = self.publish_exam(count=3, duration_seconds=600)
        guest_a = self.new_guest_client()
        guest_b = self.new_guest_client()
        user_a, _, _ = self.create_user_client("alice")
        user_b, _, _ = self.create_user_client("bob")

        # Active unsubmitted attempt -> 409
        start = guest_a.post("/api/attempts", json={"examId": pkg["exam"]["id"]})
        self.assertEqual(start.status_code, 201)
        active_id = start.json()["id"]
        self.assertEqual(guest_a.post(f"/api/attempts/{active_id}/retry-wrong").status_code, 409)

        # Guest B and User A cannot access Guest A's attempt -> 404
        self.assertEqual(guest_b.post(f"/api/attempts/{active_id}/retry-wrong").status_code, 404)
        self.assertEqual(user_a.post(f"/api/attempts/{active_id}/retry-wrong").status_code, 404)

        # Submit with 100% score -> 422
        for qid in ("q1", "q2", "q3"):
            guest_a.put(f"/api/attempts/{active_id}/answers", json={"questionId": qid, "optionId": "A"})
        guest_a.post(f"/api/attempts/{active_id}/submit")
        perfect = guest_a.post(f"/api/attempts/{active_id}/retry-wrong")
        self.assertEqual(perfect.status_code, 422)
        self.assertEqual(perfect.json()["message"], "Bạn đã trả lời đúng tất cả câu trong lượt này.")

        # Account attempt: User B and unauthenticated guest get 404; User A succeeds even on a fresh browser
        att_user_a, _ = self.start_and_submit(user_a, pkg["exam"]["id"], {"q1": "A", "q2": "B"})
        self.assertEqual(user_b.post(f"/api/attempts/{att_user_a}/retry-wrong").status_code, 404)
        self.assertEqual(guest_b.post(f"/api/attempts/{att_user_a}/retry-wrong").status_code, 404)

        # Fresh browser with only testtap_auth (no prior testtap_session cookie)
        fresh_user_a = TestClient(self.app)
        self.addCleanup(fresh_user_a.close)
        fresh_user_a.cookies.set("testtap_auth", user_a.cookies.get("testtap_auth"))
        retry_ok = fresh_user_a.post(f"/api/attempts/{att_user_a}/retry-wrong")
        self.assertEqual(retry_ok.status_code, 201, retry_ok.text)
        self.assertTrue(retry_ok.json()["accountOwned"])
        self.assertEqual([q["id"] for q in retry_ok.json()["questions"]], ["q2", "q3"])

        # Expired/invalid auth cookie -> 401
        stale = self.new_guest_client()
        stale.cookies.set("testtap_auth", "invalid-or-expired-token")
        self.assertEqual(stale.post(f"/api/attempts/{att_user_a}/retry-wrong").status_code, 401)

    def test_withdrawn_exam_blocks_retry_and_marks_can_retry_false(self):
        pkg, _ = self.publish_exam(count=4, duration_seconds=600)
        user_client, _, _ = self.create_user_client("withdrawn")
        att_id, _ = self.start_and_submit(user_client, pkg["exam"]["id"], {"q1": "A", "q2": "B"})

        with self.factory.begin() as session:
            withdraw_exam(session, pkg["exam"]["id"])

        # Retry from attempt is blocked with 404
        self.assertEqual(user_client.post(f"/api/attempts/{att_id}/retry-wrong").status_code, 404)
        # Retry from notebook is blocked with 404
        self.assertEqual(
            user_client.post("/api/me/wrong-questions/retry", json={"examId": pkg["exam"]["id"]}).status_code,
            404,
        )
        # Notebook still shows the historical missed questions, with canRetry=False
        nb = user_client.get("/api/me/wrong-questions")
        self.assertEqual(nb.status_code, 200)
        data = nb.json()
        self.assertEqual(data["totalExams"], 1)
        self.assertEqual(data["items"][0]["examId"], pkg["exam"]["id"])
        self.assertFalse(data["items"][0]["canRetry"])
        self.assertEqual(data["items"][0]["wrongCount"], 3)

    def test_notebook_mastery_clearing_subject_filter_and_retry(self):
        eng_pkg, _ = self.publish_exam(
            subject="english", category="reading", title="Đề Anh 1", count=4, duration_seconds=600
        )
        math_pkg, _ = self.publish_exam(
            subject="math", category="calculus", title="Đề Toán 1", count=4, duration_seconds=600
        )
        user_a, _, _ = self.create_user_client("mastery")
        user_b, _, _ = self.create_user_client("other")
        guest = self.new_guest_client()

        # Unauthenticated gets 401
        self.assertEqual(guest.get("/api/me/wrong-questions").status_code, 401)
        self.assertEqual(guest.post("/api/me/wrong-questions/retry", json={"examId": eng_pkg["exam"]["id"]}).status_code, 401)

        # Attempt 1 on English: q1 right, q2 wrong, q3 unanswered, q4 right
        self.start_and_submit(user_a, eng_pkg["exam"]["id"], {"q1": "A", "q2": "B", "q4": "A"})
        self.now += 60
        # Attempt 1 on Math: q1 wrong, q2..q4 right
        self.start_and_submit(user_a, math_pkg["exam"]["id"], {"q1": "C", "q2": "A", "q3": "A", "q4": "A"})

        # Check full notebook (ordered by lastSubmittedAt desc -> math first, english second)
        nb = user_a.get("/api/me/wrong-questions")
        self.assertEqual(nb.status_code, 200, nb.text)
        data = nb.json()
        self.assertEqual(find_forbidden_keys(data), [])
        self.assertEqual(data["totalWrongQuestions"], 3)
        self.assertEqual(data["totalExams"], 2)
        self.assertEqual(data["availableSubjects"], ["english", "math"])
        self.assertEqual([item["examId"] for item in data["items"]], [math_pkg["exam"]["id"], eng_pkg["exam"]["id"]])
        eng_item = data["items"][1]
        self.assertTrue(eng_item["canRetry"])
        self.assertEqual(
            [(q["questionId"], q["timesMissed"], q["wasUnanswered"]) for q in eng_item["questions"]],
            [("q2", 1, False), ("q3", 1, True)],
        )

        # Subject filter keeps full availableSubjects but filters items/totals
        math_only = user_a.get("/api/me/wrong-questions?subject=math").json()
        self.assertEqual(math_only["availableSubjects"], ["english", "math"])
        self.assertEqual(math_only["totalExams"], 1)
        self.assertEqual(math_only["totalWrongQuestions"], 1)
        self.assertEqual(math_only["items"][0]["examId"], math_pkg["exam"]["id"])

        # User B's notebook is isolated and empty
        nb_b = user_b.get("/api/me/wrong-questions").json()
        self.assertEqual(nb_b["totalWrongQuestions"], 0)
        self.assertEqual(nb_b["items"], [])

        # Retry English from notebook -> focused attempt on [q2, q3]
        self.now += 60
        retry_resp = user_a.post("/api/me/wrong-questions/retry", json={"examId": eng_pkg["exam"]["id"]})
        self.assertEqual(retry_resp.status_code, 201, retry_resp.text)
        retry_att = retry_resp.json()
        self.assertEqual(find_forbidden_keys(retry_att), [])
        self.assertEqual([q["id"] for q in retry_att["questions"]], ["q2", "q3"])
        self.assertEqual(retry_att["practice"]["mode"], "retry_wrong")

        # Master q3 (answer A), miss q2 again (answer C) -> submit!
        user_a.put(f"/api/attempts/{retry_att['id']}/answers", json={"questionId": "q2", "optionId": "C"})
        user_a.put(f"/api/attempts/{retry_att['id']}/answers", json={"questionId": "q3", "optionId": "A"})
        self.now += 30
        user_a.post(f"/api/attempts/{retry_att['id']}/submit")

        # q3 should be CLEARED from notebook; q2 remains with timesMissed=2!
        nb_after = user_a.get("/api/me/wrong-questions").json()
        self.assertEqual(nb_after["totalWrongQuestions"], 2)  # eng q2 + math q1
        # English is now newer than Math
        self.assertEqual(nb_after["items"][0]["examId"], eng_pkg["exam"]["id"])
        self.assertEqual(
            [(q["questionId"], q["timesMissed"], q["wasUnanswered"]) for q in nb_after["items"][0]["questions"]],
            [("q2", 2, False)],
        )

        # Master q2 in a second retry -> English disappears completely from notebook!
        self.now += 60
        retry2 = user_a.post("/api/me/wrong-questions/retry", json={"examId": eng_pkg["exam"]["id"]})
        self.assertEqual(retry2.status_code, 201)
        retry2_att = retry2.json()
        self.assertEqual([q["id"] for q in retry2_att["questions"]], ["q2"])
        user_a.put(f"/api/attempts/{retry2_att['id']}/answers", json={"questionId": "q2", "optionId": "A"})
        self.now += 20
        user_a.post(f"/api/attempts/{retry2_att['id']}/submit")

        nb_final = user_a.get("/api/me/wrong-questions").json()
        self.assertEqual(nb_final["totalExams"], 1)
        self.assertEqual(nb_final["totalWrongQuestions"], 1)
        self.assertEqual(nb_final["items"][0]["examId"], math_pkg["exam"]["id"])
        self.assertEqual(nb_final["availableSubjects"], ["math"])

        # Retrying English now returns 422 since all questions were mastered
        empty_retry = user_a.post("/api/me/wrong-questions/retry", json={"examId": eng_pkg["exam"]["id"]})
        self.assertEqual(empty_retry.status_code, 422)

    def test_notebook_retry_fallback_to_last_version_when_v2_renames_ids(self):
        exam_id = f"versioned-{uuid4()}"
        self.publish_exam(exam_id=exam_id, version=1, count=4, duration_seconds=600, question_prefix="old_q")
        user_client, _, _ = self.create_user_client("versioned")
        self.start_and_submit(user_client, exam_id, {"old_q1": "A", "old_q2": "B", "old_q3": "A", "old_q4": "A"})

        # Publish v2 with matching IDs first -> notebook retry should prefer latest v2
        self.publish_exam(exam_id=exam_id, version=2, count=4, duration_seconds=600, question_prefix="old_q")
        retry_v2 = user_client.post("/api/me/wrong-questions/retry", json={"examId": exam_id})
        self.assertEqual(retry_v2.status_code, 201, retry_v2.text)
        self.assertEqual([q["id"] for q in retry_v2.json()["questions"]], ["old_q2"])
        self.assertEqual(retry_v2.json()["exam"]["version"], 2)

        # Publish v3 with completely renamed question IDs -> falls back to last attempted v1
        self.publish_exam(exam_id=exam_id, version=3, count=4, duration_seconds=600, question_prefix="new_q")
        retry_fallback = user_client.post("/api/me/wrong-questions/retry", json={"examId": exam_id})
        self.assertEqual(retry_fallback.status_code, 201, retry_fallback.text)
        retry_att = retry_fallback.json()
        self.assertEqual([q["id"] for q in retry_att["questions"]], ["old_q2"])
        self.assertEqual(retry_att["exam"]["version"], 1)

    def test_retry_endpoints_respect_attempts_rate_limit(self):
        limiter = RequestLimiter(limits={"attempts": 2, "oauth": 10, "admin": 60, "feedback": 20})
        self.assertEqual(limiter.retry_after("POST", "/api/attempts/abc/retry-wrong", "peer-1"), 0)
        self.assertEqual(limiter.retry_after("POST", "/api/me/wrong-questions/retry", "peer-1"), 0)
        self.assertGreater(limiter.retry_after("POST", "/api/attempts/abc/retry-wrong", "peer-1"), 0)


if __name__ == "__main__":
    unittest.main()
