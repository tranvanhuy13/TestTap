"""Append discovery screens to the existing .fig without replacing any original canvas node.

Requires Node, kiwi-schema 0.5.0 and fzstd 0.1.1 in --tools; Python zstandard.
Tool packages live outside frontend dependencies. Original input remains untouched.
"""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile
import zstandard


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tools', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='testtap-fig-') as temp:
        work = Path(temp)
        with zipfile.ZipFile(args.source) as original:
            canvas = original.read('canvas.fig')
            (work / 'canvas.fig').write_bytes(canvas)
            subprocess.run(['node', str(Path(__file__).with_name('extend_exam_discovery_fig.cjs')), str(work / 'canvas.fig'), str(args.output.resolve()), str(args.tools.resolve())], check=True)
            offset, chunks = 12, []
            while offset < len(canvas):
                length = int.from_bytes(canvas[offset:offset + 4], 'little')
                offset += 4
                chunks.append(canvas[offset:offset + length])
                offset += length
            payload_path = args.output / 'message.bin'
            payload = payload_path.read_bytes()
            assert chunks[1].startswith(bytes.fromhex('28b52ffd')), 'Only preserve the validated Zstandard source format'
            chunks[1] = zstandard.ZstdCompressor().compress(payload)
            assert zstandard.ZstdDecompressor().decompress(chunks[1]) == payload
            updated = canvas[:12] + b''.join(len(c).to_bytes(4, 'little') + c for c in chunks)
            target = args.output / 'TestTap — Khám phá đề — v3.fig'
            with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_STORED) as result:
                for item in original.infolist():
                    data = original.read(item.filename)
                    if item.filename == 'canvas.fig':
                        data = updated
                    elif item.filename == 'meta.json':
                        meta = json.loads(data)
                        meta['file_name'] = 'TestTap — Khám phá đề — v3'
                        data = json.dumps(meta, ensure_ascii=False).encode('utf-8')
                    result.writestr(copy.copy(item), data)
            with zipfile.ZipFile(target) as result:
                assert result.testzip() is None
                assert result.read('canvas.fig') == updated
                for item in original.infolist():
                    if item.filename not in ('canvas.fig', 'meta.json'):
                        assert result.read(item.filename) == original.read(item.filename)
            payload_path.unlink()
            print(f'Native .fig packaged ({target.stat().st_size} bytes); original resources preserved.')


if __name__ == '__main__':
    main()
