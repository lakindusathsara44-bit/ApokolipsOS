#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "ERROR: This first-run setup targets an x86_64 host. Detected: $(uname -m)" >&2
  echo "An ARM host would require slow x86 emulation for this x86_64 ISO." >&2
  exit 1
fi

if [[ ! -e /dev/kvm ]]; then
  echo "ERROR: /dev/kvm is unavailable. Enable hardware virtualization and KVM on the host." >&2
  exit 1
fi

if ! command -v apt-get >/dev/null 2>&1; then
  echo "ERROR: This installer currently supports Debian/Ubuntu (apt)." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y qemu-system-x86 qemu-utils novnc websockify nginx

echo
echo "Packages installed. Verify KVM permissions for the account that will run QEMU."
echo "Do not expose VNC TCP/5901 publicly. Put noVNC behind HTTPS and authentication."
echo "Next: follow ../README.md to boot the Apokolips OS ISO."
