#!/usr/bin/env bash
set -Eeuo pipefail

CONFIG_FILE="${APOKOLIPS_CONFIG:-/etc/apokolips-live.conf}"
if [[ ! -r "$CONFIG_FILE" ]]; then
  echo "Missing config: $CONFIG_FILE" >&2
  exit 1
fi
# This file is root-owned and must not be writable by the service account.
# shellcheck disable=SC1090
source "$CONFIG_FILE"

: "${ISO_PATH:?Set ISO_PATH in $CONFIG_FILE}"
: "${DISK_PATH:?Set DISK_PATH in $CONFIG_FILE}"
: "${MEMORY_MB:=4096}"
: "${VCPUS:=2}"
: "${DISK_SIZE:=32G}"
: "${VNC_DISPLAY:=1}"

[[ "$(uname -m)" == "x86_64" ]] || { echo "Host must be x86_64." >&2; exit 1; }
[[ -e /dev/kvm && -r /dev/kvm && -w /dev/kvm ]] || { echo "KVM unavailable or service user lacks access to /dev/kvm." >&2; exit 1; }
[[ -r "$ISO_PATH" ]] || { echo "ISO is missing or unreadable: $ISO_PATH" >&2; exit 1; }
[[ "$VCPUS" =~ ^[1-4]$ ]] || { echo "VCPUS must be between 1 and 4." >&2; exit 1; }
[[ "$MEMORY_MB" =~ ^(2048|3072|4096|6144|8192)$ ]] || { echo "MEMORY_MB must be 2048, 3072, 4096, 6144 or 8192." >&2; exit 1; }
[[ "$VNC_DISPLAY" == "1" ]] || { echo "Only loopback VNC display :1 is supported by this deployment." >&2; exit 1; }

install -d -m 0750 "$(dirname "$DISK_PATH")"
if [[ ! -e "$DISK_PATH" ]]; then
  qemu-img create -f qcow2 "$DISK_PATH" "$DISK_SIZE"
fi

# VNC is deliberately bound to loopback. Public access must go through
# websockify + Nginx TLS + HTTP authentication.
exec qemu-system-x86_64 \
  -name apokolips-live-preview \
  -machine q35,accel=kvm -cpu host \
  -smp "$VCPUS" -m "$MEMORY_MB" \
  -drive "file=$DISK_PATH,if=virtio,format=qcow2,cache=none" \
  -cdrom "$ISO_PATH" -boot order=d \
  -vnc "127.0.0.1:$VNC_DISPLAY" \
  -display none -no-reboot
