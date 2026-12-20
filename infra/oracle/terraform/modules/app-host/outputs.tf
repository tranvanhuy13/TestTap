output "instance_ocid" {
  description = "OCID of the compute instance."
  value       = oci_core_instance.this.id
}

output "public_ip" {
  description = "Public IPv4 address of the instance primary VNIC."
  value       = oci_core_instance.this.public_ip
}

output "private_ip" {
  description = "Private IPv4 address of the instance primary VNIC."
  value       = oci_core_instance.this.private_ip
}
