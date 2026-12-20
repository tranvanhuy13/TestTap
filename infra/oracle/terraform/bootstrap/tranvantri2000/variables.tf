variable "tenancy_ocid" {
  description = "Root tenancy OCID for tranvantri2000."
  type        = string
}

variable "region" {
  description = "Verified OCI home region."
  type        = string
  default     = "ap-singapore-1"
}

variable "alert_email" {
  description = "Owner email address receiving OCI Budget alerts."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly budget threshold in USD (defaults to $1 Always Free guard)."
  type        = number
  default     = 1

  validation {
    condition     = var.monthly_budget_usd >= 1 && var.monthly_budget_usd <= 5
    error_message = "Monthly Always Free guard budget must be between $1 and $5 USD."
  }
}

variable "quota_statements" {
  description = "Verified OCI Compartment Quota statements hard-blocking paid services."
  type        = list(string)
  default = [
    "zero mysql quotas in tenancy",
    "zero database quotas in tenancy",
    "zero container-engine quotas in tenancy",
    "zero compute-core quotas in tenancy",
    "set compute-core quota standard-a1-core-count to 4 in tenancy",
    "set compute-core quota standard-a1-core-regional-count to 4 in tenancy",
    "zero compute-memory quotas in tenancy",
    "set compute-memory quota standard-a1-memory-count to 24 in tenancy",
    "set compute-memory quota standard-a1-memory-regional-count to 24 in tenancy",
    "zero block-storage quotas in tenancy",
    "set block-storage quota total-storage-gb to 200 in tenancy",
    "set block-storage quota volume-count to 4 in tenancy",
    "set block-storage quota backup-count to 5 in tenancy",
    "set load-balancer quota lb-flexible-bandwidth-sum to 10 in tenancy",
    "set load-balancer quota lb-flexible-count to 1 in tenancy",
  ]
}
