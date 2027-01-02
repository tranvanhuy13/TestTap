"""Self-authored HTML/images; real websites are never fetched by CI."""
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.db.database import Base, OcrJob
from worker.ocr import engine
from worker.site_adapters import GOV_URL, ZIM_URL, extract_article, validate_site
from worker.site_draft import normalize_draft
from worker.site_import import run_site


def government_html():
    exam = ''.join(f'<p><img src="https://xdcs.cdnchinhphu.vn/p{n}.jpg"></p>' for n in range(4))
    return ('<img src="https://evil.invalid/avatar.jpg"><div itemprop="articleBody">'
            '<h2>Đáp án môn Tiếng Anh, kỳ thi tốt nghiệp THPT năm 2023</h2>'
            '<img src="https://xdcs.cdnchinhphu.vn/key.jpg">'
            '<h2>Đề thi môn Tiếng Anh tốt nghiệp THPT mã đề 401</h2>' + exam +
            '<h4>Gợi ý lời giải mã đề 401</h4><img src="https://evil.invalid/suggestion.jpg">'
            '<h3>Đề thi môn Tiếng Anh mã đề 402</h3><img src="https://evil.invalid/402.jpg"></div>')


def zim_html():
    return ('<div class="prose"><h3>Đáp án mã đề 401</h3>'
            '<img alt="Đáp án đề 401 môn tiếng Anh THPT quốc gia 2024" src="https://media.zim.vn/key.jpg">' +
            ''.join(f'<img alt="Đề thi tiếng Anh THPT Quốc gia 2024 Câu {r}" src="https://media.zim.vn/p{i}.jpg">'
                    for i, r in enumerate(['1-16', '17-30', '31-39', '40-50'])) +
            ''.join(f'<p><strong>Câu {n}: B. </strong>Self-authored answer</p>' for n in range(1, 51)) + '</div>')


class SiteAdapterTests(unittest.TestCase):
    def test_sections_order_and_source_candidates(self):
        gov = extract_article('government-english-2023', GOV_URL, government_html())
        self.assertEqual([a['role'] for a in gov['assets']], ['exam'] * 4 + ['answer_table'])
        self.assertTrue(gov['assets'][0]['url'].endswith('/p0.jpg'))
        self.assertEqual(gov['answer_candidates'], {})
        zim = extract_article('zim-english-2024', ZIM_URL, zim_html())
        self.assertEqual(len(zim['answer_candidates']), 50)
        self.assertEqual(zim['answer_candidates']['49'], 'B')
        self.assertEqual(zim['answer_verification'], 'pending')
        self.assertIsNone(zim['normalized_package'])

    def test_layout_change_missing_duplicate_external_images_rejected(self):
        for html in [government_html().replace('itemprop="articleBody"', ''),
                     government_html().replace('/p0.jpg', '/p1.jpg'),
                     government_html().replace('https://xdcs.cdnchinhphu.vn/p0.jpg', 'https://evil.invalid/p0.jpg'),
                     government_html().replace('mã đề 401</h2>', 'mã đề 402</h2>')]:
            with self.assertRaises(ValueError):
                extract_article('government-english-2023', GOV_URL, html)
        for source, url in [('unknown', GOV_URL), ('zim-english-2024', GOV_URL),
                            ('zim-english-2024', ZIM_URL + '?redirect=localhost')]:
            with self.assertRaises(ValueError):
                validate_site(source, url)
        with self.assertRaises(ValueError):
            extract_article('zim-english-2024', ZIM_URL, zim_html().replace('Câu 50:', 'Câu 49:'))
        with self.assertRaises(ValueError):
            extract_article('zim-english-2024', ZIM_URL, zim_html().replace('Câu 40-50', 'Câu 31-39'))

    def _open_db(self):
        import os
        from backend.app.db.database import database
        url = os.environ.get('TEST_DATABASE_URL', '').strip()
        if not url:
            self.skipTest('TEST_DATABASE_URL is required for DB-backed site adapter tests')
        db, factory = database(url)
        Base.metadata.create_all(db)
        return db, factory

    def test_download_errors_are_durable_and_do_not_invent_ocr(self):
        from sqlalchemy import delete
        with tempfile.TemporaryDirectory() as directory:
            db, factory = self._open_db()
            job_id = '00000000-0000-4000-8000-000000000001'
            try:
                with factory.begin() as session:
                    session.execute(delete(OcrJob).where(OcrJob.id == job_id))
                job = {'id': job_id,
                       'request': {'source_id': 'government-english-2023', 'page_url': GOV_URL}, 'config': {}}
                with patch('worker.site_import.Crawler') as crawler:
                    crawler.return_value.fetch.side_effect = [(government_html().encode(), 'text/html')] + [ValueError('robots denied')] * 5
                    run_site(job, directory, factory, lambda: None)
                    crawler.return_value.close.assert_called_once()
                self.assertEqual(job['status'], 'partial_failed')
                with factory() as session:
                    stored = session.get(OcrJob, job['id'])
                    self.assertEqual(len(stored.content['errors']), 5)
                    self.assertEqual(stored.content['pages'], [])
                    self.assertEqual(len(stored.content['site_import']['article_sha256']), 64)
            finally:
                with factory.begin() as session:
                    session.execute(delete(OcrJob).where(OcrJob.id == job_id))
                db.dispose()

    def test_real_site_pipeline_engine_with_owned_images(self):
        from sqlalchemy import delete
        try:
            engine()
        except Exception as error:
            import os
            if os.environ.get('CI'):
                self.fail(str(error))
            self.skipTest(str(error))
        font = next(Path(p) for p in ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                                     'C:/Windows/Fonts/arial.ttf'] if Path(p).exists())
        image = Image.new('RGB', (1600, 250), 'white')
        ImageDraw.Draw(image).text((40, 60), 'Tiếng Việt có dấu. English practice test.',
                                  font=ImageFont.truetype(str(font), 48), fill='black')
        output = io.BytesIO()
        image.save(output, format='PNG')
        image.close()
        with tempfile.TemporaryDirectory() as directory:
            db, factory = self._open_db()
            job_id = '00000000-0000-4000-8000-000000000002'
            try:
                with factory.begin() as session:
                    session.execute(delete(OcrJob).where(OcrJob.id == job_id))
                job = {'id': job_id,
                       'request': {'source_id': 'zim-english-2024', 'page_url': ZIM_URL}, 'config': {}}
                snapshots = []
                with patch('worker.site_import.Crawler') as crawler:
                    crawler.return_value.fetch.side_effect = [(zim_html().encode(), 'text/html')] + [(output.getvalue(), 'image/png')] * 5
                    run_site(job, directory, factory, lambda: snapshots.append(copy.deepcopy(job)))
                self.assertEqual(job['status'], 'needs_review')
                self.assertEqual(job['progress'], {'stage': 'ocr', 'completed': 5, 'total': 5, 'unit': 'page'})
                with factory() as session:
                    content = session.get(OcrJob, job['id']).content
                    self.assertEqual(len(content['pages']), 5)
                    for page in content['pages']:
                        self.assertIn('English practice test', page['original_text'])
                        self.assertIn('Tiếng Việt', page['original_text'])
                        self.assertFalse(page['confirmed'])
            finally:
                with factory.begin() as session:
                    session.execute(delete(OcrJob).where(OcrJob.id == job_id))
                db.dispose()
                self.assertIsNone(content['site_import']['normalized_package'])
            self.assertTrue(any(s['progress']['total'] is None for s in snapshots))
            db.dispose()

    def test_manual_normalization_gates_answers_and_resets_approval(self):
        # Fully self-authored 50-question package, unrelated to the two real exams.
        question = {'id': 'q1', 'type': 'single_choice', 'stem': 'Choose a letter.', 'passage_id': None,
                    'options': [{'id': c, 'text': c} for c in 'ABCD'], 'answer': 'A',
                    'source_pages': [1], 'answer_pages': [5],
                    'explanation': {'status': 'draft', 'why_correct': 'Synthetic.', 'alternatives': {}, 'evidence': 'Synthetic.'}}
        package = {'schema_version': '0.1.0', 'exam': {'id': 'synthetic', 'version': 1, 'title': 'Owned',
                   'subject': 'english', 'exam_code': '401', 'duration_seconds': 3600,
                   'scoring_policy': 'single-choice-equal-10-v1'},
                   'source': {'id': 'synthetic', 'kind': 'unverified', 'reference': ZIM_URL,
                              'rights_status': 'pending', 'rights_evidence': '', 'original_sha256': 'a' * 64},
                   'passages': [], 'questions': [{**copy.deepcopy(question), 'id': f'q{n}'} for n in range(1, 51)],
                   'review': {'status': 'approved'}}
        content = {'pages': [{'error': None, 'confirmed': True}], 'errors': [],
                   'site_import': {'page_url': ZIM_URL, 'article_sha256': 'a' * 64,
                                   'exam_code': '401', 'expected_count': 50, 'answer_candidates': {'49': 'B'}}}
        result = normalize_draft(content, json.dumps(package), GOV_URL, 'Checked official key.')
        self.assertEqual(result['site_import']['normalized_package']['review']['status'], 'draft')
        self.assertEqual(len(result['site_import']['answer_conflicts']), 1)
        for change in ['unconfirmed', 'error', 'code', 'missing_answer', 'count', 'provenance']:
            bad, doc = copy.deepcopy(content), copy.deepcopy(package)
            if change == 'unconfirmed': bad['pages'][0]['confirmed'] = False
            if change == 'error': bad['errors'] = ['download error']
            if change == 'code': doc['exam']['exam_code'] = '402'
            if change == 'missing_answer': doc['questions'][0]['answer'] = None
            if change == 'count': doc['questions'].pop()
            if change == 'provenance': doc['source']['original_sha256'] = 'b' * 64
            with self.assertRaises(Exception):
                normalize_draft(bad, json.dumps(doc), GOV_URL, 'Checked.')
