"""Validate editable design assets and optionally render them with agent-browser.

Screenshots are design previews, never evidence that the application ran.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import threading
import xml.etree.ElementTree as ET
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DESIGN = ROOT / "docs/design/account-statistics"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render', action='store_true')
    args = parser.parse_args()
    manifest = json.loads((DESIGN / 'manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['screens']) == 9
    for item in manifest['screens']:
        root = ET.parse(DESIGN / item['file']).getroot()
        ns = {'s': 'http://www.w3.org/2000/svg'}
        assert not root.findall('.//s:image', ns), item['file']
        assert not root.findall('.//s:script', ns), item['file']
        assert len(root.findall('.//s:text', ns)) == item['textLayers'], item['file']
    if not args.render:
        print(f"9 SVGs valid; {sum(x['textLayers'] for x in manifest['screens'])} text layers; no raster images or embedded scripts.")
        return
    previews = DESIGN / 'previews'
    previews.mkdir(exist_ok=True)

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(DESIGN)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = 'design-' + uuid4().hex[:8]
    browser = ROOT / 'frontend/node_modules/agent-browser/bin/agent-browser.js'

    def call(*operands):
        value = subprocess.run(['node', str(browser), '--session', session, '--json', *operands],
                               capture_output=True, encoding='utf-8', timeout=60)
        result = json.loads(value.stdout)
        if value.returncode or not result.get('success'):
            raise AssertionError(result.get('error') or value.stderr)
        return result.get('data', {})

    checks = []
    try:
        for item in manifest['screens']:
            call('set', 'viewport', str(item['width']), str(min(item['height'], 1100)))
            call('open', f"http://127.0.0.1:{server.server_port}/{item['file']}")
            call('snapshot', '-i')
            result = call('eval', '''(() => {
              const svg=document.querySelector('svg');
              const {width,height}=svg.viewBox.baseVal;
              return [...svg.querySelectorAll('text')].map(t=>({text:t.textContent,box:t.getBBox()}))
                .filter(({box:b})=>b.x < -1 || b.y < -1 || b.x+b.width > width+1 || b.y+b.height > height+1)
                .map(x=>x.text);
            })()''')['result']
            assert not result, (item['file'], result)
            call('screenshot', str(previews / item['file'].replace('.svg', '.png')), '--full')
            checks.append({'screen': item['file'], 'textWithinCanvas': True})
        (previews / 'checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'rendered': len(checks), 'textWithinCanvas': True}))
    finally:
        call('close')
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()
