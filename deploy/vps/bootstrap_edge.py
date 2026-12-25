"""One-time operator migration: enable private Caddy reload, preserve current API."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from blue_green import atomic, render
from smoke_gateway import probe

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--revision', required=True)
parser.add_argument('--container', default='testtap-vps-web-api-1')
parser.add_argument('--release', default='/home/deploy/testtap/releases/cdcffb3')
args = parser.parse_args()
if not re.fullmatch('[a-f0-9]{40}', args.revision):
    raise SystemExit('Full existing release revision required')
root = Path('/home/deploy/testtap')
shared = root / 'shared'
state = shared / 'active-api.json'
if state.exists():
    raise SystemExit('Edge already bootstrapped; do not overwrite active state')
source = Path(__file__).resolve().parents[2]
edge = shared / 'edge'
(edge / 'sites').mkdir(parents=True, exist_ok=True)
main, gateway = render(source, args.container, args.revision)
atomic(edge / 'Caddyfile', main)
atomic(edge / 'sites/gateway.caddy', gateway)
shutil.copyfile(source / 'deploy/vps/compose.edge.yml', shared / 'compose.edge.yml')
command = ['docker', 'compose', '-f', str(shared / 'compose.edge.yml')]
subprocess.run(command + ['config', '--quiet'], check=True)
subprocess.run(command + ['run', '--rm', '--no-deps', 'caddy', 'caddy', 'validate',
                         '--config', '/etc/caddy/Caddyfile', '--adapter', 'caddyfile'], check=True)
token = dict(line.split('=',1) for line in (shared / 'gateway.env').read_text().splitlines()
             if '=' in line)['TESTTAP_GATEWAY_TOKEN']
try:
    subprocess.run(command + ['up', '-d', '--wait', '--force-recreate', 'caddy'], check=True)
    probe('https://api.testtap.io.vn', token, args.revision)
except BaseException:
    # Bootstrap is the only edge recreate. Restore its old compose configuration on error.
    subprocess.run(['docker','compose','-f','compose.web.yml','-f','compose.gateway.yml',
                    'up','-d','--wait','--force-recreate','caddy'],cwd=Path(args.release) / 'deploy/vps',check=True)
    raise
image = subprocess.check_output(['docker','inspect',args.container,'--format','{{.Image}}'],text=True).strip()
atomic(state,json.dumps(dict(container=args.container,sha=args.revision,image=image,release=args.release)))
print('Edge bootstrapped with existing API; no application release changed')
