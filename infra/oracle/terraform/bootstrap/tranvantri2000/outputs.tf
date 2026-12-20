output "budget_ocid" {
  description = "OCID of the monthly Always Free guard budget."
  value       = oci_budget_budget.zero_cost_guard.id
}

output "quota_ocid" {
  description = "OCID of the Compartment Quota hard-cap policy."
  value       = oci_limits_quota.always_free_cap.id
}
