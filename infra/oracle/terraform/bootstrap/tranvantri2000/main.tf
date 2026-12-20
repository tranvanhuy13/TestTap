terraform {
  required_version = ">= 1.5.0, < 2.0.0"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "10.0.0"
    }
  }
}

provider "oci" {
  region = var.region
}

locals {
  tags = {
    tenancy     = "tranvantri2000"
    layer       = "bootstrap"
    managed_by  = "terraform-resource-manager"
    cost_policy = "always-free-zero"
  }
}

resource "oci_budget_budget" "zero_cost_guard" {
  compartment_id = var.tenancy_ocid
  display_name   = "testtap-zero-cost-guard"
  description    = "Always Free monthly budget guard ($${var.monthly_budget_usd} USD)."
  amount         = var.monthly_budget_usd
  reset_period   = "MONTHLY"
  target_type    = "COMPARTMENT"
  targets        = [var.tenancy_ocid]
  freeform_tags  = local.tags
}

resource "oci_budget_alert_rule" "actual_spend" {
  budget_id      = oci_budget_budget.zero_cost_guard.id
  display_name   = "actual-1-cent"
  type           = "ACTUAL"
  threshold      = 1
  threshold_type = "PERCENTAGE"
  recipients     = var.alert_email
  message        = "ALERT: TestTap OCI actual spend reached >= $0.01!"
  freeform_tags  = local.tags
}

resource "oci_budget_alert_rule" "forecast_spend" {
  budget_id      = oci_budget_budget.zero_cost_guard.id
  display_name   = "forecast-1-dollar"
  type           = "FORECAST"
  threshold      = 100
  threshold_type = "PERCENTAGE"
  recipients     = var.alert_email
  message        = "ALERT: TestTap OCI forecasted spend reached >= $1.00!"
  freeform_tags  = local.tags
}

resource "oci_limits_quota" "always_free_cap" {
  compartment_id = var.tenancy_ocid
  name           = "testtap-always-free-cap"
  description    = "Hard cap enforcing OCI Always Free bounds ($0). Fail rather than incur paid charges."
  statements     = var.quota_statements
  freeform_tags  = local.tags
}
