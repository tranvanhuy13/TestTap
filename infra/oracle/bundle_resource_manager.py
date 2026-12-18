"""Bundle only reviewed Terraform sources; exclude credentials, variables and state."""
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
FILES = ('versions.tf', 'variables.tf', 'main.tf', 'outputs.tf', '.terraform.lock.hcl')


def main():
    source = ROOT / 'infra/oracle/terraform'
    destination = ROOT / 'artifacts/oracle/resource-manager'
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / 'testtap-infrastructure.zip'
    for name in FILES:
        path = source / name
        if not path.is_file() or path.is_symlink():
            raise SystemExit(f'Missing or unsafe Terraform source: {name}')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES:
            bundle.write(source / name, arcname=name)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{checksum}  {archive.name}\n', encoding='ascii')
    print(f'Resource Manager bundle: {archive}\nSHA256: {checksum}\nFiles: {len(FILES)}')


if __name__ == '__main__':
    main()
