# Technical Specification: agent-environment-provisioner hardening round 2

**Status:** approved
**Author:** NullPointerLogician / Hermes Agent
**Last updated:** 2026-12-03
**Version:** 2.0.0
**Repository:** /home/dev/hermes/repos/agent-environment-provisioner

---

## 1. Objective

Complete hardening of agent-environment-provisioner: implement a real AWS cloud provider adapter (replacing stubs), add systemd unit management for the container, add external (host-port) health checks to eval.py, add cost estimation flags to eval.py, add pyproject.toml for Python packaging, clean up Docker volumes on destroy, and add pre-commit config.

---

## 2. Background

Round 1 fixed four defects (config_backend choices, alpine pin, secrets setup, crash-restart test). Round 2 addresses the remaining senior-review findings: stub cloud providers make "provider-agnostic" false advertising; no systemd unit means no host-level service management; eval.py only tests internal health; cost is hardcoded; no pyproject.toml; destroy leaks volumes; no pre-commit hooks.

---

## 3. Goals & Non-Goals

### Goals

| ID | Goal |
|----|------|
| G-1 | Implement AWS provider adapter under `opentofu/aws/` with VPC, EC2, security group, and outputs matching the local adapter's interface. |
| G-2 | Add `--provider aws` support; keep `gcp`/`digitalocean` as stubs but document them as unimplemented (honest scoping). |
| G-3 | Add systemd unit `hermes-agent.service` deployed by Ansible that manages the Docker Compose stack. |
| G-4 | Add external health check to `eval.py` against the published host port (`INGRESS_PORT`). |
| G-5 | Add `--instance-type` and `--provider` cost estimation flags to `eval.py`. |
| G-6 | Add `pyproject.toml` declaring pytest, pyyaml, jinja2 dependencies. |
| G-7 | `cmd_destroy` removes the `hermes-data` Docker volume (with confirmation flag). |
| G-8 | Add `.pre-commit-config.yaml` with ansible-lint, yamllint, ruff. |
| G-9 | All existing tests pass; new tests for AWS adapter, systemd unit, external health check. |

### Non-Goals

- GCP and DigitalOcean real adapters (remain documented stubs).
- Multi-region support.
- Terraform (not OpenTofu) support.
- Auto-scaling or load balancers beyond single EC2.

---

## 4. Requirements

### Functional

| ID | Requirement | Priority | Verification |
|----|-------------|----------|--------------|
| FR-001 | `opentofu/aws/` contains main.tf, variables.tf, outputs.tf implementing VPC + EC2 + security group. | P0 | `tofu init && tofu validate` passes in opentofu/aws/ |
| FR-002 | `provision.py --provider aws` runs OpenTofu + Ansible against AWS adapter. | P0 | Code inspection: `run_tofu_pipeline` calls aws path |
| FR-003 | `gcp` and `digitalocean` remain in CLI choices but exit with "not implemented" message. | P0 | CLI test: stub providers exit with clear message |
| FR-004 | Ansible playbook deploys `hermes-agent.service` systemd unit. | P0 | `ansible-playbook --syntax-check` passes; unit file present |
| FR-005 | `eval.py` has external health check against host port. | P0 | Source inspection: `urllib.request` to `localhost:INGRESS_PORT` |
| FR-006 | `eval.py` accepts `--instance-type` flag; cost estimate varies by type. | P0 | CLI test: different types → different cost |
| FR-007 | `pyproject.toml` exists with pytest, pyyaml, jinja2 dependencies. | P0 | `pip install -e .` works in clean venv |
| FR-008 | `cmd_destroy --destroy-data` removes `hermes-data` volume. | P0 | Source inspection: `docker volume rm` called |
| FR-009 | `.pre-commit-config.yaml` exists with ansible-lint, yamllint, ruff. | P0 | File inspection |

### Non-Functional

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-001 | All existing tests pass | 12 tests, exit 0 |
| NFR-002 | New tests pass | AWS adapter unit test, external health check unit test |
| NFR-003 | No new third-party runtime dependencies | pyproject.toml only |
| NFR-004 | AWS adapter follows same interface as local (target_endpoint output) | Output key matches |

---

## 5. Proposed Design

### AWS adapter (`opentofu/aws/`)

```
opentofu/aws/
├── main.tf          # VPC, subnet, security group, EC2 instance
├── variables.tf     # ingress_port, hermes_image, config_backend, data_dir, instance_type
├── outputs.tf       # target_endpoint (public IP:port)
└── terraform.tfvars.example
```

- VPC with public subnet, internet gateway, route table
- Security group: SSH (22), HTTP (8642), health (9119)
- EC2 t3.micro (configurable via instance_type), user-data runs cloud-init equivalent (install Docker, docker-compose, deploy compose)
- Output: `target_endpoint` = `http://<public_ip>:<ingress_port>`

### systemd unit

`ansible/roles/hermes_agent/files/hermes-agent.service`:
```
[Unit]
Description=Hermes Agent Docker Compose Stack
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/data
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
ExecReload=/usr/bin/docker compose restart

[Install]
WantedBy=multi-user.target
```

Ansible playbook adds: copy unit file → `systemctl daemon-reload` → `systemctl enable hermes-agent.service`.

### eval.py additions

- `measure_external_health()`: polls `http://localhost:INGRESS_PORT/health` from host
- `--instance-type` flag: maps instance types to hourly rates (t3.micro, t3.small, c5.large, etc.)
- `--provider` flag for cost: hetzner, aws (default hetzner)
- Cost = instance hourly rate × 24

### pyproject.toml

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "agent-environment-provisioner"
version = "1.0.0"
requires-python = ">=3.14"
dependencies = ["pyyaml>=6.0", "jinja2>=3.0"]

[project.scripts]
provision = "provision:main"
tasks = "tasks:main"

[tool.pytest.ini_options]
testpaths = ["tests"]
```

### destroy volume cleanup

`cmd_destroy` gains `--destroy-data` flag; when set, runs `docker volume rm hermes-data` after `docker compose down`.

### pre-commit config

`.pre-commit-config.yaml`:
- ansible-lint (ansible files)
- yamllint (yaml files)
- ruff (Python files)

---

## 6. Interfaces & APIs

### CLI changes

| Flag | Before | After |
|------|--------|-------|
| `--provider` | local, aws, gcp, digitalocean (aws/gcp/do are stubs) | local (real), aws (real), gcp/do (stub, "not implemented") |
| `--config-backend` | file, remote | file, remote (unchanged from round 1) |
| `--instance-type` | N/A | t3.micro (default), t3.small, c5.large, etc. |
| `--destroy-data` | N/A | boolean flag for volume removal |

### eval.py outputs

| Metric | Before | After |
|--------|--------|-------|
| boot_time_s | ✓ | ✓ |
| health_pass_rate_pct | ✓ (internal) | ✓ (internal + external) |
| crash_restart_ok | ✓ (manual start) | ✓ (auto-restart verified) |
| cost_eur_per_day | ✓ (Hetzner CX22 hardcoded) | ✓ (configurable instance type + provider) |

---

## 7. Data

No data schema changes. `config.yaml` unchanged. `eval-results.json` gains `external_health_pass_rate_pct` and `instance_type` fields.

---

## 8. Alternatives Considered

| Alternative | Pros | Cons | Decision |
|-------------|------|------|----------|
| Implement all 3 cloud providers | Complete provider-agnostic story | High effort, GCP/Do not needed for portfolio | Rejected — AWS only, others documented as stubs |
| Use Terraform instead of OpenTofu | More familiar to some | Repo already uses OpenTofu; pinning consistency | Rejected |
| Add external health check to provision.py instead of eval.py | Deployment-time validation | eval.py is the metrics tool; belongs there | Accepted |
| systemd unit managed by tasks.py instead of Ansible | Simpler | Ansible is the deployment tool; belongs there | Accepted |

---

## 9. Trade-Offs

- AWS adapter adds ~200 lines of OpenTofu; increases repo complexity but makes "provider-agnostic" honest for at least one cloud.
- systemd unit adds host dependency; on systems without systemd it's a no-op (Ansible can skip).
- pyproject.toml changes import paths slightly; tests may need adjustment if they import modules directly.

---

## 10. Rollout & Testing Plan

| Phase | What happens | Success criteria |
|-------|-------------|------------------|
| AWS adapter | Write opentofu/aws/ main.tf, variables.tf, outputs.tf | `tofu init && tofu validate` passes |
| systemd unit | Create unit file; add to Ansible playbook | `ansible-playbook --syntax-check` passes |
| eval.py external health | Add `measure_external_health()` | Function exists, returns bool |
| eval.py cost flags | Add `--instance-type`, `--provider` | Different types → different cost |
| pyproject.toml | Create; install in clean venv | `pip install -e .` succeeds; `provision`/`tasks` entry points work |
| destroy volume | Add `--destroy-data` flag | `docker volume rm` called when flag set |
| pre-commit | Create `.pre-commit-config.yaml` | File passes `pre-commit config-validate` |
| Tests | Add unit tests for AWS adapter, external health | New tests pass alongside existing 12 |

---

## 11. Success Metrics

- `tofu init && tofu validate` passes in both `opentofu/local/` and `opentofu/aws/`
- `ansible-playbook --syntax-check` passes
- `pip install -e .` works in a clean Python 3.14 venv
- `provision.py --provider aws --help` shows aws as valid choice
- `eval.py --help` shows `--instance-type` and `--provider` flags
- `.pre-commit-config.yaml` passes validation
- All tests pass (existing 12 + new AWS + external health tests)

---

## 12. Open Questions

| # | Question | Owner | Due |
|---|----------|-------|-----|
| 1 | AWS region default (us-east-1 vs eu-central-1 for Hetzner cost comparison)? | User | before AWS adapter |
| 2 | EC2 instance type default (t3.micro vs t4g.micro for ARM)? | User | before AWS adapter |

---

## 13. Verification

| Requirement | Method | Acceptance |
|-------------|--------|------------|
| FR-001 | `tofu init && tofu validate` in opentofu/aws/ | exit 0 |
| FR-002 | Code inspection of provision.py | aws path calls tofu in opentofu/aws/ |
| FR-003 | CLI test | `provision.py --provider gcp` exits with "not implemented" |
| FR-004 | `ansible-playbook --syntax-check` | exit 0; unit file in roles/hermes_agent/files/ |
| FR-005 | Source inspection | eval.py has external health check function |
| FR-006 | CLI test | `--instance-type t3.small` → different cost than default |
| FR-007 | `pip install -e .` in clean venv | exit 0; entry points work |
| FR-008 | Source inspection | `--destroy-data` triggers `docker volume rm` |
| FR-009 | `pre-commit config-validate` | exit 0 |
| NFR-001 | pytest | 12+ tests pass |
| NFR-002 | pytest | new tests pass |

---

## 14. Appendices

### 14.1 Assumptions and Dependencies

- OpenTofu installed for AWS adapter validation
- Ansible installed for syntax checks
- Python 3.14 with pytest, pyyaml, jinja2
- AWS credentials not required for `tofu validate` (dry validation)

### 14.2 Traceability

FR-001 → opentofu/aws/ → tofu validate
FR-002 → provision.py run_tofu_pipeline → code inspection
FR-003 → CLI stub providers → exit code test
FR-004 → Ansible systemd role → syntax check
FR-005 → eval.py external health → source inspection
FR-006 → eval.py cost flags → CLI test
FR-007 → pyproject.toml → pip install test
FR-008 → cmd_destroy volume → source inspection
FR-009 → pre-commit → config-validate

#spec #agent-environment-provisioner #hardening-round-2