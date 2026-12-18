"""Fresh install over pinned SSH; expected fingerprint must come from trusted OCI console history."""
import argparse
import hashlib
import ipaddress
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def validate_release(archive):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    expected = archive.with_suffix('.gz.sha256').read_text().split()[0]
    if digest != expected or not re.fullmatch(r'[a-f0-9]{12}-[a-f0-9]{12}\.tar\.gz', archive.name):
        raise ValueError('Release checksum or identifier mismatch.')
    with tarfile.open(archive) as bundle:
        for item in bundle:
            path = PurePosixPath(item.name)
            if (path.is_absolute() or '..' in path.parts or item.issym() or item.islnk()
                    or '\\' in item.name or ':' in item.name or not item.isfile()
                    or any(x.startswith('.env') or x in ('private', '.terraform') for x in path.parts)):
                raise ValueError('Unsafe or sensitive archive member.')
    return archive.name[:-7], digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True, type=ipaddress.IPv4Address)
    parser.add_argument('--host-fingerprint', required=True)
    parser.add_argument('--archive', required=True, type=Path)
    parser.add_argument('--install', action='store_true', help='Explicitly install; otherwise verify only.')
    args = parser.parse_args()
    if not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', args.host_fingerprint):
        parser.error('Expected SHA256 fingerprint from trusted OCI console output.')
    release, digest = validate_release(args.archive)
    private = ROOT / 'artifacts/oracle/private'
    scan = subprocess.check_output(['ssh-keyscan', '-T', '10', '-t', 'ed25519', str(args.host)], text=True)
    actual = subprocess.check_output(['ssh-keygen', '-lf', '-'], input=scan, text=True).split()[1]
    if actual != args.host_fingerprint:
        raise RuntimeError('Host key mismatch; do not connect.')
    known = private / 'verified-known-hosts'
    known.write_text(scan, encoding='ascii')
    common = ['-i', str(private / 'testtap_oracle'), '-o', 'BatchMode=yes',
              '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={known}', '-o', 'ConnectTimeout=15']
    host = f'ubuntu@{args.host}'
    def ssh(command):
        subprocess.run(['ssh', *common, host, command], check=True)
    ssh('test "$(. /etc/os-release; echo "$ID:$VERSION_ID")" = ubuntu:24.04')
    if not args.install:
        print('SSH host pinned and Ubuntu verified; no install requested.')
        return
    ssh('test ! -e /opt/testtap/current && sudo test ! -e /etc/testtap/app.env')
    subprocess.run(['scp', *common, str(args.archive.resolve()), host + ':/tmp/' + args.archive.name], check=True)
    remote = '/tmp/' + args.archive.name
    target = '/opt/testtap/releases/' + release
    command = f"echo {shlex.quote(digest + '  ' + remote)} | sha256sum --check && "
    command += f'sudo mkdir -p {target} && sudo tar -xzf {remote} -C {target} && '
    command += f'sudo bash {target}/infra/oracle/install.sh {target} && sudo bash {target}/infra/oracle/server-smoke.sh'
    ssh(command)
    print('Fresh install and read-only smoke passed; run guest E2E in isolated QA before acceptance.')


if __name__ == '__main__':
    main()
