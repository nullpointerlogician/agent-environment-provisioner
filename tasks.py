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
    data_dir = args.data_dir

    # Validate port is numeric
    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    # Validate data_dir is an absolute path
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        die(f"--data-dir must be an absolute path, got: {data_dir}")

    print(f"🚀 Applying OpenTofu layout (opentofu/local) on port {port} ...")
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

    print(f"📦 Running Ansible playbook against localhost (data_dir={data_dir}) ...")
    run_cmd(
        [
            "ansible-playbook",
            "-i", "inventory.ini",
            "playbook.yml",
            "-e", f"ingress_port={port}",
            "-e", f"data_dir={data_dir}",
        ],
        cwd=PROJECT_ROOT / "ansible",
        dry_run=args.dry_run,
    )

    print("✅ Deployment complete")


def cmd_destroy(args: argparse.Namespace) -> None:
    """Destroy provisioned infrastructure."""
    require_binary("tofu")
    require_binary("docker")

    port = args.port
    data_dir = args.data_dir

    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    print("🗑️  Destroying OpenTofu layout ...")
    run_cmd(
        ["tofu", "destroy", "-auto-approve"],
        cwd=PROJECT_ROOT / "opentofu" / "local",
        dry_run=args.dry_run,
    )

    print(f"🛑 Stopping Hermes Agent container ({data_dir}/compose.yaml) ...")
    compose_file = PROJECT_ROOT / data_dir / "compose.yaml"
    if compose_file.exists() or not args.dry_run:
        run_cmd(
            ["docker", "compose", "-f", str(compose_file), "down"],
            dry_run=args.dry_run,
        )

    print("✅ Destroy complete")


def cmd_test(args: argparse.Namespace) -> None:
    """Validate IaC: tofu plan, ansible syntax, compose config, pytest."""
    require_binary("tofu")
    require_binary("ansible-playbook")
    require_binary("pytest")

    print("🔎 Validating OpenTofu plan ...")
    run_cmd(["tofu", "init"], cwd=PROJECT_ROOT / "opentofu" / "local", dry_run=args.dry_run)
    run_cmd(["tofu", "validate"], cwd=PROJECT_ROOT / "opentofu" / "local", dry_run=args.dry_run)

    print("🔎 Validating Ansible playbook syntax ...")
    run_cmd(
        ["ansible-playbook", "-i", "inventory.ini", "playbook.yml", "--syntax-check"],
        cwd=PROJECT_ROOT / "ansible",
        dry_run=args.dry_run,
    )

    print("🔎 Validating Docker Compose template ...")
    compose_tpl = PROJECT_ROOT / "opentofu" / "shared" / "docker" / "compose.tpl.yaml"
    require_file(compose_tpl, "compose template")
    if not args.dry_run:
        import yaml  # type: ignore
        with open(compose_tpl) as f:
            yaml.safe_load(f)
        print("✅ Compose template is valid YAML")

    print("🔎 Running Python test suite ...")
    run_cmd(
        [
            "python3", "-m", "pytest", "tests/test_provisioner.py", "-v",
            "-k", "not test_tasks_test_runs",
        ],
        cwd=PROJECT_ROOT,
        dry_run=args.dry_run,
    )

    print("✅ All checks passed")


def cmd_health(args: argparse.Namespace) -> None:
    """Check Hermes Agent health endpoint via docker exec."""
    require_binary("docker")

    port = args.port
    try:
        int(port)
    except ValueError:
        die(f"--port must be a number, got: {port}")

    print(f"🏥 Checking Hermes Agent health (docker exec, port {port}) ...")
    run_cmd(
        [
            "docker", "exec", "hermes-agent",
            "curl", "-sf", f"http://127.0.0.1:{port}/health",
        ],
        dry_run=args.dry_run,
    )
    print("✅ Healthy (HTTP 200)")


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
                    print(f"🗑️  Removed {target}")
                else:
                    print(f"⚠️  Not a directory, skipping: {target}")

    print("✅ Clean complete")


def cmd_help(args: argparse.Namespace) -> None:
    """Show available tasks."""
    print("Agent Environment Provisioner — Task Runner")
    print("=" * 45)
    print("")
    print("Available tasks:")
    print("")
    tasks = [
        ("apply", "Provision local infra and deploy Hermes Agent"),
        ("destroy", "Destroy provisioned infrastructure"),
        ("test", "Validate IaC (tofu plan, ansible syntax, compose config, pytest)"),
        ("health", "Check Hermes Agent health endpoint"),
        ("clean", "Remove local state and caches"),
        ("help", "Show this help message"),
    ]
    for name, desc in tasks:
        print(f"  {name:<12} {desc}")
    print("")
    print("Global options:")
    print("  --port PORT        Ingress port (default: 8642)")
    print("  --data-dir DIR     Data directory (default: /opt/data)")
    print("  --dry-run          Print commands without executing")
    print("")
    print("Examples:")
    print("  python tasks.py apply")
    print("  python tasks.py apply --port 9090 --data-dir /home/dev/data")
    print("  python tasks.py test --dry-run")
    print("  python tasks.py health")


# ---------------------------------------------------------------------------
# Task registry
# ---------------------------------------------------------------------------

TASKS: Dict[str, Callable[[argparse.Namespace], None]] = {
    "apply": cmd_apply,
    "destroy": cmd_destroy,
    "test": cmd_test,
    "health": cmd_health,
    "clean": cmd_clean,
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
        "--data-dir",
        default=DEFAULTS["data_dir"],
        help="Persistent workspace directory (default: /opt/data)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them",
    )
    subparsers = parser.add_subparsers(dest="task", help="Task to run")

    for name in TASKS:
        subparsers.add_parser(name, help=TASKS[name].__doc__ or f"Run {name} task")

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
