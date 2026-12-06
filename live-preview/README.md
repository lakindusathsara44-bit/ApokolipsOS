# Apokolips OS Live Preview

This directory contains the first deployment scaffold for a **real ISO-backed remote desktop**. It is not an OS simulator.

## Architecture

```text
Browser (HTML5)
   | HTTPS + WebSocket
   v
Nginx reverse proxy (TLS + access control)
   | /novnc/ -> noVNC web client
   | /websockify -> WebSocket proxy
   v
websockify -> 127.0.0.1:5901
   |
QEMU/KVM -> Apokolips OS ISO + persistent qcow2 disk
```

The browser only displays and controls the remote desktop. The ISO boots on the server.

## Important free-hosting constraint

A permanently available, public, x86_64 VM with KVM acceleration is not guaranteed by a free hosting plan. Oracle Cloud Always Free's Ampere A1 capacity is ARM-based; an x86_64 ISO would need slow software emulation there. The AMD micro VM has only 1 GB RAM and is not a practical desktop host. Capacity can also be unavailable. Therefore **do not promise a public always-on demo until a suitable x86_64 KVM host has actually been provisioned and tested**.

A zero-cost first test can run on an x86_64 computer you control and be exposed temporarily through a secure tunnel. For a persistent public demo, a suitable x86_64 KVM server is required. GitHub Pages can host the static page, but cannot run QEMU.

## Requirements for the real host

- Linux x86_64 host with working `/dev/kvm` and KVM access
- Enough RAM for the guest (start with 4 GB for testing; tune to the ISO's actual desktop requirements)
- A bootable Apokolips OS x86_64 ISO
- QEMU, noVNC, websockify and a TLS reverse proxy
- Authentication in front of the public preview

## First host checks

Run:

```bash
uname -m
test -e /dev/kvm && echo "KVM device available" || echo "KVM unavailable"
```

Expected architecture is `x86_64`, and `/dev/kvm` must exist. Do not expose QEMU's VNC port (5901) directly to the public internet.

## Install host packages

On Debian/Ubuntu x86_64:

```bash
sudo bash scripts/host-setup.sh
```

## Boot the ISO (manual first test)

Create a persistent disk and boot the ISO. Replace the ISO path with the actual build artifact:

```bash
sudo install -d -m 0750 /var/lib/apokolips-live
sudo qemu-img create -f qcow2 /var/lib/apokolips-live/system.qcow2 32G
sudo qemu-system-x86_64 \
  -enable-kvm -machine q35 -cpu host -smp 2 -m 4096 \
  -drive file=/var/lib/apokolips-live/system.qcow2,if=virtio,format=qcow2 \
  -cdrom /path/to/ApokolipsOS.iso -boot d \
  -vnc 127.0.0.1:1
```

QEMU's VNC display `:1` listens on TCP 5901. Keep it bound to loopback. After installation, remove `-cdrom` and `-boot d` to boot from the persistent disk.

Start noVNC/websockify on the host, pointing it at `127.0.0.1:5901`, and reverse-proxy it behind HTTPS and authentication. Example noVNC quick start:

```bash
/usr/share/novnc/utils/novnc_proxy --vnc localhost:5901 --listen localhost:6081
```

The exact package path may differ by distribution. The web page in `web/index.html` expects noVNC to be reverse-proxied at `/novnc/`.

## Security requirements before public launch

- Never expose TCP 5901 or the raw QEMU monitor publicly.
- Use HTTPS/WSS, strong authentication, rate limiting and a session timeout.
- Give each visitor an isolated VM/session if multiple users are allowed.
- Revert guest state between visitors; do not let public visitors access host files or credentials.
- Limit CPU, memory, disk and session duration.
- Keep the ISO and VM disk outside the web root.

## Current implementation status

- [x] Architecture and host requirements documented
- [x] Browser entry page scaffolded
- [x] Host package preflight installer added
- [ ] Obtain and verify a bootable Apokolips OS ISO
- [ ] Provision a suitable x86_64 KVM host
- [ ] Configure TLS, authentication and reverse proxy
- [ ] Boot-test the actual ISO and verify keyboard/mouse streaming
- [ ] Publish the live endpoint

No public endpoint is configured yet. The preview must not be labelled live until the real ISO is booted and tested.
