#!/usr/bin/env bash
set -Eeuo pipefail
CONFIG_FILE="${APOKOLIPS_CONFIG:-/etc/apokolips-live.conf}"
[[ -r "$CONFIG_FILE" ]] || { echo "Missing config: $CONFIG_FILE" >&2; exit 1; }
# Config must be root-owned and not writable by the service account.
# shellcheck disable=SC1090
source "$CONFIG_FILE"
: "${DISK_PATH:?Set DISK_PATH}"
: "${MEMORY_MB:=4096}"
: "${VCPUS:=2}"
: "${DISK_SIZE:=32G}"
: "${VNC_DISPLAY:=1}"
: "${BOOT_ISO:=1}"
[[ "$(uname -m)" == "x86_64" ]] || { echo "Host must be x86_64." >&2; exit 1; }
[[ -e /dev/kvm && -r /dev/kvm && -w /dev/kvm ]] || { echo "KVM unavailable or service user lacks /dev/kvm access." >&2; exit 1; }
[[ "$VCPUS" =~ ^[1-4]$ ]] || { echo "VCPUS must be between 1 and 4." >&2; exit 1; }
[[ "$MEMORY_MB" =~ ^(2048|3072|4096|6144|8192)$ ]] || { echo "Unsupported MEMORY_MB." >&2; exit 1; }
[[ "$VNC_DISPLAY" == "1" ]] || { echo "Only loopback VNC display :1 is supported." >&2; exit 1; }
[[ "$BOOT_ISO" == "0" || "$BOOT_ISO" == "1" ]] || { echo "BOOT_ISO must be 0 or 1." >&2; exit 1; }
install -d -m 0750 "$(dirname "$DISK_PATH")"
if [[ ! -e "$DISK_PATH" ]]; then qemu-img create -f qcow2 "$DISK_PATH" "$DISK_SIZE"; fi
BOOT_ARGS=(-boot order=c)
if [[ "$BOOT_ISO" == "1" ]]; then
  : "${ISO_PATH:?Set ISO_PATH when BOOT_ISO=1}"
  [[ -r "$ISO_PATH" ]] || { echo "ISO missing or unreadable: $ISO_PATH" >&2; exit 1; }
  BOOT_ARGS=(-cdrom "$ISO_PATH" -boot order=d)
fi
exec qemu-system-x86_64 -name apokolips-live-preview -machine q35,accel=kvm -cpu host \
  -smp "$VCPUS" -m "$MEMORY_MB" \
  -drive "file=$DISK_PATH,if=virtio,format=qcow2,cache=none" \
  "${BOOT_ARGS[@]}" -vnc "127.0.0.1:$VNC_DISPLAY" -display none -no-reboot
