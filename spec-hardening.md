# Technical Specification: agent-environment-provisioner hardening

**Status:** approved
**Author:** NullPointerLogician / Hermes Agent
**Last updated:** 2026-12-03
**Version:** 1.0.0
**Repository:** /home/dev/hermes/repos/agent-environment-provisioner

---

## 1. Objective

Fix four defects in agent-environment-provisioner: (1) `config_backend: local` is offered as a CLI/config choice but Hermes rejects it at runtime; (2) `cmd_backup` pulls `alpine:latest` violating the repo's own no-`latest` pinning rule; (3) `cmd_secrets_setup` contains a no-op `os.rename(secrets.enc.yaml, secrets.enc.yaml)` that does nothing; (4) `eval.py` crash-restart test calls `docker start` manually instead of verifying Docker's `restart: unless-stopped` auto-restart behavior.

---

## 2. Background

Repo is a portfolio IaC project deploying Hermes Agent via OpenTofu → Ansible → Docker Compose. README pins all versions ("never use `latest`"), yet `cmd_backup` uses `alpine:latest`. README documents `config_backend` accepts only `file` or `remote`, yet CLI offers `local`. The secrets setup and crash-restart tests have latent bugs that would only surface in production use.

---

## 3. Goals & Non-Goals

### Goals

| ID | Goal |
|----|------|
| G-1 | Remove `local` from valid `config_backend` choices in `provision.py` CLI and `config.yaml`; keep only `file` and `remote`. |
| G-2 | Pin `alpine:latest` → exact version in `cmd_backup` (tasks.py). |
| G-3 | Fix the no-op `os.rename` in `cmd_secrets_setup` so encrypted secrets are correctly named `secrets.enc.yaml`. |
| G-4 | Fix `eval.py` crash-restart to verify Docker auto-restart after `docker kill` before calling `docker start`. |
| G-5 | All 25+ existing tests still pass; no regressions. |

### Non-Goals

- Adding cloud provider adapters (aws/gcp/digitalocean remain out of scope).
- Adding systemd unit for the container.
- Changing deployment architecture (OpenTofu → Ansible → Docker Compose stays).

---

## 4. Requirements

### Functional

| ID | Requirement | Priority | Verification |
|----|-------------|----------|--------------|
| FR-001 | `provision.py --config-backend local` is rejected with non-zero exit. | P0 | CLI test: invalid choice exits non-zero. |
| FR-002 | `provision.py --config-backend file|remote` accepted. | P0 | CLI test: valid choices exit zero. |
| FR-003 | `config.yaml` lists only `file` and `remote` as config_backend options. | P0 | File inspection. |
| FR-004 | `cmd_backup` references a pinned alpine version (not `latest`). | P0 | Source inspection: no `alpine:latest` string. |
| FR-005 | `cmd_secrets_setup` produces `secrets.enc.yaml` (not a no-op rename). | P0 | Source inspection: os.rename source != destination. |
| FR-006 | `eval.py` crash-restart verifies container auto-restarted after `docker kill` before `docker start`. | P0 | Source inspection: `docker ps` check between kill and start. |

### Non-Functional

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-001 | Existing test suite passes | 25+ tests, exit 0 |
| NFR-002 | No new third-party dependencies | import check |
| NFR-003 | All changes deterministic | git diff reviewable |

---

## 5. Proposed Design

Four targeted edits, no architectural changes:

1. `provision.py`: remove `"local"` from `--config-backend` choices list.
2. `config.yaml`: remove `local` from any config_backend documentation/options.
3. `tasks.py cmd_backup`: change `"alpine:latest"` → `"alpine:3.21"`.
4. `tasks.py cmd_secrets_setup`: fix `os.rename` to move SOPS output to `secrets.enc.yaml` correctly.
5. `eval.py measure_crash_restart`: after `docker kill`, poll `docker ps` to confirm container restarted before calling `docker start`.

---

## 6. Interfaces & APIs

No external API changes. CLI `--config-backend` choices narrowed from `[local, file, remote]` to `[file, remote]`.

---

## 7. Data

No data schema changes. `config.yaml` and `secrets.enc.yaml` file paths unchanged.

---

## 8. Alternatives Considered

| Alternative | Pros | Cons | Decision |
|-------------|------|------|----------|
| Targeted fixes (chosen) | Low risk, verifiable, fast | Doesn't address stub cloud providers | Accepted |
| Full rearchitecture | Addresses all issues | High risk, out of scope for this goal | Rejected |
| Do nothing | Zero risk | Defects ship to users | Rejected |

---

## 9. Trade-Offs

- Narrowing `--config-backend` choices is a breaking change for anyone passing `local`, but `local` never worked, so no valid use case is lost.
- Pinning `alpine:3.21` means future Alpine security updates require a version bump (intentional, matches repo's pinning philosophy).

---

## 10. Rollout & Testing Plan

| Phase | What happens | Success criteria |
|-------|-------------|------------------|
| Implement | Apply 5 code edits | Files edited, no syntax errors |
| Test | Run pytest suite | 25+ tests pass, exit 0 |
| Verify | `provision.py --config-backend local` rejected | Non-zero exit |
| Verify | No `alpine:latest` string in repo | grep returns empty |

---

## 11. Success Metrics

- All 25 existing tests pass.
- `provision.py --config-backend local` exits non-zero.
- `provision.py --config-backend file` and `--config-backend remote` exit zero.
- `grep -rn "alpine:latest"` returns no matches in `src/`/repo root.
- `eval.py` contains a `docker ps` auto-restart check between `kill` and `start`.

---

## 12. Open Questions

None — all decisions made.

---

## 13. Verification

| Requirement | Method | Acceptance |
|-------------|--------|------------|
| FR-001 | CLI test | `local` exits non-zero |
| FR-002 | CLI test | `file`/`remote` exit zero |
| FR-003 | File inspection | `config.yaml` has only `file`/`remote` |
| FR-004 | Source inspection | no `alpine:latest` |
| FR-005 | Source inspection | os.rename source != dest |
| FR-006 | Source inspection | `docker ps` between kill and start |
| NFR-001 | pytest | 25+ tests pass |

---

## 14. Appendices

### 14.1 Assumptions and Dependencies

- Repo at `/home/dev/hermes/repos/agent-environment-provisioner`.
- Python 3.14 venv active; `pytest`, `pyyaml`, `jinja2` installed.
- No network access needed for code changes (tests may require `tofu`/`ansible` binaries for integration tests, but unit tests mock them).

#spec #agent-environment-provisioner #hardening