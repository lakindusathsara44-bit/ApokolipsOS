# Device desktop control plane

This is the browser-device control API foundation. It does not run QEMU and does not claim to provision VMs by itself. The separate host agent is a required deployment component.

## Configuration

Required environment:
- DATABASE_URL: PostgreSQL connection string from a secret manager.
- APOKOLIPS_ALLOWED_ORIGIN: exact HTTPS origin, e.g. https://preview.apokolips.xyz.
- APOKOLIPS_ROOT_IMAGE_VERSION: immutable verified guest image identifier.
- APOKOLIPS_DEVICE_KEY_SECRET: stable server-only HMAC secret, at least 32 random bytes encoded as hex (`openssl rand -hex 32`). Preserve it across restarts and backups; rotating it without a migration breaks browser-key recovery.

Optional quota environment:
- DESKTOP_DATA_QUOTA_BYTES (default 10 GiB)
- DESKTOP_CPU_QUOTA (default 2)
- DESKTOP_MEMORY_QUOTA_MB (default 4096)
- DEVICE_COOKIE_TTL_SECONDS (default 180 days)

Install dependencies from requirements.txt and run with:
uvicorn app:app --host 127.0.0.1 --port 8090

Bind only to loopback behind the authenticated TLS reverse proxy. Do not expose this service directly.

## Database

For a fresh database, review and apply ../DEVICE-DESKTOPS.sql. For an existing database created before browser-profile bootstrap, apply migrations/001_browser_profile_bootstrap.sql first. The API requires PostgreSQL with pgcrypto. These are operator-run migrations; do not apply them blindly to a production database.

## Browser calls

Send same-origin requests with credentials included and header X-Apokolips-Request: 1. The browser cookie is host-only, Secure, HttpOnly and SameSite=Strict. JavaScript cannot read it.

First visit:
POST /api/device/bootstrap

Read status:
GET /api/desktop

Start/stop:
POST /api/desktop/start
POST /api/desktop/stop

Reset:
1. POST /api/desktop/reset-challenge
2. Display the returned challenge only to the initiating browser and ask the visitor to tick a confirmation checkbox and type exactly DELETE MY DESKTOP.
3. POST /api/desktop/reset with JSON {"challenge":"...","confirmation":"DELETE MY DESKTOP"}.

The challenge is single-use, expires after five minutes, and is stored only as a digest. The server enqueues reset; the UI must not claim completion until a host agent verifies VM fencing and storage deletion.

## Important limitations before deployment

- The schema/API currently provide the control-plane identity and job enqueue boundary only.
- A production host agent must claim jobs with a transactional lease, validate typed operations, stop/fence QEMU, detach the disk, delete all owned volumes and snapshots, and report success only after verification.
- The VM launcher must create one VM and one isolated data disk per desktop, with a single-writer lease and per-VM private VNC endpoint.
- The reverse proxy must authenticate the device cookie for API and WebSocket routes. Never use the old shared Basic Auth password as device identity.
- No anonymous public access until host-agent, storage isolation, resource quotas, rate limits, backup deletion policy, browser tests and security review are complete.
- The current single-VM systemd units are not multi-tenant. Do not enable them as the multi-user backend.

## Install as a local systemd service

1. Provision PostgreSQL and create a least-privilege database/user.
2. Apply ../DEVICE-DESKTOPS.sql after reviewing it.
3. Copy .env.example to /etc/apokolips-control-plane.env. Set the database password, APOKOLIPS_ROOT_IMAGE_VERSION to the digest of the verified immutable guest image, and generate APOKOLIPS_DEVICE_KEY_SECRET with `openssl rand -hex 32`. Keep that HMAC secret stable and root-protected; do not commit it. The API refuses to start if required values are missing or placeholders.
4. Set file ownership to root:apokolips and mode 0640.
5. Run sudo bash live-preview/control-plane/install.sh from the repository root.
6. Review the unit and environment file, then start it manually. It listens only on 127.0.0.1:8090.
7. Keep the existing Nginx Basic Auth protection until the complete multi-tenant rollout gates pass. Do not publish the API or remove the shared gate yet.

The installer installs Python and a virtual environment, copies the API plus its identity helper and installs pinned direct dependencies. It does not create the database, provision a VM host, configure TLS, install a host agent, or enable/start the service automatically.
