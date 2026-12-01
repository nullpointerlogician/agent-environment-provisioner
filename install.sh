#!/usr/bin/env bash
# agent-environment-provisioner — One-command installer
# Installs Hermes Agent on a local target via OpenTofu → Ansible → Docker Compose.
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/nullpointerlogician/agent-environment-provisioner/main/install.sh | bash
#
# Or clone and run manually:
#   git clone https://github.com/nullpointerlogician/agent-environment-provisioner.git
#   cd agent-environment-provisioner
#   python3 tasks.py apply
set -euo pipefail

REPO_URL="https://github.com/nullpointerlogician/agent-environment-provisioner.git"
TARGET_DIR="${AGENT_ENV_DIR:-$HOME/agent-environment-provisioner}"

echo "📦 agent-environment-provisioner — Installer"
echo ""

# Check for required tools
for cmd in python3 git docker; do
    if ! command -v "$cmd" &>/dev/null; then
        echo "❌ Required command not found: $cmd"
        echo "   Please install $cmd first."
        exit 1
    fi
done

# Check for tofu (OpenTofu)
if ! command -v tofu &>/dev/null; then
    echo "⚠️  OpenTofu (tofu) not found on PATH."
    echo "   Install it first: wget -qO- https://get.opentofu.org/opentofu | sh -s -- --install"
    echo ""
    read -p "Install OpenTofu now? [y/N] " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        wget -qO- https://get.opentofu.org/opentofu | sh -s -- --install
        echo "✅ OpenTofu installed. Please restart your shell and re-run this installer."
        exit 0
    else
        echo "❌ OpenTofu is required. Exiting."
        exit 1
    fi
fi

# Check for ansible-playbook
if ! command -v ansible-playbook &>/dev/null; then
    echo "⚠️  Ansible (ansible-playbook) not found on PATH."
    echo "   Install it with: pip3 install ansible"
    read -p "Install Ansible now? [y/N] " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        pip3 install ansible
        echo "✅ Ansible installed."
    else
        echo "❌ Ansible is required. Exiting."
        exit 1
    fi
fi

# Clone or update the repo
if [ -d "$TARGET_DIR" ]; then
    echo "📂 $TARGET_DIR already exists. Updating..."
    cd "$TARGET_DIR"
    git pull
else
    echo "📥 Cloning $REPO_URL → $TARGET_DIR"
    git clone "$REPO_URL" "$TARGET_DIR"
    cd "$TARGET_DIR"
fi

# Run the provisioner
echo ""
echo "🚀 Running provisioner..."
python3 tasks.py apply

echo ""
echo "✅ Done! Hermes Agent is running."
echo "   API:      http://localhost:8642/health"
echo "   Dashboard: http://localhost:9119/login (admin / P@ssword1!)"
