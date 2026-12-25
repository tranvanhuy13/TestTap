"""Verify the no-database public gateway without printing its secret."""
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json


def probe(origin, token, revision=None):
    checks = [
        ('/api/health/live', False, 404, None),
        ('/api/health/live', True, 200, 'alive'),
        ('/api/health/ready', True, 503, 'unavailable'),
        ('/api/exams', True, 503, None),
        ('/admin/crawl', True, 404, None),
        ('/api/admin/jobs', True, 404, None),
    ]
    for path, authenticated, expected, status in checks:
        headers = {'X-TestTap-Gateway': token} if authenticated else {}
        request = Request(origin + path, headers=headers)
        try:
            response = urlopen(request, timeout=20)
        except HTTPError as error:
            response = error
        with response:
            if response.code != expected:
                raise RuntimeError(f'{path}: expected {expected}, received {response.code}')
            if revision is not None and response.headers.get('X-TestTap-Release') != revision:
                raise RuntimeError(f'{path}: traffic is not reaching the selected release')
            if status is not None and json.load(response).get('status') != status:
                raise RuntimeError(f'{path}: unexpected health response')
        print(f'PASS {path} gateway={authenticated} status={expected}')


if __name__ == '__main__':
    lines = Path('/home/deploy/testtap/shared/gateway.env').read_text().splitlines()
    values = dict(line.split('=', 1) for line in lines if '=' in line)
    probe('https://api.testtap.io.vn', values['TESTTAP_GATEWAY_TOKEN'])
