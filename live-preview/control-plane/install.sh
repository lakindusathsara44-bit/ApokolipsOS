#!/usr/bin/env bash
set -Eeuo pipefail
if [[ $EUID -ne 0 ]]; then echo "Run with sudo: sudo bash live-preview/control-plane/install.sh" >&2; exit 1; fi
if [[ ! -e /etc/apokolips-control-plane.env ]]; then
  echo "Create /etc/apokolips-control-plane.env from README.md first; refusing to install without secrets/config." >&2
  exit 1
fi
if ! id apokolips >/dev/null 2>&1; then
  echo "The restricted apokolips service account is missing. Install the KVM host prerequisites first." >&2
  exit 1
fi
if ! command -v apt-get >/dev/null 2>&1; then echo "Debian/Ubuntu host required." >&2; exit 1; fi
apt-get update
apt-get install -y python3 python3-venv
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
install -d -o root -g apokolips -m 0750 /opt/apokolips-control-plane
install -o root -g apokolips -m 0640 "$PROJECT_DIR/app.py" /opt/apokolips-control-plane/app.py
install -o root -g apokolips -m 0640 "$PROJECT_DIR/identity.py" /opt/apokolips-control-plane/identity.py
install -o root -g apokolips -m 0640 "$PROJECT_DIR/requirements.txt" /opt/apokolips-control-plane/requirements.txt
python3 -m venv /opt/apokolips-control-plane/venv
/opt/apokolips-control-plane/venv/bin/pip install --disable-pip-version-check --requirement /opt/apokolips-control-plane/requirements.txt
install -o root -g root -m 0644 "$PROJECT_DIR/systemd/apokolips-control-plane.service" /etc/systemd/system/apokolips-control-plane.service
install -d -o apokolips -g apokolips -m 0750 /var/lib/apokolips-control-plane
chown root:apokolips /etc/apokolips-control-plane.env
chmod 0640 /etc/apokolips-control-plane.env
systemctl daemon-reload
echo "Installed control-plane unit. Review DB schema and environment, then start manually with:"
echo "sudo systemctl enable --now apokolips-control-plane"
echo "Service binds only to 127.0.0.1:8090; do not expose this port publicly."
