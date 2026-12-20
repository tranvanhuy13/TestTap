from pathlib import Path
import unittest

REPO = Path(__file__).resolve().parents[3]
TF_ROOT = REPO / 'infra' / 'oracle' / 'terraform'
DEPLOY_ROOT = REPO / 'deploy'


class ModularTerraformAndDeployTests(unittest.TestCase):
    def test_bootstrap_stack_has_hard_zero_cost_guardrails(self):
        bootstrap = (TF_ROOT / 'bootstrap' / 'tranvantri2000' / 'main.tf').read_text(encoding='utf-8')
        variables = (TF_ROOT / 'bootstrap' / 'tranvantri2000' / 'variables.tf').read_text(encoding='utf-8')
        self.assertIn('oci_budget_budget', bootstrap)
        self.assertIn('oci_limits_quota', bootstrap)
        self.assertIn('zero mysql quotas in tenancy', variables)
        self.assertIn('zero database quotas in tenancy', variables)
        self.assertIn('zero container-engine quotas in tenancy', variables)
        self.assertIn('set compute-core quota standard-a1-core-count to 4 in tenancy', variables)

    def test_network_edge_enforces_private_db_subnet_and_service_gateway(self):
        net = (TF_ROOT / 'modules' / 'network-edge' / 'main.tf').read_text(encoding='utf-8')
        host = (TF_ROOT / 'modules' / 'app-host' / 'main.tf').read_text(encoding='utf-8')
        self.assertIn('source  = "oracle/oci"', net)
        self.assertIn('source  = "oracle/oci"', host)
        self.assertIn('oci_core_service_gateway', net)
        self.assertNotIn('oci_core_nat_gateway', net)
        self.assertIn('prohibit_public_ip_on_vnic = true', net)
        self.assertIn('ignore_changes = [enabled]', net)
        self.assertIn('source_type               = "NETWORK_SECURITY_GROUP"', net)
        self.assertIn('min = 3306', net)

    def test_prod_deployment_splits_app_and_db_hosts_within_always_free(self):
        prod = (TF_ROOT / 'deployments' / 'testtap' / 'prod' / 'main.tf').read_text(encoding='utf-8')
        self.assertIn('module "app_host"', prod)
        self.assertIn('module "db_host"', prod)
        self.assertIn('assign_public_ip        = true', prod)
        self.assertIn('assign_public_ip        = false', prod)
        self.assertIn('module.network_edge.private_subnet_id', prod)
        self.assertIn('module.network_edge.db_nsg_ids', prod)

    def test_deploy_stack_separates_app_and_db_and_blocks_public_admin(self):
        dockerfile = (REPO / 'Dockerfile').read_text(encoding='utf-8')
        app_compose = (DEPLOY_ROOT / 'compose.app.yml').read_text(encoding='utf-8')
        db_compose = (DEPLOY_ROOT / 'compose.db.yml').read_text(encoding='utf-8')
        caddy = (DEPLOY_ROOT / 'Caddyfile').read_text(encoding='utf-8')

        self.assertIn('USER testtap', dockerfile)
        self.assertIn('contracts/schemas/exam-import.schema.json', dockerfile)
        self.assertNotIn('mysql:', app_compose)
        self.assertIn('image: mysql:8.0', db_compose)
        self.assertIn('api.testtap.io.vn', caddy)
        self.assertIn('@blocked path /api/admin /api/admin/* /admin /admin/*', caddy)
        self.assertIn('header X-TestTap-Gateway {$TESTTAP_GATEWAY_TOKEN}', caddy)
        self.assertIn('header_up -X-TestTap-Gateway', caddy)


if __name__ == '__main__':
    unittest.main()
