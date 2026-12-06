# Apokolips OS Live Preview

This is deployment scaffolding for a **real ISO-backed remote desktop**, not a browser simulation.

## Architecture

```text
Browser (HTML5 noVNC client)
  | HTTPS + authenticated WebSocket
  v
Nginx (TLS, Basic Auth, security headers)
  | /novnc/ static client
  | /websockify WebSocket upgrade
  v
websockify (127.0.0.1:6081) -> QEMU VNC (127.0.0.1:5901)
  |
QEMU/KVM x86_64 VM -> Apokolips OS ISO + persistent qcow2 disk
```

The ISO executes on the server. The HTML page only displays and controls the actual desktop. noVNC requires WebSockets and websockify provides the WebSocket-to-TCP bridge. See https://github.com/novnc/noVNC.

## Free-hosting reality

A permanently available free x86_64 KVM host is **not guaranteed**. Oracle Always Free offers AMD E2.1.Micro instances with only 1 GB RAM and ARM-based Ampere A1 resources up to 2 OCPUs / 12 GB RAM. A1 is ARM, not a practical accelerated host for this x86_64 ISO; E2.1.Micro is too small for a desktop VM. Oracle also documents capacity shortages. GitHub Pages serves static files and cannot run QEMU. Official references:
- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site

A temporary zero-cost test can use an x86_64 computer controlled by the project owner and a secure tunnel. A public always-on service needs a suitable x86_64 KVM host.

## Host requirements

- Debian/Ubuntu x86_64 with working `/dev/kvm`
- Verified bootable Apokolips OS amd64 ISO
- Sufficient host CPU/RAM (4 GB guest RAM is only a starting point)
- QEMU/KVM, noVNC, websockify, Nginx, TLS certificate and authentication
- DNS name pointing to the host

## Install host packages and service files

From this directory on the intended x86_64 host:

```bash
sudo bash scripts/host-setup.sh
```

The script refuses ARM hosts and hosts without `/dev/kvm`. It installs packages, creates a restricted service account and installs service/config templates. It does not start services or expose ports.

## Configure and boot the ISO

Copy a verified ISO to `/srv/apokolips-live/iso/apokolips-os-amd64.iso`. Review `/etc/apokolips-live.conf`:

```bash
ISO_PATH=/srv/apokolips-live/iso/apokolips-os-amd64.iso
DISK_PATH=/var/lib/apokolips-live/system.qcow2
MEMORY_MB=4096
VCPUS=2
DISK_SIZE=32G
VNC_DISPLAY=1
BOOT_ISO=1
```

Start the VM service to boot the ISO:

```bash
sudo systemctl enable --now apokolips-live-vm.service
sudo systemctl status apokolips-live-vm.service
```

The VM initially boots from the ISO. You can use its live environment or install to the attached virtual disk. After installation, shut down the VM and set `BOOT_ISO=0` to boot the installed system from the persistent qcow2 disk. The VM launcher binds VNC to loopback only.

## Configure WebSocket bridge

```bash
sudo systemctl enable --now apokolips-live-websockify.service
sudo systemctl status apokolips-live-websockify.service
```

websockify listens on `127.0.0.1:6081` and forwards to QEMU VNC at `127.0.0.1:5901`. Neither port should be opened in the cloud firewall.

## Configure HTTPS and authentication before public access

1. Point a DNS name (for example `preview.example.com`) to the host.
2. Create credentials: `sudo htpasswd -c /etc/nginx/.htpasswd-apokolips <username>`.
3. Replace the example hostname and certificate paths in `nginx/apokolips-live.conf`.
4. Obtain a certificate before enabling this TLS server block (stop Nginx temporarily if using standalone validation): `sudo systemctl stop nginx && sudo certbot certonly --standalone -d preview.example.com && sudo systemctl start nginx`.
5. Enable the Nginx site:

```bash
sudo ln -s /etc/nginx/sites-available/apokolips-live.conf /etc/nginx/sites-enabled/apokolips-live.conf
sudo nginx -t
sudo systemctl reload nginx
```

6. Create `/var/www/apokolips-live/live-preview-config.json`:

```json
{"novncUrl":"/novnc/vnc.html?autoconnect=true&resize=scale&path=websockify"}
```

Protect this config from untrusted writes. The HTML page accepts only a same-origin noVNC path. In the cloud firewall, allow inbound TCP 80 and 443; keep 5901 and 6081 closed. Restrict SSH to your own IP.

## Security

- Never expose TCP 5901, TCP 6081, QEMU monitor or anonymous SSH access.
- Require HTTPS, authentication, firewall restrictions and session timeouts.
- Keep ISO and VM disk outside the web root.
- A shared VM is not safe for unrestricted anonymous multi-user use. Add per-user isolated VMs and reset state before allowing public sessions.
- Restrict CPU, RAM, disk growth and session duration. Monitor bandwidth.
- This sample is a protected single-operator preview, not a multi-tenant public cloud service.

## Device-based persistent desktops (next architecture)

The product decision is one persistent desktop per browser profile, without accounts. Reset requires a clear confirmation and verified server-side deletion. The full security model, lifecycle, API contract and acceptance tests are documented in:

- [Device-scoped desktop architecture](DEVICE-DESKTOPS.md)
- [Reference PostgreSQL schema](DEVICE-DESKTOPS.sql)
- [Security rollout gates](SECURITY-ROLLOUT.md)

**Important:** the current host scripts and Nginx configuration still run one protected operator VM. They are not multi-tenant and must not be opened to anonymous visitors. The documents above are the target architecture, not a claim that the control plane or per-device VM provisioning is already implemented. Do not remove Basic Auth or expose the preview publicly until every rollout gate passes.

## Status

- [x] Architecture and deployment documentation
- [x] Responsive HTML5 noVNC entry page
- [x] x86_64/KVM host preflight and package setup
- [x] QEMU launcher with ISO/live and installed-disk boot modes
- [x] systemd units for VM and WebSocket bridge
- [x] Nginx TLS/authenticated reverse-proxy example
- [ ] Build and verify a bootable Apokolips OS ISO
- [ ] Provision a suitable x86_64 KVM host
- [ ] Configure DNS, TLS and credentials
- [ ] Boot-test actual ISO and browser keyboard/mouse
- [ ] Verify public live endpoint

Do not label this live until the actual ISO has booted on the host and a browser has successfully controlled the desktop.

## Control-plane implementation foundation

A first FastAPI/PostgreSQL control-plane service now exists under [control-plane](control-plane/README.md). It provides browser-token bootstrap, device-owned desktop status, start/stop job enqueueing, and single-use reset challenges. The browser credential is a random Secure/HttpOnly/SameSite=Strict cookie; only its SHA-256 digest is stored in PostgreSQL. Reset requires the exact phrase and enqueues deletion rather than pretending that a browser request deleted a disk.

The API binds to loopback through its systemd unit. Install instructions and environment template are in that directory. The service is not enabled automatically.

**Not implemented yet:** a production host agent/job consumer, per-desktop QEMU launcher, persistent disk creation/mounting, lease-authenticated VNC/WebSocket routing, backup lifecycle, rate limiting at the edge, and end-to-end multi-browser tests. Therefore the API is a control-plane foundation, not a working multi-user cloud OS. Keep the current shared Basic Auth gate and do not enable public anonymous sessions.
