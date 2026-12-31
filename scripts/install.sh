#!/usr/bin/env bash
# Install Partha on Linux/macOS. Usage: ./scripts/install.sh
set -e
cd "$(dirname "$0")/.."
python3 -m pip install --user .
echo "Partha installed. Try: partha examples/hello.partha"
echo "No-install option: open playground/playground.partha in any browser."
