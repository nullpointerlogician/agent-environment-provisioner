#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
INFRA_DIR = PROJECT_ROOT / "opentofu"
ANSIBLE_DIR = PROJECT_ROOT / "ansible"

DEFAULTS = {
    "hermes_image": "nousresearch/hermes-agent:0.23.5",
    "config_backend": "file",
    "data_dir": "/opt/data",
    "port": 8642,
}


def run(cmd, cwd=None, check=True, capture=False, env=None):
    """Run a command, streaming output by default; capture when requested."""
    result = subprocess.run(
        cmd,
        cwd=cwd,
        check=check,
        capture_output=capture,
        text=True,
        env=env,
    )
    return result


def wait_for_http(url, timeout_s=600, interval_s=5):
    """Poll an HTTP endpoint until it returns 200 or timeout is reached."""
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
            last_err = e
        time.sleep(interval_s)
    print(f" Timed out waiting for {url} to become healthy (last error: {last_err})")
    return False


def run_local(port: int, hermes_image: str, config_backend: str, data_dir: str):
    """Provision Hermes Agent on localhost via OpenTofu + Ansible + Docker Compose."""
    provider_path = INFRA_DIR / "local"

    if not provider_path.exists():
        print(f" Error: local provider adapter not implemented at {provider_path}")
        sys.exit(1)

    if subprocess.run(["which", "tofu"], capture_output=True).returncode != 0:
        print(" Error: 'tofu' (OpenTofu) is not installed. Local provider requires OpenTofu.")
        sys.exit(1)

    if subprocess.run(["which", "ansible-playbook"], capture_output=True).returncode != 0:
        print(" Error: 'ansible-playbook' is not installed. Local provider requires Ansible.")
        sys.exit(1)

    print(f"  Initializing OpenTofu driver for adapter: [local]...")
    run(["tofu", "init"], cwd=provider_path, capture=True)

    tofu_vars = [
        f"-var=ingress_port={port}",
    ]

    print(f" Deploying OpenTofu layout via local adapter...")
    run(["tofu", "apply", "-auto-approve"] + tofu_vars, cwd=provider_path)

    print("  Running Ansible orchestration overlay against localhost...")
    ansible_vars = [
        "-e", f"ingress_port={port}",
        "-e", f"data_dir={data_dir}",
        "-e", f"hermes_image={hermes_image}",
        "-e", f"config_backend={config_backend}",
    ]
    run(["ansible-playbook", "-i", "inventory.ini", "playbook.yml"] + ansible_vars, cwd=ANSIBLE_DIR)

    output_json = run(
        ["tofu", "output", "-json"],
        cwd=provider_path,
        capture=True,
    )
    outputs = json.loads(output_json.stdout)
    endpoint = outputs["target_endpoint"]["value"]

    print("\n [Deployment Complete] ")
    print(" Your Hermes Agent environment is active and waiting for requests at:")
    print(f" {endpoint}")


def run_tofu_pipeline(provider: str, port: int, hermes_image: str, config_backend: str, data_dir: str):
    """Execute OpenTofu + Ansible pipeline for cloud providers (aws, gcp, digitalocean)."""
    provider_path = INFRA_DIR / provider

    if not provider_path.exists():
        print(f" Error: The provider adapter '{provider}' is not implemented at {provider_path}")
        sys.exit(1)

    if subprocess.run(["which", "tofu"], capture_output=True).returncode != 0:
        print(" Error: 'tofu' (OpenTofu) is not installed. Cloud providers require OpenTofu.")
        sys.exit(1)

    print(f"  Initializing OpenTofu driver for adapter: [{provider.upper()}]...")

    tofu_vars = [
        f"-var=ingress_port={port}",
        f"-var=hermes_image={hermes_image}",
        f"-var=config_backend={config_backend}",
        f"-var=data_dir={data_dir}",
    ]

    try:
        run(["tofu", "init"], cwd=provider_path, capture=True)
        print(f" Deploying state layout via {provider} adapter...")
        run(["tofu", "apply", "-auto-approve"] + tofu_vars, cwd=provider_path)

        print("  Infrastructure provisioned. Launching Ansible orchestration overlay...")
        ansible_vars = [
            "-e", f"ingress_port={port}",
            "-e", f"data_dir={data_dir}",
            "-e", f"hermes_image={hermes_image}",
            "-e", f"config_backend={config_backend}",
        ]
        run(["ansible-playbook", "-i", "inventory.ini", "playbook.yml"] + ansible_vars, cwd=ANSIBLE_DIR)

        output_json = run(
            ["tofu", "output", "-json"],
            cwd=provider_path,
            capture=True,
        )
        outputs = json.loads(output_json.stdout)
        endpoint = outputs["target_endpoint"]["value"]

        print("\n [Deployment Complete] ")
        print(" Your Hermes Agent environment is active and waiting for requests at:")
        print(f" {endpoint}")

    except subprocess.CalledProcessError as e:
        print(f"\n Pipeline execution failed during provisioning state: {e}")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Provider-Agnostic Hermes Agent Provisioning Utility.")
    parser.add_argument(
        "--provider",
        default="local",
        choices=["local", "aws", "gcp", "digitalocean"],
        help="The pluggable target infrastructure adapter to use. (Default: local)",
    )
    parser.add_argument("--hermes-image", default=DEFAULTS["hermes_image"],
                        help="Hermes Agent Docker image")
    parser.add_argument("--instance-type", default="t3.micro",
                        help="EC2 instance type for AWS provider (default: t3.micro)")
    parser.add_argument("--config-backend", default=DEFAULTS["config_backend"],
                        choices=["file", "remote"],
                        help="Hermes config backend (file or remote config plane)")
    parser.add_argument("--data-dir", default=DEFAULTS["data_dir"],
                        help="Persistent workspace directory mounted into the container")
    parser.add_argument("--port", type=int, default=DEFAULTS["port"],
                        help="The public listening port for the Hermes Agent API")

    args = parser.parse_args()

    if args.provider == "local":
        run_local(args.port, args.hermes_image, args.config_backend, args.data_dir)
    else:
        run_tofu_pipeline(args.provider, args.port, args.hermes_image,
                          args.config_backend, args.data_dir)


if __name__ == "__main__":
    main()
