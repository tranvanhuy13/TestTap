"""Package a built checkout with an explicit allowlist; exclude runtime data/secrets."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    if not (ROOT / 'frontend/dist/index.html').is_file():
        raise SystemExit('Build frontend first.')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    paths = [ROOT / name for name in ('pyproject.toml', 'uv.lock')]
    for folder in ('backend/app', 'worker', 'contracts/schemas', 'infra/oracle', 'frontend/dist'):
        paths.extend(path for path in (ROOT / folder).rglob('*') if path.is_file())
    files = sorted(path for path in paths if '__pycache__' not in path.parts
                   and path.suffix not in {'.pyc', '.pyo'}
                   and not path.name.startswith('.env')
                   and 'terraform' not in path.relative_to(ROOT).parts
                   and '.terraform' not in path.relative_to(ROOT).parts
                   and 'tests' not in path.relative_to(ROOT).parts)
    if any(path.is_symlink() for path in files):
        raise SystemExit('Symlinks not allowed in release package.')
    checksums = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in files}
    digest = hashlib.sha256(json.dumps(checksums, sort_keys=True).encode()).hexdigest()
    release_id = f'{revision[:12]}-{digest[:12]}'
    output = ROOT / 'artifacts/oracle'
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / 'release.json'
    manifest.write_text(json.dumps({'release_id': release_id, 'source_revision': revision,
                                   'files': checksums}, indent=2), encoding='utf-8')
    archive = output / f'{release_id}.tar.gz'
    with tarfile.open(archive, 'w:gz') as bundle:
        for path in files:
            bundle.add(path, arcname=path.relative_to(ROOT).as_posix(), recursive=False)
        bundle.add(manifest, arcname='release.json')
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.gz.sha256').write_text(f'{checksum}  {archive.name}\n', encoding='ascii')
    print(json.dumps({'release_id': release_id, 'archive': str(archive), 'sha256': checksum,
                      'file_count': len(files)}))


if __name__ == '__main__':
    main()
