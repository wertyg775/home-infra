terraform {
  required_version = ">= 1.7"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.122.0"
    }
  }
}

provider "proxmox" {
  endpoint = var.proxmox_endpoint
}

resource "proxmox_virtual_environment_vm" "nextcloud" {
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [clone]
  }

  node_name = var.nextcloud_proxmox_node
  vm_id     = 106
  name      = "nextcloud"

  clone {
    vm_id = 9102
  }

  on_boot = true
  started = true

  startup {
    order      = 3
    up_delay   = 15
    down_delay = 30
  }

  scsi_hardware = "virtio-scsi-single"
  boot_order    = ["scsi0"]

  cpu {
    cores = 2
    type  = "host"
  }

  memory {
    dedicated = 4096
  }

  agent {
    enabled = true
  }

  operating_system {
    type = "l26"
  }

  disk {
    datastore_id = "local-lvm"
    interface    = "scsi0"
    size         = 64
  }

  network_device {
    bridge      = "vmbr0"
    model       = "virtio"
    mac_address = var.nextcloud_mac_address != null && var.nextcloud_mac_address != "" ? var.nextcloud_mac_address : null
    firewall    = true
  }

  serial_device {
    device = "socket"
  }

  vga {
    type = "serial0"
  }

  # ide2 cloud-init drive is created and managed by this block.
  initialization {
    datastore_id = "local-lvm"
    interface    = "ide2"

    dns {
      servers = [var.pihole_ip, "1.1.1.1"]
    }

    ip_config {
      ipv4 {
        address = "${var.nextcloud_ip}/${var.lan_prefix_len}"
        gateway = var.lan_gateway
      }
    }

    user_account {
      username = var.vm_username
      keys     = [trimspace(file(pathexpand(var.nextcloud_ssh_public_key_path)))]
    }
  }
}
