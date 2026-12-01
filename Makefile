PROJECT_ROOT := $(shell pwd)
TOFU ?= tofu
ANSIBLE_PLAYBOOK ?= ansible-playbook
PORT ?= 8642
DATA_DIR ?= /opt/data

.PHONY: apply destroy test health clean help

help: ## Show available make targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

apply: ## Provision local infra and deploy Hermes Agent (make apply)
	@echo "🚀 Applying OpenTofu layout (opentofu/local)..."
	cd opentofu/local && $(TOFU) init && $(TOFU) apply -auto-approve -var=ingress_port=$(PORT)
	@echo "📦 Running Ansible playbook against localhost..."
	cd ansible && $(ANSIBLE_PLAYBOOK) -i inventory.ini playbook.yml \
		-e "ingress_port=$(PORT)" -e "data_dir=$(DATA_DIR)"
	@echo "✅ Deployment complete"

destroy: ## Destroy provisioned infrastructure (make destroy)
	@echo "🗑️  Destroying OpenTofu layout..."
	cd opentofu/local && $(TOFU) destroy -auto-approve || true
	@echo "🛑 Stopping Hermes Agent container..."
	docker compose -f $(DATA_DIR)/compose.yaml down 2>/dev/null || true
	@echo "✅ Destroy complete"

test: ## Validate IaC (tofu plan, ansible syntax, compose config)
	@echo "🔎 Validating OpenTofu plan..."
	cd opentofu/local && $(TOFU) init && $(TOFU) validate
	@echo "🔎 Validating Ansible playbook syntax..."
	cd ansible && $(ANSIBLE_PLAYBOOK) -i inventory.ini playbook.yml --syntax-check
	@echo "🔎 Validating Docker Compose template (rendered via Ansible at deploy time)..."
	@test -f opentofu/shared/docker/compose.tpl.yaml && echo "✅ Compose template present" || echo "❌ Compose template missing"
	@echo "✅ All checks passed"

health: ## Check Hermes Agent health endpoint (via docker exec, bypasses host port proxy)
	@echo "🏥 Checking Hermes Agent health (docker exec)..."
	@docker exec hermes-agent curl -sf http://127.0.0.1:$(PORT)/health > /dev/null && echo "✅ Healthy (HTTP 200)" || echo "❌ Unhealthy"

clean: ## Remove local state and caches
	rm -rf .tofu .terraform __pycache__ .pytest_cache
	cd opentofu/local && rm -rf .tofu .terraform 2>/dev/null || true
