#!/usr/bin/env bash
set -euo pipefail

# Install LinuxLens in user space (never run the main CLI as root).
if [[ "${EUID:-$(id -u)}" -eq 0 ]]; then
  echo "Error: Do not run this installer as root. Run as an ordinary user."
  exit 1
fi

python3 -m pip install --user -e ".[dev]"

echo "LinuxLens installed."
echo "Optional Strategy A (scoped sudo for dmidecode -t memory):"
echo "  sudo cp scripts/linuxlens-sudoers.example /etc/sudoers.d/linuxlens"
echo "  (edit <username> with: sudo visudo -f /etc/sudoers.d/linuxlens)"
echo ""
echo "Optional Strategy B (Unix-socket privilege helper):"
echo "  sudo cp scripts/linuxlens_priv_helper.py /usr/local/bin/linuxlens_priv_helper.py"
echo "  sudo cp scripts/linuxlens-priv-helper.service /etc/systemd/system/"
echo "  sudo systemctl enable --now linuxlens-priv-helper.service"
