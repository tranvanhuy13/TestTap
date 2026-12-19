"""Run Terraform in OCI Resource Manager through OCI CLI, without UI automation."""
import argparse
import configparser
import hashlib
import ipaddress
import json
from pathlib import Path
import subprocess
from urllib.request import urlopen

from orm_plan_policy import validate_plan
from resume_policy import validate_resume, validate_resume_plan

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / 'artifacts/oracle/resource-manager'
CONFIG = ROOT / 'artifacts/oracle/private/oci/config'
CLI = ROOT / 'artifacts/oracle/cli-venv/Scripts/oci.exe'
REGION = 'ap-singapore-1'


def run(*arguments, json_output=True):
    command = [str(CLI), '--config-file', str(CONFIG), '--profile', 'TESTTAP',
               '--auth', 'security_token', '--region', REGION, '--no-retry', '--output', 'json', *arguments]
    result = subprocess.run(command, cwd=WORK, capture_output=True, text=True)
    if result.returncode:
        # Keep raw diagnostic output local; never echo config, tokens or request data.
        (WORK / 'last-cli-error.log').write_text(result.stderr, encoding='utf-8')
        raise RuntimeError('OCI CLI failed; inspect the local private diagnostic log.')
    if not json_output:
        return None
    if result.stdout.strip():
        return json.loads(result.stdout)
    # OCI CLI emits no JSON for an empty paginated list.
    if 'list' in arguments and '--all' in arguments:
        return {'data': []}
    raise RuntimeError('OCI CLI returned an empty response for a non-list request.')


def save(name, value):
    (WORK / name).write_text(json.dumps(value, indent=2), encoding='utf-8')


def load(name):
    return json.loads((WORK / name).read_text(encoding='utf-8'))


def prepare():
    config = configparser.ConfigParser()
    if not config.read(CONFIG) or not config.has_section('TESTTAP'):
        raise RuntimeError('Complete OCI CLI authentication first; no session config found.')
    tenancy = config['TESTTAP']['tenancy']
    subscriptions = run('iam', 'region-subscription', 'list', '--tenancy-id', tenancy)['data']
    if not any(x['is-home-region'] and x['region-name'] == REGION for x in subscriptions):
        raise RuntimeError('Singapore is not the authenticated tenancy home region.')
    tenancy_details = run('iam', 'tenancy', 'get', '--tenancy-id', tenancy)['data']
    if tenancy_details['name'] != 'tranvantri2000':
        raise RuntimeError('Authenticated tenancy differs from the user-approved tenancy.')
    stacks = run('resource-manager', 'stack', 'list', '--compartment-id', tenancy, '--all')['data']
    matches = [x for x in stacks if x['display-name'] == 'testtap-infrastructure' and x['lifecycle-state'] != 'DELETED']
    if matches:
        raise RuntimeError('Existing deployment stack found; inspect/reuse its state instead of creating a duplicate.')
    instances = run('compute', 'instance', 'list', '--compartment-id', tenancy, '--all')['data']
    vcns = run('network', 'vcn', 'list', '--compartment-id', tenancy, '--all')['data']
    if any(x.get('display-name', '').startswith('testtap') and x['lifecycle-state'] != 'TERMINATED' for x in instances):
        raise RuntimeError('Existing TestTap instance found; manual state reconciliation required.')
    if any(x.get('display-name', '').startswith('testtap') for x in vcns):
        raise RuntimeError('Existing TestTap VCN found; do not create a duplicate.')
    quota = run('limits', 'resource-availability', 'get', '--compartment-id', tenancy,
                '--service-name', 'block-storage', '--limit-name', 'total-free-storage-gb-regional')['data']
    if quota.get('available') is None or quota['available'] < 50:
        raise RuntimeError('Less than 50 GB Always Free block volume capacity is verified.')
    a1 = run('limits', 'resource-availability', 'get', '--compartment-id', tenancy,
             '--service-name', 'compute', '--limit-name', 'standard-a1-core-regional-count')['data']
    if a1.get('used') != 0:
        raise RuntimeError('A1 is already in use; recalculate the shared Always Free allowance before deployment.')
    domains = run('iam', 'availability-domain', 'list', '--compartment-id', tenancy)['data']
    images = run('compute', 'image', 'list', '--compartment-id', tenancy,
                 '--operating-system', 'Canonical Ubuntu', '--operating-system-version', '24.04',
                 '--shape', 'VM.Standard.A1.Flex', '--sort-by', 'TIMECREATED', '--sort-order', 'DESC', '--all')['data']
    candidates = [x for x in images if x['display-name'].startswith('Canonical-Ubuntu-24.04-')
                  and 'aarch64' in x['display-name'] and x['lifecycle-state'] == 'AVAILABLE']
    if not domains or not candidates:
        raise RuntimeError('No verified availability domain or Ubuntu 24.04 ARM platform image.')
    with urlopen('https://api.ipify.org?format=json', timeout=20) as response:
        address = ipaddress.ip_address(json.load(response)['ip'])
    if address.version != 4 or not address.is_global:
        raise RuntimeError('Cannot verify the administrator public IPv4 address.')
    variables = {'compartment_ocid': tenancy, 'availability_domain': domains[0]['name'],
                 'image_ocid': candidates[0]['id'], 'admin_cidr': f'{address}/32',
                 'ssh_public_key': (ROOT / 'artifacts/oracle/private/testtap_oracle.pub').read_text().strip()}
    save('variables.json', variables)
    versions = run('resource-manager', 'stack', 'list-terraform-versions', '--compartment-id', tenancy)['data']
    items = versions.get('items', []) if isinstance(versions, dict) else versions
    selected = next((x['name'] for x in items if x.get('name') == '1.5.x'), None)
    if selected is None:
        raise RuntimeError('Verify a compatible Resource Manager Terraform version before proceeding.')
    digest = hashlib.sha256((WORK / 'testtap-infrastructure.zip').read_bytes()).hexdigest()
    save('context.json', {'compartment': tenancy, 'terraform_version': selected, 'bundle_sha256': digest,
                          'variables_sha256': hashlib.sha256((WORK / 'variables.json').read_bytes()).hexdigest(),
                          'image_name': candidates[0]['display-name'], 'free_volume_available_gb': quota['available']})
    print(json.dumps({'prepared': True, 'home_region': REGION, 'free_volume_available_gb': quota['available'],
                      'existing_testtap_resources': 0, 'image': candidates[0]['display-name'],
                      'terraform_version': selected, 'ssh_ingress': 'one administrator IPv4 /32'}))


def check_bundle(context):
    if hashlib.sha256((WORK / 'testtap-infrastructure.zip').read_bytes()).hexdigest() != context['bundle_sha256']:
        raise RuntimeError('Bundle changed after preparation; revalidate before submitting a job.')
    if hashlib.sha256((WORK / 'variables.json').read_bytes()).hexdigest() != context['variables_sha256']:
        raise RuntimeError('Variables changed after the verified inventory/image/quota snapshot.')


def plan():
    context = load('context.json')
    check_bundle(context)
    if (WORK / 'deployment.json').exists():
        raise RuntimeError('A stack/job is already recorded; inspect it before starting another job.')
    stack = run('resource-manager', 'stack', 'create', '--compartment-id', context['compartment'],
                '--display-name', 'testtap-infrastructure', '--description', 'TestTap Free Tier SSH-only internal preview',
                '--config-source', 'testtap-infrastructure.zip', '--variables', 'file://variables.json',
                '--terraform-version', context['terraform_version'])['data']
    deployment = {'stack_id': stack['id']}
    save('deployment.json', deployment)
    job = run('resource-manager', 'job', 'create-plan-job', '--stack-id', stack['id'],
              '--display-name', 'testtap-reviewed-plan')['data']
    deployment['plan_job_id'] = job['id']
    save('deployment.json', deployment)
    print(json.dumps({'stack_id': stack['id'], 'plan_job_id': job['id'], 'status': job['lifecycle-state']}))


def status():
    deployment = load('deployment.json')
    for kind in ('plan', 'apply'):
        identifier = deployment.get(f'{kind}_job_id')
        if identifier:
            job = run('resource-manager', 'job', 'get', '--job-id', identifier)['data']
            print(json.dumps({'job': kind, 'status': job['lifecycle-state'], 'failure': job.get('failure-details')}))


def resume_plan():
    context, deployment, variables = load('context.json'), load('deployment.json'), load('variables.json')
    check_bundle(context)
    stack = run('resource-manager', 'stack', 'get', '--stack-id', deployment['stack_id'])['data']
    if (stack['compartment-id'] != context['compartment'] or stack['variables'] != variables
            or stack['lifecycle-state'] != 'ACTIVE'):
        raise RuntimeError('Existing stack scope, variables or state differs from the reviewed deployment.')
    previous = run('resource-manager', 'job', 'get', '--job-id', deployment['apply_job_id'])['data']
    logs = run('resource-manager', 'job', 'get-job-logs', '--job-id', deployment['apply_job_id'], '--all')['data']
    if not any('Out of host capacity' in x.get('message', '') for x in logs):
        raise RuntimeError('Previous failure is not a verified host capacity error.')
    jobs = run('resource-manager', 'job', 'list', '--stack-id', deployment['stack_id'],
               '--compartment-id', context['compartment'], '--all')['data']
    active = [x for x in jobs if x['lifecycle-state'] not in ('SUCCEEDED', 'FAILED', 'CANCELED')]
    run('resource-manager', 'stack', 'get-stack-tf-state', '--stack-id', deployment['stack_id'],
        '--file', 'resume-state.json', json_output=False)
    with urlopen('https://api.ipify.org?format=json', timeout=20) as response:
        address = ipaddress.ip_address(json.load(response)['ip'])
    validate_resume(deployment, previous, load('resume-state.json'), active, f'{address}/32', variables)
    quota = run('limits', 'resource-availability', 'get', '--compartment-id', context['compartment'],
                '--service-name', 'block-storage', '--limit-name', 'total-free-storage-gb-regional')['data']
    cores = run('limits', 'resource-availability', 'get', '--compartment-id', context['compartment'],
                '--service-name', 'compute', '--limit-name', 'standard-a1-core-regional-count')['data']
    instances = run('compute', 'instance', 'list', '--compartment-id', context['compartment'], '--all')['data']
    if quota.get('available', 0) < 50 or cores.get('used') != 0 or any(
            x['lifecycle-state'] != 'TERMINATED' and x.get('display-name', '').startswith('testtap') for x in instances):
        raise RuntimeError('Quota or instance inventory differs; do not retry allocation.')
    job = run('resource-manager', 'job', 'create-plan-job', '--stack-id', deployment['stack_id'],
              '--display-name', 'testtap-capacity-resume-plan')['data']
    deployment['attempt_history'] = [{k: deployment[k] for k in ('plan_job_id', 'apply_job_id')}]
    deployment.pop('apply_job_id')
    deployment['plan_job_id'] = job['id']
    save('deployment.json', deployment)
    print(json.dumps({'resume_plan': job['lifecycle-state'], 'existing_stack_preserved': True}))


def apply():
    context = load('context.json')
    check_bundle(context)
    deployment = load('deployment.json')
    if 'apply_job_id' in deployment:
        raise RuntimeError('Apply has already been submitted; inspect it before retrying.')
    job = run('resource-manager', 'job', 'get', '--job-id', deployment['plan_job_id'])['data']
    if job['lifecycle-state'] != 'SUCCEEDED':
        raise RuntimeError('A successful plan is required before Apply.')
    run('resource-manager', 'job', 'get-job-tf-plan', '--job-id', deployment['plan_job_id'],
        '--tf-plan-format', 'JSON', '--file', 'reviewed-plan.json', json_output=False)
    review = validate_plan(load('reviewed-plan.json'), load('variables.json'))
    if deployment.get('attempt_history'):
        validate_resume_plan(load('reviewed-plan.json'))
    save('plan-policy.json', review)
    job = run('resource-manager', 'job', 'create-apply-job', '--stack-id', deployment['stack_id'],
              '--execution-plan-strategy', 'FROM_PLAN_JOB_ID',
              '--execution-plan-job-id', deployment['plan_job_id'], '--display-name', 'testtap-reviewed-apply')['data']
    deployment['apply_job_id'] = job['id']
    save('deployment.json', deployment)
    print(json.dumps({'apply_job_id': job['id'], 'status': job['lifecycle-state'], 'policy': review}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['prepare', 'plan', 'status', 'apply', 'resume-plan'])
    phase = parser.parse_args().phase
    WORK.mkdir(parents=True, exist_ok=True)
    {'prepare': prepare, 'plan': plan, 'status': status, 'apply': apply, 'resume-plan': resume_plan}[phase]()
