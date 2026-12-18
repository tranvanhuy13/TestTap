variable "compartment_ocid" {
  description = "Root compartment of the verified Free Tier tenancy."
  type        = string
}

variable "admin_cidr" {
  description = "Administrator public IPv4 /32; the only permitted ingress."
  type        = string
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && try(tonumber(split("/", var.admin_cidr)[1]) == 32, false)
    error_message = "SSH must be limited to one administrator IPv4 /32."
  }
}

variable "availability_domain" {
  description = "Verified availability domain in Singapore."
  type        = string
}

variable "image_ocid" {
  description = "Pinned Canonical Ubuntu 24.04 ARM platform image."
  type        = string
}

variable "ssh_public_key" {
  description = "Previously approved dedicated public key only, never a private key."
  type        = string
  validation {
    condition     = can(regex("^ssh-(rsa|ed25519) [A-Za-z0-9+/=]+", trimspace(var.ssh_public_key)))
    error_message = "Provide an OpenSSH RSA or Ed25519 public key."
  }
}
