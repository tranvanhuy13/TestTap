"""Unified OCI operations CLI for TestTap: cost audit, capacity check, budget setup, and IGW kill-switch."""
import argparse
import configparser
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
CLI = REPO / 'artifacts' / 'oracle' / 'cli-venv' / 'bin' / 'oci'
CONFIG = REPO / 'artifacts' / 'oracle' / 'private' / 'oci' / 'config'
REGION = 'ap-singapore-1'

VCN_NAME = 'testtap-vcn'
IGW_NAME = 'testtap-internet'
BUDGET_NAME = 'testtap-zero-cost-guard'
HOME_AD = 'jfDe:AP-SINGAPORE-1-AD-1'

MAX_A1_OCPUS = 4
MAX_A1_RAM_GB = 24
MAX_STORAGE_GB = 200
MAX_OBJECT_STORAGE_BYTES = 5 * 1024 * 1024 * 1024
REQUIRED_VPU = 10

LOGIN_HINT = (
    './artifacts/oracle/cli-venv/bin/oci session authenticate '
    '--config-location artifacts/oracle/private/oci/config '
    '--token-location artifacts/oracle/private/oci/sessions '
    '--profile-name TESTTAP --region ap-singapore-1 --tenancy-name tranvantri2000'
)


def read_tenancy(config_path=CONFIG):
    cp = configparser.ConfigParser()
    if not cp.read(config_path) or not cp.has_section('TESTTAP'):
        raise RuntimeError(f'OCI session config not found. Login first:\n  {LOGIN_HINT}')
    return cp['TESTTAP']['tenancy']


def _exec_oci(arguments):
    command = [
        str(CLI), '--config-file', str(CONFIG), '--profile', 'TESTTAP',
        '--auth', 'security_token', '--region', REGION, '--no-retry',
        '--output', 'json', *arguments,
    ]
    return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)


def run_oci(*arguments):
    result = _exec_oci(arguments)
    combined = (result.stdout or '') + '\n' + (result.stderr or '')
    if result.returncode != 0 and any(k in combined.lower() for k in ('notauthenticated', 'expired', 're-authenticate')):
        refresh = subprocess.run(
            [str(CLI), 'session', 'refresh', '--config-file', str(CONFIG), '--profile', 'TESTTAP'],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        if refresh.returncode == 0:
            result = _exec_oci(arguments)
            combined = (result.stdout or '') + '\n' + (result.stderr or '')
        else:
            raise RuntimeError(f'OCI session token expired. Re-authenticate with:\n  {LOGIN_HINT}')
    if result.returncode != 0:
        lines = [line.strip() for line in combined.splitlines() if line.strip()]
        raise RuntimeError(f'OCI CLI error: {lines[-1] if lines else f"exit {result.returncode}"}')
    return json.loads(result.stdout) if result.stdout.strip() else {'data': []}


# --- Kill-switch (Internet Gateway ON/OFF) ---

def find_target_igw(vcns, igws):
    vcn = next((v for v in vcns if v.get('display-name') == VCN_NAME and v.get('lifecycle-state') != 'TERMINATED'), None)
    if vcn is None:
        return None, None
    igw = next(
        (g for g in igws if g.get('vcn-id') == vcn['id']
         and g.get('display-name') == IGW_NAME
         and g.get('lifecycle-state') != 'TERMINATED'),
        None,
    )
    return vcn, igw


def format_igw_status(vcn, igw):
    if vcn is None:
        return {'status': 'NOT_PROVISIONED', 'detail': f'VCN {VCN_NAME} not found in {REGION}.'}
    if igw is None:
        return {'status': 'NOT_PROVISIONED', 'vcn': vcn['display-name'], 'detail': f'Internet Gateway {IGW_NAME} not found.'}
    enabled = bool(igw.get('is-enabled'))
    return {
        'status': 'ONLINE' if enabled else 'OFFLINE_CUT',
        'is_enabled': enabled,
        'vcn': vcn['display-name'],
        'internet_gateway': igw['display-name'],
        'lifecycle_state': igw.get('lifecycle-state'),
    }


def cmd_killswitch(tenancy, action):
    vcns = run_oci('network', 'vcn', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    vcn = next((v for v in vcns if v.get('display-name') == VCN_NAME and v.get('lifecycle-state') != 'TERMINATED'), None)
    igws = (
        run_oci('network', 'internet-gateway', 'list', '--compartment-id', tenancy, '--vcn-id', vcn['id'], '--all').get('data', [])
        if vcn else []
    )
    vcn, igw = find_target_igw(vcns, igws)
    if action == 'status':
        print(json.dumps(format_igw_status(vcn, igw), indent=2))
        return
    if vcn is None or igw is None:
        raise RuntimeError(f'Cannot toggle kill-switch: {VCN_NAME}/{IGW_NAME} is not provisioned yet.')
    enabled = action == 'on'
    updated = run_oci(
        'network', 'internet-gateway', 'update',
        '--ig-id', igw['id'], '--is-enabled', 'true' if enabled else 'false',
    ).get('data', {})
    if bool(updated.get('is-enabled')) != enabled:
        raise RuntimeError('OCI returned unexpected Internet Gateway state after update.')
    summary = format_igw_status(vcn, updated)
    summary['action'] = 'ENABLED_INTERNET' if enabled else 'CUT_INTERNET_EGRESS_ZERO'
    print(json.dumps(summary, indent=2))


# --- Always Free Cost Audit & Capacity ---

def evaluate_audit(regions, instances, volumes, nat_gateways, load_balancers, bucket_bytes, budgets):
    violations = []
    region_names = [r.get('region-name') for r in regions]
    if region_names != [REGION]:
        violations.append(f'Unexpected subscribed regions: {region_names} (expected only [{REGION}]).')

    active_insts = [i for i in instances if i.get('lifecycle-state') not in ('TERMINATED', 'TERMINATING')]
    total_ocpu, total_ram = 0.0, 0.0
    for inst in active_insts:
        if inst.get('shape') != 'VM.Standard.A1.Flex':
            violations.append(f'Non-A1 compute instance found: {inst.get("display-name")} ({inst.get("shape")}).')
            continue
        cfg = inst.get('shape-config') or {}
        total_ocpu += float(cfg.get('ocpus') or 0)
        total_ram += float(cfg.get('memory-in-gbs') or 0)
    if total_ocpu > MAX_A1_OCPUS or total_ram > MAX_A1_RAM_GB:
        violations.append(f'A1 allocation exceeds Always Free: {total_ocpu} OCPU / {total_ram} GB.')

    active_vols = [v for v in volumes if v.get('lifecycle-state') not in ('TERMINATED', 'TERMINATING')]
    total_gb = sum(int(v.get('size-in-gbs') or 0) for v in active_vols)
    if total_gb > MAX_STORAGE_GB:
        violations.append(f'Total boot/block volume {total_gb} GB exceeds Always Free {MAX_STORAGE_GB} GB.')
    for vol in active_vols:
        vpu = vol.get('vpus-per-gb')
        if vpu is not None and int(vpu) != REQUIRED_VPU:
            violations.append(f'Volume {vol.get("display-name")} has VPU={vpu} (must be {REQUIRED_VPU}).')

    active_nats = [n for n in nat_gateways if n.get('lifecycle-state') not in ('TERMINATED', 'TERMINATING')]
    if active_nats:
        violations.append(f'Paid NAT Gateway(s) detected: {len(active_nats)}.')

    active_lbs = [lb for lb in load_balancers if lb.get('lifecycle-state') not in ('TERMINATED', 'TERMINATING')]
    if len(active_lbs) > 1:
        violations.append(f'More than 1 Load Balancer detected: {len(active_lbs)}.')
    for lb in active_lbs:
        max_mbps = int((lb.get('shape-details') or {}).get('maximum-bandwidth-in-mbps') or 0)
        if max_mbps > 10:
            violations.append(f'Load Balancer {lb.get("display-name")} bandwidth {max_mbps} Mbps > 10 Mbps.')

    if bucket_bytes > MAX_OBJECT_STORAGE_BYTES:
        violations.append(f'Object Storage usage {bucket_bytes} bytes exceeds 5 GiB conservative guard.')

    has_guard_budget = any(
        b.get('lifecycle-state') == 'ACTIVE' and float(b.get('amount') or 999) <= 1.0
        for b in budgets
    )
    if not has_guard_budget:
        violations.append('No active <= $1.00 OCI Budget Alert configured yet.')

    return {
        'passed': len(violations) == 0,
        'violations': violations,
        'summary': {
            'regions': region_names,
            'active_instances': len(active_insts),
            'a1_ocpus': total_ocpu,
            'a1_ram_gb': total_ram,
            'volume_gb': total_gb,
            'nat_gateways': len(active_nats),
            'load_balancers': len(active_lbs),
            'object_storage_bytes': bucket_bytes,
            'has_1usd_budget': has_guard_budget,
        },
    }


def cmd_audit(tenancy):
    regions = run_oci('iam', 'region-subscription', 'list', '--tenancy-id', tenancy).get('data', [])
    instances = run_oci('compute', 'instance', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    boot_vols = run_oci('bv', 'boot-volume', 'list', '--compartment-id', tenancy, '--availability-domain', HOME_AD, '--all').get('data', [])
    block_vols = run_oci('bv', 'volume', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    nat_gws = run_oci('network', 'nat-gateway', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    lbs = run_oci('lb', 'load-balancer', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    budgets = run_oci('budgets', 'budget', 'budget', 'list', '--compartment-id', tenancy, '--all').get('data', [])

    ns = run_oci('os', 'ns', 'get', '--compartment-id', tenancy).get('data')
    bucket_bytes = 0
    if ns:
        buckets = run_oci('os', 'bucket', 'list', '--namespace-name', ns, '--compartment-id', tenancy, '--all').get('data', [])
        for b in buckets:
            details = run_oci('os', 'bucket', 'get', '--namespace-name', ns, '--bucket-name', b['name'], '--fields', 'approximateSize').get('data', {})
            bucket_bytes += int(details.get('approximate-size') or 0)

    report = evaluate_audit(regions, instances, boot_vols + block_vols, nat_gws, lbs, bucket_bytes, budgets)
    print(json.dumps(report, indent=2))
    if not report['passed']:
        sys.exit(2)


def cmd_capacity(tenancy):
    fd_shapes = [
        {'faultDomain': fd, 'instanceShape': 'VM.Standard.A1.Flex', 'instanceShapeConfig': {'ocpus': 1, 'memoryInGBs': 6}}
        for fd in ('FAULT-DOMAIN-1', 'FAULT-DOMAIN-2', 'FAULT-DOMAIN-3')
    ]
    rep = run_oci(
        'compute', 'compute-capacity-report', 'create',
        '--compartment-id', tenancy,
        '--availability-domain', HOME_AD,
        '--shape-availabilities', json.dumps(fd_shapes),
    ).get('data', {})
    rows = [
        {'fault_domain': x.get('fault-domain'), 'shape': x.get('instance-shape'), 'status': x.get('availability-status')}
        for x in rep.get('shape-availabilities', [])
    ]
    print(json.dumps({'availability_domain': HOME_AD, 'results': rows}, indent=2))


def cmd_setup_budget(tenancy, email):
    existing = run_oci('budgets', 'budget', 'budget', 'list', '--compartment-id', tenancy, '--all').get('data', [])
    found = next((b for b in existing if b.get('display-name') == BUDGET_NAME and b.get('lifecycle-state') == 'ACTIVE'), None)
    if found is not None:
        print(json.dumps({'budget': BUDGET_NAME, 'status': 'ALREADY_EXISTS', 'amount': found.get('amount')}, indent=2))
        return
    created = run_oci(
        'budgets', 'budget', 'budget', 'create',
        '--compartment-id', tenancy, '--display-name', BUDGET_NAME,
        '--description', 'TestTap Zero-Cost Guard ($1/month threshold)',
        '--amount', '1', '--reset-period', 'MONTHLY',
        '--target-type', 'COMPARTMENT', '--targets', json.dumps([tenancy]),
    ).get('data', {})
    for rule_name, rule_type, threshold, msg in (
        ('actual-1-cent', 'ACTUAL', '1', 'ALERT: TestTap OCI actual spend reached >= $0.01!'),
        ('forecast-1-dollar', 'FORECAST', '100', 'ALERT: TestTap OCI forecasted spend reached >= $1.00!'),
    ):
        run_oci(
            'budgets', 'budget', 'alert-rule', 'create',
            '--budget-id', created['id'], '--display-name', rule_name,
            '--type', rule_type, '--threshold', threshold,
            '--threshold-type', 'PERCENTAGE', '--recipients', email, '--message', msg,
        )
    print(json.dumps({'budget': BUDGET_NAME, 'status': 'CREATED', 'amount_usd': 1, 'alert_rules': 2}, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('audit', help='Read-only Always Free compliance audit')
    sub.add_parser('capacity', help='Read-only Singapore A1 capacity report across all 3 fault domains')
    ks_p = sub.add_parser('killswitch', help='Toggle testtap-internet Internet Gateway ON/OFF')
    ks_p.add_argument('action', choices=['status', 'off', 'on'])
    b_p = sub.add_parser('setup-budget', help='Create $1/month OCI Budget with $0.01 & $1 alerts')
    b_p.add_argument('--email', required=True)
    args = parser.parse_args(argv)
    try:
        tenancy = read_tenancy()
        if args.command == 'audit':
            cmd_audit(tenancy)
        elif args.command == 'capacity':
            cmd_capacity(tenancy)
        elif args.command == 'killswitch':
            cmd_killswitch(tenancy, args.action)
        elif args.command == 'setup-budget':
            cmd_setup_budget(tenancy, args.email)
    except RuntimeError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
