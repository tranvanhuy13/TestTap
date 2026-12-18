"""Encrypt verified backups locally; store only ciphertext in a private Standard OCI bucket."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import tarfile
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import resource_manager as oci

BUCKET = 'testtap-encrypted-backups'
FREE_BUDGET = 5 * 1024 ** 3  # Conservative below both trial and Always Free Standard allowance.
MAX_BACKUP = 256 * 1024 ** 2
MAGIC = b'TESTTAP-AESGCM-1\n'
FILES = ('database.sql.gz', 'import.tar.gz', 'release.txt', 'SHA256SUMS', 'COMPLETE')


def encrypt(data, key):
    nonce = secrets.token_bytes(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, MAGIC)


def decrypt(data, key):
    if not data.startswith(MAGIC):
        raise ValueError('Unsupported backup format.')
    nonce = data[len(MAGIC):len(MAGIC)+12]
    return AESGCM(key).decrypt(nonce, data[len(MAGIC)+12:], MAGIC)


def pack(directory):
    for name in FILES:
        path = directory / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('Backup incomplete or contains symlinks.')
    expected = {}
    for line in (directory/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        expected[name.lstrip('* ')] = digest
    if set(expected) != set(FILES[:3]):
        raise ValueError('Unexpected checksum manifest.')
    if sum((directory / name).stat().st_size for name in FILES) > MAX_BACKUP:
        raise ValueError('Backup exceeds reviewed per-object memory/size budget.')
    for name, digest in expected.items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest() != digest:
            raise ValueError('Backup checksum mismatch.')
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w') as archive:
        for name in FILES:
            archive.add(directory/name, arcname=name, recursive=False)
    return output.getvalue()


def inventory(context):
    namespace = oci.run('os', 'ns', 'get', '--compartment-id', context['compartment'])['data']
    children = oci.run('iam', 'compartment', 'list', '--compartment-id', context['compartment'],
                       '--compartment-id-in-subtree', 'true', '--access-level', 'ANY', '--all')['data']
    compartments = {context['compartment']} | {x['id'] for x in children if x['lifecycle-state'] == 'ACTIVE'}
    total = 0
    target = None
    for compartment in compartments:
        buckets = oci.run('os', 'bucket', 'list', '--namespace-name', namespace,
                          '--compartment-id', compartment, '--all')['data']
        for bucket in buckets:
            details = oci.run('os', 'bucket', 'get', '--namespace-name', namespace,
                              '--bucket-name', bucket['name'], '--fields', 'approximateSize')['data']
            size = details.get('approximate-size')
            if size is None:
                raise RuntimeError('Storage usage unknown; refuse free-tier assumption.')
            total += size
            if bucket['name'] == BUCKET:
                if (details['public-access-type'] != 'NoPublicAccess' or details['storage-tier'] != 'Standard'
                        or details.get('versioning') not in (None, 'Disabled')
                        or compartment != context['compartment']):
                    raise RuntimeError('Existing bucket differs from reviewed private Standard configuration.')
                target = details
    if total >= FREE_BUDGET:
        raise RuntimeError('Conservative free storage budget exhausted; no upload or bucket creation.')
    return namespace, total, target


def prepare_bucket():
    context = oci.load('context.json')
    namespace, total, bucket = inventory(context)
    if bucket is None:
        oci.run('os', 'bucket', 'create', '--namespace-name', namespace,
                '--compartment-id', context['compartment'], '--name', BUCKET,
                '--public-access-type', 'NoPublicAccess', '--storage-tier', 'Standard', '--versioning', 'Disabled')
    oci.save('backup-bucket.json', {'namespace': namespace, 'bucket': BUCKET})
    print(json.dumps({'private_standard_bucket_ready': True, 'total_storage_bytes': total,
                      'budget_bytes': FREE_BUDGET, 'automatic_deletion': False}))


def upload(directory, key_file):
    data = pack(directory)
    context = oci.load('context.json')
    namespace, total, target = inventory(context)
    if target is None or total + len(data) + 128 >= FREE_BUDGET:
        raise RuntimeError('Prepare the private bucket or review the storage budget first.')
    key = key_file.read_bytes()
    if len(key) != 32:
        raise ValueError('Use an independently generated 32-byte key, kept outside the bucket.')
    payload = encrypt(data, key)
    name = 'backups/' + uuid4().hex + '.aesgcm'
    encrypted = oci.WORK / 'pending-backup.aesgcm'
    encrypted.write_bytes(payload)
    oci.run('os', 'object', 'put', '--namespace-name', namespace, '--bucket-name', BUCKET,
            '--name', name, '--file', str(encrypted), '--no-overwrite')
    restored = oci.WORK / (uuid4().hex + '.roundtrip.aesgcm')
    oci.run('os', 'object', 'get', '--namespace-name', namespace, '--bucket-name', BUCKET,
            '--name', name, '--file', str(restored), json_output=False)
    if decrypt(restored.read_bytes(), key) != data:
        raise RuntimeError('Downloaded ciphertext did not recover the original backup.')
    receipt = {'object': name, 'encrypted_sha256': hashlib.sha256(payload).hexdigest(),
               'roundtrip_verified': True, 'database_restore_verified': False}
    oci.save('backup-receipt.json', receipt)
    print(json.dumps({'offhost_roundtrip_verified': True, 'database_restore_verified': False}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['prepare-bucket', 'upload'])
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--key-file', type=Path)
    args = parser.parse_args()
    if args.phase == 'prepare-bucket':
        prepare_bucket()
    elif args.directory and args.key_file:
        upload(args.directory, args.key_file)
    else:
        parser.error('upload requires a completed local backup directory and separate key file.')
