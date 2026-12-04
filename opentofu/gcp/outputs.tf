output "target_endpoint" {
  value       = "http://${google_compute_instance.hermes.network_interface[0].access_config[0].nat_ip}:${var.ingress_port}"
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

output "instance_id" {
  value       = google_compute_instance.hermes.id
  description = "Compute Engine instance ID"
}

output "instance_name" {
  value       = google_compute_instance.hermes.name
  description = "Compute Engine instance name"
}

output "ip_address" {
  value       = google_compute_instance.hermes.network_interface[0].access_config[0].nat_ip
  description = "Compute Engine instance external IP address"
}
