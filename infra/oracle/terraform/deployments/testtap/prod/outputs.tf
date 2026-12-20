output "vcn_ocid" {
  description = "OCID of the TestTap VCN."
  value       = module.network_edge.vcn_id
}

output "internet_gateway_ocid" {
  description = "OCID of the Internet Gateway (controlled by killswitch.sh)."
  value       = module.network_edge.internet_gateway_id
}

output "service_gateway_ocid" {
  description = "OCID of the Always Free Service Gateway."
  value       = module.network_edge.service_gateway_id
}

output "app_instance_ocid" {
  description = "OCID of the TestTap application host (testtap-app)."
  value       = module.app_host.instance_ocid
}

output "app_public_ip" {
  description = "Public IPv4 of VM App (point api.testtap.io.vn A record here)."
  value       = module.app_host.public_ip
}

output "app_private_ip" {
  description = "Private IPv4 of VM App inside the VCN."
  value       = module.app_host.private_ip
}

output "db_instance_ocid" {
  description = "OCID of the isolated database host (testtap-db)."
  value       = module.db_host.instance_ocid
}

output "db_private_ip" {
  description = "Private IPv4 of VM DB (use in DATABASE_URL on VM App)."
  value       = module.db_host.private_ip
}
