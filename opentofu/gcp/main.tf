terraform {
  required_version = ">= 1.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# Google Cloud provider adapter: provisions a real Compute Engine VM running Hermes Agent.
#
# Resources:
#   - VPC network (auto subnet mode)
#   - Firewall: SSH (22), Hermes API (${var.ingress_port}), metrics (${var.dashboard_port})
#   - Compute Engine instance (${var.machine_type} by default, configurable, Ubuntu image)
#   - Startup script: installs Docker + Docker Compose, deploys Hermes Agent compose
#
# Output contract (matches local/aws/digitalocean adapters):
#   target_endpoint  = http://<external_ip>:${var.ingress_port}
#   data_dir         = ${var.data_dir}
#   hermes_image     = ${var.hermes_image}

resource "google_compute_network" "hermes" {
  name                    = "hermes-agent-vpc"
  auto_create_subnetworks = true

  description = "Hermes Agent VPC"
}

resource "google_compute_firewall" "hermes" {
  name    = "hermes-agent-firewall"
  network = google_compute_network.hermes.id

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }

  allow {
    protocol = "tcp"
    ports    = [tostring(var.ingress_port)]
  }

  allow {
    protocol = "tcp"
    ports    = [tostring(var.dashboard_port)]
  }

  allow {
    protocol = "icmp"
  }

  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["hermes-agent"]

  description = "Hermes Agent firewall"
}

resource "google_compute_instance" "hermes" {
  name         = "hermes-agent"
  machine_type = var.machine_type
  zone         = var.zone
  tags         = ["hermes-agent"]

  boot_disk {
    initialize_params {
      image = "ubuntu-2204-jammy-v20260108"
    }
  }

  network_interface {
    network = google_compute_network.hermes.id
    access_config {
      # Ephemeral external IP
    }
  }

  metadata_startup_script = <<-EOF
              #!/bin/bash
              apt-get update -y
              apt-get install -y docker.io docker-compose-v2 curl python3 python3-pip ansible
              systemctl enable docker
              systemctl start docker
              usermod -aG docker root
              mkdir -p ${var.data_dir}
              cd ${var.data_dir} && docker compose up -d
              EOF

  lifecycle {
    ignore_changes = [
      machine_type,
    ]
  }
}
