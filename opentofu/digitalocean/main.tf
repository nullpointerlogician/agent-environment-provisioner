terraform {
  required_version = ">= 1.0"
  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.0"
    }
  }
}

# DigitalOcean provider adapter: provisions a real Droplet running Hermes Agent.
#
# Resources:
#   - VPC (private networking for the Droplet)
#   - Firewall: SSH (22), Hermes API (${var.ingress_port}), metrics (${var.dashboard_port})
#   - Droplet (${var.size} by default, configurable, Ubuntu image)
#   - User-data: installs Docker + Docker Compose, deploys Hermes Agent compose
#
# Output contract (matches local/aws adapters):
#   target_endpoint  = http://<public_ip>:${var.ingress_port}
#   data_dir         = ${var.data_dir}
#   hermes_image     = ${var.hermes_image}

resource "digitalocean_vpc" "hermes" {
  name     = "hermes-agent-vpc"
  region   = var.region
  ip_range = "10.0.0.0/16"

  description = "Hermes Agent VPC"
}

resource "digitalocean_firewall" "hermes" {
  name = "hermes-agent-firewall"

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = tostring(var.ingress_port)
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = tostring(var.dashboard_port)
    source_addresses = ["0.0.0.0/0", "::/0"]
  }

  # Outbound: allow all
  outbound_rule {
    protocol              = "tcp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "1-65535"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }

  outbound_rule {
    protocol              = "icmp"
    destination_addresses = ["0.0.0.0/0", "::/0"]
  }
}

resource "digitalocean_droplet" "hermes" {
  image  = "ubuntu-22-04-x64"
  name   = "hermes-agent"
  region = var.region
  size   = var.size
  vpc_uuid = digitalocean_vpc.hermes.id

  user_data = <<-EOF
              #cloud-config
              package_update: true
              packages:
                - docker.io
                - docker-compose-v2
                - curl
                - python3
                - python3-pip
                - ansible
              runcmd:
                - systemctl enable docker
                - systemctl start docker
                - usermod -aG docker $${data_dir_user:-root}
                - mkdir -p ${var.data_dir}
                - cd ${var.data_dir} && docker compose up -d
              EOF

  tags = [
    "hermes-agent-droplet",
  ]
}
