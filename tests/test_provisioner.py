"""Test suite for agent-environment-provisioner.

Focuses on CORE logic that can actually fail in production:

1. Health polling (wait_for_http) — the gateway to knowing deployment succeeded
2. CLI argument parsing — the user interface to provisioning
3. Compose template rendering — Jinja2 must produce valid Docker Compose
4. Ansible playbook syntax — must parse before provisioning runs
5. OpenTofu validation — must validate before apply
6. Makefile targets — must actually execute
7. .gitignore enforcement — secrets must actually be ignored by git

Tests that merely read files and match strings are EXCLUDED — they don't prove
anything works.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import yaml

PROJECT_ROOT = Path(__file__).parent.parent.resolve()


def env_with_tofu():
    """Return environment with tofu (installed at ~/.local/usr/bin) on PATH."""
    env = os.environ.copy()
    tofu_path = os.path.expanduser("~/.local/usr/bin")
    existing = env.get("PATH", "")
    env["PATH"] = f"{tofu_path}:{existing}"
    return env


@pytest.fixture
def project_root():
    return PROJECT_ROOT


#  provision.py core logic 

def test_wait_for_http_returns_true_on_200(project_root):
    """wait_for_http returns True when the endpoint returns HTTP 200."""
    sys.path.insert(0, str(project_root))
    import provision

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        assert provision.wait_for_http("http://localhost:8642/health", timeout_s=1, interval_s=1) is True


def test_wait_for_http_returns_false_on_timeout(project_root):
    """wait_for_http returns False when the endpoint never returns 200."""
    sys.path.insert(0, str(project_root))
    import provision

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.side_effect = OSError("connection refused")

        assert provision.wait_for_http("http://localhost:8642/health", timeout_s=1, interval_s=1) is False


def test_wait_for_http_returns_false_on_non_200(project_root):
    """wait_for_http returns False when the endpoint returns non-200."""
    sys.path.insert(0, str(project_root))
    import provision

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.status = 500
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        assert provision.wait_for_http("http://localhost:8642/health", timeout_s=1, interval_s=1) is False


def test_provision_cli_help_runs(project_root):
    """provision.py --provider local --help actually executes and lists expected flags."""
    result = subprocess.run(
        ["python3", "provision.py", "--provider", "local", "--help"],
        cwd=project_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "--port" in result.stdout
    assert "--hermes-image" in result.stdout
    assert "--config-backend" in result.stdout
    assert "--data-dir" in result.stdout


def test_provision_cli_rejects_invalid_provider(project_root):
    """provision.py rejects invalid provider with non-zero exit."""
    result = subprocess.run(
        ["python3", "provision.py", "--provider", "not-a-real-provider"],
        cwd=project_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0


#  Compose template rendering 

def test_compose_template_renders_valid_yaml(project_root):
    """The Jinja2 compose template renders to valid Docker Compose YAML."""
    import jinja2

    tpl_path = project_root / "opentofu" / "shared" / "docker" / "compose.tpl.yaml"
    template = tpl_path.read_text()
    rendered = jinja2.Template(template).render(
        hermes_image="nousresearch/hermes-agent:0.23.5",
        ingress_port=8642,
        config_backend="file",
        dashboard_port=9119,
        data_dir="/opt/data",
    )
    parsed = yaml.safe_load(rendered)
    assert "services" in parsed
    assert "hermes" in parsed["services"]
    svc = parsed["services"]["hermes"]
    assert svc["image"] == "nousresearch/hermes-agent:0.23.5"
    assert "8642:8642" in svc["ports"]
    assert "9119:9119" in svc["ports"]
    assert svc["command"] == "gateway run"
    assert svc["restart"] == "unless-stopped"

    # Persistence assertions
    env = {e.split("=", 1)[0]: e.split("=", 1)[1] for e in svc.get("environment", [])}
    assert env.get("HERMES_HOME") == "/opt/data", "HERMES_HOME must point at the persistent volume"
    assert "/opt/data/config.yaml:/opt/data/config.yaml" in svc["volumes"], "config.yaml must be bind-mounted rw (not :ro)"
    assert any("hermes-data:/opt/data" == v for v in svc["volumes"]), "hermes-data named volume must mount /opt/data"
    assert "hermes-data" in parsed.get("volumes", {}), "hermes-data named volume must be defined"


#  Ansible playbook 

def test_ansible_playbook_syntax_check(project_root):
    """ansible-playbook --syntax-check passes against the playbook."""
    result = subprocess.run(
        ["ansible-playbook", "-i", "inventory.ini", "playbook.yml", "--syntax-check"],
        cwd=project_root / "ansible",
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"Ansible syntax check failed: {result.stderr}"


#  OpenTofu 

def test_opentofu_validate_passes(project_root):
    """tofu validate passes against the local provider configuration."""
    result = subprocess.run(
        ["tofu", "validate"],
        cwd=project_root / "opentofu" / "local",
        capture_output=True,
        text=True,
        env=env_with_tofu(),
    )
    assert result.returncode == 0, f"tofu validate failed: {result.stderr}"


#  tasks.py task runner 

def test_tasks_test_runs(project_root):
    """python3 tasks.py test executes successfully end-to-end."""
    result = subprocess.run(
        ["python3", "tasks.py", "test"],
        cwd=project_root,
        capture_output=True,
        text=True,
        env=env_with_tofu(),
    )
    assert result.returncode == 0, f"tasks.py test failed: {result.stderr}"


def test_tasks_cli_help_runs(project_root):
    """python3 tasks.py --help actually executes and lists expected tasks."""
    result = subprocess.run(
        ["python3", "tasks.py", "--help"],
        cwd=project_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "apply" in result.stdout
    assert "destroy" in result.stdout
    assert "test" in result.stdout
    assert "health" in result.stdout
    assert "clean" in result.stdout


def test_tasks_rejects_invalid_task(project_root):
    """python3 tasks.py with invalid task exits non-zero."""
    result = subprocess.run(
        ["python3", "tasks.py", "not-a-real-task"],
        cwd=project_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0


#  .gitignore 

def test_gitignore_blocks_secrets(project_root):
    """.gitignore prevents .env from being tracked by git."""
    result = subprocess.run(
        ["git", "check-ignore", ".env"],
        cwd=project_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, ".env should be gitignored"
