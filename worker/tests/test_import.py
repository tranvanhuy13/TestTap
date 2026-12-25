import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from pypdf import PdfWriter
from pypdf.generic import (DecodedStreamObject, DictionaryObject, NameObject)

from worker.__main__ import ingest, validate_config
from worker.crawler import Crawler
from worker.parser import parse


def pdf(path, lines):
    """Self-authored PDF with Helvetica; no third-party exam data."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({
        NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(('BT /F1 12 Tf 30 750 Td 16 TL ' + '\n'.join(
        f'({line}) Tj T*' for line in lines) + ' ET').encode())
    page[NameObject('/Contents')] = writer._add_object(stream)
    writer.write(path)


def synthetic_config():
    return {"id": "self-authored", "category": "school_trial",
            "allowed_hosts": ["school.example.edu.vn"],
            "download_allowed": True, "rights_evidence": "Self-authored test",
            "expected_count": 1,
            "exam": {"id": "synthetic", "version": 1, "title": "Synthetic",
                     "subject": "english", "exam_code": "101", "duration_seconds": 300,
                     "scoring_policy": "single-choice-equal-10-v1"},
            "exam_pdf": {"url": "https://school.example.edu.vn/exam.pdf"},
            "answer_pdf": {"url": "https://school.example.edu.vn/answers.pdf"}}


class ParserTests(unittest.TestCase):
    def test_pdf_to_staging_and_duplicate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pdf(root / 'exam.pdf', ['Exam code: 101', 'Question 1. Choose two.',
                                    'A. One B. Two C. Three D. Four'])
            pdf(root / 'answers.pdf', ['Exam code: 101', '1: B'])
            config = synthetic_config()
            config['exam_pdf']['path'] = str(root / 'exam.pdf')
            config['answer_pdf']['path'] = str(root / 'answers.pdf')
            result = ingest(config, root / 'data', local=True)
            self.assertEqual(result['status'], 'needs_review')
            self.assertEqual(result['answered_count'], 1)
            draft = json.loads(Path(result['output']).read_text(encoding='utf-8'))
            self.assertEqual(draft['candidate']['questions'][0]['answer'], 'B')
            self.assertEqual(draft['candidate']['questions'][0]['source_pages'], [1])
            self.assertEqual(draft['candidate']['review']['status'], 'needs_review')
            self.assertTrue(ingest(config, root / 'data', local=True)['duplicate'])
            pdf(root / 'answers.pdf', ['Exam code: 101', '1: C'])
            changed = ingest(config, root / 'data', local=True)
            self.assertNotEqual(changed['output'], result['output'])

    def test_missing_conflicting_and_mismatched_answers(self):
        pages = [{'page': 1, 'text': 'Exam code: 101\nQuestion 1. Test\nA. a B. b C. c D. d'}]
        for answer, issue in [('Exam code: 102\n1: A', 'answers: missing_or_mismatched_exam_code'),
                              ('Exam code: 101', 'q1: missing_answer'),
                              ('Exam code: 101\n1: A\n1: B', 'q1: duplicate_answer')]:
            with self.subTest(issue=issue):
                questions, issues = parse(pages, [{'page': 1, 'text': answer}], '101', 1)
                self.assertIn(issue, issues)
                self.assertIsNone(questions[0]['answer'])

    def test_unsupported_scan_count_and_duplicate_questions(self):
        pages = [{'page': 1, 'text': 'Question 1. Test\nQuestion 1. Again',
                  'needs_ocr': True, 'has_graphics': True}]
        _, issues = parse(pages, [], '101', 2)
        self.assertIn('question_count_or_order_mismatch', issues)
        self.assertIn('exam: page_1_needs_ocr', issues)
        self.assertIn('q1: invalid_options_or_unsupported_type', issues)

    def test_failure_persisted(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = synthetic_config()
            config['exam_pdf']['path'] = str(Path(temporary) / 'missing.pdf')
            with self.assertRaises(FileNotFoundError):
                ingest(config, Path(temporary), local=True)
            report = json.loads(next(Path(temporary).glob('normalized/*.job.json')).read_text(encoding='utf-8'))
            self.assertEqual(report['status'], 'failed')

    def test_discovery_config_requires_no_invented_pdf_pair(self):
        config = json.loads(Path('worker/source.example.json').read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            validate_config(config, require_documents=False)
        config.update(download_allowed=True, rights_evidence='Operator verified scope')
        validate_config(config, require_documents=False)
        with self.assertRaisesRegex(ValueError, 'PDF'):
            validate_config(config)


class CrawlTests(unittest.TestCase):
    def test_single_page_extracts_pdf_links_without_following_html(self):
        crawler = Crawler(['school.example.edu.vn'])
        try:
            with patch.object(crawler, 'fetch', return_value=(
                    b'<a href="/paper.pdf">PDF</a><a href="/another-page">next</a>', 'text/html')) as fetch:
                self.assertEqual(crawler.discover(['https://school.example.edu.vn/page'],
                                                 1, single_page=True),
                                 ['https://school.example.edu.vn/paper.pdf'])
                fetch.assert_called_once_with('https://school.example.edu.vn/page')
        finally:
            crawler.close()

    def setUp(self):
        self.crawler = Crawler(['school.example.edu.vn'])
        self.address = patch('worker.crawler.socket.getaddrinfo', return_value=[
            (2, 1, 6, '', ('8.8.8.8', 443))])
        self.address.start()
        self.sleep = patch('worker.crawler.time.sleep')
        self.sleep.start()

    def tearDown(self):
        self.crawler.close()
        self.address.stop()
        self.sleep.stop()

    def transport(self, handler):
        self.crawler.client.close()
        self.crawler.client = httpx.Client(transport=httpx.MockTransport(handler))

    def test_robots_and_discovery(self):
        def handle(request):
            if request.url.path == '/robots.txt':
                return httpx.Response(200, text='User-agent: *\nDisallow: /private')
            if request.url.path.endswith('.pdf'):
                return httpx.Response(200, content=b'%PDF-test')
            return httpx.Response(200, headers={'content-type': 'text/html'},
                                  text='<a href="/exam.pdf">PDF</a><a href="https://evil.invalid/x">x</a>')
        self.transport(handle)
        self.assertEqual(self.crawler.discover(['https://school.example.edu.vn/']),
                         ['https://school.example.edu.vn/exam.pdf'])
        with self.assertRaisesRegex(ValueError, 'robots'):
            self.crawler.fetch('https://school.example.edu.vn/private')

    def test_block_host_and_private_address(self):
        with self.assertRaises(ValueError):
            self.crawler.check_url('https://evil.invalid/')
        with patch('worker.crawler.socket.getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 443))]):
            with self.assertRaises(ValueError):
                self.crawler.check_url('https://school.example.edu.vn/')

    def test_bounded_retry_redirect_and_size(self):
        calls = []
        def handle(request):
            calls.append(request)
            return httpx.Response(503)
        self.transport(handle)
        with self.assertRaises(ValueError):
            self.crawler._request('https://school.example.edu.vn/', 100)
        self.assertEqual(len(calls), 3)
        self.transport(lambda r: httpx.Response(302, headers={'Location': 'https://evil.invalid/'}))
        with self.assertRaises(ValueError):
            self.crawler._request('https://school.example.edu.vn/', 100)
        self.transport(lambda r: httpx.Response(200, content=b'12345'))
        with self.assertRaises(ValueError):
            self.crawler._request('https://school.example.edu.vn/', 4)

    def test_missing_robots_404_410_only_and_document_404_still_fails(self):
        for status in (404, 410):
            self.crawler.robots.clear()
            self.transport(lambda r: httpx.Response(status) if r.url.path == '/robots.txt'
                           else httpx.Response(200, content=b'public'))
            self.assertEqual(self.crawler.fetch('https://school.example.edu.vn/page')[0], b'public')
        for status in (401, 403, 302, 503):
            self.crawler.robots.clear()
            self.transport(lambda r: httpx.Response(status))
            with self.assertRaises(ValueError):
                self.crawler.fetch('https://school.example.edu.vn/page')
        self.crawler.robots.clear()
        self.transport(lambda r: httpx.Response(404))
        with self.assertRaises(ValueError):
            self.crawler.fetch('https://school.example.edu.vn/page')


if __name__ == '__main__':
    unittest.main()
