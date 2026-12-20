terraform {
  required_version = ">= 1.5.0, < 2.0.0"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 10.0.0, < 11.0.0"
    }
  }
}

data "oci_core_services" "all_oci_services" {
  filter {
    name   = "name"
    values = ["All .* Services In Oracle Services Network"]
    regex  = true
  }
}

resource "oci_core_vcn" "this" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = [var.vcn_cidr]
  display_name   = "${var.name_prefix}-vcn"
  dns_label      = var.dns_label
  freeform_tags  = var.tags
}

resource "oci_core_internet_gateway" "this" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-internet"
  enabled        = true
  freeform_tags  = var.tags

  # Allow emergency killswitch.sh off/on without Terraform fighting back on plan/apply.
  lifecycle {
    ignore_changes = [enabled]
  }
}

# Always Free ($0): lets private subnet hosts reach OCI Object Storage privately without a paid NAT Gateway.
resource "oci_core_service_gateway" "this" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-service-gw"
  freeform_tags  = var.tags

  services {
    service_id = data.oci_core_services.all_oci_services.services[0].id
  }
}

resource "oci_core_route_table" "public" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-public-route"
  freeform_tags  = var.tags

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.this.id
  }
}

resource "oci_core_route_table" "private" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-private-route"
  freeform_tags  = var.tags

  route_rules {
    destination       = data.oci_core_services.all_oci_services.services[0].cidr_block
    destination_type  = "SERVICE_CIDR_BLOCK"
    network_entity_id = oci_core_service_gateway.this.id
  }
}

# Subnet-level default-deny security list; workload traffic is controlled strictly by NSGs below.
resource "oci_core_security_list" "default_deny" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-subnet-deny-all"
  freeform_tags  = var.tags
}

resource "oci_core_subnet" "public" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.this.id
  cidr_block                 = var.public_subnet_cidr
  display_name               = "${var.name_prefix}-public-subnet"
  dns_label                  = "public"
  security_list_ids          = [oci_core_security_list.default_deny.id]
  route_table_id             = oci_core_route_table.public.id
  prohibit_public_ip_on_vnic = false
  freeform_tags              = var.tags
}

resource "oci_core_subnet" "private" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.this.id
  cidr_block                 = var.private_subnet_cidr
  display_name               = "${var.name_prefix}-private-subnet"
  dns_label                  = "private"
  security_list_ids          = [oci_core_security_list.default_deny.id]
  route_table_id             = oci_core_route_table.private.id
  prohibit_public_ip_on_vnic = true
  freeform_tags              = var.tags
}

resource "oci_core_network_security_group" "ssh_admin" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-nsg-app-admin"
  freeform_tags  = var.tags
}

resource "oci_core_network_security_group_security_rule" "ssh_ingress" {
  network_security_group_id = oci_core_network_security_group.ssh_admin.id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = var.admin_cidr
  source_type               = "CIDR_BLOCK"
  description               = "SSH tunnel from administrator IPv4 /32 only"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "all_egress" {
  network_security_group_id = oci_core_network_security_group.ssh_admin.id
  direction                 = "EGRESS"
  protocol                  = "all"
  destination               = "0.0.0.0/0"
  destination_type          = "CIDR_BLOCK"
  description               = "GHCR pulls, ACME Let's Encrypt, Google OIDC, and private DB traffic"
}

resource "oci_core_network_security_group" "https_gateway" {
  count          = var.enable_public_https ? 1 : 0
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-nsg-https-gateway"
  freeform_tags  = var.tags
}

resource "oci_core_network_security_group_security_rule" "http_acme_ingress" {
  count                     = var.enable_public_https ? 1 : 0
  network_security_group_id = oci_core_network_security_group.https_gateway[0].id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  description               = "Public HTTP 80 for Caddy ACME HTTP-01 challenge and HTTPS redirect"

  tcp_options {
    destination_port_range {
      min = 80
      max = 80
    }
  }
}

resource "oci_core_network_security_group_security_rule" "https_ingress" {
  count                     = var.enable_public_https ? 1 : 0
  network_security_group_id = oci_core_network_security_group.https_gateway[0].id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = "0.0.0.0/0"
  source_type               = "CIDR_BLOCK"
  description               = "Public HTTPS 443 for Vercel API gateway (admin blocked at Caddy)"

  tcp_options {
    destination_port_range {
      min = 443
      max = 443
    }
  }
}

# Isolated database NSG: zero Internet ingress; only VM App NSG may reach MySQL 3306 or SSH 22.
resource "oci_core_network_security_group" "db_private" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.this.id
  display_name   = "${var.name_prefix}-nsg-db-private"
  freeform_tags  = var.tags
}

resource "oci_core_network_security_group_security_rule" "db_mysql_from_app" {
  network_security_group_id = oci_core_network_security_group.db_private.id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = oci_core_network_security_group.ssh_admin.id
  source_type               = "NETWORK_SECURITY_GROUP"
  description               = "MySQL 3306 strictly from App host NSG"

  tcp_options {
    destination_port_range {
      min = 3306
      max = 3306
    }
  }
}

resource "oci_core_network_security_group_security_rule" "db_ssh_from_app" {
  network_security_group_id = oci_core_network_security_group.db_private.id
  direction                 = "INGRESS"
  protocol                  = "6"
  source                    = oci_core_network_security_group.ssh_admin.id
  source_type               = "NETWORK_SECURITY_GROUP"
  description               = "SSH ProxyJump from App host NSG only"

  tcp_options {
    destination_port_range {
      min = 22
      max = 22
    }
  }
}

resource "oci_core_network_security_group_security_rule" "db_egress_vcn" {
  network_security_group_id = oci_core_network_security_group.db_private.id
  direction                 = "EGRESS"
  protocol                  = "all"
  destination               = var.vcn_cidr
  destination_type          = "CIDR_BLOCK"
  description               = "Internal VCN traffic"
}

resource "oci_core_network_security_group_security_rule" "db_egress_oci_services" {
  network_security_group_id = oci_core_network_security_group.db_private.id
  direction                 = "EGRESS"
  protocol                  = "6"
  destination               = data.oci_core_services.all_oci_services.services[0].cidr_block
  destination_type          = "SERVICE_CIDR_BLOCK"
  description               = "Private encrypted backups to OCI Object Storage via Service Gateway ($0)"
}
