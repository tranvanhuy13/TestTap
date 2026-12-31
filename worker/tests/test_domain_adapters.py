"""Unit tests for domain/archetype adapters, source profiles, and safe fetcher upgrades."""

import unittest
from unittest.mock import patch

import httpx

from worker.adapters import (
    ADAPTERS,
    TRUST_TIERS,
    extract_from_profile,
    load_profiles,
    probe_source,
    resolve_adapter_name,
    validate_source_url,
)
from worker.crawler import (
    AccessControlBlockedError,
    Crawler,
    RedirectOutsideAllowlistError,
)


class SourceProfileTests(unittest.TestCase):
    def test_all_configured_profiles_are_valid_and_download_disabled(self):
        profiles = load_profiles()
        self.assertGreaterEqual(len(profiles), 7)
        for source_id, profile in profiles.items():
            with self.subTest(source_id=source_id):
                self.assertIn(profile["trust_tier"], TRUST_TIERS)
                self.assertIn(resolve_adapter_name(profile), ADAPTERS)
                self.assertIs(profile["download_allowed"], False)
                for seed in profile["seed_urls"]:
                    self.assertEqual(validate_source_url(profile, seed), seed)

    def test_url_patterns_and_deny_patterns_enforced(self):
        profile = load_profiles()["socson-school-survey"]
        self.assertTrue(
            validate_source_url(
                profile,
                "https://thptsocson.hanoi.edu.vn/hoat-dong-chuyen-mon/dap-an-khoi-12/ct/980/25802",
            )
        )
        with self.assertRaises(ValueError):
            validate_source_url(
                profile,
                "https://thptsocson.hanoi.edu.vn/hoat-dong-chuyen-mon/danh-sach-hoc-sinh-lop-12/ct/980/999",
            )
        with self.assertRaises(ValueError):
            validate_source_url(profile, "https://thptsocson.hanoi.edu.vn/tin-tuc-chung")
        with self.assertRaises(ValueError):
            validate_source_url(profile, "https://evil.invalid/hoat-dong-chuyen-mon/ct/1/2")


class EnhancedCrawlerTests(unittest.TestCase):
    def setUp(self):
        self.address = patch(
            "worker.crawler.socket.getaddrinfo",
            return_value=[(2, 1, 6, "", ("8.8.8.8", 443))],
        )
        self.address.start()
        self.sleep = patch("worker.crawler.time.sleep")
        self.sleep.start()

    def tearDown(self):
        self.address.stop()
        self.sleep.stop()

    def _crawler(self, hosts, handler, max_redirects=2):
        crawler = Crawler(hosts, max_redirects=max_redirects)
        crawler.client.close()
        crawler.client = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(crawler.close)
        return crawler

    def test_safe_same_allowlist_redirect_and_external_redirect_rejection(self):
        def handle(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nAllow: /")
            if request.url.path == "/old":
                return httpx.Response(301, headers={"Location": "https://cdn.example.vn/new"})
            if request.url.path == "/escape":
                return httpx.Response(302, headers={"Location": "https://evil.invalid/phish"})
            return httpx.Response(200, headers={"content-type": "text/html", "etag": '"v1"'}, text="<p>ok</p>")

        crawler = self._crawler(["site.example.vn", "cdn.example.vn"], handle, max_redirects=2)
        res = crawler.fetch_with_meta("https://site.example.vn/old")
        self.assertEqual(res.final_url, "https://cdn.example.vn/new")
        self.assertEqual(res.redirects, ["https://cdn.example.vn/new"])
        self.assertEqual(res.etag, '"v1"')

        with self.assertRaises(RedirectOutsideAllowlistError) as ctx:
            crawler.fetch_with_meta("https://site.example.vn/escape")
        self.assertEqual(ctx.exception.target_url, "https://evil.invalid/phish")

    def test_conditional_get_304_and_antibot_detection(self):
        def handle(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="")
            if request.url.path == "/cached" and request.headers.get("if-none-match") == '"v1"':
                return httpx.Response(304, headers={"etag": '"v1"'})
            if request.url.path == "/cf":
                return httpx.Response(
                    200,
                    headers={"content-type": "text/html"},
                    text="<html><title>Just a moment...</title><div class='cf-browser-verification'></div></html>",
                )
            return httpx.Response(403)

        crawler = self._crawler(["site.example.vn"], handle, max_redirects=2)
        res = crawler.fetch_with_meta("https://site.example.vn/cached", etag='"v1"')
        self.assertTrue(res.not_modified)
        self.assertEqual(res.status_code, 304)

        with self.assertRaises(AccessControlBlockedError):
            crawler.fetch_with_meta("https://site.example.vn/cf")
        with self.assertRaises(AccessControlBlockedError):
            crawler.fetch_with_meta("https://site.example.vn/denied")


class DomainAdapterTests(unittest.TestCase):
    def setUp(self):
        self.profiles = load_profiles()

    def test_moet_portal_extracts_external_drive_references(self):
        profile = self.profiles["vqa-official-answers-2025"]
        html = (
            "<h1>Công bố đáp án THPT 2025</h1>"
            '<div id="news-bodyhtml" class="bodytext">'
            '<a href="https://drive.google.com/drive/folders/abc123">Chương trình 2018</a>'
            "</div>"
        )
        bundle = extract_from_profile(profile, profile["seed_urls"][0], html)
        self.assertEqual(bundle["adapter"], "moet_portal_v1")
        self.assertEqual(bundle["trust_tier"], "official_primary")
        self.assertEqual(len(bundle["external_references"]), 1)
        self.assertEqual(bundle["external_references"][0]["kind"], "google_drive_folder")
        self.assertFalse(bundle["auto_publish"])

    def test_chinhphu_adapter_handles_both_pdf_and_image_articles(self):
        p2025 = self.profiles["government-official-answers-2025"]
        html_pdf = (
            "<h1>ĐÁP ÁN tất cả môn thi tốt nghiệp THPT 2025</h1>"
            '<div class="detail-content">'
            '<a href="https://bcp.cdnchinhphu.vn/2025/11-tienganh-2018.pdf">Tiếng Anh</a>'
            '<a href="https://evil.invalid/fake.pdf">Fake</a>'
            "</div>"
        )
        b_pdf = extract_from_profile(p2025, p2025["seed_urls"][0], html_pdf)
        self.assertEqual(len(b_pdf["assets"]), 1)
        self.assertEqual(b_pdf["assets"][0]["format_hint"], "pdf")
        self.assertEqual(len(b_pdf["external_references"]), 1)

        p2023 = self.profiles["government-english-2023"]
        html_img = (
            "<h1>Thi tốt nghiệp THPT 2023: Đề thi môn Tiếng Anh</h1>"
            '<div itemprop="articleBody">'
            "<h2>Đề thi môn Tiếng Anh mã đề 402</h2>"
            '<img src="https://xdcs.cdnchinhphu.vn/402-p1.jpg">'
            "<h2>Đáp án môn Tiếng Anh</h2>"
            '<img src="https://xdcs.cdnchinhphu.vn/key.jpg">'
            "</div>"
        )
        b_img = extract_from_profile(
            p2023,
            "https://xaydungchinhsach.chinhphu.vn/bai-viet-khac-2024.htm",
            html_img,
        )
        self.assertEqual([a["role"] for a in b_img["assets"]], ["exam_page", "answer_table"])
        self.assertIn("402", b_img["detected_metadata"]["exam_codes"])

    def test_edu_vn_adapter_extracts_tai_and_blocks_pii(self):
        hanoi = self.profiles["hanoi-survey-2025"]
        detail_html = (
            "<h1>Đề thi khảo sát khối 12</h1>"
            '<div class="qicontentdetail">'
            '<div>TiengAnh_12.pdf <a href="/tai/abc123">Tải về</a></div>'
            '<div>Danh sách học sinh thi khảo sát.xlsx <a href="/tai/pii999">Tải về</a></div>'
            "</div>"
        )
        b_detail = extract_from_profile(hanoi, hanoi["seed_urls"][0], detail_html)
        self.assertEqual(len(b_detail["assets"]), 1)
        self.assertEqual(len(b_detail["blocked_links"]), 1)
        self.assertEqual(b_detail["blocked_links"][0]["reason"], "pii_student_data_blocked")

        socson = self.profiles["socson-school-survey"]
        cat_html = (
            "<h1>Hoạt động chuyên môn</h1>"
            '<div>'
            '<a href="/hoat-dong-chuyen-mon/dap-an-khao-sat-khoi-12/ct/980/100">Đáp án khảo sát khối 12</a>'
            '<a href="/hoat-dong-chuyen-mon/danh-sach-phong-thi/ct/980/101">Danh sách phòng thi học sinh</a>'
            "</div>"
        )
        b_cat = extract_from_profile(socson, socson["seed_urls"][0], cat_html)
        self.assertEqual(len(b_cat["article_links"]), 1)
        self.assertTrue(b_cat["article_links"][0]["grade_12_hint"])
        self.assertEqual(len(b_cat["blocked_links"]), 1)

    def test_zim_and_aggregator_adapters_and_fail_closed(self):
        zim = self.profiles["zim-english-2024"]
        zim_html = (
            "<h1>Giải đề tiếng Anh THPT 2025</h1>"
            '<div class="prose">'
            "<h2>Đề thi mã đề 405</h2>"
            '<img alt="Đề thi tiếng Anh Câu 1-16" src="https://media.zim.vn/p1.jpg">'
            '<img alt="Đáp án đề 405" src="https://media.zim.vn/key.jpg">'
            "<p>Câu 1: A. Giải thích</p>"
            "</div>"
        )
        b_zim = extract_from_profile(zim, "https://zim.vn/giai-de-tieng-anh-2025", zim_html)
        self.assertEqual(b_zim["reference_answers"], {"1": "A"})
        self.assertEqual([a["role"] for a in b_zim["assets"]], ["exam_page", "answer_table"])

        toanmath = self.profiles["toanmath-long-an-2025"]
        tm_html = (
            "<h1>Đề thi thử Toán 2025</h1>"
            '<div class="entry-content">'
            '<a href="https://toanmath.com/toanmath-pdf/de-toan.pdf">TẢI XUỐNG PDF</a>'
            "</div>"
        )
        b_tm = extract_from_profile(toanmath, toanmath["seed_urls"][0], tm_html)
        self.assertEqual(len(b_tm["assets"]), 1)
        self.assertEqual(b_tm["assets"][0]["format_hint"], "pdf")

        # Fail-closed when container structure drifts
        with self.assertRaises(ValueError):
            extract_from_profile(toanmath, toanmath["seed_urls"][0], "<div>no content container</div>")

    def test_probe_source_orchestrates_crawler_and_adapter(self):
        profile = self.profiles["toanmath-long-an-2025"]
        with patch("worker.crawler.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", 443))]), patch(
            "worker.crawler.time.sleep"
        ):
            crawler = Crawler(profile["allowed_hosts"], max_redirects=2)
            crawler.client.close()
            crawler.client = httpx.Client(
                transport=httpx.MockTransport(
                    lambda r: httpx.Response(200, text="")
                    if r.url.path == "/robots.txt"
                    else httpx.Response(
                        200,
                        headers={"content-type": "text/html"},
                        text='<div class="entry-content"><a href="/toanmath-pdf/a.pdf">PDF</a></div>',
                    )
                )
            )
            try:
                report = probe_source(profile, crawler=crawler)
                self.assertEqual(report["http"]["status_code"], 200)
                self.assertEqual(len(report["assets"]), 1)
            finally:
                crawler.close()

    def test_sqlite_staging_store_persists_and_deduplicates(self):
        import tempfile
        from pathlib import Path
        from worker.crawl_store import connect_store, save_bundle

        profile = self.profiles["zim-english-2024"]
        html = (
            "<h1>Giải đề tiếng Anh THPT 2024</h1>"
            '<div class="prose">'
            '<img alt="Đề thi tiếng Anh Câu 1-16" src="https://media.zim.vn/p1.jpg">'
            '<a href="https://drive.google.com/file/d/xyz/view">PDF</a>'
            "<p>Câu 1: B. Giải thích</p>"
            "</div>"
        )
        bundle = extract_from_profile(profile, profile["seed_urls"][0], html)
        bundle["http"] = {"status_code": 200, "bytes": len(html)}
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "crawl.sqlite"
            first = save_bundle(db_path, bundle)
            second = save_bundle(db_path, bundle)
            self.assertFalse(first["duplicate"])
            self.assertTrue(second["duplicate"])
            self.assertEqual(first["run_id"], second["run_id"])
            conn = connect_store(db_path)
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM crawl_runs").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM crawl_assets").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM crawl_external_refs").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM crawl_reference_answers").fetchone()[0], 1)
                row = conn.execute("SELECT review_status, auto_publish FROM crawl_runs").fetchone()
                self.assertEqual(row["review_status"], "needs_review")
                self.assertEqual(row["auto_publish"], 0)
            finally:
                conn.close()

    def test_multi_code_columnar_and_sectioned_answer_parser(self):
        from worker.parser import extract_answers_for_code, parse

        columnar_pages = [
            {
                "page": 1,
                "text": (
                    "BỘ GIÁO DỤC VÀ ĐÀO TẠO — ĐÁP ÁN MÔN TIẾNG ANH\n"
                    "Câu  401  402  403\n"
                    "1    A    B    C\n"
                    "2    D    A    B\n"
                    "3    C    BAD  A\n"
                ),
            }
        ]
        ans_401, issues_401 = extract_answers_for_code(columnar_pages, "401")
        self.assertEqual(ans_401, {1: ("A", 1), 2: ("D", 1), 3: ("C", 1)})
        self.assertEqual(issues_401, [])

        ans_402, issues_402 = extract_answers_for_code(columnar_pages, "402")
        self.assertEqual(ans_402, {1: ("B", 1), 2: ("A", 1)})
        self.assertIn("q3: invalid_table_row", issues_402)

        sectioned_pages = [
            {
                "page": 1,
                "text": "Mã đề: 1101\n1: B\n2: C\nMã đề: 1102\n1: D\n2: A\n",
            }
        ]
        exam_pages = [
            {
                "page": 1,
                "text": (
                    "Mã đề: 1102\n"
                    "Question 1. First?\nA. a B. b C. c D. d\n"
                    "Question 2. Second?\nA. a B. b C. c D. d\n"
                ),
            }
        ]
        questions, issues = parse(exam_pages, sectioned_pages, "1102", 2)
        self.assertEqual([q["answer"] for q in questions], ["D", "A"])
        self.assertNotIn("answers: missing_or_mismatched_exam_code", issues)


if __name__ == "__main__":
    unittest.main()
