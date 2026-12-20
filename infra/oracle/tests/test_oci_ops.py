import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import oci_ops as ops  # noqa: E402


class OciOpsTests(unittest.TestCase):
    def _clean_audit_args(self):
        return {
            'regions': [{'region-name': 'ap-singapore-1'}],
            'instances': [{
                'display-name': 'testtap-prod',
                'shape': 'VM.Standard.A1.Flex',
                'lifecycle-state': 'RUNNING',
                'shape-config': {'ocpus': 1, 'memory-in-gbs': 6},
            }],
            'volumes': [{'display-name': 'boot', 'lifecycle-state': 'AVAILABLE', 'size-in-gbs': 50, 'vpus-per-gb': 10}],
            'nat_gateways': [],
            'load_balancers': [],
            'bucket_bytes': 1024 * 1024,
            'budgets': [{'display-name': 'testtap-zero-cost-guard', 'lifecycle-state': 'ACTIVE', 'amount': 1.0}],
        }

    def test_killswitch_not_provisioned_and_toggle_format(self):
        self.assertEqual(ops.format_igw_status(None, None)['status'], 'NOT_PROVISIONED')
        vcns = [
            {'id': 'v-old', 'display-name': 'testtap-vcn', 'lifecycle-state': 'TERMINATED'},
            {'id': 'v-live', 'display-name': 'testtap-vcn', 'lifecycle-state': 'AVAILABLE'},
        ]
        igws = [
            {'id': 'ig-live', 'vcn-id': 'v-live', 'display-name': 'testtap-internet', 'is-enabled': False, 'lifecycle-state': 'AVAILABLE'},
        ]
        vcn, igw = ops.find_target_igw(vcns, igws)
        self.assertEqual(ops.format_igw_status(vcn, igw)['status'], 'OFFLINE_CUT')
        igw['is-enabled'] = True
        self.assertEqual(ops.format_igw_status(vcn, igw)['status'], 'ONLINE')

    def test_always_free_audit_passes_and_catches_violations(self):
        clean = self._clean_audit_args()
        self.assertTrue(ops.evaluate_audit(**clean)['passed'])

        bad = self._clean_audit_args()
        bad['regions'].append({'region-name': 'ap-tokyo-1'})
        bad['instances'].append({'display-name': 'paid', 'shape': 'VM.Standard.E4.Flex', 'lifecycle-state': 'RUNNING'})
        bad['volumes'].append({'display-name': 'fast', 'lifecycle-state': 'AVAILABLE', 'size-in-gbs': 50, 'vpus-per-gb': 20})
        bad['nat_gateways'].append({'lifecycle-state': 'AVAILABLE'})
        bad['budgets'] = []
        report = ops.evaluate_audit(**bad)
        self.assertFalse(report['passed'])
        self.assertEqual(len(report['violations']), 5)


if __name__ == '__main__':
    unittest.main()
