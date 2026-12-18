terraform {
  required_version = ">= 1.5.0, < 2.0.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "10.0.0"
    }
  }
}

# Resource Manager injects authentication; never include a private API key.
provider "oci" {
  region = "ap-singapore-1"
}
