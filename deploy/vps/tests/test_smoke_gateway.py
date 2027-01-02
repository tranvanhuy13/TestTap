"""Check that process health cannot hide broken readiness or gateway policy."""
from contextlib import redirect_stdout
from email.message import Message
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('smoke_gateway', Path(__file__).resolve().parents[1] / 'smoke_gateway.py')
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)


class Response(io.BytesIO):
    def __init__(self, code, body=b''):
        super().__init__(body)
        self.code = code
        self.headers = Message()


class GatewayTests(unittest.TestCase):
    def test_ready_database_contract(self):
        responses = [Response(404), Response(200, b'{"status":"alive"}'),
                     Response(200, b'{"status":"ready"}'), Response(200, b'[]'),
                     Response(404), Response(401), Response(401), Response(404)]
        with patch.object(gateway, 'urlopen', side_effect=responses):
            gateway.probe('https://api.example.test', 'synthetic', database_ready=True)

    def responses(self):
        return [Response(404), Response(200, b'{"status":"alive"}'),
                Response(503, b'{"status":"unavailable"}'), Response(503),
                Response(404), Response(401), Response(401), Response(404)]

    def test_valid_no_database_contract_and_private_header(self):
        output = io.StringIO()
        with patch.object(gateway, 'urlopen', side_effect=self.responses()) as request, redirect_stdout(output):
            gateway.probe('https://example.test', 'fixture-secret')
        self.assertIsNone(request.call_args_list[0].args[0].get_header('X-testtap-gateway'))
        for call in request.call_args_list:
            self.assertEqual(call.args[0].get_header('User-agent'),
                             'TestTap-Deploy/1.0 (+https://testtap.io.vn)')
        self.assertEqual(request.call_args_list[1].args[0].get_header('X-testtap-gateway'), 'fixture-secret')
        self.assertNotIn('fixture-secret', output.getvalue())

    def test_edge_forbidden_is_still_a_failure(self):
        with patch.object(gateway, 'urlopen', return_value=Response(403)):
            with self.assertRaisesRegex(RuntimeError, 'expected 404, received 403'):
                gateway.probe('https://example.test', 'fixture-secret')

    def test_unexpected_ready_database_fails_no_database_gate(self):
        responses = self.responses()
        responses[2] = Response(200, b'{"status":"ready"}')
        with patch.object(gateway, 'urlopen', side_effect=responses), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'expected 503'):
                gateway.probe('https://example.test', 'fixture-secret')

    def test_live_status_code_without_alive_body_fails(self):
        responses = self.responses()
        responses[1] = Response(200, b'{"status":"unavailable"}')
        with patch.object(gateway, 'urlopen', side_effect=responses), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'unexpected health response'):
                gateway.probe('https://example.test', 'fixture-secret')

    def test_success_statuses_from_wrong_release_fail_after_switch(self):
        with patch.object(gateway, 'urlopen', side_effect=self.responses()), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'selected release'):
                gateway.probe('https://example.test', 'fixture-secret', 'a' * 40)

    def test_all_probes_assert_selected_revision(self):
        responses = self.responses()
        for response in responses:
            response.headers['X-TestTap-Release'] = 'a' * 40
        with patch.object(gateway, 'urlopen', side_effect=responses), redirect_stdout(io.StringIO()):
            gateway.probe('https://example.test', 'fixture-secret', 'a' * 40)


if __name__ == '__main__':
    unittest.main()
