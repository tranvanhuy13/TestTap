"""Negative checks for destructive, over-budget or publicly exposed Terraform plans."""
import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('orm_policy', Path(__file__).parents[1] / 'orm_plan_policy.py')
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


class PlanPolicyTests(unittest.TestCase):
    def setUp(self):
        self.variables = {'admin_cidr': '8.8.8.8/32', 'image_ocid': 'test-image',
                          'ssh_public_key': 'ssh-ed25519 AAAATEST test-fixture'}
        self.plan = {'resource_changes': [
            {'address': name, 'mode': 'managed', 'change': {'actions': ['create'], 'after': {}}}
            for name in sorted(policy.ALLOWED)]}
        self.instance = next(x for x in self.plan['resource_changes'] if x['address'] == 'oci_core_instance.testtap')
        self.instance['change']['after'] = {
            'shape': 'VM.Standard.A1.Flex', 'shape_config': [{'ocpus': 1, 'memory_in_gbs': 6}],
            'source_details': [{'source_id': 'test-image', 'boot_volume_size_in_gbs': '50',
                                'boot_volume_vpus_per_gb': '10'}],
            'metadata': {'ssh_authorized_keys': self.variables['ssh_public_key']}}
        self.security = next(x for x in self.plan['resource_changes'] if x['address'] == 'oci_core_security_list.testtap')
        self.security['change']['after'] = {'ingress_security_rules': [
            {'protocol': '6', 'source': '8.8.8.8/32', 'tcp_options': [{'min': 22, 'max': 22}]}]}

    def test_exact_allocation_and_ssh_only_plan_is_accepted(self):
        self.assertEqual(policy.validate_plan(self.plan, self.variables)['resources'], 6)

    def test_delete_replace_or_update_is_rejected(self):
        for actions in (['delete'], ['delete', 'create'], ['update']):
            with self.subTest(actions=actions):
                changed = copy.deepcopy(self.plan)
                changed['resource_changes'][0]['change']['actions'] = actions
                with self.assertRaises(ValueError):
                    policy.validate_plan(changed, self.variables)

    def test_unexpected_resource_is_rejected(self):
        self.plan['resource_changes'].append({'address': 'oci_core_nat_gateway.paid',
                                             'change': {'actions': ['create'], 'after': {}}})
        with self.assertRaises(ValueError):
            policy.validate_plan(self.plan, self.variables)

    def test_public_database_port_is_rejected(self):
        self.security['change']['after']['ingress_security_rules'][0]['tcp_options'] = [{'min': 3306, 'max': 3306}]
        with self.assertRaises(ValueError):
            policy.validate_plan(self.plan, self.variables)

    def test_broad_or_private_administrator_range_is_rejected(self):
        for cidr in ('0.0.0.0/0', '8.8.8.0/24', '127.0.0.1/32'):
            with self.subTest(cidr=cidr), self.assertRaises(ValueError):
                policy.validate_plan(self.plan, dict(self.variables, admin_cidr=cidr))

    def test_larger_compute_allocation_is_rejected(self):
        self.instance['change']['after']['shape_config'][0]['ocpus'] = 4
        with self.assertRaises(ValueError):
            policy.validate_plan(self.plan, self.variables)

    def test_unverified_image_or_key_is_rejected(self):
        for field in ('image_ocid', 'ssh_public_key'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                policy.validate_plan(self.plan, dict(self.variables, **{field: 'unverified'}))


if __name__ == '__main__':
    unittest.main()
