"""Tests for withdrawing temporary sample exams and idempotent catalog maintenance."""

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.exams.catalog import withdraw_exam
from app.db.database import Base, database
from app.main import create_app

REPO = Path(__file__).resolve().parents[2]
WITHDRAWN_FILE = REPO / "contracts/exams/withdrawn.json"


class WithdrawnExamsCatalogTests(unittest.TestCase):
    def setUp(self):
        from db_test_utils import open_test_database, test_database_url
        self.db_url = test_database_url()
        self.engine, self.factory = open_test_database(clean=True)
        self.addCleanup(self.engine.dispose)
        self.app = create_app(self.factory, clock=lambda: 1000.0, secure_cookie=False)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def test_withdrawn_manifest_lists_temporary_samples_and_is_idempotent(self):
        import os, subprocess, sys
        exam_ids = json.loads(WITHDRAWN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            exam_ids,
            [
                "english-thpt-practice-01",
                "english-thpt-practice-02",
                "english-thpt-practice-03",
            ],
        )
        # Running withdraw-list via CLI on an empty DB must succeed and skip absent IDs cleanly.
        env = {**os.environ, "DATABASE_URL": self.db_url}
        proc = subprocess.run(
            [sys.executable, "-m", "backend.app.cli", "withdraw-list", str(WITHDRAWN_FILE)],
            capture_output=True, text=True, env=env, cwd=str(REPO), check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["withdrawn"], [])
        self.assertEqual(payload["skipped"], exam_ids)
        listing = self.client.get("/api/exams")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json(), [])


if __name__ == "__main__":
    unittest.main()
