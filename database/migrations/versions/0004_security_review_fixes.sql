-- TrustDesk AI: migration 0004 (review 2026-12-16 at 0d8bef7, findings FR-01, FR-05, FR-06).
-- Same restrictions as 0001: no percent signs and no colon followed by a letter in this file.

-- FR-01. Identity evidence must be a passkey assertion (invariant 1).
-- Evidence methods are the contract's MethodType values. Only webauthn evidence may be 'valid';
-- the existing table CHECK then requires the challenge it answered and the credential that
-- signed it, and evidence_guard requires that challenge to be consumed before expiry.
-- Approver review is recorded in approvals, not as evidence. AI or other signals never are.
ALTER TABLE evidence
  ADD CONSTRAINT evidence_method_allowed CHECK (method IN ('webauthn', 'federated_oidc')),
  ADD CONSTRAINT evidence_valid_requires_passkey CHECK (result <> 'valid' OR method = 'webauthn');

-- FR-05. Webhook redeliveries must carry the same body as the first delivery. The API stores
-- the SHA-256 of the raw signed body; a redelivery with a different body is rejected.
-- NULL means a row stored before this migration (not compared).
ALTER TABLE inbound_events ADD COLUMN payload_hash bytea
  CHECK (payload_hash IS NULL OR octet_length(payload_hash) = 32);
GRANT INSERT (payload_hash) ON inbound_events TO trustdesk_app;

-- FR-06. The application role may append only the audit events the application emits.
-- The tenant still comes from the login binding and the hash trigger still assigns chain_pos,
-- prev_hash and hash; actor, target and detail remain caller-supplied (see ADR-0004).
-- Adding an event type or outcome needs a migration, which is reviewed like any schema change.
CREATE OR REPLACE FUNCTION append_audit_event(
  p_event_type text,
  p_correlation_id text,
  p_actor text,
  p_target text,
  p_outcome text,
  p_detail jsonb
) RETURNS public.audit_events
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
DECLARE
  bound_tenant uuid := public.trustdesk_current_tenant_id();
  inserted public.audit_events;
BEGIN
  IF bound_tenant IS NULL THEN
    RAISE EXCEPTION 'database login is not bound to a tenant';
  END IF;
  IF p_event_type IS NULL OR p_event_type NOT IN (
    'authorization.decided',
    'directory.methods_listed',
    'directory.searched',
    'ticket.upserted',
    'verification.cancel_rejected',
    'verification.cancelled',
    'verification.create_rejected',
    'verification.created',
    'webhook.accepted',
    'webhook.dead_lettered',
    'webhook.duplicate',
    'webhook.rejected'
  ) THEN
    RAISE EXCEPTION 'audit event type is not allowed for this role';
  END IF;
  IF p_outcome IS NULL OR p_outcome NOT IN (
    'success', 'failure', 'rejected', 'duplicate',
    'granted', 'blocked', 'awaiting_approval', 'denied'
  ) THEN
    RAISE EXCEPTION 'audit outcome is not allowed for this role';
  END IF;
  INSERT INTO public.audit_events (tenant_id, event_type, correlation_id, actor, target, outcome,
    detail)
  VALUES (bound_tenant, p_event_type, p_correlation_id, p_actor, p_target, p_outcome,
    coalesce(p_detail, CAST('{}' AS jsonb)))
  RETURNING * INTO inserted;
  RETURN inserted;
END
$$;
REVOKE ALL ON FUNCTION append_audit_event(text, text, text, text, text, jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION append_audit_event(text, text, text, text, text, jsonb)
  TO trustdesk_app;
