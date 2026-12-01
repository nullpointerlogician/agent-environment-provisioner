terraform {
  required_version = ">= 1.0"
}

# Local provider adapter: targets localhost (Docker host).
#
# For the local provider, OpenTofu does not provision a VM — the target is
# the machine running `provision.py`. OpenTofu's role here is to validate
# the environment (Docker reachable) and emit the standardized
# `target_endpoint` output that the rest of the pipeline consumes.
#
# Cloud providers (aws, gcp, digitalocean) replace this module with real
# VM resources; the Ansible playbook and `target_endpoint` output contract
# remain identical across providers.
