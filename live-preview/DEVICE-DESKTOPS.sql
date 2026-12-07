-- Reference PostgreSQL schema. Apply only in a reviewed control-plane migration.
-- Never store the raw browser bearer token.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TYPE desktop_state AS ENUM ('provisioning','stopped','starting','running','stopping','deleting','reset','error');

CREATE TABLE browser_devices (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  token_digest BYTEA NOT NULL UNIQUE,
  bootstrap_key_digest BYTEA,
  token_rotated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  revoked_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX browser_devices_bootstrap_key_digest_uidx
  ON browser_devices (bootstrap_key_digest)
  WHERE bootstrap_key_digest IS NOT NULL;

CREATE TABLE persistent_desktops (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  device_id UUID NOT NULL UNIQUE REFERENCES browser_devices(id) ON DELETE RESTRICT,
  state desktop_state NOT NULL DEFAULT 'provisioning',
  desktop_version BIGINT NOT NULL DEFAULT 1 CHECK (desktop_version > 0),
  host_id TEXT,
  volume_id TEXT UNIQUE,
  vm_id TEXT UNIQUE,
  root_image_version TEXT NOT NULL,
  data_quota_bytes BIGINT NOT NULL CHECK (data_quota_bytes > 0),
  cpu_quota INTEGER NOT NULL CHECK (cpu_quota BETWEEN 1 AND 4),
  memory_quota_mb INTEGER NOT NULL CHECK (memory_quota_mb BETWEEN 1024 AND 8192),
  active_lease_digest BYTEA,
  lease_expires_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  reset_requested_at TIMESTAMPTZ,
  reset_completed_at TIMESTAMPTZ,
  last_active_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE desktop_reset_challenges (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  desktop_id UUID NOT NULL REFERENCES persistent_desktops(id) ON DELETE RESTRICT,
  challenge_digest BYTEA NOT NULL UNIQUE,
  desktop_version BIGINT NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE desktop_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  desktop_id UUID NOT NULL REFERENCES persistent_desktops(id) ON DELETE RESTRICT,
  operation TEXT NOT NULL CHECK (operation IN ('provision','start','stop','reset')),
  status TEXT NOT NULL CHECK (status IN ('queued','running','succeeded','failed')),
  attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  idempotency_key UUID NOT NULL UNIQUE DEFAULT gen_random_uuid(),
  requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at TIMESTAMPTZ,
  safe_error_code TEXT
);

CREATE INDEX desktop_jobs_queue_idx ON desktop_jobs(status, requested_at);
CREATE INDEX desktop_lease_expiry_idx ON persistent_desktops(lease_expires_at)
  WHERE active_lease_digest IS NOT NULL;
CREATE INDEX devices_last_seen_idx ON browser_devices(last_seen_at);

-- Do not cascade-delete volumes/jobs. Keep an auditable tombstone until
-- the host agent confirms the VM is fenced and all owned storage is gone.