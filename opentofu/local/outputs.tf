output "target_endpoint" {
  value       = "http://localhost:${var.ingress_port}"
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

output "dashboard_port" {
  value       = var.dashboard_port
  description = "Hermes Agent dashboard port"
}
