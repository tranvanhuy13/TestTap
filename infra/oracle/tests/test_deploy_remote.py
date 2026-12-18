import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parents[1]))
from deploy_remote import validate_release


class ReleaseTests(unittest.TestCase):
    def archive(self, directory, member):
        archive = Path(directory) / 'aaaaaaaaaaaa-bbbbbbbbbbbb.tar.gz'
        with tarfile.open(archive, 'w:gz') as bundle:
            info = tarfile.TarInfo(member)
            info.size = 1
            bundle.addfile(info, io.BytesIO(b'x'))
        archive.with_suffix('.gz.sha256').write_text(hashlib.sha256(archive.read_bytes()).hexdigest())
        return archive

    def test_valid_release_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = self.archive(directory, 'backend/app/main.py')
            self.assertEqual(validate_release(archive)[0], 'aaaaaaaaaaaa-bbbbbbbbbbbb')
            archive.write_bytes(b'corrupt')
            with self.assertRaises(ValueError): validate_release(archive)

    def test_traversal_and_secret_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            for member in ('../root', '/root/file', '.env', 'artifacts/private/token'):
                with self.subTest(member=member), self.assertRaises(ValueError):
                    validate_release(self.archive(directory, member))
