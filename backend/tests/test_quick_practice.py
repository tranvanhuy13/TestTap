"""Synthetic-only coverage of proportional attempts, ordering and answer isolation."""
import copy
import json
import os
from pathlib import Path
import random
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, text

from app.db.database import Attempt, Base, ExamVersion, database
from app.core.auth import digest
from app.db.database import AuthSession, User
from app.exams.importer import content_hash, publish
from app.main import create_app
from app.db.migrations import migrate
from app.exams.quick_practice import configure, groups, practice_options
from app.exams.service import expire_attempts


def package_fixture(count=40):
    package = json.loads((Path(__file__).resolve().parents[2] /
                          "contracts/examples/english-import.sample.json").read_text(encoding="utf-8"))
    template = package["questions"][0]
    package["questions"] = []
    package["passages"] = []
    for index in range(count):
        question = copy.deepcopy(template)
        question.update(id=f"q{index + 1}", passage_id=None, stem=f"Synthetic item {index + 1}")
        question["explanation"].update(status="approved", why_correct="Synthetic explanation without position labels.")
        package["questions"].append(question)
    package["exam"].update(id=f"quick-{uuid4()}", duration_seconds=3000,
                           scoring_policy="single-choice-equal-10-v1",
                           practice={"shuffle_questions": True, "shuffle_options": True})
    package["source"].update(rights_status="approved", original_sha256="a" * 64)
    package["review"].update(status="approved", reviewer="Synthetic practice reviewer")
    package["review"]["reviewed_content_sha256"] = content_hash(package)
    return package


class SelectionTests(unittest.TestCase):
    def test_proportional_rounding_and_short_exam(self):
        package = package_fixture()
        self.assertEqual([item["questionCount"] for item in practice_options(package)], [8, 12, 16, 24])
        package["questions"] = package["questions"][:3]
        self.assertEqual([item["questionCount"] for item in practice_options(package)], [1, 1, 1, 1])
        package["exam"]["duration_seconds"] = 600
        self.assertEqual(practice_options(package), [])

    def test_groups_are_whole_and_largest_feasible_count(self):
        package = package_fixture(12)
        for index, question in enumerate(package["questions"]):
            question["passage_id"] = f"p{index // 3}"
        # N=12 / 50min -> 10min target 2 cannot fit a 3-question group.
        self.assertFalse(practice_options(package)[0]["available"])
        # 20min target 4 chooses exactly one group of 3, never splits a group.
        config = configure(package, "quick", 20, rng=random.Random(4))
        self.assertEqual(len(config["questionIds"]), 3)
        picked = set(config["questionIds"])
        self.assertTrue(any(picked == {q["id"] for q in group} for group in groups(package)))

    def test_dependency_groups_merge_overlapping_passages(self):
        package = package_fixture(4)
        package["questions"][0]["passage_id"] = "p1"
        package["questions"][1].update(passage_id="p1", practice={"group_id": "g1"})
        package["questions"][2]["practice"] = {"group_id": "g1"}
        self.assertEqual(sorted(len(group) for group in groups(package)), [1, 3])

    def test_seeded_random_selection_and_permutations_do_not_mutate_source(self):
        package = package_fixture()
        original = copy.deepcopy(package)
        first = configure(package, "quick", 10, rng=random.Random(1))
        second = configure(package, "quick", 10, rng=random.Random(2))
        self.assertNotEqual(first["questionIds"], second["questionIds"])
        self.assertEqual(package, original)
        original_ids = [q["id"] for q in package["questions"]]
        self.assertNotEqual(first["questionIds"], [qid for qid in original_ids if qid in first["questionIds"]])
        self.assertTrue(any(order != [o["id"] for o in package["questions"][0]["options"]]
                            for order in first["optionIds"].values()))

    def test_shuffling_keeps_each_passage_group_in_original_internal_order(self):
        package = package_fixture(12)
        for index, question in enumerate(package["questions"]):
            question["passage_id"] = f"p{index // 3}"
        config = configure(package, "quick", 30, rng=random.Random(4))
        ids = config["questionIds"]
        for group in groups(package):
            expected = [q["id"] for q in group]
            actual = [qid for qid in ids if qid in expected]
            if actual:
                self.assertEqual(actual, expected)
                self.assertEqual(ids.index(actual[-1]) - ids.index(actual[0]), len(actual) - 1)

    def test_shuffle_safety_defaults_and_per_item_exception(self):
        package = package_fixture()
        del package["exam"]["practice"]
        config = configure(package, "quick", 10, rng=random.Random(2))
        self.assertTrue(config["shuffleQuestions"])
        self.assertTrue(config["shuffleOptions"])
        package["exam"]["practice"] = {"shuffle_questions": False, "shuffle_options": False}
        disabled = configure(package, "quick", 10, rng=random.Random(2))
        self.assertFalse(disabled["shuffleQuestions"])
        self.assertFalse(disabled["shuffleOptions"])
        with self.assertRaises(ValueError):
            configure(package, "quick", 10, shuffle_questions=True)
        with self.assertRaises(ValueError):
            configure(package, "quick", 10, shuffle_options=True)
        package["exam"]["practice"] = {"shuffle_options": True}
        package["questions"][0]["practice"] = {"shuffle_options": False}
        config = configure(package, shuffle_options=True, rng=random.Random(8))
        self.assertEqual(config["optionIds"]["q1"], [o["id"] for o in package["questions"][0]["options"]])


class QuickPracticeApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(os.environ.get("TEST_DATABASE_URL") or
                                             f"sqlite:///{self.temp.name}/practice.sqlite")
        Base.metadata.create_all(self.engine)
        self.package = package_fixture()
        self.version_id = publish(self.factory, self.package)
        self.now = 1000.0
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        with self.factory.begin() as session:
            session.execute(delete(Attempt).where(Attempt.version_id == self.version_id))
            session.execute(delete(ExamVersion).where(ExamVersion.exam_id == self.package["exam"]["id"]))
        self.engine.dispose()
        self.temp.cleanup()

    def start(self, **options):
        return self.client.post("/api/attempts", json={"examId": self.package["exam"]["id"], **options})

    def test_preview_and_all_durations(self):
        preview = self.client.get(f'/api/exams/{self.package["exam"]["id"]}').json()
        self.assertTrue(preview["shuffleQuestionsAvailable"])
        self.assertTrue(preview["shuffleOptionsAvailable"])
        self.assertNotIn("questions", preview)
        for minutes, count in [(10, 8), (15, 12), (20, 16), (30, 24)]:
            response = self.start(mode="quick", durationMinutes=minutes, expectedVersion=1)
            self.assertEqual(response.status_code, 201, response.text)
            attempt = response.json()
            self.assertEqual(len(attempt["questions"]), count)
            self.assertEqual(len({q["id"] for q in attempt["questions"]}), count)
            self.assertEqual(attempt["practice"]["selectedQuestionCount"], count)
            self.assertEqual(attempt["practice"]["durationSeconds"], minutes * 60)
            self.assertEqual(attempt["practice"]["percentage"], count / 40 * 100)

    def test_orders_persist_and_grading_uses_selected_questions(self):
        attempt = self.start(mode="quick", durationMinutes=10).json()
        aid = attempt["id"]
        self.assertEqual(attempt, self.client.get(f"/api/attempts/{aid}").json())
        with TestClient(self.app) as restarted:
            restarted.cookies.update(self.client.cookies)
            self.assertEqual(attempt, restarted.get(f"/api/attempts/{aid}").json())
        answer = self.package["questions"][0]["answer"]
        for question in attempt["questions"]:
            response = self.client.put(f"/api/attempts/{aid}/answers", json={"questionId": question["id"], "optionId": answer})
            self.assertEqual(response.status_code, 200)
        result = self.client.post(f"/api/attempts/{aid}/submit").json()
        self.assertEqual(result["score"], 10)
        self.assertEqual(result["correct"], 8)
        self.assertEqual([q["options"] for q in attempt["questions"]], [q["options"] for q in result["questions"]])
        self.assertEqual(result, self.client.post(f"/api/attempts/{aid}/submit").json())

    def test_rejects_original_question_outside_subset_and_unauthorized_access(self):
        attempt = self.start(mode="quick", durationMinutes=10).json()
        aid = attempt["id"]
        ids = {q["id"] for q in attempt["questions"]}
        excluded = next(q for q in self.package["questions"] if q["id"] not in ids)
        self.assertEqual(self.client.put(f"/api/attempts/{aid}/answers", json={
            "questionId": excluded["id"], "optionId": excluded["answer"]}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/attempts/{aid}/result").status_code, 409)
        for forbidden in ["correctOption", "explanation", "why_correct", "optionIds", '"answer":']:
            self.assertNotIn(forbidden, self.client.get(f"/api/attempts/{aid}").text)
        with TestClient(self.app) as other:
            self.assertEqual(other.get(f"/api/attempts/{aid}").status_code, 404)
            self.assertEqual(other.post(f"/api/attempts/{aid}/submit").status_code, 404)

    def test_expiry_worker_uses_subset(self):
        attempt = self.start(mode="quick", durationMinutes=10).json()
        self.now += 600
        self.assertEqual(expire_attempts(self.factory, self.now), 1)
        result = self.client.get(f'/api/attempts/{attempt["id"]}/result').json()
        self.assertEqual((result["unanswered"], result["elapsedSeconds"]), (8, 600))
        self.assertEqual(self.client.put(f'/api/attempts/{attempt["id"]}/answers', json={
            "questionId": attempt["questions"][0]["id"], "optionId": "A"}).status_code, 409)

    def test_old_requests_and_null_configuration_remain_full(self):
        attempt = self.start().json()
        self.assertEqual(len(attempt["questions"]), 40)
        self.assertFalse(attempt["practice"]["shuffleOptions"])
        self.assertEqual([q["id"] for q in attempt["questions"]], [q["id"] for q in self.package["questions"]])
        with self.factory.begin() as session:
            session.get(Attempt, attempt["id"]).configuration = None
        restored = self.client.get(f'/api/attempts/{attempt["id"]}').json()
        self.assertEqual(restored, attempt)
        self.assertEqual(self.client.post(f'/api/attempts/{attempt["id"]}/submit').json()["unanswered"], 40)

    def test_invalid_configuration_and_stale_preview(self):
        for body in [{"mode": "quick"}, {"mode": "quick", "durationMinutes": 50},
                     {"mode": "full", "durationMinutes": 10}, {"shuffleOptions": "true"},
                     {"mode": "quick", "durationMinutes": 10, "questionCount": 1}]:
            self.assertEqual(self.start(**body).status_code, 422, body)
        self.assertEqual(self.start(mode="quick", durationMinutes=10, expectedVersion=2).status_code, 409)

    def test_migration_repeatability_preserves_attempt_configuration(self):
        attempt = self.start(mode="quick", durationMinutes=15).json()
        migrate(self.engine)
        migrate(self.engine)
        self.assertEqual(attempt, self.client.get(f'/api/attempts/{attempt["id"]}').json())

    def test_account_ongoing_and_history_use_selected_count_and_stay_private(self):
        user_id = str(uuid4())
        token = uuid4().hex + uuid4().hex
        with self.factory.begin() as session:
            session.add(User(id=user_id, google_sub=user_id, name="Synthetic learner", email="qa@example.invalid"))
            session.flush()
            session.add(AuthSession(token_hash=digest(token), user_id=user_id, expires_at=self.now + 86400))
        try:
            self.client.cookies.set("testtap_auth", token)
            attempt = self.start(mode="quick", durationMinutes=20).json()
            self.assertTrue(attempt["accountOwned"])
            ongoing = self.client.get("/api/me/in-progress-attempts").json()["items"]
            self.assertEqual(ongoing[0]["questionCount"], 16)
            self.assertEqual(ongoing[0]["practice"], attempt["practice"])
            self.client.post(f'/api/attempts/{attempt["id"]}/submit')
            history = self.client.get("/api/me/attempts").json()["items"]
            self.assertEqual(history[0]["practice"], attempt["practice"])
            self.assertEqual(len(history[0]["questions"]), 16)
            self.client.cookies.delete("testtap_auth")
            # The guest cookie of the same browser cannot claim this account's attempt.
            self.assertEqual(self.client.get(f'/api/attempts/{attempt["id"]}').status_code, 404)
        finally:
            with self.factory.begin() as session:
                session.execute(delete(Attempt).where(Attempt.user_id == user_id))
                session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
                session.execute(delete(User).where(User.id == user_id))

    def test_selected_passages_only_and_accepted_answers(self):
        with self.factory.begin() as session:
            version = session.get(ExamVersion, self.version_id)
            content = copy.deepcopy(version.content)
            content["passages"] = [{"id": "used", "text": "Selected passage.", "source_pages": [1]},
                                   {"id": "unused", "text": "Unselected passage.", "source_pages": [1]}]
            for question in content["questions"]:
                question["passage_id"] = None
                question["accepted_answers"] = [question["answer"], "A"]
            content["questions"][0]["passage_id"] = "used"
            content["questions"][1]["passage_id"] = "unused"
            version.content = content
        attempt = self.start(mode="quick", durationMinutes=10).json()
        included = {q["id"] for q in attempt["questions"]}
        self.assertEqual("Selected passage." in attempt["passage"], "q1" in included)
        self.assertEqual("Unselected passage." in attempt["passage"], "q2" in included)
        qid = attempt["questions"][0]["id"]
        self.client.put(f'/api/attempts/{attempt["id"]}/answers', json={"questionId": qid, "optionId": "A"})
        result = self.client.post(f'/api/attempts/{attempt["id"]}/submit').json()
        self.assertEqual(result["correct"], 1)
        self.assertEqual(result["score"], 1.25)


class QuickPracticeMigrationTests(unittest.TestCase):
    def test_additive_upgrade_is_repeatable_and_preserves_legacy_row(self):
        with tempfile.TemporaryDirectory() as directory:
            engine, factory = database(f"sqlite:///{directory}/legacy.sqlite")
            try:
                migrate(engine)
                package = package_fixture()
                version_id = publish(factory, package)
                with factory.begin() as session:
                    session.add(Attempt(id="legacy", owner_hash="a" * 64, version_id=version_id,
                                        started_at=1000, ends_at=4000, answers={"q1": "B"}))
                with engine.begin() as connection:
                    connection.execute(text("ALTER TABLE attempts DROP COLUMN configuration"))
                migrate(engine)
                migrate(engine)
                self.assertIn("configuration", {column["name"] for column in inspect(engine).get_columns("attempts")})
                with factory() as session:
                    legacy = session.get(Attempt, "legacy")
                    self.assertIsNone(legacy.configuration)
                    self.assertEqual(legacy.answers, {"q1": "B"})
            finally:
                engine.dispose()
