# Hermes Agent Deployment — Ops Runbook

Single-VM, local-provider deployment of Hermes Agent via OpenTofu → Ansible → Docker Compose.

Repo: `agent-environment-provisioner/`

---

## Lifecycle Commands

### Deploy (one command)

```bash
make apply
```

Runs:
1. `tofu init` + `tofu apply` in `opentofu/local/` — validates environment, emits `target_endpoint`
2. `ansible-playbook` against localhost — installs Docker, creates `/opt/data`, templates compose, starts Hermes Agent
3. Polls `http://localhost:8642/health` until HTTP 200

### Custom port / image

```bash
make apply PORT=9090 HERMES_IMAGE=nousresearch/hermes-agent:0.23.5
```

Or via `provision.py` directly:

```bash
python3 provision.py --provider local --port 8642 --hermes-image nousresearch/hermes-agent:0.23.5 --config-backend file
```

### Health check

```bash
make health
```

Equivalent:

```bash
curl -sf http://localhost:8642/health && echo "OK" || echo "UNHEALTHY"
```

### Destroy

```bash
make destroy
```

Stops the Hermes Agent container, destroys OpenTofu state, removes `/opt/data/compose.yaml`. **The `hermes-data` named volume is preserved** so Hermes state survives destruction — back it up first if you need it.

### Back up Hermes data

```bash
python3 tasks.py backup
```

Exports the `hermes-data` Docker volume to a timestamped `.tar.gz` in `./backups/` (overridable with `--backup-dir`). Runs `docker run --rm -v hermes-data:/source:ro ...` so it works whether or not the container is currently running.

### Restore Hermes data from backup

```bash
docker run --rm -v hermes-data:/target -v /path/to/backup.tar.gz:/backup.tar.gz alpine:latest \
  tar xzf /backup.tar.gz -C /target
```

Then restart the container: `docker compose -f /opt/data/compose.yaml up -d`.

### Clean local caches

```bash
make clean
```

Removes `.tofu/`, `.terraform/`, `__pycache__/`, `.pytest_cache/`.

### Validate without deploying

```bash
make test
```

Runs `tofu validate`, `ansible-playbook --syntax-check`, and confirms the compose template is present.

---

## Endpoints

| Endpoint | Purpose |
|---|---|
| `http://localhost:8642/health` | Hermes Agent health check (HTTP 200 = ready) |
| `http://localhost:9119` | Hermes Dashboard — built-in admin panel (config, API keys, skills, MCP, models, chat) |
| `file:///opt/data/dashboard/index.html` | Status dashboard (open in browser; polls `/health` via JS) |
| `http://localhost:8642/v1/...` | OpenAI-compatible API (once gateway is running) |

---

## Persistent Workspace

| Path | Purpose |
|---|---|
| `/opt/data` | Persistent workspace mounted into container (sessions, skills, config). Backed by named Docker volume `hermes-data` so data survives container restarts and destruction. **Host destruction warning:** the volume lives on the Docker host — back up with `python3 tasks.py backup` before destroying the host. Set via `data_dir` var; defaults to `/opt/data`. |
| `/opt/data/compose.yaml` | Rendered Docker Compose file (Ansible-templated at deploy time) |

---

## Files

| File | Purpose |
|---|---|
| `provision.py` | Python orchestrator: OpenTofu → Ansible → output |
| `config.yaml` | Provider / Hermes / network / workspace defaults |
| `Makefile` | `make apply | destroy | test | health | clean | help` |
| `.gitignore` | Prevents secret/state leaks (`.env`, `*.enc.yaml`, `.tofu/`, etc.) |
| `opentofu/local/*.tf` | OpenTofu local provider (validation + `target_endpoint` output) |
| `opentofu/shared/docker/compose.tpl.yaml` | Ansible-templated Hermes Agent compose schema |
| `ansible/playbook.yml` | Main execution playbook |
| `ansible/roles/system_prep/` | Docker install + `/opt/data` workspace |
| `ansible/roles/hermes_agent/` | Compose deploy + health polling |
| `ansible/inventory.ini` | Target hosts (`localhost` for local provider) |
| `.sops.yaml` | SOPS age encryption config |
| `secrets.enc.yaml` | Encrypted secrets (SOPS + age) |
| `.env.example` | Example environment variables (copy to `.env`, never commit) |

**Known host limitation**: On some hosts, Docker's userland port proxy resets external connections to port 8642. The container is healthy internally (Docker healthcheck passes, `docker exec curl /health` returns 200). External `curl http://localhost:8642/health` may fail with connection reset — this is a host Docker networking quirk, not a provisioning issue.

---

## Secrets

No secrets are committed to git.

1. Generate an age key: `age-keygen -o age-key.txt`
2. Add your public key to `.sops.yaml`
3. Edit `secrets.enc.yaml` with `sops --encrypt --age <age-public-key> --encrypted-regex '^(HERMES|API)' secrets.yaml > secrets.enc.yaml`
4. Copy `.env.example` to `.env` and fill in values
5. `.gitignore` blocks `.env`, `*.enc.yaml`, `secrets/` — never commit these

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `make health` fails (connection refused) | Container not started or not ready | Run `make apply`, wait for health poll to complete |
| `tofu init` fails | OpenTofu not installed | Install: `wget -qO- https://get.opentofu.org/opentofu \| sh -s -- --install` |
| `ansible-playbook` not found | Ansible not installed | Install: `pip3 install ansible` |
| Port 8642 already in use | Another service on 8642 | Use `make apply PORT=<other>` |
| Container exits immediately | Invalid image or missing env | Check `docker logs hermes-agent` |

---

## Providers

| Provider | Status |
|---|---|
| `local` |  Implemented (localhost via Docker Compose) |
| `aws` |  Stub (wired in `provision.py`, `opentofu/aws/` not authored) |
| `gcp` |  Stub |
| `digitalocean` |  Stub |
