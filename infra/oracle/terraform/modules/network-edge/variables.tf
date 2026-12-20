variable "compartment_ocid" {
  description = "Compartment OCID hosting the VCN and NSGs."
  type        = string
}

variable "name_prefix" {
  description = "Resource naming prefix (e.g. testtap)."
  type        = string
}

variable "dns_label" {
  description = "Alphanumeric VCN DNS label (max 15 chars)."
  type        = string
}

variable "vcn_cidr" {
  description = "CIDR block for the VCN."
  type        = string
  default     = "10.42.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public subnet (VM App)."
  type        = string
  default     = "10.42.1.0/24"
}

variable "private_subnet_cidr" {
  description = "CIDR block for the private subnet (VM DB, zero public IP)."
  type        = string
  default     = "10.42.2.0/24"
}

variable "admin_cidr" {
  description = "Administrator public IPv4 /32 allowed for SSH TCP 22."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && try(tonumber(split("/", var.admin_cidr)[1]) == 32, false)
    error_message = "SSH ingress must be restricted to a single administrator IPv4 /32."
  }
}

variable "enable_public_https" {
  description = "Opt-in flag to attach a public HTTPS 443 NSG (keep false for SSH-only internal preview)."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Standard freeform tags applied to all network resources."
  type        = map(string)
  default     = {}
}
