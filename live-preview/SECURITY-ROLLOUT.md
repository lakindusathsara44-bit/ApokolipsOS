# Multi-tenant live-preview rollout gates

Do not switch the public preview hostname from protected single-operator mode to anonymous device sessions until every gate passes.

## Gate A — Control plane
- IndexedDB browser-profile bootstrap, HMAC-derived HttpOnly device cookies, digest-only key storage, revocation and CSRF/Origin validation are implemented and tested.
- The server-only HMAC secret is backed up and kept stable; key rotation has a reviewed migration/recovery plan.
- Database migrations, transactional device-to-desktop uniqueness, durable job queue and audit events are deployed.
- Strict request limits, rate limits and generic public errors are enabled.
- No account or OAuth dependency is introduced.

## Gate B — VM/storage isolation
- Host agent runs on a dedicated x86_64 KVM host.
- Per-desktop VM creation uses a verified immutable base image and separate data volume.
- Per-VM VNC/WebSocket endpoints are private and lease-authorized.
- CPU, RAM, disk and concurrency quotas are enforced before provisioning.
- A writable data volume can never be mounted by two VMs simultaneously.

## Gate C — Reset correctness
- Reset challenge is single-use, short-lived and bound to the device and desktop version.
- Explicit confirmation phrase is required.
- VM is fenced and stopped before disk deletion.
- Host verifies removal of all data volumes, snapshots and relevant backups under the published retention policy.
- UI distinguishes requested, in-progress, completed and failed states.

## Gate D — Verification
- Unit, integration and security tests cover every acceptance test in DEVICE-DESKTOPS.md.
- Test two separate browser profiles and reconnect/reset flows.
- Verify mobile touch input, keyboard, reconnect and idle shutdown.
- Load-test admission control; capacity exhaustion must never map visitors to a shared VM.
- Complete an operator runbook, backup/restore drill, monitoring and incident response plan.

## Launch policy
The current single-VM system remains restricted to its operator until all gates pass. Do not remove Nginx authentication or enable anonymous public access as a shortcut. GitHub Pages cannot host the VM control plane or KVM guest; API and host agent require a separately provisioned server.