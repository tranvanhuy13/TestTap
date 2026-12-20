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
  project     = "testtap"
  environment = "prod"
  name_prefix = "testtap"

  tags = {
    project     = local.project
    environment = local.environment
    layer       = "deployment"
    managed_by  = "terraform"
    cost_policy = "always-free-zero"
  }

  # Minimal cloud-init for VM App: install Docker Engine + Compose plugin on Ubuntu 24.04 ARM.
  app_cloud_init = <<-EOF
    #cloud-config
    package_update: true
    packages:
      - ca-certificates
      - curl
      - docker.io
      - docker-compose-v2
    runcmd:
      - systemctl enable --now docker
      - usermod -aG docker ubuntu
      - mkdir -p /opt/testtap/deploy
      - chown -R ubuntu:ubuntu /opt/testtap
  EOF
}

module "network_edge" {
  source = "../../../modules/network-edge"

  compartment_ocid    = var.compartment_ocid
  name_prefix         = local.name_prefix
  dns_label           = "testtap"
  admin_cidr          = var.admin_cidr
  enable_public_https = var.enable_public_https
  tags                = local.tags
}

module "app_host" {
  source = "../../../modules/app-host"

  compartment_ocid        = var.compartment_ocid
  availability_domain     = var.availability_domain
  display_name            = "${local.name_prefix}-app-${local.environment}"
  hostname_label          = "app"
  subnet_id               = module.network_edge.public_subnet_id
  assign_public_ip        = true
  nsg_ids                 = module.network_edge.app_nsg_ids
  image_ocid              = var.image_ocid
  ssh_public_key          = var.ssh_public_key
  ocpus                   = var.app_ocpus
  memory_in_gbs           = var.app_memory_in_gbs
  boot_volume_size_in_gbs = var.app_boot_volume_size_in_gbs
  user_data_base64        = base64encode(local.app_cloud_init)
  tags                    = merge(local.tags, { role = "app" })
}

module "db_host" {
  source = "../../../modules/app-host"

  compartment_ocid        = var.compartment_ocid
  availability_domain     = var.availability_domain
  display_name            = "${local.name_prefix}-db-${local.environment}"
  hostname_label          = "db"
  subnet_id               = module.network_edge.private_subnet_id
  assign_public_ip        = false
  nsg_ids                 = module.network_edge.db_nsg_ids
  image_ocid              = var.image_ocid
  ssh_public_key          = var.ssh_public_key
  ocpus                   = var.db_ocpus
  memory_in_gbs           = var.db_memory_in_gbs
  boot_volume_size_in_gbs = var.db_boot_volume_size_in_gbs
  tags                    = merge(local.tags, { role = "db" })
}
