"""Verify a capacity retry preserves the existing stack and its network state."""
from orm_plan_policy import ALLOWED


NETWORK = ALLOWED - {'oci_core_instance.testtap'}


def validate_resume(deployment, previous_job, state, active_jobs, current_cidr, variables):
    if deployment.get('attempt_history'):
        raise ValueError('One capacity retry per reviewed deployment; inspect before another attempt.')
    if previous_job.get('stack-id') != deployment['stack_id']:
        raise ValueError('Previous Apply belongs to a different stack.')
    if previous_job.get('lifecycle-state') != 'FAILED':
        raise ValueError('Only a failed Apply may be resumed.')
    if active_jobs:
        raise ValueError('A Resource Manager job is still active.')
    if current_cidr != variables['admin_cidr']:
        raise ValueError('Administrator IPv4 changed; review the firewall update separately.')
    observed = set()
    for resource in state.get('resources', []):
        if resource.get('mode') == 'data':
            continue
        if resource.get('module') or len(resource.get('instances', [])) != 1:
            raise ValueError('Unexpected module or instance count in existing state.')
        observed.add(resource['type'] + '.' + resource['name'])
    if observed != NETWORK:
        raise ValueError('State must contain exactly the five existing network resources and no VM.')


def validate_resume_plan(plan):
    observed = set()
    for resource in plan.get('resource_changes', []):
        if resource.get('mode') == 'data':
            continue
        address = resource['address']
        observed.add(address)
        expected = ['no-op'] if address in NETWORK else ['create']
        if address not in ALLOWED or resource['change']['actions'] != expected:
            raise ValueError('Capacity retry must preserve networks and only create the VM.')
    if observed != ALLOWED:
        raise ValueError('Retry plan does not contain the exact reviewed resource set.')
