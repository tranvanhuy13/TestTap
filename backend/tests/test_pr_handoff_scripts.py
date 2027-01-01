from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import publish_pr_artifact, render_evidence_image, update_handoff_docx


class PublishPrArtifactTests(unittest.TestCase):
    def test_rewrite_attachment_references_markdown_and_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            img1 = tmp_dir / "checks.png"
            img2 = tmp_dir / "nested" / "ui.png"
            img2.parent.mkdir(parents=True)
            img1.write_bytes(b"\x89PNG\r\n\x1a\n123")
            img2.write_bytes(b"\x89PNG\r\n\x1a\n456")

            body = (
                "# Evidence\n\n"
                "![Checks](./checks.png)\n"
                '<img src="nested/ui.png" alt="UI" />\n'
            )
            url_map = {
                img1: "https://github.com/user-attachments/assets/aaa",
                img2: "https://github.com/user-attachments/assets/bbb",
            }
            rewritten, unmatched = publish_pr_artifact.rewrite_attachment_references(
                body, url_map, body_dir=tmp_dir, cwd=tmp_dir
            )
            self.assertEqual(unmatched, [])
            self.assertIn("![Checks](https://github.com/user-attachments/assets/aaa)", rewritten)
            self.assertIn('src="https://github.com/user-attachments/assets/bbb"', rewritten)

    def test_rewrite_flags_unreferenced_unless_append_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            img = tmp_dir / "unused.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            url_map = {img: "https://github.com/user-attachments/assets/zzz"}

            _, unmatched = publish_pr_artifact.rewrite_attachment_references(
                "# Report without image", url_map, body_dir=tmp_dir, cwd=tmp_dir
            )
            self.assertEqual(unmatched, [img])

            appended, unmatched2 = publish_pr_artifact.rewrite_attachment_references(
                "# Report without image",
                url_map,
                body_dir=tmp_dir,
                cwd=tmp_dir,
                append_unreferenced=True,
            )
            self.assertEqual(unmatched2, [])
            self.assertIn("![unused.png](https://github.com/user-attachments/assets/zzz)", appended)

    def test_dry_run_and_invalid_sha_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            img = tmp_dir / "checks.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n")
            md = tmp_dir / "report.md"
            md.write_text("# Report\n\n![Checks](./checks.png)\n", encoding="utf-8")

            with self.assertRaises(publish_pr_artifact.ArtifactPublishError):
                publish_pr_artifact.main(
                    [
                        "--pr",
                        "77",
                        "--body-file",
                        str(md),
                        "--attach",
                        str(img),
                        "--commit",
                        "not-a-sha",
                        "--dry-run",
                    ]
                )

            buf = io.StringIO()
            with mock.patch("sys.stdout", buf):
                code = publish_pr_artifact.main(
                    [
                        "--pr",
                        "77",
                        "--repo",
                        "tranvanhuy13/TestTap",
                        "--body-file",
                        str(md),
                        "--attach",
                        str(img),
                        "--commit",
                        "a" * 40,
                        "--dry-run",
                    ]
                )
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["pr"], 77)
            self.assertEqual(payload["commit_oid"], "a" * 40)

    def test_publish_end_to_end_mocked_and_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            img = tmp_dir / "checks.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            md = tmp_dir / "report.md"
            md.write_text("# Report\n\n![Checks](./checks.png)\n", encoding="utf-8")
            sha = "1" * 40
            uploaded_url = "https://github.com/user-attachments/assets/test-asset-1"

            stored: dict[str, str] = {}

            def fake_publish(repo, pr_number, name, artifact_type, body, commit_oid, token):
                stored["body"] = body
                stored["commit_oid"] = commit_oid
                return {"number": 1, "name": name, "commit_oid": commit_oid, "body": body}

            def fake_verify(repo, pr_number, artifact_number, expected_commit_oid, expected_urls, token):
                self.assertEqual(expected_commit_oid, sha)
                self.assertEqual(expected_urls, [uploaded_url])
                self.assertIn(uploaded_url, stored["body"])
                return {"number": artifact_number, "commit_oid": sha, "body": stored["body"]}

            buf = io.StringIO()
            with (
                mock.patch.object(publish_pr_artifact, "resolve_token", return_value="fake-token"),
                mock.patch.object(publish_pr_artifact, "_get_pr_info", return_value=(12345, sha)),
                mock.patch.object(publish_pr_artifact, "_upload_attachment", return_value=uploaded_url),
                mock.patch.object(publish_pr_artifact, "_publish_artifact", side_effect=fake_publish),
                mock.patch.object(publish_pr_artifact, "_verify_artifact", side_effect=fake_verify),
                mock.patch("sys.stdout", buf),
            ):
                code = publish_pr_artifact.main(
                    [
                        "--pr",
                        "77",
                        "--repo",
                        "tranvanhuy13/TestTap",
                        "--name",
                        "testtap-evidence",
                        "--body-file",
                        str(md),
                        "--attach",
                        str(img),
                        "--commit",
                        sha,
                    ]
                )
            self.assertEqual(code, 0)
            result = json.loads(buf.getvalue())
            self.assertTrue(result["verified"])
            self.assertEqual(result["url"], "https://github.com/tranvanhuy13/TestTap/pull/77/artifacts/1")
            self.assertEqual(result["attachments"][0]["url"], uploaded_url)

    def test_upload_attachment_direct_vs_actions_reservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "checks.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")

            class FakeResp:
                def __init__(self, payload: dict[str, str]) -> None:
                    self._data = json.dumps(payload).encode("utf-8")

                def read(self) -> bytes:
                    return self._data

                def __enter__(self) -> "FakeResp":
                    return self

                def __exit__(self, *args: object) -> None:
                    return None

            seen_urls: list[str] = []

            def fake_urlopen(req, timeout=60):
                seen_urls.append(req.full_url)
                return FakeResp({"url": "https://github.com/user-attachments/assets/direct-1"})

            with (
                mock.patch.dict("os.environ", {}, clear=False),
                mock.patch.object(publish_pr_artifact.urllib.request, "urlopen", side_effect=fake_urlopen),
            ):
                publish_pr_artifact.os.environ.pop("GITHUB_ACTIONS", None)
                url = publish_pr_artifact._upload_attachment(12345, 77, img, "fake-token")
            self.assertEqual(url, "https://github.com/user-attachments/assets/direct-1")
            self.assertEqual(len(seen_urls), 1)
            self.assertIn("uploads.github.com/user-attachments/assets", seen_urls[0])
            self.assertNotIn("upload_token=", seen_urls[0])

            seen_urls.clear()
            with (
                mock.patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}, clear=False),
                mock.patch.object(
                    publish_pr_artifact, "_http_json", return_value=(200, {"upload_token": "tok-123"})
                ),
                mock.patch.object(publish_pr_artifact.urllib.request, "urlopen", side_effect=fake_urlopen),
            ):
                url2 = publish_pr_artifact._upload_attachment(12345, 77, img, "fake-token")
            self.assertEqual(url2, "https://github.com/user-attachments/assets/direct-1")
            self.assertIn("upload_token=tok-123", seen_urls[0])


class UpdateHandoffDocxTests(unittest.TestCase):
    def test_append_and_idempotent_update_on_real_handoff_copy(self) -> None:
        source_docx = ROOT / "docs" / "design" / "TestTap-Thiet-ke-he-thong.docx"
        self.assertTrue(source_docx.is_file())
        original_bytes = source_docx.read_bytes()

        paras_v1 = update_handoff_docx.build_handoff_paragraphs(
            title="Kiểm thử tự động bàn giao",
            branch="feature/test-handoff-script",
            date="31/12/2026",
            revision="abc1234",
            done="Tạo script cập nhật DOCX không cần python-docx.",
            verification="unittest pass 100%.",
            missing="Không áp dụng.",
            integration="Chỉ có trên nhánh kiểm thử.",
            next_steps="Chờ review.",
        )
        updated_v1, action_v1 = update_handoff_docx.update_docx_bytes(original_bytes, paras_v1)
        self.assertEqual(action_v1, "appended")

        # Update the same heading again -> should update in place, not duplicate
        paras_v2 = update_handoff_docx.build_handoff_paragraphs(
            title="Kiểm thử tự động bàn giao",
            branch="feature/test-handoff-script",
            date="31/12/2026",
            revision="def5678",
            done="Cập nhật lần 2.",
            verification="unittest pass 100% (v2).",
            missing="Không áp dụng.",
            integration="Chỉ có trên nhánh kiểm thử.",
            next_steps="Sẵn sàng merge.",
        )
        updated_v2, action_v2 = update_handoff_docx.update_docx_bytes(updated_v1, paras_v2)
        self.assertEqual(action_v2, "updated")

        with zipfile.ZipFile(io.BytesIO(updated_v2), "r") as zf:
            self.assertIsNone(zf.testzip())
            root = ET.fromstring(zf.read("word/document.xml"))
        ns = {"w": update_handoff_docx.W_NS}
        body = root.find("w:body", ns)
        assert body is not None
        children = list(body)
        # sectPr must remain last element in body
        self.assertEqual(children[-1].tag, f"{{{update_handoff_docx.W_NS}}}sectPr")
        texts = [
            "".join(t.text or "" for t in p.findall(".//w:t", ns))
            for p in body.findall("w:p", ns)
        ]
        target_heading = "Bàn giao PR: Kiểm thử tự động bàn giao (feature/test-handoff-script)"
        self.assertEqual(texts.count(target_heading), 1)
        self.assertTrue(any("def5678" in t for t in texts))
        self.assertFalse(any("abc1234" in t for t in texts))


class RenderEvidenceImageTests(unittest.TestCase):
    def test_redacts_tokens_and_renders_valid_png(self) -> None:
        raw = "PASS: all checks green\nAuthorization: Bearer super_secret_token_123456\nghp_abcdefghijklmno12345\n"
        redacted = render_evidence_image.redact_secrets(raw)
        self.assertNotIn("super_secret_token_123456", redacted)
        self.assertNotIn("ghp_abcdefghijklmno12345", redacted)
        self.assertIn("[REDACTED]", redacted)
        self.assertIn("[REDACTED_GH_TOKEN]", redacted)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "evidence.png"
            render_evidence_image.render_evidence_png(
                title="TestTap CI & Rule Verification",
                subtitle="HEAD: abcdef1 | Linux remote VM",
                body_text=raw,
                output_path=out,
            )
            self.assertTrue(out.is_file())
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
