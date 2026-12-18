locals {
  tags = {
    project     = "testtap"
    environment = "internal"
    managed_by  = "terraform-resource-manager"
  }
}

resource "oci_core_vcn" "testtap" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = ["10.42.0.0/16"]
  display_name   = "testtap-vcn"
  dns_label      = "testtap"
  freeform_tags  = local.tags
}

# User explicitly approved public IPv4/route and SSH restricted to one /32.
resource "oci_core_internet_gateway" "testtap" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.testtap.id
  display_name   = "testtap-internet"
  enabled        = true
  freeform_tags  = local.tags
}

resource "oci_core_route_table" "testtap" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.testtap.id
  display_name   = "testtap-route"
  freeform_tags  = local.tags
  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.testtap.id
  }
}

resource "oci_core_security_list" "testtap" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.testtap.id
  display_name   = "testtap-ssh-only"
  freeform_tags  = local.tags
  ingress_security_rules {
    protocol    = "6"
    source      = var.admin_cidr
    source_type = "CIDR_BLOCK"
    description = "SSH tunnel from administrator IPv4 only"
    tcp_options {
      min = 22
      max = 22
    }
  }
  egress_security_rules {
    protocol         = "all"
    destination      = "0.0.0.0/0"
    destination_type = "CIDR_BLOCK"
    description      = "Package updates, Google OIDC and approved source fetching"
  }
}

resource "oci_core_subnet" "testtap" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.testtap.id
  cidr_block                 = "10.42.1.0/24"
  display_name               = "testtap-private-subnet"
  dns_label                  = "internal"
  security_list_ids          = [oci_core_security_list.testtap.id]
  route_table_id             = oci_core_route_table.testtap.id
  prohibit_public_ip_on_vnic = false
  freeform_tags              = local.tags
}

resource "oci_core_instance" "testtap" {
  compartment_id      = var.compartment_ocid
  availability_domain = var.availability_domain
  display_name        = "testtap-internal"
  shape               = "VM.Standard.A1.Flex"
  freeform_tags       = local.tags
  shape_config {
    ocpus         = 1
    memory_in_gbs = 6
  }
  source_details {
    source_type             = "image"
    source_id               = var.image_ocid
    boot_volume_size_in_gbs = 50
    boot_volume_vpus_per_gb = 10
  }
  create_vnic_details {
    subnet_id        = oci_core_subnet.testtap.id
    assign_public_ip = true
    hostname_label   = "testtap"
  }
  metadata = {
    ssh_authorized_keys = trimspace(var.ssh_public_key)
  }
  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }
  lifecycle {
    prevent_destroy = true
  }
}
