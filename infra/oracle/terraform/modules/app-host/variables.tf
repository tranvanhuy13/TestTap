variable "compartment_ocid" {
  description = "Compartment OCID hosting the compute instance."
  type        = string
}

variable "availability_domain" {
  description = "Verified availability domain in the home region."
  type        = string
}

variable "display_name" {
  description = "Display name for the OCI compute instance."
  type        = string
}

variable "hostname_label" {
  description = "DNS hostname label for the primary VNIC."
  type        = string
}

variable "subnet_id" {
  description = "OCID of the subnet for the primary VNIC."
  type        = string
}

variable "nsg_ids" {
  description = "List of Network Security Group OCIDs attached to the primary VNIC."
  type        = list(string)
}

variable "assign_public_ip" {
  description = "Whether to assign an ephemeral public IPv4 (true for App host, false for Private DB host)."
  type        = bool
  default     = true
}

variable "user_data_base64" {
  description = "Optional base64-encoded cloud-init script executed on first boot."
  type        = string
  default     = ""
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
    error_message = "Provide a valid OpenSSH RSA or Ed25519 public key."
  }
}

variable "ocpus" {
  description = "Always Free A1 OCPU count (1..4)."
  type        = number
  default     = 1

  validation {
    condition     = var.ocpus >= 1 && var.ocpus <= 4
    error_message = "OCPUs must remain within the Always Free A1 limit (1..4)."
  }
}

variable "memory_in_gbs" {
  description = "Always Free A1 memory in GB (6..24)."
  type        = number
  default     = 6

  validation {
    condition     = var.memory_in_gbs >= 6 && var.memory_in_gbs <= 24
    error_message = "Memory must remain within the Always Free A1 limit (6..24 GB)."
  }
}

variable "boot_volume_size_in_gbs" {
  description = "Boot volume size in GB (50..200 within Always Free total)."
  type        = number
  default     = 50

  validation {
    condition     = var.boot_volume_size_in_gbs >= 50 && var.boot_volume_size_in_gbs <= 200
    error_message = "Boot volume size must remain within Always Free bounds (50..200 GB)."
  }
}

variable "tags" {
  description = "Standard freeform tags applied to the instance."
  type        = map(string)
  default     = {}
}
