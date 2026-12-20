output "vcn_id" {
  description = "OCID of the VCN."
  value       = oci_core_vcn.this.id
}

output "internet_gateway_id" {
  description = "OCID of the Internet Gateway (controlled by killswitch.sh)."
  value       = oci_core_internet_gateway.this.id
}

output "service_gateway_id" {
  description = "OCID of the Always Free Service Gateway for private OCI Object Storage backups."
  value       = oci_core_service_gateway.this.id
}

output "public_subnet_id" {
  description = "OCID of the public subnet (VM App)."
  value       = oci_core_subnet.public.id
}

output "private_subnet_id" {
  description = "OCID of the private subnet (VM DB)."
  value       = oci_core_subnet.private.id
}

output "app_nsg_ids" {
  description = "List of NSG OCIDs to attach to the application host VNIC."
  value = concat(
    [oci_core_network_security_group.ssh_admin.id],
    var.enable_public_https ? [oci_core_network_security_group.https_gateway[0].id] : [],
  )
}

output "db_nsg_ids" {
  description = "List of NSG OCIDs to attach to the isolated database host VNIC."
  value       = [oci_core_network_security_group.db_private.id]
}
