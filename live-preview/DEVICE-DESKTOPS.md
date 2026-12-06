# Device-scoped persistent desktops

## Product decision
One persistent desktop per browser profile. No account, email, password, OAuth or cross-device sync. A different browser, private profile, cleared site data or another device receives a different desktop. Websites cannot reliably identify a physical device across browsers; do not use invasive fingerprinting or claim otherwise.

## Browser identity
- First visit: the browser creates a cryptographically random profile-scoped bootstrap key (at least 256 bits) and reuses it across tabs for that origin.
- Send the bootstrap key only as the same-origin `X-Apokolips-Bootstrap-Key` header. Store only its SHA-256 digest server-side; it is a sensitive bearer recovery credential: anyone who obtains it can claim that browser profile's desktop.
- Derive the cookie bearer token with HMAC-SHA-256 using a server-only secret. Never send that secret to the browser or log either value.
- Set a host-only cookie with Secure, HttpOnly, SameSite=Strict, Path=/ and a bounded lifetime. JavaScript must never read or store the bearer cookie.
- The stable bootstrap key makes simultaneous first-visit requests converge on one device record. A different browser profile gets a different random key.
- Do not use IP address, User-Agent, canvas, fonts or browser fingerprinting as identity.
- A copied cookie is a bearer credential. Protect against XSS, CSRF and log leakage.
- Clearing cookies/site data or changing browser profile loses the automatic desktop reference. Without account-based recovery, recovery is unavailable; warn users before they save important work.

## Resource model
Each browser identity maps to exactly one durable desktop record. The record owns a server-generated UUID, one persistent data volume, an ephemeral VM root overlay based on a read-only verified OS image, quotas and lifecycle state.

The VM root overlay is disposable and must be deleted on reset (it contains installed applications and system settings). The user's home/data volume is persistent and mounted at /home/apokolips; it too is deleted on reset. Persist documents, downloads, projects and user preferences. Never put host credentials, VNC passwords or server configuration in the user volume.

Only one active writable VM lease is allowed per desktop. A second tab attaches to the existing lease or receives a clear already-active response; it must not mount the same volume in another VM. Use a per-desktop lock and renewable lease.

## Lifecycle
1. First visit creates device identity and desktop record transactionally; enqueue provisioning.
2. Host agent creates a data volume and VM overlay from trusted templates, applies quotas and boots the guest.
3. Reconnect validates the cookie, acquires/renews the lease and reconnects to that desktop's private WebSocket proxy.
4. Idle timeout stops the VM but retains the data volume.
5. Returning visitor starts a fresh VM overlay and attaches the same data volume.
6. Reset requires explicit confirmation, fences/stops the VM, detaches storage, deletes the complete root overlay, data volume, snapshots and backup copies, verifies deletion, then provisions a fresh empty desktop and increments desktop_version. The browser identity remains unchanged.
7. Failures remain in deleting/error state and alert operators. Never report deletion success before host verification.

## Reset safety
The reset screen must state that files, downloads, projects, installed applications and settings will be permanently erased. The client requests a short-lived reset challenge. The server returns a random single-use challenge bound to the device and desktop version. User must tick a checkbox and type DELETE MY DESKTOP. Submission requires a same-origin custom header.

The server verifies the device cookie, challenge expiry and ownership, exact phrase, Origin/Host, CSRF protection and unused challenge. Consume it atomically and enqueue an idempotent reset job. The UI says Reset requested until the host confirms the VM is stopped and all old root/data volumes, snapshots and backup copies are deleted, then confirms a clean desktop is being provisioned. Client confirmation is not proof of deletion.

## Control-plane API contract
All routes are same-origin HTTPS. No route accepts a disk path, QEMU argument, arbitrary command, VNC target or user-selected VM ID.

| Method and path | Purpose |
|---|---|
| POST /api/device/bootstrap | Create/validate browser identity and set/rotate secure cookie |
| GET /api/desktop | Return this browser's desktop state and safe capabilities |
| POST /api/desktop/start | Acquire lease and enqueue/start the owned VM |
| POST /api/desktop/stop | Stop this browser's VM; retain data |
| POST /api/desktop/reset-challenge | Issue one-time short-lived reset challenge |
| POST /api/desktop/reset | Validate challenge and enqueue verified deletion |
| GET /api/desktop/events | Authenticated lifecycle updates; no host details |

Mutating routes require CSRF/Origin validation, rate limits and audit events. Browser errors are generic; restricted logs must never contain bearer tokens.

## Host-agent boundary
The public API must not run QEMU or shell commands directly. It writes lifecycle jobs to a durable queue. A narrowly privileged host agent accepts typed operations keyed by server-generated desktop UUIDs only.

- No user-controlled shell strings, filesystem paths, QEMU flags or image names.
- Resolve volume paths from trusted server metadata under a fixed storage root; reject symlinks and path traversal.
- Use per-VM Unix sockets and random VNC credentials. Never expose VNC, websockify, QEMU monitor or host-agent sockets publicly.
- WebSocket proxy authenticates the device lease and routes only to that desktop's private VNC endpoint.
- Do not use shared Nginx Basic Auth as multi-tenant identity.
- Enforce CPU, RAM, disk, I/O, process and network quotas with host cgroups and confinement.
- Encrypt backups and define retention. Reset must delete every backup copy and snapshot of that desktop; no recoverable copy may remain after reset completion.

## Acceptance tests
- Two browser profiles receive different identities, VM UUIDs and storage.
- Same profile reconnects to the same data volume after refresh/reopen.
- Two tabs cannot concurrently mount one writable volume.
- Stop/start preserves files.
- Expired, replayed, missing and cross-device reset challenges are rejected.
- Incorrect confirmation never queues deletion.
- Active VM is fenced/stopped before storage deletion.
- Completion is reported only after the host verifies all old root/data volumes, snapshots and backup copies are gone and a clean desktop is reprovisioned.
- Forged IDs, paths, QEMU options, WebSocket targets and cross-device calls are rejected.
- Cookies are Secure, HttpOnly, SameSite=Strict; raw tokens never reach logs/database.
- Capacity exhaustion never falls back to a shared desktop.

## Current status
The existing live-preview host setup is a single-operator, single-VM scaffold. This document specifies the multi-tenant design; it does not claim the device control plane, host agent, per-device VM provisioning, encrypted storage or reset deletion workflow is implemented or live. Keep public access disabled until these components and tests are complete.