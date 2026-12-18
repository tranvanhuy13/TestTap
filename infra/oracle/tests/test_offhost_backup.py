import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from cryptography.exceptions import InvalidTag

sys.path.insert(0, str(Path(__file__).parents[1]))
from offhost_backup import encrypt, decrypt, pack


class BackupTests(unittest.TestCase):
    def test_ciphertext_tampering_wrong_key_and_nonce_uniqueness(self):
        key = b'a' * 32
        first = encrypt(b'fixture', key)
        self.assertEqual(decrypt(first, key), b'fixture')
        self.assertNotEqual(first, encrypt(b'fixture', key))
        for data, candidate in ((first[:-1] + bytes([first[-1] ^ 1]), key), (first, b'b' * 32)):
            with self.assertRaises(InvalidTag): decrypt(data, candidate)

    def test_backup_requires_complete_manifest_and_matching_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('database.sql.gz', 'import.tar.gz', 'release.txt'):
                (root/name).write_bytes(b'fixture')
            (root/'SHA256SUMS').write_text(''.join(hashlib.sha256(b'fixture').hexdigest()+'  '+x+'\n'
                for x in ('database.sql.gz', 'import.tar.gz', 'release.txt')))
            with self.assertRaises(ValueError): pack(root)
            (root/'COMPLETE').touch()
            self.assertTrue(pack(root))
            (root/'database.sql.gz').write_bytes(b'corrupt')
            with self.assertRaises(ValueError): pack(root)
