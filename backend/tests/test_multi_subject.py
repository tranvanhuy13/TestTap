import base64
import copy
import io
import os
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.db.database import Base, ExamAsset, ExamVersion, database
from app.exams.importer import content_hash, publish
from app.main import create_app
from app.db.migrations import migrate
from app.db.postgres_transfer import transfer_sqlite_to_postgres
from app.db.database import is_postgres_url


SAFE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="140" viewBox="0 0 240 140">'
    '<line x1="10" y1="120" x2="220" y2="120" stroke="#1d4ed8" stroke-width="2"/>'
    '<path d="M20 110 Q120 10 210 110" fill="none" stroke="#1d4ed8" stroke-width="3"/>'
    '</svg>'
)


def make_png_b64():
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (29, 78, 216)).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def math_package(exam_id=None):
    package = {
        "schema_version": "0.2.0",
        "exam": {
            "id": exam_id or f"math-{uuid4()}",
            "version": 1,
            "title": "Toán THPT: Đồ thị hàm số & Tích phân",
            "subject": "math",
            "category": "calculus",
            "description": "Bài trắc nghiệm Toán mẫu có công thức LaTeX và đồ thị SVG.",
            "exam_format": "topic_practice",
            "topics": ["calculus", "algebra"],
            "content_format": "rich_v1",
            "reference_sheet": {
                "title": "Công thức nguyên hàm cơ bản",
                "content": "Công thức: \\(\\int x^n\\,dx = \\frac{x^{n+1}}{n+1} + C\\).",
            },
            "exam_code": "M101",
            "duration_seconds": 1200,
            "scoring_policy": "single-choice-equal-10-v1",
        },
        "source": {
            "id": "original-math-test",
            "kind": "original",
            "reference": "Synthetic math fixture",
            "rights_status": "approved",
            "rights_evidence": "Self-authored test fixture.",
            "original_sha256": "b" * 64,
        },
        "passages": [],
        "assets": [
            {
                "id": "fig_parabola",
                "kind": "graph",
                "mime": "image/svg+xml",
                "svg": SAFE_SVG,
                "alt": "Đồ thị parabol",
                "caption": "Hình 1. Đồ thị hàm bậc hai",
            },
            {
                "id": "opt_png",
                "kind": "figure",
                "mime": "image/png",
                "data_base64": make_png_b64(),
                "alt": "Hình minh họa phương án A",
            },
        ],
        "questions": [
            {
                "id": "q1",
                "type": "single_choice",
                "stem": "Cho hàm số \\(y = -x^2 + 4x\\) có đồ thị như hình vẽ. Giá trị lớn nhất là?",
                "passage_id": None,
                "asset_ids": ["fig_parabola"],
                "source_pages": [1],
                "answer_pages": [2],
                "options": [
                    {"id": "A", "text": "\\(4\\)", "asset_id": "opt_png"},
                    {"id": "B", "text": "\\(2\\)"},
                    {"id": "C", "text": "\\(0\\)"},
                    {"id": "D", "text": "\\(-4\\)"},
                ],
                "answer": "A",
                "explanation": {
                    "status": "approved",
                    "why_correct": "Đỉnh parabol có tung độ \\(y = 4\\).",
                    "alternatives": {
                        "B": "Đây là hoành độ đỉnh \\(x = 2\\).",
                        "C": "Giá trị tại \\(x = 0\\).",
                        "D": "Ngược dấu giá trị cực đại.",
                    },
                    "evidence": "Công thức tọa độ đỉnh \\(x_I = -\\frac{b}{2a} = 2\\).",
                },
            }
        ],
        "review": {
            "status": "approved",
            "reviewer": "Synthetic reviewer",
            "reviewed_content_sha256": None,
            "notes": "Verified synthetic math exam.",
        },
    }
    package["review"]["reviewed_content_sha256"] = content_hash(package)
    return package


class MultiSubjectTests(unittest.TestCase):
    def setUp(self):
        from db_test_utils import open_test_database
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = open_test_database()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.engine.dispose)
        self.app = create_app(self.factory, clock=lambda: 2000.0, secure_cookie=False)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.created_exam_ids = []

    def tearDown(self):
        from sqlalchemy import delete
        from app.db.database import Attempt
        with self.factory.begin() as session:
            if self.created_exam_ids:
                versions = list(session.scalars(
                    ExamVersion.__table__.select().with_only_columns(ExamVersion.id).where(
                        ExamVersion.exam_id.in_(self.created_exam_ids)
                    )
                ))
                if versions:
                    session.execute(delete(Attempt).where(Attempt.version_id.in_(versions)))
                session.execute(delete(ExamVersion).where(ExamVersion.exam_id.in_(self.created_exam_ids)))
        self.client.close()
        self.engine.dispose()
        self.temp.cleanup()

    def test_publish_math_exam_strips_inline_assets_and_serves_sanitized_figures(self):
        pkg = math_package()
        self.created_exam_ids.append(pkg["exam"]["id"])
        version_id = publish(self.factory, pkg)
        # Re-publishing the identical package stays idempotent after asset extraction.
        self.assertEqual(publish(self.factory, pkg), version_id)

        with self.factory() as session:
            stored = session.get(ExamVersion, version_id)
            self.assertEqual(stored.subject, "math")
            for stored_asset in stored.content["assets"]:
                self.assertNotIn("svg", stored_asset)
                self.assertNotIn("data_base64", stored_asset)
                self.assertTrue(stored_asset["url"].startswith("/api/assets/"))

        subjects_res = self.client.get("/api/meta/subjects")
        self.assertEqual(subjects_res.status_code, 200)
        subject_ids = {item["id"] for item in subjects_res.json()}
        self.assertTrue({"english", "math", "physics", "chemistry"}.issubset(subject_ids))

        listed = self.client.get("/api/exams", params={"subject": "math", "topic": "calculus"}).json()
        match = next((item for item in listed if item["id"] == pkg["exam"]["id"]), None)
        self.assertIsNotNone(match)
        self.assertEqual(match["category"], "calculus")
        self.assertEqual(match["examFormat"], "topic_practice")
        self.assertEqual(match["contentFormat"], "rich_v1")
        self.assertTrue(match["hasReferenceSheet"])
        self.assertTrue(match["hasFigures"])

        started = self.client.post("/api/attempts", json={"examId": pkg["exam"]["id"]})
        self.assertEqual(started.status_code, 201)
        attempt = started.json()
        self.assertEqual(attempt["contentFormat"], "rich_v1")
        self.assertEqual(attempt["referenceSheet"]["title"], "Công thức nguyên hàm cơ bản")
        self.assertEqual(len(attempt["questions"][0]["assets"]), 1)
        svg_url = attempt["questions"][0]["assets"][0]["url"]
        opt_url = attempt["questions"][0]["options"][0]["asset"]["url"]

        svg_res = self.client.get(svg_url)
        self.assertEqual(svg_res.status_code, 200)
        self.assertEqual(svg_res.headers["content-type"], "image/svg+xml")
        self.assertIn("immutable", svg_res.headers["cache-control"])
        self.assertEqual(svg_res.headers["x-content-type-options"], "nosniff")
        self.assertIn("sandbox", svg_res.headers["content-security-policy"])

        png_res = self.client.get(opt_url)
        self.assertEqual(png_res.status_code, 200)
        self.assertEqual(png_res.headers["content-type"], "image/png")
        self.assertEqual(self.client.get("/api/assets/not-a-hash").status_code, 404)

        self.assertEqual(self.client.put(
            f"/api/attempts/{attempt['id']}/answers",
            json={"questionId": "q1", "optionId": "A"},
        ).status_code, 200)
        result = self.client.post(f"/api/attempts/{attempt['id']}/submit").json()
        self.assertEqual(result["score"], 10)
        self.assertEqual(result["gradingStatus"], "graded")
        self.assertEqual(result["maxScore"], 10)
        self.assertEqual(result["contentFormat"], "rich_v1")

    def test_rejects_unsafe_svg_and_dangling_asset_references(self):
        unsafe_variants = [
            '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><rect width="10" height="10"/></svg>',
            '<!DOCTYPE svg SYSTEM "http://evil.example/x.dtd"><svg xmlns="http://www.w3.org/2000/svg"/>',
            '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>',
            '<svg xmlns="http://www.w3.org/2000/svg"><use href="https://evil.example/x.svg#a"/></svg>',
        ]
        for bad_svg in unsafe_variants:
            pkg = math_package()
            pkg["assets"][0]["svg"] = bad_svg
            pkg["review"]["reviewed_content_sha256"] = content_hash(pkg)
            with self.assertRaises(ValueError):
                publish(self.factory, pkg)

        dangling = math_package()
        dangling["questions"][0]["asset_ids"] = ["missing_asset"]
        dangling["review"]["reviewed_content_sha256"] = content_hash(dangling)
        with self.assertRaises(ValueError):
            publish(self.factory, dangling)

    @unittest.skipUnless(is_postgres_url(os.environ.get("TEST_DATABASE_URL", "")),
                         "SQLite -> PostgreSQL binary transfer runs in PostgreSQL CI")
    def test_postgres_transfer_handles_binary_exam_assets(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from db_test_utils import isolated_schema_database, test_database_url
        sqlite_path = Path(self.temp.name) / "legacy-assets.sqlite"
        source_engine = create_engine("sqlite:///" + sqlite_path.as_posix())
        try:
            Base.metadata.create_all(source_engine)
            source_factory = sessionmaker(source_engine, expire_on_commit=False)
            pkg = math_package()
            publish(source_factory, pkg)
        finally:
            source_engine.dispose()
        with isolated_schema_database():
            report = transfer_sqlite_to_postgres(sqlite_path, test_database_url())
            self.assertGreaterEqual(report["exam_assets"]["rows"], 2)


if __name__ == "__main__":
    unittest.main()
