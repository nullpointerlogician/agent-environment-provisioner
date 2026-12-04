output "target_endpoint" {
  value       = "http://${digitalocean_droplet.hermes.ipv4_address}:${var.ingress_port}"
  description = "Hermes Agent API endpoint"
}

output "data_dir" {
  value       = var.data_dir
  description = "Persistent workspace directory"
}

output "hermes_image" {
  value       = var.hermes_image
  description = "Hermes Agent Docker image"
}

output "droplet_id" {
  value       = digitalocean_droplet.hermes.id
  description = "DigitalOcean Droplet ID"
}

output "ip_address" {
  value       = digitalocean_droplet.hermes.ipv4_address
  description = "DigitalOcean Droplet public IPv4 address"
}
