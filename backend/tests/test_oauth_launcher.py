"""Local launcher validates credentials without network or database writes."""
import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/run_google_oauth_local.py"
LAUNCHER = runpy.run_path(str(SCRIPT))


class OAuthLauncherTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.client = Path(temporary.name) / "client.json"
        self.payload = {"web": {
            "client_id": "synthetic-client", "client_secret": "synthetic-secret",
            "redirect_uris": [LAUNCHER["CALLBACK"]],
        }}
        env = patch.dict(os.environ, DATABASE_URL="mysql+pymysql://synthetic@127.0.0.1/test")
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, check=True):
        arguments = [str(SCRIPT), "--client-json", str(self.client)]
        if check:
            arguments.append("--check")
        output = io.StringIO()
        with patch("sys.argv", arguments), contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(output), patch("subprocess.call") as start:
            try:
                code = LAUNCHER["main"]()
            except SystemExit as error:
                code = error.code
            self.assertNotIn("synthetic-secret", output.getvalue())
            return code, start.call_args, output.getvalue()

    def write_client(self):
        self.client.write_text(json.dumps(self.payload), encoding="utf-8-sig")

    def test_check_accepts_web_client_without_starting_server(self):
        self.write_client()
        code, call, _ = self.invoke()
        self.assertEqual(code, 0)
        self.assertIsNone(call)

    def test_missing_file_and_malformed_json_fail_without_traceback(self):
        self.assertEqual(self.invoke()[0], 2)
        self.client.write_text("invalid JSON", encoding="utf-8")
        self.assertEqual(self.invoke()[0], 2)

    def test_rejects_non_web_or_malformed_client(self):
        for payload in ({"installed": {}}, [], {"web": []}, {"web": None}):
            with self.subTest(payload=payload):
                self.payload = payload
                self.write_client()
                code, call, _ = self.invoke()
                self.assertEqual(code, 2)
                self.assertIsNone(call)

    def test_rejects_blank_secret_and_wrong_callback(self):
        for field, value in (("client_secret", " "), ("client_id", 42),
                             ("redirect_uris", ["http://localhost:5173/api/auth/google/callback"]),
                             ("redirect_uris", LAUNCHER["CALLBACK"])):
            with self.subTest(field=field, value=value):
                with patch.dict(self.payload["web"], {field: value}):
                    self.write_client()
                    self.assertEqual(self.invoke()[0], 2)

    def test_requires_supported_database_configuration(self):
        self.write_client()
        for value in ("", "sqlite:///test.sqlite", "sqlite+pysqlite:///test.sqlite", "oracle://synthetic/unsupported"):
            with patch.dict(os.environ, DATABASE_URL=value):
                self.assertEqual(self.invoke()[0], 2)

    def test_accepts_explicit_postgres_neon_configuration(self):
        self.write_client()
        for value in (
            "postgresql://user:pw@ep-test-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require",
            "postgresql+psycopg://user:pw@127.0.0.1:5432/testtap",
            "postgres://user:pw@ep-test.ap-southeast-1.aws.neon.tech/testtap?sslmode=require",
        ):
            with patch.dict(os.environ, DATABASE_URL=value):
                self.assertEqual(self.invoke()[0], 0)

    def test_launch_passes_secrets_only_in_child_environment(self):
        self.write_client()
        _, call, _ = self.invoke(check=False)
        command = call.args[0]
        self.assertNotIn("synthetic-secret", " ".join(command))
        self.assertIn("--no-access-log", command)
        self.assertEqual(call.kwargs["env"]["GOOGLE_CLIENT_SECRET"], "synthetic-secret")
        self.assertEqual(call.kwargs["env"]["COOKIE_SECURE"], "false")
        self.assertEqual(call.kwargs["cwd"], SCRIPT.parents[1])
