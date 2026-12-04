variable "project" {
  description = "Google Cloud project ID"
  type        = string
}

variable "region" {
  description = "GCP region for deployment"
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "GCP zone for deployment"
  type        = string
  default     = "us-central1-a"
}

variable "machine_type" {
  description = "Compute Engine machine type"
  type        = string
  default     = "e2-medium"
}

variable "ingress_port" {
  description = "Host port exposed for the Hermes Agent API"
  type        = number
  default     = 8642
}

variable "data_dir" {
  description = "Persistent workspace directory mounted into the container"
  type        = string
  default     = "/opt/data"
}

variable "hermes_image" {
  description = "Hermes Agent Docker image"
  type        = string
  default     = "nousresearch/hermes-agent:0.23.5"
}

variable "config_backend" {
  description = "Hermes config backend: file or remote"
  type        = string
  default     = "remote"
}

variable "dashboard_port" {
  description = "Host port exposed for the Hermes Agent dashboard"
  type        = number
  default     = 9119
}
