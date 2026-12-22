import base64
import io
from unittest.mock import patch
from PIL import Image
from sqlalchemy import delete
from app.database import OcrJob
from test_admin_crawl import AdminCrawlTests
from worker.admin_jobs import JobQueue


class OcrApiTests(AdminCrawlTests):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.remove_ocr)

    def remove_ocr(self):
        with self.factory.begin() as session:
            session.execute(delete(OcrJob))

    def upload(self, data=b"\x89PNG\r\n\x1a\nsynthetic-corrupt"):
        return self.client.post('/api/admin/crawl/ocr', headers=self.headers,
            json={'rights_evidence': 'Self-created test image',
                  'files': [{'data': base64.b64encode(data).decode()}]})

    def test_private_routes_and_origin(self):
        paths = ['/ocr', '/ocr/capabilities', '/ocr/missing', '/ocr/missing/files/0',
                 '/ocr/missing/pages/0/image', '/ocr/missing/text']
        self.client.cookies.clear()
        for path in paths:
            self.assertEqual(self.client.get('/api/admin/crawl'+path).status_code, 401)
        self.client.cookies.set('testtap_auth', self.user_token)
        for path in paths:
            self.assertEqual(self.client.get('/api/admin/crawl'+path).status_code, 403)
        self.client.cookies.set('testtap_auth', self.admin_token)
        self.assertEqual(self.client.post('/api/admin/crawl/ocr', json={}).status_code, 403)

    def test_upload_dedup_edit_txt_review(self):
        self.assertEqual(self.upload(b'not image').status_code, 422)
        response = self.upload()
        self.assertEqual(response.status_code, 202)
        job_id = response.json()['id']
        self.assertEqual(self.upload().json()['id'], job_id)
        self.assertEqual(self.client.get(f'/api/admin/crawl/ocr/{job_id}/files/0').status_code, 200)
        self.assertEqual(self.client.get(f'/api/admin/crawl/ocr/{job_id}/files/99').status_code, 404)
        url = f'/api/admin/crawl/ocr/{job_id}'
        self.assertEqual(self.client.post(url+'/review', json={}, headers=self.headers).status_code, 409)
        with self.factory.begin() as session:
            job = session.get(OcrJob, job_id)
            job.status = 'needs_review'
            job.content = {**job.content, 'pages': [{'index': 0, 'original_text': 'Original',
                'edited_text': 'Original', 'confirmed': False, 'error': None}]}
        edited = self.client.post(url+'/pages/0', json={'text': 'Tiếng Việt đã sửa', 'confirmed': True}, headers=self.headers)
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()['pages'][0]['original_text'], 'Original')
        self.assertIn('Tiếng Việt đã sửa', self.client.get(url+'/text').text)
        self.assertEqual(self.client.post(url+'/review', json={}, headers=self.headers).json()['status'], 'text_review')
        self.now += 601
        self.assertEqual(self.client.get(url+'/text').status_code, 401)

    def test_worker_persists_page_and_retry_keeps_success(self):
        buffer = io.BytesIO()
        Image.new('RGB', (200, 100), 'white').save(buffer, format='PNG')
        job_id = self.upload(buffer.getvalue()).json()['id']
        with patch('worker.ocr.engine', return_value='synthetic-engine'), patch('worker.ocr.recognize', return_value='Test text'):
            result = JobQueue(self.temp.name, self.factory).run_one()
        self.assertEqual(result['status'], 'needs_review')
        url = f'/api/admin/crawl/ocr/{job_id}'
        page = self.client.get(url).json()['pages'][0]
        self.assertEqual(page['original_text'], 'Test text')
        self.assertEqual(self.client.get(url+'/pages/0/image').status_code, 200)
        self.assertEqual(self.client.post(url+'/pages/0', headers=self.headers,
            json={'text': 'Edited', 'confirmed': True}).status_code, 200)
        with self.factory.begin() as session:
            job = session.get(OcrJob, job_id)
            job.status = 'partial_failed'
        self.assertEqual(self.client.post(url+'/retry', headers=self.headers, json={}).status_code, 200)
        with patch('worker.ocr.engine', return_value='synthetic-engine'), patch('worker.ocr.recognize') as recognize:
            JobQueue(self.temp.name, self.factory).run_one()
            recognize.assert_not_called()
        page = self.client.get(url).json()['pages'][0]
        self.assertEqual(page['edited_text'], 'Edited')
        self.assertTrue(page['confirmed'])

    def test_limits_and_shared_queue_capacity(self):
        payload = {'rights_evidence': 'Self-created fixture',
                   'files': [{'data': base64.b64encode(b'\x89PNG\r\n\x1a\nx').decode()}] * 11}
        self.assertEqual(self.client.post('/api/admin/crawl/ocr', json=payload, headers=self.headers).status_code, 422)
        with patch('app.ocr.MAX_BYTES', 8):
            self.assertEqual(self.upload().status_code, 413)
        with self.factory.begin() as session:
            for index in range(20):
                session.add(OcrJob(id=f'capacity-{index}', created_at=index, status='queued',
                                  fingerprint=str(index), content={}))
        self.assertEqual(self.upload().status_code, 409)
        self.assertEqual(self.post().status_code, 422)
