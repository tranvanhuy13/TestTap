output "instance_ocid" {
  value = oci_core_instance.testtap.id
}

output "public_ip" {
  description = "SSH-only endpoint restricted to administrator /32."
  value       = oci_core_instance.testtap.public_ip
}

output "private_ip" {
  value = oci_core_instance.testtap.private_ip
}

output "vcn_ocid" {
  value = oci_core_vcn.testtap.id
}
