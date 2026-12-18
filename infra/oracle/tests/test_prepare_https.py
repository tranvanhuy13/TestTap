from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
from prepare_https import render


class HttpsTests(unittest.TestCase):
    def test_https_blocks_admin_and_requires_gateway(self):
        result = render('api.example.com', 'a' * 64)
        for required in ('listen 443 ssl', 'TLSv1.2 TLSv1.3', 'location ^~ /api/admin/ { return 404; }',
                         'if ($testtap_gateway_ok = 0)', 'access_log off', 'proxy_pass http://127.0.0.1:8000'):
            self.assertIn(required, result)
        self.assertNotIn('__BACKEND_HOST__', result)

    def test_configuration_injection_and_weak_tokens_are_rejected(self):
        for host, token in (('api.example.com; listen 80;', 'a'*64), ('api.example.com\n', 'a'*64),
                            ('api.example.com', 'weak'), ('api.example.com', '"' * 64)):
            with self.subTest(host=host), self.assertRaises(ValueError): render(host, token)
