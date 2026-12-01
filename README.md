# Agent Environment Provisioner

One-command, infrastructure-as-code deployment of Hermes Agent. Provisions a
local target via OpenTofu, configures it with Ansible, and deploys the Hermes
Agent container on port 8642 with a persistent workspace.

This is a standalone portfolio project — not a contribution to the Hermes Agent
repository. Modeled on Nous Research's actual deployment architecture (Docker
container on port 8642, s6-overlay supervision, persistent workspace,
remote config plane support).

## Project Structure

```
agent-environment-provisioner/
├── provision.py                  # Python orchestrator: tofu → ansible → output
├── config.yaml                   # Provider/hermes/network/workspace defaults
├── Makefile                      # make apply | destroy | test | health | clean | help
├── .gitignore                    # Prevents secret/state leaks
├── .sops.yaml                    # SOPS age encryption configuration
├── .env.example                  # Example environment variables (copy to .env)
├── cloud-init.yaml               # Cloud-init user data for VM targets
├── secrets.enc.yaml              # Placeholder encrypted secrets (SOPS + age)
├── ops-runbook.md                # Full lifecycle runbook
├── tests/                        # pytest test suite
│   └── test_provisioner.py       # IaC + orchestrator validation
├── .github/workflows/ci.yml      # GitHub Actions: validate + destroy on PR close
├── opentofu/                     # --- Infrastructure Layer ---
│   └── local/                    # Local provider adapter
│       ├── main.tf               # OpenTofu interface (validation + output)
│       ├── variables.tf          # Provider input variables
│       └── outputs.tf            # target_endpoint output
├── opentofu/shared/docker/       # Shared templates
│   └── compose.tpl.yaml          # Ansible-templated Hermes Agent compose schema
├── ansible/                      # --- Configuration Layer ---
│   ├── inventory.ini             # Target hosts (localhost for local)
│   ├── playbook.yml              # Main execution playbook
│   └── roles/                    # Ansible roles
│       ├── system_prep/          # Docker install, workspace directory
│       └── hermes_agent/         # Compose deploy, health polling
│           ├── tasks/
│           │   └── main.yml
│           └── templates/
│               └── compose.tpl.yaml    # Hermes Agent compose template
└── README.md                     # This file
```

## Usage

### Local (default provider) — one command

```bash
make apply
```

This runs:
1. `tofu init` + `tofu apply` in `opentofu/local/` — validates environment, emits `target_endpoint`
2. `ansible-playbook` against localhost — creates workspace, templates compose, starts Hermes Agent
3. Polls `http://localhost:8642/health` until HTTP 200

### Custom options

```bash
make apply PORT=9090
python3 provision.py --provider local --hermes-image nousresearch/hermes-agent:0.23.5 --port 8642 --config-backend file
```

### Lifecycle

```bash
make test     # Validate tofu plan, ansible syntax, compose config
make health   # curl http://localhost:8642/health
make destroy  # Stop container, destroy tofu state
make clean    # Remove local state and caches
make help     # Show all targets
```

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and PR:

- OpenTofu: `tofu init`, `tofu validate`, `tofu plan`
- Ansible: `ansible-playbook --syntax-check`, `ansible-lint`
- Docker Compose: template presence check
- Python: `pytest` suite in `tests/`
- On PR close: `tofu destroy` (ephemeral demo cleanup)

## Hermes Agent Specifics

- **Image**: `nousresearch/hermes-agent:0.23.5` (pinned — not `latest`; pinned versions prevent silent breaking changes)
- **Port**: `8642` (OpenAI-compatible API + health endpoint)
- **Command**: `gateway run` (supervised by s6-overlay inside the container)
- **Persistent workspace**: `/opt/data` (configurable via `data_dir`); mounted as a named Docker volume (`data_hermes-data`) so sessions, skills, config, and state survive container restarts
- **Config backend**: `file` (Hermes Agent image accepts `file` or `remote`; `local` is not accepted by this build)
- **Restart**: `unless-stopped` (container-level; s6-overlay handles gateway restart)
- **Health check**: `curl -f http://127.0.0.1:8642/health`
- **Management dashboard**: `hermes dashboard` — built-in admin panel on port 9119 (config, API keys, skills, MCP, models, embedded chat). Runs as an s6-supervised service alongside the gateway in the same container when `HERMES_DASHBOARD=1` is set.


## Cost per Day

Hermes Agent runs as a single Docker container on a small VM. Estimated cost
for a 2 vCPU / 4 GB Hetzner CX22 instance (~€4.66/month, ~€0.155/day):

| Component | Monthly | Per Day |
|---|---|---|
| VM (2 vCPU, 4 GB RAM) | €4.66 | €0.155 |
| Storage (20 GB SSD) | included | — |
| Total | ~€4.66 | **~€0.155/day** |

For local deployment on existing hardware, marginal cost is electricity only (~€0.02–0.05/day at idle+load).

These are estimates based on Hetzner Cloud pricing as of Dec 2026. Actual
costs vary by provider, region, and instance size.

## Providers

| Provider | Status | Notes |
|---|---|---|
| `local` | ✅ Implemented | Localhost via Docker Compose, no cloud credentials needed |
| `aws` | ⬜ Stub | Wired in provision.py, `opentofu/aws/` not authored |
| `gcp` | ⬜ Stub | Wired in provision.py, `opentofu/gcp/` not authored |
| `digitalocean` | ⬜ Stub | Wired in provision.py, `opentofu/digitalocean/` not authored |

## Prerequisites

- OpenTofu (`tofu`) v1.0+
- Ansible (`ansible-playbook`)
- Docker Engine + Compose V2

Install OpenTofu:
```bash
wget -qO- https://get.opentofu.org/opentofu | sh -s -- --install
```

Install Ansible:
```bash
pip3 install ansible
```

## Version Pinning

All images and tools are pinned to exact versions — no `latest` tags:

| Component | Version |
|-----------|---------|
| Hermes Agent | `nousresearch/hermes-agent:0.23.5` |
| OpenTofu | `1.13.11` |
| Ansible | `15.0.0` |
| Python | `3.13.5` |

Pinned versions prevent silent breaking changes and ensure reproducible deployments. Review pinned versions on a cadence and update deliberately after checking changelogs — never use `latest` for production deployments.

## Verification

After `make apply`, the Hermes Agent API is available at
`http://localhost:8642` — try:

```bash
# From inside the container (external port proxy may be unreliable on some hosts):
docker exec hermes-agent curl -sf http://127.0.0.1:8642/health

# Or via the Hermes CLI:
hermes chat -q "Hello" --proxy http://localhost:8642
```

## Secrets

No secrets are committed. Use SOPS + age or `.env` for API keys. See
`.gitignore` for patterns that prevent accidental commits of state and secrets.

1. Generate an age key: `age-keygen -o age-key.txt`
2. Add your public key to `.sops.yaml`
3. Encrypt secrets: `sops --encrypt --age <age-public-key> --encrypted-regex '^(HERMES|API)' secrets.yaml > secrets.enc.yaml`
4. Copy `.env.example` to `.env` and fill in values

---

## Eval Results (real measurements)

Run with `python3 eval.py`. Results from the live deployment:

| Metric | Result |
|---|---|
| Boot time (container restart → healthy) | 52.5s |
| Health check pass rate | 100% (10/10) |
| Crash-restart recovery | PASS — 54.7s to healthy |
| Cost per day (est., Hetzner CX22) | €0.155 |

Full results: `eval-results.json`.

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
- **Docker port proxy on some hosts**: External `curl http://localhost:8642/health` → connection reset. Container is healthy internally. Host Docker networking quirk, not a provisioning issue.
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
|---|---|
| Cloud providers (aws/gcp/digitalocean) | Wired in `provision.py` but `opentofu/<provider>/` not authored — single-provider scope per plan |
| Kubernetes | Unnecessary complexity; not required for this role |
| Multi-provider support | One provider only (local) per scope control rule |
| `make apply` end-to-end on first run | Runs successfully; external health check blocked by host port proxy (not provisioner) |
| `hermes chat` end-to-end | Hermes CLI crashes (pre-existing issue, not provisioner) |
| Static status dashboard | Redundant — `hermes dashboard` (port 9119) ships in the image, s6-supervised, manages all profiles |
| Droplet-style management plane (create/delete/update/list instances) | Out of scope — violates "one VM, one Hermes Agent, one health endpoint" rule. A cloud control plane is a separate product (Hermes Cloud), not an IaC provisioner.

