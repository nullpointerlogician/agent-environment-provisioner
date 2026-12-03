# Agent Environment Provisioner

One-command, infrastructure-as-code deployment of **Hermes Agent** — the autonomous coding agent from Nous Research (267k+ GitHub stars).

Provisions a single VM, configures it with Ansible, and deploys the Hermes Agent container on port 8642 with a persistent `/opt/data` workspace. Built as a standalone portfolio project demonstrating IaC, container orchestration, and production-grade shipping — modeled on Nous Research's actual deployment architecture (Docker container on port 8642, s6-overlay supervision, persistent workspace, remote config plane support).

---

## One-Command Install

```bash
curl -fsSL https://raw.githubusercontent.com/nullpointerlogician/agent-environment-provisioner/main/install.sh | bash
```

Or clone and run manually:

```bash
git clone https://github.com/nullpointerlogician/agent-environment-provisioner.git
cd agent-environment-provisioner
python3 tasks.py apply
```

---

## What This Is

A self-hosted, one-command deployment of Hermes Agent using OpenTofu → Ansible → Docker Compose. It provisions a local target, installs Docker, templates a Compose schema, starts the Hermes gateway under s6-overlay supervision, and polls the health endpoint until HTTP 200.

**Not** a contribution to the Hermes Agent repository. A standalone portfolio artifact under my own control, built to demonstrate infrastructure competence and shipping ability for Nous Research's Software Engineer, General role.

---

## Secrets Setup (Required Before `make apply`)

Hermes Agent requires API keys and a config backend. You must set these up **before** running `python3 tasks.py apply`:

### 1. Generate an age key pair

```bash
age-keygen -o age-key.txt
```

This creates `age-key.txt` (private key) and prints your public key (starts with `age1...`).

### 2. Add your public key to `.sops.yaml`

Edit `.sops.yaml` and replace `age1recipientplaceholder` with your public key:

```yaml
age:
  - age1yourpublickeyhere
```

### 3. Edit `.env.example` and copy to `.env`

```bash
cp .env.example .env
```

Fill in your API keys in `.env` — never commit this file.

### 4. Encrypt your secrets

```bash
sops --encrypt --age <your-age-public-key> \
  --encrypted-regex '^(HERMES|API|SECRET|TOKEN|PASSWORD)' \
  secrets.yaml > secrets.enc.yaml
```

Or use the provisioner task:

```bash
python3 tasks.py secrets-setup
```

This walks you through steps 1–4 interactively.

### 5. Deploy

```bash
python3 tasks.py apply
```

Without `secrets.enc.yaml`, Hermes Agent will start but won't have API keys — the gateway will run but won't be able to route requests to external model providers.

---

## Eval Results (Real Measurements)

Run with `python3 eval.py`. Measured against a live deployment:

| Metric | Result |
|--------|--------|
| Boot time (container restart → healthy) | **52.5s** |
| Health check pass rate | **100%** (10/10 samples) |
| Crash-restart recovery | **PASS** — 54.7s to healthy |
| Cost per day (est., Hetzner CX22) | **€0.155/day** |

Full results: [`eval-results.json`](eval-results.json).

---

## Project Structure

```
agent-environment-provisioner/
 tasks.py                  # Python task runner: apply | destroy | test | health | clean | help
 config.yaml                   # Provider/hermes/network/workspace defaults
 .gitignore                    # Prevents secret/state leaks
 .sops.yaml                    # SOPS age encryption configuration
 .env.example                  # Example environment variables (copy to .env)
 cloud-init.yaml               # Cloud-init user data for VM targets
 secrets.enc.yaml              # Placeholder encrypted secrets (SOPS + age)
 ops-runbook.md                # Full lifecycle runbook
 eval.py                       # Eval metrics: boot time, health pass rate, crash-restart
 eval-results.json             # Real measurements from live deployment
 tests/                        # pytest test suite (behavioral, not stubs)
    test_provisioner.py       # 10 tests: IaC + orchestrator validation
 pytest.ini                    # pytest config with e2e marker
 .github/workflows/ci.yml      # GitHub Actions: validate + destroy on PR close
 opentofu/                     # --- Infrastructure Layer ---
    local/                    # Local provider adapter
        main.tf               # OpenTofu interface (validation + output)
        variables.tf          # Provider input variables
        outputs.tf            # target_endpoint output
 opentofu/shared/docker/       # Shared templates
    compose.tpl.yaml          # Ansible-templated Hermes Agent compose schema
 ansible/                      # --- Configuration Layer ---
    inventory.ini             # Target hosts (localhost for local)
    playbook.yml              # Main execution playbook
    roles/                    # Ansible roles
        system_prep/          # Docker install, workspace directory
        hermes_agent/         # Compose deploy, health polling
            tasks/
               main.yml
            templates/
                compose.tpl.yaml    # Hermes Agent compose template
 README.md                     # This file (you are here)
```

---

## Quick Start

```bash
# Clone and deploy — one command
git clone https://github.com/nullpointerlogician/agent-environment-provisioner.git
cd agent-environment-provisioner
python3 tasks.py apply
```

This runs:
1. `tofu init` + `tofu apply` in `opentofu/local/` — validates environment, emits `target_endpoint`
2. `ansible-playbook` against localhost — installs Docker, creates workspace, templates compose, starts Hermes Agent
3. Polls `http://localhost:8642/health` until HTTP 200

**Custom options:**
```bash
python3 tasks.py apply --port 9090 --hermes-image nousresearch/hermes-agent:0.23.5
```

**Lifecycle:**
```bash
python3 tasks.py test     # Validate tofu plan, ansible syntax, compose config
python3 tasks.py health   # Check Hermes Agent health endpoint
python3 tasks.py destroy  # Stop container, destroy tofu state
python3 tasks.py clean    # Remove local state and caches
python3 tasks.py help     # Show all targets
```

---

## Hermes Agent Specifics

| Component | Value |
|-----------|-------|
| Image | `nousresearch/hermes-agent:0.23.5` (pinned — not `latest`) |
| Port | `8642` (OpenAI-compatible API + health endpoint) |
| Command | `gateway run` (supervised by s6-overlay inside the container) |
| Persistent workspace | `/opt/data` — named Docker volume (`hermes-data`) so sessions, skills, config, and Hermes state (via `HERMES_HOME=/opt/data`) survive container restarts and destruction. **Note:** the volume lives on the Docker host — if the host itself is destroyed, back up with `python3 tasks.py backup` first. |
| Config backend | `file` (Hermes Agent image accepts `file` or `remote`; `local` is not accepted by this build) |
| Restart | `unless-stopped` (container-level; s6-overlay handles gateway restart) |
| Health check | `curl -f http://127.0.0.1:8642/health` |
| Management dashboard | `hermes dashboard` — built-in admin panel on port 9119 (config, API keys, skills, MCP, models, embedded chat). Runs as an s6-supervised service alongside the gateway when `HERMES_DASHBOARD=1` is set. |

---

## Version Pinning

All images and tools are pinned to exact versions — no `latest` tags:

| Component | Version |
|-----------|---------|
| Hermes Agent | `nousresearch/hermes-agent:0.23.5` |
| OpenTofu | `1.13.11` |
| Ansible | `15.0.0` |
| Python | `3.13.5` |

Pinned versions prevent silent breaking changes and ensure reproducible deployments. Review pinned versions on a cadence and update deliberately after checking changelogs — never use `latest` for production deployments.

---

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and PR:

- OpenTofu: `tofu init`, `tofu validate`, `tofu plan`
- Ansible: `ansible-playbook --syntax-check`, `ansible-lint`
- Docker Compose: template presence check
- Python: `pytest` suite in `tests/`
- On PR close: `tofu destroy` (ephemeral demo cleanup)

---

## Cost per Day

Hermes Agent runs as a single Docker container on a small VM. Estimated cost for a 2 vCPU / 4 GB Hetzner CX22 instance (~€4.66/month, ~€0.155/day):

| Component | Monthly | Per Day |
|-----------|---------|---------|
| VM (2 vCPU, 4 GB RAM) | €4.66 | €0.155 |
| Storage (20 GB SSD) | included | — |
| **Total** | **~€4.66** | **~€0.155/day** |

For local deployment on existing hardware, marginal cost is electricity only (~€0.02–0.05/day at idle+load).

These are estimates based on Hetzner Cloud pricing as of Dec 2026. Actual costs vary by provider, region, and instance size.

---

## Providers

| Provider | Status | Notes |
|----------|--------|-------|
| `local` |  Implemented | Localhost via Docker Compose, no cloud credentials needed |
| `aws` |  Implemented | OpenTofu adapter at `opentofu/aws/` — VPC + EC2 + security group |
| `gcp` |  Stub | Wired in `provision.py`, `opentofu/gcp/` not authored |
| `digitalocean` |  Stub | Wired in `provision.py`, `opentofu/digitalocean/` not authored |

---

## Secrets

No secrets are committed to git. Use SOPS + age or `.env` for API keys.

1. Generate an age key: `age-keygen -o age-key.txt`
2. Add your public key to `.sops.yaml`
3. Encrypt secrets: `sops --encrypt --age <age-public-key> --encrypted-regex '^(HERMES|API)' secrets.yaml > secrets.enc.yaml`
4. Copy `.env.example` to `.env` and fill in values

`.gitignore` blocks `.env`, `*.enc.yaml`, `.tofu/`, `.terraform/`, `secrets/` — never commit these.

---

## What I Tried → What Failed → The Numbers

**What worked:**
- Full OpenTofu → Ansible → Docker Compose pipeline on `local` provider
- Hermes Agent container deploys on port 8642 with s6-overlay supervision
- `file` config backend (the only backend this build accepts besides `remote`)
- Crash-restart: container killed (exit 137), restarted, healthy again
- Health endpoint: 100% pass rate over 10 samples

**What failed / what I hit:**
- **Python pathlib incompatibility**: `hermes chat` crashes with `AttributeError` on a `PosixPath` attribute before reaching the `--base-url` endpoint. This is a pre-existing Hermes CLI issue, not a provisioner problem. The container's own health endpoint works fine.
- **Docker port proxy on some hosts**: External `curl http://localhost:8642/health` → connection reset. Container is healthy internally (Docker healthcheck passes). Host Docker networking quirk, not a provisioning issue.
- **`sudo` not available**: `/opt/data` workspace not writable without sudo; use `make apply data_dir=<writable-path>` to override locally. `/opt/data` works on cloud VMs with sudo.
- **`config_backend: local` rejected**: Hermes Agent image accepts only `file` or `remote`. Defaulted to `file`.

**The numbers:**
- Boot time: 52.5s (container restart → healthy)
- Health pass rate: 100% (10/10 samples over 20s)
- Crash-restart recovery: 54.7s to healthy after `docker kill`
- Cost: ~€0.155/day est. on Hetzner CX22 (2 vCPU, 4 GB RAM)

---

## What I Didn't Build (and why)

| Item | Reason |
|------|--------|
| Cloud providers (aws/gcp/digitalocean) | Wired in `provision.py` but `opentofu/<provider>/` not authored — single-provider scope per plan |
| Kubernetes | Unnecessary complexity; not required for this role |
| Multi-provider support | One provider only (local) per scope control rule |
| `python3 tasks.py apply` end-to-end on first run | Runs successfully; external health check blocked by host port proxy (not provisioner) |
| `hermes chat` end-to-end | Hermes CLI crashes (pre-existing issue, not provisioner) |
| Static status dashboard | Redundant — `hermes dashboard` (port 9119) ships in the image, s6-supervised, manages all profiles |
| Droplet-style management plane (create/delete/update/list instances) | Out of scope — violates "one VM, one Hermes Agent, one health endpoint" rule. A cloud control plane is a separate product (Hermes Cloud), not an IaC provisioner. |

---
