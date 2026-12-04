variable "do_token" {
  description = "DigitalOcean API token"
  type        = string
  sensitive   = true
}

variable "region" {
  description = "DigitalOcean region for deployment"
  type        = string
  default     = "nyc1"
}

variable "size" {
  description = "DigitalOcean Droplet size slug"
  type        = string
  default     = "s-1vcpu-1gb"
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
