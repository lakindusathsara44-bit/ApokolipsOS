#!/usr/bin/env bash
set -Eeuo pipefail
if [[ $EUID -ne 0 ]]; then echo "Run with sudo: sudo bash scripts/host-setup.sh" >&2; exit 1; fi
if [[ "$(uname -m)" != "x86_64" ]]; then echo "ERROR: Requires x86_64 host; detected $(uname -m)." >&2; exit 1; fi
if [[ ! -e /dev/kvm ]]; then echo "ERROR: /dev/kvm unavailable; hardware-accelerated KVM is required." >&2; exit 1; fi
if ! command -v apt-get >/dev/null 2>&1; then echo "ERROR: Debian/Ubuntu hosts only." >&2; exit 1; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y qemu-system-x86 qemu-utils novnc websockify nginx apache2-utils certbot python3-certbot-nginx
getent group kvm >/dev/null || groupadd --system kvm
if ! id apokolips >/dev/null 2>&1; then
  useradd --system --home-dir /var/lib/apokolips-live --create-home --shell /usr/sbin/nologin --groups kvm apokolips
else usermod -aG kvm apokolips; fi
install -d -o apokolips -g kvm -m 0750 /var/lib/apokolips-live
install -d -o root -g apokolips -m 0750 /srv/apokolips-live/iso
install -d -o root -g root -m 0755 /var/www/apokolips-live
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
install -d -o root -g root -m 0755 /opt/apokolips-live/scripts
install -o root -g root -m 0755 "$PROJECT_DIR/scripts/start-vm.sh" /opt/apokolips-live/scripts/start-vm.sh
install -o root -g root -m 0644 "$PROJECT_DIR/systemd/apokolips-live-vm.service" /etc/systemd/system/
install -o root -g root -m 0644 "$PROJECT_DIR/systemd/apokolips-live-websockify.service" /etc/systemd/system/
install -o root -g root -m 0644 "$PROJECT_DIR/nginx/apokolips-live.conf" /etc/nginx/sites-available/apokolips-live.conf
install -o root -g root -m 0644 "$PROJECT_DIR/web/index.html" /var/www/apokolips-live/index.html
if [[ ! -e /etc/apokolips-live.conf ]]; then
cat > /etc/apokolips-live.conf <<'EOF'
ISO_PATH=/srv/apokolips-live/iso/apokolips-os-amd64.iso
DISK_PATH=/var/lib/apokolips-live/system.qcow2
MEMORY_MB=4096
VCPUS=2
DISK_SIZE=32G
VNC_DISPLAY=1
BOOT_ISO=1
EOF
chown root:apokolips /etc/apokolips-live.conf
chmod 0640 /etc/apokolips-live.conf
fi
systemctl daemon-reload
echo "Host files installed; no service started and no port exposed."
echo "Next: copy a verified ISO, review /etc/apokolips-live.conf, configure DNS/TLS/auth, then follow README.md."
