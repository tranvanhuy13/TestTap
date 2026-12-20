variable "compartment_ocid" {
  description = "Compartment OCID (or root tenancy OCID) hosting TestTap prod."
  type        = string
}

variable "region" {
  description = "Verified OCI home region."
  type        = string
  default     = "ap-singapore-1"
}

variable "availability_domain" {
  description = "Verified availability domain in Singapore."
  type        = string
}

variable "admin_cidr" {
  description = "Administrator public IPv4 /32 allowed for SSH TCP 22."
  type        = string

  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && try(tonumber(split("/", var.admin_cidr)[1]) == 32, false)
    error_message = "SSH must be limited to one administrator IPv4 /32."
  }
}

variable "image_ocid" {
  description = "Pinned Canonical Ubuntu 24.04 ARM platform image OCID."
  type        = string
}

variable "ssh_public_key" {
  description = "Dedicated OpenSSH RSA or Ed25519 public key (never a private key)."
  type        = string

  validation {
    condition     = can(regex("^ssh-(rsa|ed25519) [A-Za-z0-9+/=]+", trimspace(var.ssh_public_key)))
    error_message = "Provide an OpenSSH RSA or Ed25519 public key."
  }
}

variable "enable_public_https" {
  description = "Opt-in flag to open public TCP 80/443 on VM App NSG for Caddy Let's Encrypt & Vercel proxy."
  type        = bool
  default     = false
}

# Total across VM App + VM DB defaults to 2 OCPU / 12 GB RAM / 100 GB storage (50% of Always Free $0).
variable "app_ocpus" {
  description = "VM App A1 OCPU allocation."
  type        = number
  default     = 1
}

variable "app_memory_in_gbs" {
  description = "VM App A1 memory allocation in GB."
  type        = number
  default     = 6
}

variable "app_boot_volume_size_in_gbs" {
  description = "VM App boot volume size in GB."
  type        = number
  default     = 50
}

variable "db_ocpus" {
  description = "VM DB A1 OCPU allocation."
  type        = number
  default     = 1
}

variable "db_memory_in_gbs" {
  description = "VM DB A1 memory allocation in GB."
  type        = number
  default     = 6
}

variable "db_boot_volume_size_in_gbs" {
  description = "VM DB boot volume size in GB."
  type        = number
  default     = 50
}
