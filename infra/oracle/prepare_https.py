"""Prepare private HTTPS configuration; does not open ports, edit app.env or reload services."""
import argparse
import os
from pathlib import Path
import re

FRONTEND = 'https://testtap-nu.vercel.app'


def render(host, token):
    if (len(host) > 253 or not re.fullmatch(r'[a-z0-9]+(?:[.-][a-z0-9]+)*\.[a-z]{2,}', host)
            or not re.fullmatch(r'[a-f0-9]{64}', token)):
        raise ValueError('DNS hostname and 256-bit hex gateway token required.')
    template = Path(__file__).with_name('nginx-api-https.template').read_text()
    return template.replace('__BACKEND_HOST__', host).replace('__GATEWAY_TOKEN__', token)


def write_new(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-host', required=True)
    parser.add_argument('--gateway-token-file', required=True, type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args()
    token = args.gateway_token_file.read_text().strip()
    config = render(args.backend_host, token)
    if args.output_dir.exists():
        parser.error('Use a new private output directory; never overwrite deployed configuration.')
    args.output_dir.mkdir(mode=0o700, parents=True)
    write_new(args.output_dir / 'nginx-api.conf', config)
    write_new(args.output_dir / 'app-origin.env', f'APP_ORIGIN={FRONTEND}\nCOOKIE_SECURE=true\n'
              f'GOOGLE_REDIRECT_URI={FRONTEND}/api/auth/google/callback\n')
    print('Private configuration prepared. Certificates, OAuth credentials, approval of ingress and nginx -t are required before activation.')


if __name__ == '__main__':
    main()
