"""Fresh-install safety checks; never connects to an actual database."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('oracle_initialize', Path(__file__).parents[1] / 'initialize.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class InitializeTests(unittest.TestCase):
    def test_existing_configuration_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / 'app.env'
            destination.write_text('preserve-existing', encoding='utf-8')
            with patch.object(module.subprocess, 'run') as run:
                with self.assertRaises(SystemExit):
                    module.initialize(destination)
                run.assert_not_called()
            self.assertEqual(destination.read_text(), 'preserve-existing')

    def test_existing_database_prevents_schema_and_credential_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / 'app.env'
            with patch.object(module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, 'testtap\n')) as run:
                with self.assertRaises(SystemExit):
                    module.initialize(destination)
                self.assertEqual(run.call_count, 1)
            self.assertFalse(destination.exists())

    def test_fresh_install_keeps_secrets_out_of_output_and_process_arguments(self):
        with tempfile.TemporaryDirectory() as temp:
            destination = Path(temp) / 'config/app.env'
            output = io.StringIO()
            with patch.object(module.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '')) as run:
                with contextlib.redirect_stdout(output):
                    module.initialize(destination)
            values = dict(line.split('=', 1) for line in destination.read_text().splitlines())
            self.assertEqual(values['APP_ORIGIN'], 'http://127.0.0.1:8080')
            self.assertEqual(values['COOKIE_SECURE'], 'false')
            password = values['DATABASE_URL'].split(':')[2].split('@')[0]
            self.assertEqual(len(password), 64)
            self.assertNotIn(password, output.getvalue())
            self.assertNotIn(values['ADMIN_CRAWL_TOKEN'], output.getvalue())
            for call in run.call_args_list:
                self.assertNotIn(password, ' '.join(call.args[0]))
            self.assertEqual(run.call_args_list[1].kwargs['stderr'], subprocess.DEVNULL)


if __name__ == '__main__':
    unittest.main()
