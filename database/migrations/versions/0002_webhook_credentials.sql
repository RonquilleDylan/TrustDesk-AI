-- TrustDesk AI: migration 0002 (S1-05, S1-08).
--   * integration_settings gains the opaque webhook credential binding: credential_id resolves to
--     exactly one tenant, vendor, allowed adapter and secret_ref (docs/openapi.yaml ingestEvent).
--   * tickets keep the claimed employee and assigned agent references verbatim, so a claim that
--     does not resolve to a directory identity is still recorded as the claim it was.
-- Same restrictions as 0001: no percent signs and no colon followed by a letter in this file.

ALTER TABLE integration_settings
  ADD COLUMN credential_id text,
  ADD COLUMN adapter text,
  ADD COLUMN enabled boolean NOT NULL DEFAULT true;
UPDATE integration_settings
SET credential_id = 'whc-' || CAST(integration_id AS text), adapter = vendor
WHERE credential_id IS NULL;
ALTER TABLE integration_settings
  ALTER COLUMN credential_id SET NOT NULL,
  ALTER COLUMN adapter SET NOT NULL,
  ADD CONSTRAINT integration_settings_credential_id_format
    CHECK (credential_id ~ '^[A-Za-z0-9][A-Za-z0-9_.-]{7,127}$');
-- Credential IDs are resolved before a tenant context exists, so they are unique globally.
CREATE UNIQUE INDEX integration_settings_credential_idx ON integration_settings (credential_id);

ALTER TABLE tickets
  ADD COLUMN claimed_employee_ref text,
  ADD COLUMN assigned_agent_ref text;
GRANT INSERT (claimed_employee_ref, assigned_agent_ref) ON tickets TO trustdesk_app;
