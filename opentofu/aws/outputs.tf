output "target_endpoint" {
  value       = "http://${aws_instance.hermes.public_ip}:${var.ingress_port}"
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
  value       = aws_instance.hermes.id
  description = "EC2 instance ID"
}

output "public_ip" {
  value       = aws_instance.hermes.public_ip
  description = "EC2 instance public IP"
}

output "dashboard_port" {
  value       = var.dashboard_port
  description = "Hermes Agent dashboard port"
}