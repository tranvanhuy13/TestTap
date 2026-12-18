"""Reject Terraform plans outside the reviewed single-VM SSH-only deployment."""
import ipaddress

ALLOWED = {
    'oci_core_vcn.testtap', 'oci_core_internet_gateway.testtap',
    'oci_core_route_table.testtap', 'oci_core_security_list.testtap',
    'oci_core_subnet.testtap', 'oci_core_instance.testtap',
}


def validate_plan(plan, variables):
    network = ipaddress.ip_network(variables['admin_cidr'])
    if network.version != 4 or network.prefixlen != 32 or not network.network_address.is_global:
        raise ValueError('Administrator access must use a public IPv4 /32.')
    changes = plan.get('resource_changes', [])
    observed = set()
    for resource in changes:
        if resource.get('mode') == 'data':
            continue
        address = resource['address']
        observed.add(address)
        if address not in ALLOWED or resource['change']['actions'] not in (['create'], ['no-op']):
            raise ValueError('Plan contains unexpected resources, updates, replacements or deletions.')
        after = resource['change']['after']
        if address == 'oci_core_instance.testtap':
            if after['shape'] != 'VM.Standard.A1.Flex':
                raise ValueError('Only the reviewed A1 shape is allowed.')
            shape = after['shape_config'][0]
            boot = after['source_details'][0]
            if (float(shape['ocpus']) != 1 or float(shape['memory_in_gbs']) != 6
                    or float(boot['boot_volume_size_in_gbs']) != 50
                    or float(boot['boot_volume_vpus_per_gb']) != 10):
                raise ValueError('Compute or boot volume exceeds reviewed allocation.')
            if boot['source_id'] != variables['image_ocid']:
                raise ValueError('Image differs from the verified Ubuntu ARM image.')
            if after['metadata']['ssh_authorized_keys'].strip() != variables['ssh_public_key'].strip():
                raise ValueError('SSH key differs from the approved dedicated key.')
        if address == 'oci_core_security_list.testtap':
            rules = after.get('ingress_security_rules', [])
            if len(rules) != 1:
                raise ValueError('Exactly one SSH ingress rule is required.')
            rule = rules[0]
            ports = rule.get('tcp_options', [])
            if (rule.get('protocol') != '6' or rule.get('source') != variables['admin_cidr']
                    or len(ports) != 1 or ports[0].get('min') != 22 or ports[0].get('max') != 22):
                raise ValueError('Public ingress must be SSH 22 from the administrator /32 only.')
    if observed != ALLOWED:
        raise ValueError('Plan must describe exactly the six reviewed infrastructure resources.')
    return {'resources': len(observed), 'actions': 'create/no-op only', 'ingress': 'SSH 22 from administrator /32 only'}
