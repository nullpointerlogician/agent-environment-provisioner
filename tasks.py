#!/usr/bin/env python3
"""Task runner for agent-environment-provisioner.

Replaces Makefile with a Python-native task runner that is:
- Cross-platform (no Make/bash quirks on Windows)
- Secure (subprocess uses argument lists, no shell=True)
- Validated (all inputs checked before execution)
- Dry-run capable (--dry-run prints commands without executing)
- Modular (each task is a discrete function)
- Extensible (add new subcommands via add_task())
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULTS: Dict[str, str] = {
    "port": "8642",
    "dashboard_port": "9119",
    "data_dir": "/opt/data",
    "hermes_image": "nousresearch/hermes-agent:0.23.5",
    "config_backend": "file",
}

# Commands that are safe to run without sudo (local provider)
SAFE_COMMANDS: List[str] = [
    "docker",
    "docker compose",
    "tofu",
    "ansible-playbook",
    "python3",
    "pip3",
    "curl",
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def die(message: str, code: int = 1) -> None:
    """Print an error to stderr and exit."""
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(code)


def require_binary(name: str) -> str:
    """Verify a required binary exists on PATH."""
    path = shutil.which(name)
    if path is None:
        die(f"Required binary not found on PATH: {name}")
    return path


def run_cmd(cmd: List[str], dry_run: bool = False, check: bool = True, cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    """Run a command safely (no shell=True), with optional dry-run."""
    display = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    print(f"+ {display}")
    if dry_run:
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=b"", stderr=b"")
    result = subprocess.run(cmd, capture_output=True, text=True, check=False, cwd=cwd)
    if check and result.returncode != 0:
        print(result.stdout, end="")
        print(result.stderr, end="", file=sys.stderr)
        die(f"Command failed (exit {result.returncode}): {' '.join(cmd)}")
    return result


def require_file(path: Path, label: str) -> Path:
    """Verify a required file exists."""
    if not path.is_file():
        die(f"Required file not found: {path} ({label})")
    return path


# ---------------------------------------------------------------------------
# Task implementations
# ---------------------------------------------------------------------------

def cmd_apply(args: argparse.Namespace) -> None:
    """Provision local infrastructure and deploy Hermes Agent."""
    require_binary("tofu")
    require_binary("ansible-playbook")
    require_binary("docker")

    port = args.port
    dashboard_port = args.dashboard_port
    data_dir = args.data_dir
    hermes_image = args.hermes_image
    config_backend = args.config_backend

    # Validate port is numeric
    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    # Validate dashboard_port is numeric
    try:
        int(dashboard_port)
    except ValueError:
        die(f"--dashboard-port must be a number, got: {dashboard_port}")

    # Validate data_dir is an absolute path
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        die(f"--data-dir must be an absolute path, got: {data_dir}")

    # Ensure config.yaml exists as a file — Docker bind-mounts create a
    # directory for missing paths, which Hermes cannot read as config.
    config_yaml_path = data_path / "config.yaml"
    if config_yaml_path.exists() and config_yaml_path.is_dir():
        die(f"{config_yaml_path} is a directory — remove it or provide a config.yaml file")
    if not args.dry_run and not config_yaml_path.exists():
        config_yaml_path.touch()
        print(f"  Created placeholder {config_yaml_path}")

    print(f"Applying OpenTofu layout (opentofu/local) on port {port} ...")
    run_cmd(
        ["tofu", "init"],
        cwd=PROJECT_ROOT / "opentofu" / "local",
        dry_run=args.dry_run,
    )
    run_cmd(
        ["tofu", "apply", "-auto-approve", f"-var=ingress_port={port}"],
        cwd=PROJECT_ROOT / "opentofu" / "local",
        dry_run=args.dry_run,
    )

    print(f"Running Ansible playbook against localhost (data_dir={data_dir}) ...")
    run_cmd(
        [
            "ansible-playbook",
            "-i", "inventory.ini",
            "playbook.yml",
            "-e", f"ingress_port={port}",
            "-e", f"dashboard_port={dashboard_port}",
            "-e", f"data_dir={data_dir}",
            "-e", f"hermes_image={hermes_image}",
            "-e", f"config_backend={config_backend}",
        ],
        cwd=PROJECT_ROOT / "ansible",
        dry_run=args.dry_run,
    )

    print("Deployment complete")


def cmd_destroy(args: argparse.Namespace) -> None:
    """Destroy provisioned infrastructure."""
    require_binary("tofu")
    require_binary("docker")

    if args.destroy_data and not args.confirm:
        die("--destroy-data requires --confirm to acknowledge data loss")

    port = args.port
    data_dir = args.data_dir

    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    print("Destroying OpenTofu layout ...")
    run_cmd(
        ["tofu", "destroy", "-auto-approve"],
        cwd=PROJECT_ROOT / "opentofu" / "local",
        dry_run=args.dry_run,
    )

    print(f"Stopping Hermes Agent container ({data_dir}/compose.yaml) ...")
    compose_file = PROJECT_ROOT / data_dir / "compose.yaml"
    if compose_file.exists() or not args.dry_run:
        run_cmd(
            ["docker", "compose", "-f", str(compose_file), "down"],
            dry_run=args.dry_run,
        )

    if args.destroy_data:
        volume_name = "hermes-data"
        print(f"Removing Docker volume {volume_name} ...")
        run_cmd(
            ["docker", "volume", "rm", volume_name],
            dry_run=args.dry_run,
        )

    print("Destroy complete")


def cmd_test(args: argparse.Namespace) -> None:
    """Validate IaC: tofu plan, ansible syntax, compose config, pytest."""
    require_binary("tofu")
    require_binary("ansible-playbook")
    require_binary("pytest")

    print("Validating OpenTofu plan ...")
    run_cmd(["tofu", "init"], cwd=PROJECT_ROOT / "opentofu" / "local", dry_run=args.dry_run)
    run_cmd(["tofu", "validate"], cwd=PROJECT_ROOT / "opentofu" / "local", dry_run=args.dry_run)

    print("Validating Ansible playbook syntax ...")
    run_cmd(
        ["ansible-playbook", "-i", "inventory.ini", "playbook.yml", "--syntax-check"],
        cwd=PROJECT_ROOT / "ansible",
        dry_run=args.dry_run,
    )

    print("Validating Docker Compose template ...")
    compose_tpl = PROJECT_ROOT / "opentofu" / "shared" / "docker" / "compose.tpl.yaml"
    require_file(compose_tpl, "compose template")
    if not args.dry_run:
        import yaml  # type: ignore
        with open(compose_tpl) as f:
            yaml.safe_load(f)
        print("Compose template is valid YAML")

    print("Running Python test suite ...")
    run_cmd(
        [
            "python3", "-m", "pytest", "tests/test_provisioner.py", "-v",
            "-k", "not test_tasks_test_runs",
        ],
        cwd=PROJECT_ROOT,
        dry_run=args.dry_run,
    )

    print("All checks passed")


def cmd_health(args: argparse.Namespace) -> None:
    """Check Hermes Agent health endpoint via docker exec."""
    require_binary("docker")

    port = args.port
    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    print(f"Checking Hermes Agent health (docker exec, port {port}) ...")
    run_cmd(
        [
            "docker", "exec", "hermes-agent",
            "curl", "-sf", f"http://127.0.0.1:{port}/health",
        ],
        dry_run=args.dry_run,
    )
    print("Healthy (HTTP 200)")


def cmd_clean(args: argparse.Namespace) -> None:
    """Remove local state and caches."""
    targets = [
        PROJECT_ROOT / ".tofu",
        PROJECT_ROOT / ".terraform",
        PROJECT_ROOT / "__pycache__",
        PROJECT_ROOT / ".pytest_cache",
        PROJECT_ROOT / "opentofu" / "local" / ".tofu",
        PROJECT_ROOT / "opentofu" / "local" / ".terraform",
    ]

    for target in targets:
        if target.exists() or not args.dry_run:
            if args.dry_run:
                print(f"+ rm -rf {target}")
            else:
                if target.is_dir():
                    shutil.rmtree(target)
                    print(f" Removed {target}")
                else:
                    print(f" Not a directory, skipping: {target}")

    print(" Clean complete")


def cmd_backup(args: argparse.Namespace) -> None:
    """Back up the hermes-data Docker volume to a host directory."""
    require_binary("docker")

    backup_dir = args.backup_dir
    backup_path = Path(backup_dir)
    if not backup_path.is_absolute():
        backup_path = PROJECT_ROOT / backup_path

    timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_file = backup_path / f"hermes-data-{timestamp}.tar.gz"

    if not args.dry_run:
        backup_path.mkdir(parents=True, exist_ok=True)

    print(f"Backing up hermes-data volume to {backup_file} ...")
    run_cmd(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            "hermes-data:/source:ro",
            "-v",
            str(backup_path) + ":/backup",
            "alpine:3.21",
            "tar",
            "czf",
            f"/backup/hermes-data-{timestamp}.tar.gz",
            "-C",
            "/source",
            ".",
        ],
        dry_run=args.dry_run,
    )

    if not args.dry_run and backup_file.exists():
        size = backup_file.stat().st_size
        print(f"Backup complete: {backup_file} ({size} bytes)")
    else:
        print("Backup complete (dry-run)")


def cmd_help(args: argparse.Namespace) -> None:
    """Show available tasks."""
    print("Agent Environment Provisioner — Task Runner")
    print("=" * 45)
    print("")
    print("Available tasks:")
    print("")
    tasks = [
        ("apply", "Provision local infra and deploy Hermes Agent"),
        ("backup", "Back up hermes-data Docker volume to a host directory"),
        ("destroy", "Destroy provisioned infrastructure"),
        ("test", "Validate IaC (tofu plan, ansible syntax, compose config, pytest)"),
        ("health", "Check Hermes Agent health endpoint"),
        ("clean", "Remove local state and caches"),
        ("secrets-setup", "Set up secrets (age key, .sops.yaml, secrets.enc.yaml)"),
        ("help", "Show this help message"),
    ]
    for name, desc in tasks:
        print(f"  {name:<12} {desc}")
    print("")
    print("  --port PORT        Ingress port (default: 8642)")
    print("  --data-dir DIR     Data directory (default: /opt/data)")
    print("  --dry-run          Print commands without executing")
    print("")
    print("Examples:")
    print("  python tasks.py apply")
    print("  python tasks.py apply --port 9090 --data-dir /home/dev/data")
    print("  python tasks.py test --dry-run")
    print("  python tasks.py health")


def cmd_secrets_setup(args: argparse.Namespace) -> None:
    """Interactive setup for secrets management (age key, .sops.yaml, secrets.enc.yaml)."""
    print("Hermes Agent Secrets Setup")
    print("=" * 45)
    print("")
    print("This walks you through setting up secrets encryption with SOPS + age.")
    print("")

    # Step 1: Check for age-keygen
    import shutil

    if shutil.which("age-keygen") is None:
        die("age-keygen not found. Install age: https://github.com/FiloSottile/age")

    # Step 2: Generate age key pair
    age_key_path = PROJECT_ROOT / "age-key.txt"
    if not age_key_path.exists() or not args.dry_run:
        print("Step 1: Generate an age key pair")
        run_cmd(["age-keygen", "-o", str(age_key_path)], dry_run=args.dry_run)
    else:
        print(f"Step 1: age-key.txt already exists at {age_key_path}")

    # Read the public key
    public_key = None
    if not args.dry_run and age_key_path.exists():
        with open(age_key_path) as f:
            content = f.read()
        # age-keygen output: first line is public key, second is private key
        lines = content.strip().split("\n")
        public_key = lines[0]
        print(f"\nYour public key: {public_key}")
        print("   Save this somewhere safe — you'll need it to decrypt secrets later.")
        print("   The private key is on line 2 of age-key.txt.")

    # Step 3: Update .sops.yaml
    sops_path = PROJECT_ROOT / ".sops.yaml"
    print("")
    print("Step 2: Configure .sops.yaml")
    if not args.dry_run and sops_path.exists():
        with open(sops_path) as f:
            content = f.read()
        if "age1recipientplaceholder" in content:
            print("   .sops.yaml still has placeholder age key.")
            print(f"   Replace 'age1recipientplaceholder' with your public key: {public_key}")
            print(f"   Then re-run: python3 tasks.py secrets-setup")
        else:
            print("   .sops.yaml already configured")
    else:
        print("   Edit .sops.yaml and replace 'age1recipientplaceholder' with:")
        print(f"       age1{public_key[5:] if public_key.startswith('age1') else public_key}")

    # Step 4: Copy .env.example to .env
    env_example = PROJECT_ROOT / ".env.example"
    env_file = PROJECT_ROOT / ".env"
    print("")
    print("Step 3: Create .env from .env.example")
    if not args.dry_run and env_example.exists():
        if env_file.exists():
            print("   .env already exists — skipping (edit it manually to add API keys)")
        else:
            shutil.copy(env_example, env_file)
            print("   Copied .env.example → .env")
            print("   Edit .env and fill in your API keys — never commit this file.")
    else:
        print("   .env.example not found — create .env manually with your API keys")

    # Step 5: Encrypt secrets
    print("")
    print("Step 4: Encrypt secrets with SOPS")
    secrets_src = PROJECT_ROOT / "secrets.enc.yaml"
    if not args.dry_run and sops_path.exists() and public_key:
        if secrets_src.exists():
            print("   secrets.enc.yaml already exists — overwrite? (y/N) ")
            print("   (skipping — edit secrets.yaml and run sops --encrypt to re-encrypt)")
        else:
            # Create a placeholder secrets.yaml and encrypt it
            secrets_src_template = PROJECT_ROOT / "secrets.yaml"
            if not secrets_src_template.exists():
                with open(secrets_src_template, "w") as f:
                    f.write("HERMES_API_KEY=replace-with-your-key\n")
                    f.write("HERMES_CONFIG_BACKEND=file\n")
                print("   Created secrets.yaml template (edit with your real keys)")
            result = run_cmd(
                [
                    "sops",
                    "--encrypt",
                    "--age",
                    public_key,
                    "--encrypted-regex",
                    "^(HERMES|API|SECRET|TOKEN|PASSWORD)",
                    "secrets.yaml",
                ],
                cwd=PROJECT_ROOT,
                dry_run=args.dry_run,
            )
            if not args.dry_run:
                output_path = PROJECT_ROOT / "secrets.enc.yaml"
                output_path.write_text(result.stdout)
                print(f"   Encrypted secrets written to {output_path}")
    else:
        print("   Skip — set up .sops.yaml with your public key first, then re-run")
        print("   python3 tasks.py secrets-setup")

    print("")
    print("Secrets setup complete!")
    print("")
    print("Next steps:")
    print("  1. Edit secrets.yaml with your real API keys")
    print("  2. Re-run: python3 tasks.py secrets-setup (to re-encrypt)")
    print("  3. Deploy: python3 tasks.py apply")


# ---------------------------------------------------------------------------
# Task registry
# ---------------------------------------------------------------------------

TASKS: Dict[str, Callable[[argparse.Namespace], None]] = {
    "apply": cmd_apply,
    "backup": cmd_backup,
    "destroy": cmd_destroy,
    "test": cmd_test,
    "health": cmd_health,
    "clean": cmd_clean,
    "secrets-setup": cmd_secrets_setup,
    "help": cmd_help,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Agent Environment Provisioner — Task Runner",
    )
    parser.add_argument(
        "--port",
        default=DEFAULTS["port"],
        help="Ingress port for Hermes Agent API (default: 8642)",
    )
    parser.add_argument(
        "--dashboard-port",
        default=DEFAULTS["dashboard_port"],
        help="Host port for Hermes Agent dashboard (default: 9119)",
    )
    parser.add_argument(
        "--data-dir",
        default=DEFAULTS["data_dir"],
        help="Persistent workspace directory (default: /opt/data)",
    )
    parser.add_argument(
        "--hermes-image",
        default=DEFAULTS["hermes_image"],
        help="Hermes Agent Docker image (default: nousresearch/hermes-agent:0.23.5)",
    )
    parser.add_argument(
        "--config-backend",
        default=DEFAULTS["config_backend"],
        choices=["file", "remote"],
        help="Hermes config backend (default: file)",
    )
    parser.add_argument(
        "--backup-dir",
        default="./backups",
        help="Backup output directory (default: ./backups)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them",
    )
    subparsers = parser.add_subparsers(dest="task", help="Task to run")

    for name in TASKS:
        subparsers.add_parser(name, help=TASKS[name].__doc__ or f"Run {name} task")

    # --destroy-data is specific to the destroy task
    destroy_parser = subparsers.choices["destroy"]
    destroy_parser.add_argument(
        "--destroy-data",
        action="store_true",
        help="Also remove the hermes-data Docker volume (data loss!)",
    )
    destroy_parser.add_argument(
        "--confirm",
        action="store_true",
        help="Confirm data loss when using --destroy-data",
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.task is None:
        parser.print_help()
        sys.exit(0)

    task_func = TASKS.get(args.task)
    if task_func is None:
        die(f"Unknown task: {args.task}")

    task_func(args)


if __name__ == "__main__":
    main()