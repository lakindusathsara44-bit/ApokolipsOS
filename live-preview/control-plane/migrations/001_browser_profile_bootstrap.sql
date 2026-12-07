-- Upgrade an existing Apokolips OS control-plane database for stable
-- browser-profile bootstrap. Run once before deploying the matching API.
BEGIN;

ALTER TABLE browser_devices
  ADD COLUMN IF NOT EXISTS bootstrap_key_digest BYTEA;

CREATE UNIQUE INDEX IF NOT EXISTS browser_devices_bootstrap_key_digest_uidx
  ON browser_devices (bootstrap_key_digest)
  WHERE bootstrap_key_digest IS NOT NULL;

COMMIT;
