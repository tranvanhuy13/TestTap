"""End-to-end tests for the 3 self-authored English practice exams in contracts/exams/."""

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.database import Base, database
from app.importer import publish, validate_publication
from app.main import create_app

REPO = Path(__file__).resolve().parents[2]
EXAMS_DIR = REPO / "contracts/exams"


class PracticeExamPackagesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.engine, self.factory = database(f"sqlite:///{self.temp.name}/practice.sqlite")
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.app = create_app(self.factory, clock=lambda: 1000.0, secure_cookie=False)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def test_three_original_packages_publish_idempotently_and_run_guest_flow(self):
        paths = sorted(EXAMS_DIR.glob("*.json"))
        self.assertEqual(len(paths), 3)
        packages = [json.loads(path.read_text(encoding="utf-8")) for path in paths]

        published_ids = {}
        for pkg in packages:
            validate_publication(pkg)
            first_id = publish(self.factory, pkg)
            second_id = publish(self.factory, pkg)
            self.assertEqual(first_id, second_id)
            published_ids[pkg["exam"]["id"]] = first_id

        listing = self.client.get("/api/exams")
        self.assertEqual(listing.status_code, 200)
        ids = {item["id"] for item in listing.json()}
        self.assertEqual(ids, set(published_ids))

        # Verify guest can complete a full attempt without login and answers never leak early.
        sample = packages[0]
        start = self.client.post("/api/attempts", json={"examId": sample["exam"]["id"]})
        self.assertEqual(start.status_code, 201)
        aid = start.json()["id"]

        detail = self.client.get(f"/api/attempts/{aid}")
        self.assertEqual(detail.status_code, 200)
        for forbidden in ("correctOption", "why_correct", '"answer":'):
            self.assertNotIn(forbidden, detail.text)
        self.assertEqual(len(detail.json()["questions"]), 20)

        for q in sample["questions"]:
            save = self.client.put(
                f"/api/attempts/{aid}/answers",
                json={"questionId": q["id"], "optionId": q["answer"]},
            )
            self.assertEqual(save.status_code, 200)

        submit = self.client.post(f"/api/attempts/{aid}/submit")
        self.assertEqual(submit.status_code, 200)
        result = submit.json()
        self.assertEqual(result["score"], 10)
        self.assertEqual(result["correct"], 20)


if __name__ == "__main__":
    unittest.main()
