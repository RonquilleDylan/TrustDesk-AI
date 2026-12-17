-- TrustDesk AI: initial schema (migration 0001).
-- Rules enforced here:
--   * tenant_id on every tenant-owned table; composite foreign keys keep children in the same tenant.
--   * Credentials hold public keys and metadata only.
--   * Grants are consumed once through consume_authorization_grant().
--   * audit_events is append-only: no UPDATE, DELETE or TRUNCATE for any role (trigger) and the
--     application role has no such privileges at all (GRANT/REVOKE below).
-- Keep this file free of the characters percent and colon-followed-by-a-letter: it is executed
-- through the database driver without parameter parsing.

CREATE TABLE tenants (
  tenant_id     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name          text NOT NULL,
  enforcement_mode text NOT NULL DEFAULT 'advisory' CHECK (enforcement_mode IN ('advisory','enforced')),
  auth_mode     text NOT NULL DEFAULT 'native' CHECK (auth_mode IN ('native','federated','hybrid')),
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE SCHEMA trustdesk_private;
REVOKE ALL ON SCHEMA trustdesk_private FROM PUBLIC;
CREATE TABLE trustdesk_private.tenant_database_roles (
  database_role name NOT NULL PRIMARY KEY,
  tenant_id uuid NOT NULL REFERENCES tenants (tenant_id)
);
REVOKE ALL ON trustdesk_private.tenant_database_roles FROM PUBLIC;

CREATE TABLE agents (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  agent_id      uuid NOT NULL DEFAULT gen_random_uuid(),
  external_ref  text NOT NULL,
  role          text NOT NULL CHECK (role IN ('help_desk_agent','security_approver','tenant_admin','auditor')),
  disabled_at   timestamptz,
  PRIMARY KEY (tenant_id, agent_id),
  UNIQUE (tenant_id, external_ref)
);

CREATE TABLE directory_identities (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  identity_id   uuid NOT NULL DEFAULT gen_random_uuid(),
  directory_object_id text NOT NULL,
  employee_id   text,
  display_name  text NOT NULL,
  privilege_tier text NOT NULL DEFAULT 'standard' CHECK (privilege_tier IN ('standard','elevated','privileged')),
  synced_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, identity_id),
  UNIQUE (tenant_id, directory_object_id)
);

CREATE TABLE credentials (
  tenant_id     uuid NOT NULL,
  credential_id bytea NOT NULL,
  identity_id   uuid NOT NULL,
  public_key    bytea NOT NULL,
  sign_count    bigint NOT NULL DEFAULT 0,
  device_bound  boolean,
  transports    text[],
  label         text,
  enrolled_via  text NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  revoked_at    timestamptz,
  PRIMARY KEY (tenant_id, credential_id),
  FOREIGN KEY (tenant_id, identity_id) REFERENCES directory_identities
);

CREATE TABLE integration_settings (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  integration_id uuid NOT NULL DEFAULT gen_random_uuid(),
  kind          text NOT NULL CHECK (kind IN ('ticketing','directory','communication','authenticator','siem')),
  vendor        text NOT NULL,
  endpoint      text NOT NULL,
  secret_ref    text NOT NULL,
  field_mapping jsonb NOT NULL DEFAULT '{}',
  schema_version text NOT NULL DEFAULT '1',
  is_mock       boolean NOT NULL DEFAULT false,
  PRIMARY KEY (tenant_id, integration_id)
);

CREATE TABLE tickets (
  tenant_id     uuid NOT NULL,
  ticket_pk     uuid NOT NULL DEFAULT gen_random_uuid(),
  source_vendor text NOT NULL,
  external_ticket_id text NOT NULL,
  assigned_agent_id uuid,
  claimed_identity_id uuid,
  requested_operation text CHECK (requested_operation IS NULL OR requested_operation IN
                    ('general_support','password_reset','account_unlock','mfa_reset','privileged_recovery','sensitive_disclosure')),
  status        text,
  updated_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, ticket_pk),
  UNIQUE (tenant_id, source_vendor, external_ticket_id),
  FOREIGN KEY (tenant_id, assigned_agent_id) REFERENCES agents,
  FOREIGN KEY (tenant_id, claimed_identity_id) REFERENCES directory_identities
);

CREATE TABLE inbound_events (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  integration_id uuid NOT NULL,
  source_vendor text NOT NULL,
  external_event_id text NOT NULL,
  receipt_id    uuid NOT NULL DEFAULT gen_random_uuid(),
  received_at   timestamptz NOT NULL DEFAULT now(),
  payload       jsonb NOT NULL,
  status        text NOT NULL DEFAULT 'accepted' CHECK (status IN ('accepted','processed','rejected','dead_letter')),
  failure_reason text,
  PRIMARY KEY (tenant_id, integration_id, external_event_id),
  FOREIGN KEY (tenant_id, integration_id) REFERENCES integration_settings (tenant_id, integration_id)
);

CREATE TABLE communication_sessions (
  tenant_id     uuid NOT NULL,
  comm_pk       uuid NOT NULL DEFAULT gen_random_uuid(),
  external_call_id text NOT NULL,
  ticket_pk     uuid,
  started_at    timestamptz,
  ended_at      timestamptz,
  PRIMARY KEY (tenant_id, comm_pk),
  UNIQUE (tenant_id, external_call_id),
  FOREIGN KEY (tenant_id, ticket_pk) REFERENCES tickets
);

CREATE TABLE media_risk_events (
  tenant_id     uuid NOT NULL,
  event_id      uuid NOT NULL DEFAULT gen_random_uuid(),
  comm_pk       uuid NOT NULL,
  kind          text NOT NULL CHECK (kind IN ('synthetic_speech','social_engineering')),
  state         text NOT NULL CHECK (state IN ('clean_signal','suspicious','uncertain','unavailable')),
  score         real,
  quality       real,
  model_version text,
  evidence_spans jsonb,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, event_id),
  FOREIGN KEY (tenant_id, comm_pk) REFERENCES communication_sessions
);

CREATE TABLE verification_sessions (
  tenant_id     uuid NOT NULL,
  verification_id uuid NOT NULL DEFAULT gen_random_uuid(),
  ticket_pk     uuid NOT NULL,
  identity_id   uuid NOT NULL,
  comm_pk       uuid,
  operation     text NOT NULL CHECK (operation IN ('general_support','password_reset','account_unlock','mfa_reset','privileged_recovery','sensitive_disclosure')),
  requested_by_agent_id uuid NOT NULL,
  status        text NOT NULL DEFAULT 'created' CHECK (status IN ('created','pending','verified','failed','expired','cancelled')),
  expires_at    timestamptz NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, verification_id),
  UNIQUE (tenant_id, verification_id, operation),
  FOREIGN KEY (tenant_id, ticket_pk) REFERENCES tickets,
  FOREIGN KEY (tenant_id, identity_id) REFERENCES directory_identities,
  FOREIGN KEY (tenant_id, comm_pk) REFERENCES communication_sessions,
  FOREIGN KEY (tenant_id, requested_by_agent_id) REFERENCES agents
);
CREATE INDEX verification_sessions_ticket_idx ON verification_sessions (tenant_id, ticket_pk);

CREATE TABLE challenges (
  tenant_id     uuid NOT NULL,
  challenge_id  uuid NOT NULL DEFAULT gen_random_uuid(),
  verification_id uuid NOT NULL,
  method        text NOT NULL,
  challenge_hash bytea NOT NULL,
  expires_at    timestamptz NOT NULL,
  consumed_at   timestamptz,
  PRIMARY KEY (tenant_id, challenge_id),
  UNIQUE (tenant_id, challenge_id, verification_id),
  FOREIGN KEY (tenant_id, verification_id) REFERENCES verification_sessions
);

CREATE TABLE evidence (
  tenant_id     uuid NOT NULL,
  evidence_id   uuid NOT NULL DEFAULT gen_random_uuid(),
  verification_id uuid NOT NULL,
  challenge_id  uuid,
  credential_id bytea,
  method        text NOT NULL,
  result        text NOT NULL CHECK (result IN ('valid','invalid')),
  failure_reason text,
  user_verified boolean,
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, evidence_id),
  FOREIGN KEY (tenant_id, verification_id) REFERENCES verification_sessions,
  FOREIGN KEY (tenant_id, challenge_id, verification_id)
    REFERENCES challenges (tenant_id, challenge_id, verification_id),
  FOREIGN KEY (tenant_id, credential_id) REFERENCES credentials (tenant_id, credential_id),
  -- A challenge backs at most one evidence record.
  UNIQUE (tenant_id, challenge_id),
  -- Valid passkey evidence must name the challenge it answered and the credential that signed it.
  CHECK (result <> 'valid' OR method <> 'webauthn'
         OR (challenge_id IS NOT NULL AND credential_id IS NOT NULL))
);

CREATE TABLE policy_versions (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  policy_version integer NOT NULL,
  content       jsonb NOT NULL,
  activated_at  timestamptz,
  created_by    uuid,
  PRIMARY KEY (tenant_id, policy_version)
);

CREATE TABLE operations (
  tenant_id     uuid NOT NULL,
  operation_id  uuid NOT NULL DEFAULT gen_random_uuid(),
  verification_id uuid NOT NULL,
  target_identity_id uuid NOT NULL,
  operation     text NOT NULL CHECK (operation IN ('general_support','password_reset','account_unlock','mfa_reset','privileged_recovery','sensitive_disclosure')),
  request_hash  bytea NOT NULL,
  status        text NOT NULL DEFAULT 'requested' CHECK (status IN
                  ('requested','awaiting_evidence','awaiting_review','authorized','executing','succeeded','failed','needs_reconciliation','denied','expired')),
  created_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, operation_id),
  UNIQUE (tenant_id, operation_id, verification_id, target_identity_id, operation, request_hash),
  FOREIGN KEY (tenant_id, verification_id, operation)
    REFERENCES verification_sessions (tenant_id, verification_id, operation),
  FOREIGN KEY (tenant_id, target_identity_id) REFERENCES directory_identities
);

CREATE TABLE approvals (
  tenant_id     uuid NOT NULL,
  approval_id   uuid NOT NULL DEFAULT gen_random_uuid(),
  operation_id  uuid NOT NULL,
  approver_agent_id uuid NOT NULL,
  decision      text NOT NULL CHECK (decision IN ('approved','rejected')),
  decided_at    timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, approval_id),
  FOREIGN KEY (tenant_id, operation_id) REFERENCES operations,
  FOREIGN KEY (tenant_id, approver_agent_id) REFERENCES agents
);

CREATE TABLE authorization_grants (
  tenant_id     uuid NOT NULL,
  grant_id      uuid NOT NULL DEFAULT gen_random_uuid(),
  operation_id  uuid NOT NULL,
  actor_agent_id uuid NOT NULL,
  target_identity_id uuid NOT NULL,
  operation     text NOT NULL CHECK (operation IN ('general_support','password_reset','account_unlock','mfa_reset','privileged_recovery','sensitive_disclosure')),
  request_hash  bytea NOT NULL,
  policy_version integer NOT NULL,
  verification_id uuid NOT NULL,
  expires_at    timestamptz NOT NULL,
  consumed_at   timestamptz,
  PRIMARY KEY (tenant_id, grant_id),
  FOREIGN KEY (tenant_id, operation_id, verification_id, target_identity_id, operation, request_hash)
    REFERENCES operations (tenant_id, operation_id, verification_id, target_identity_id, operation, request_hash),
  FOREIGN KEY (tenant_id, actor_agent_id) REFERENCES agents (tenant_id, agent_id),
  FOREIGN KEY (tenant_id, target_identity_id) REFERENCES directory_identities (tenant_id, identity_id),
  FOREIGN KEY (tenant_id, policy_version) REFERENCES policy_versions (tenant_id, policy_version),
  FOREIGN KEY (tenant_id, verification_id) REFERENCES verification_sessions (tenant_id, verification_id),
  CHECK (operation IN ('general_support','password_reset','account_unlock','mfa_reset','privileged_recovery','sensitive_disclosure'))
);
-- The App role may consume a grant through the guarded function below, but cannot create or
-- rewrite grants. A zero result means replay, expiry, tampered request, or wrong actor.

-- Approvals a grant relies on. A trigger below admits only approved decisions for the grant's
-- own operation.
CREATE TABLE grant_approvals (
  tenant_id     uuid NOT NULL,
  grant_id      uuid NOT NULL,
  approval_id   uuid NOT NULL,
  PRIMARY KEY (tenant_id, grant_id, approval_id),
  FOREIGN KEY (tenant_id, grant_id) REFERENCES authorization_grants (tenant_id, grant_id),
  FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals (tenant_id, approval_id)
);

CREATE TABLE operation_attempts (
  tenant_id     uuid NOT NULL,
  attempt_id    uuid NOT NULL DEFAULT gen_random_uuid(),
  operation_id  uuid NOT NULL,
  grant_id      uuid NOT NULL,
  started_at    timestamptz NOT NULL DEFAULT now(),
  finished_at   timestamptz,
  outcome       text CHECK (outcome IN ('succeeded','failed','ambiguous')),
  detail        text,
  PRIMARY KEY (tenant_id, attempt_id),
  FOREIGN KEY (tenant_id, operation_id) REFERENCES operations,
  FOREIGN KEY (tenant_id, grant_id) REFERENCES authorization_grants
);

CREATE TABLE audit_events (
  tenant_id     uuid NOT NULL REFERENCES tenants,
  seq           bigint GENERATED ALWAYS AS IDENTITY,
  -- Per-tenant chain position, assigned by audit_events_set_hash() under the tenant lock.
  -- Verify the chain in chain_pos order, not seq order.
  chain_pos     bigint NOT NULL,
  event_id      uuid NOT NULL DEFAULT gen_random_uuid(),
  occurred_at   timestamptz NOT NULL DEFAULT now(),
  event_type    text NOT NULL,
  correlation_id text NOT NULL,
  actor         text,
  target        text,
  outcome       text,
  detail        jsonb NOT NULL DEFAULT '{}',
  prev_hash     bytea,
  hash          bytea NOT NULL,
  PRIMARY KEY (tenant_id, seq),
  UNIQUE (tenant_id, chain_pos)
);
CREATE INDEX audit_events_correlation_idx ON audit_events (tenant_id, correlation_id);

CREATE EXTENSION IF NOT EXISTS pgcrypto;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE FUNCTION audit_events_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_events is append-only';
END
$$;
CREATE TRIGGER audit_no_update_delete BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION audit_events_immutable();
CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit_events
  FOR EACH STATEMENT EXECUTE FUNCTION audit_events_immutable();

CREATE FUNCTION audit_events_set_hash() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
DECLARE
  previous_hash bytea;
  previous_pos bigint;
BEGIN
  -- The chain position is assigned only after the tenant lock is held, so chain order and
  -- chain_pos order always agree. The lookup below must see rows committed while this
  -- transaction waited for the lock, which only READ COMMITTED guarantees.
  IF current_setting('transaction_isolation') <> 'read committed' THEN
    RAISE EXCEPTION 'audit events must be written under READ COMMITTED';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended(CAST(NEW.tenant_id AS text), 0));
  SELECT ae.hash, ae.chain_pos INTO previous_hash, previous_pos
  FROM public.audit_events ae
  WHERE ae.tenant_id = NEW.tenant_id
  ORDER BY ae.chain_pos DESC
  LIMIT 1;

  NEW.chain_pos := coalesce(previous_pos, 0) + 1;
  NEW.prev_hash := previous_hash;
  -- occurred_at is hashed as integer microseconds since the Unix epoch, which does not depend
  -- on the session TimeZone or DateStyle. Verifiers must use the same canonical form.
  NEW.hash := public.digest(
    coalesce(previous_hash, decode('', 'hex')) ||
    convert_to(CAST(jsonb_build_array(
      NEW.tenant_id, NEW.chain_pos, NEW.event_id,
      CAST(extract(epoch FROM NEW.occurred_at) * 1000000 AS bigint), NEW.event_type,
      NEW.correlation_id, NEW.actor, NEW.target, NEW.outcome, NEW.detail,
      encode(previous_hash, 'hex')
    ) AS text), 'UTF8'),
    'sha256'
  );
  RETURN NEW;
END
$$;
CREATE TRIGGER audit_set_hash BEFORE INSERT ON audit_events
  FOR EACH ROW EXECUTE FUNCTION audit_events_set_hash();

CREATE FUNCTION immutable_security_record() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'security records are immutable';
END
$$;
CREATE TRIGGER evidence_immutable BEFORE UPDATE OR DELETE ON evidence
  FOR EACH ROW EXECUTE FUNCTION immutable_security_record();
CREATE TRIGGER approvals_immutable BEFORE UPDATE OR DELETE ON approvals
  FOR EACH ROW EXECUTE FUNCTION immutable_security_record();
CREATE TRIGGER grant_approvals_immutable BEFORE UPDATE OR DELETE ON grant_approvals
  FOR EACH ROW EXECUTE FUNCTION immutable_security_record();

-- Separation of duties. The database cannot tell which agent is behind a service login, so the
-- approval service must still take approver_agent_id from the authenticated session; this
-- trigger rejects approvers who are disabled, lack the approver role, or requested the operation.
CREATE FUNCTION approvals_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM public.agents a
    WHERE a.tenant_id = NEW.tenant_id AND a.agent_id = NEW.approver_agent_id
      AND a.role = 'security_approver' AND a.disabled_at IS NULL
  ) THEN
    RAISE EXCEPTION 'approver must be an active security_approver';
  END IF;
  IF EXISTS (
    SELECT 1
    FROM public.operations o
    JOIN public.verification_sessions v
      ON v.tenant_id = o.tenant_id AND v.verification_id = o.verification_id
    WHERE o.tenant_id = NEW.tenant_id AND o.operation_id = NEW.operation_id
      AND v.requested_by_agent_id = NEW.approver_agent_id
  ) THEN
    RAISE EXCEPTION 'an agent cannot approve an operation they requested';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER approvals_guard BEFORE INSERT ON approvals
  FOR EACH ROW EXECUTE FUNCTION approvals_guard();

CREATE FUNCTION grant_approvals_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM public.approvals ap
    JOIN public.authorization_grants g
      ON g.tenant_id = ap.tenant_id AND g.operation_id = ap.operation_id
    WHERE ap.tenant_id = NEW.tenant_id AND ap.approval_id = NEW.approval_id
      AND g.grant_id = NEW.grant_id AND ap.decision = 'approved'
  ) THEN
    RAISE EXCEPTION 'a grant may cite only approved decisions for its own operation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER grant_approvals_guard BEFORE INSERT ON grant_approvals
  FOR EACH ROW EXECUTE FUNCTION grant_approvals_guard();

-- Valid evidence must answer a challenge that was consumed before it expired, signed by an
-- unrevoked credential enrolled for the identity being verified.
CREATE FUNCTION evidence_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF NEW.result <> 'valid' THEN
    RETURN NEW;
  END IF;
  IF NEW.challenge_id IS NULL OR NOT EXISTS (
    SELECT 1 FROM public.challenges c
    WHERE c.tenant_id = NEW.tenant_id AND c.challenge_id = NEW.challenge_id
      AND c.verification_id = NEW.verification_id
      AND c.consumed_at IS NOT NULL AND c.consumed_at <= c.expires_at
  ) THEN
    RAISE EXCEPTION 'valid evidence requires a challenge consumed before expiry';
  END IF;
  IF NEW.credential_id IS NOT NULL AND NOT EXISTS (
    SELECT 1
    FROM public.credentials cr
    JOIN public.verification_sessions v
      ON v.tenant_id = cr.tenant_id AND v.identity_id = cr.identity_id
    WHERE cr.tenant_id = NEW.tenant_id AND cr.credential_id = NEW.credential_id
      AND v.verification_id = NEW.verification_id AND cr.revoked_at IS NULL
  ) THEN
    RAISE EXCEPTION 'credential is revoked or not enrolled for this identity';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER evidence_guard BEFORE INSERT ON evidence
  FOR EACH ROW EXECUTE FUNCTION evidence_guard();

-- Status changes. The application role may update only the status column (grants below); these
-- triggers allow only forward transitions and require the evidence or grant each step relies on.
CREATE FUNCTION verification_status_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
    RETURN NEW;
  END IF;
  IF OLD.status || '>' || NEW.status NOT IN (
    'created>pending', 'created>verified', 'created>failed', 'created>expired',
    'created>cancelled', 'pending>verified', 'pending>failed', 'pending>expired',
    'pending>cancelled'
  ) THEN
    RAISE EXCEPTION USING MESSAGE =
      'verification status cannot change from ' || OLD.status || ' to ' || NEW.status;
  END IF;
  IF NEW.status = 'verified' AND (OLD.expires_at <= clock_timestamp() OR NOT EXISTS (
    SELECT 1 FROM public.evidence e
    WHERE e.tenant_id = OLD.tenant_id AND e.verification_id = OLD.verification_id
      AND e.result = 'valid'
  )) THEN
    RAISE EXCEPTION 'verification requires valid evidence before expiry';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER verification_status_guard BEFORE UPDATE ON verification_sessions
  FOR EACH ROW EXECUTE FUNCTION verification_status_guard();

CREATE FUNCTION operation_status_guard() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF NEW.status IS NOT DISTINCT FROM OLD.status THEN
    RETURN NEW;
  END IF;
  IF OLD.status || '>' || NEW.status NOT IN (
    'requested>awaiting_evidence', 'requested>awaiting_review', 'requested>authorized',
    'requested>denied', 'requested>expired',
    'awaiting_evidence>awaiting_review', 'awaiting_evidence>authorized',
    'awaiting_evidence>denied', 'awaiting_evidence>expired',
    'awaiting_review>authorized', 'awaiting_review>denied', 'awaiting_review>expired',
    'authorized>executing', 'authorized>expired',
    'executing>succeeded', 'executing>failed', 'executing>needs_reconciliation',
    'needs_reconciliation>succeeded', 'needs_reconciliation>failed'
  ) THEN
    RAISE EXCEPTION USING MESSAGE =
      'operation status cannot change from ' || OLD.status || ' to ' || NEW.status;
  END IF;
  IF NEW.status = 'authorized' AND NOT EXISTS (
    SELECT 1 FROM public.authorization_grants g
    WHERE g.tenant_id = OLD.tenant_id AND g.operation_id = OLD.operation_id
  ) THEN
    RAISE EXCEPTION 'an operation is authorized only once a grant exists';
  END IF;
  IF NEW.status = 'executing' AND NOT EXISTS (
    SELECT 1 FROM public.authorization_grants g
    WHERE g.tenant_id = OLD.tenant_id AND g.operation_id = OLD.operation_id
      AND g.consumed_at IS NOT NULL
  ) THEN
    RAISE EXCEPTION 'an operation executes only after its grant is consumed';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER operation_status_guard BEFORE UPDATE ON operations
  FOR EACH ROW EXECUTE FUNCTION operation_status_guard();

CREATE FUNCTION authorization_grants_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'authorization grants cannot be deleted';
  END IF;
  IF ROW(
    NEW.tenant_id, NEW.grant_id, NEW.operation_id, NEW.actor_agent_id,
    NEW.target_identity_id, NEW.operation, NEW.request_hash, NEW.policy_version,
    NEW.verification_id, NEW.expires_at
  ) IS DISTINCT FROM ROW(
    OLD.tenant_id, OLD.grant_id, OLD.operation_id, OLD.actor_agent_id,
    OLD.target_identity_id, OLD.operation, OLD.request_hash, OLD.policy_version,
    OLD.verification_id, OLD.expires_at
  ) OR (OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at) THEN
    RAISE EXCEPTION 'authorization grants are immutable except for first consumption';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER authorization_grants_guard
  BEFORE UPDATE OR DELETE ON authorization_grants
  FOR EACH ROW EXECUTE FUNCTION authorization_grants_guard();

CREATE FUNCTION challenge_consumption_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.consumed_at IS NOT NULL AND NEW.consumed_at IS DISTINCT FROM OLD.consumed_at THEN
    RAISE EXCEPTION 'consumed challenges cannot be reset';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER challenge_consumption_guard
  BEFORE UPDATE ON challenges
  FOR EACH ROW EXECUTE FUNCTION challenge_consumption_guard();

CREATE FUNCTION trustdesk_current_tenant_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, trustdesk_private AS $$
  SELECT tenant_id
  FROM trustdesk_private.tenant_database_roles
  WHERE database_role = session_user
$$;
REVOKE ALL ON FUNCTION trustdesk_current_tenant_id() FROM PUBLIC;

CREATE FUNCTION consume_authorization_grant(
  requested_grant_id uuid,
  requested_hash bytea,
  requested_actor_id uuid
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public AS $$
BEGIN
  IF public.trustdesk_current_tenant_id() IS NULL THEN
    RETURN false;
  END IF;
  UPDATE public.authorization_grants
  SET consumed_at = clock_timestamp()
  WHERE tenant_id = public.trustdesk_current_tenant_id()
    AND grant_id = requested_grant_id
    AND consumed_at IS NULL
    AND expires_at > clock_timestamp()
    AND request_hash = requested_hash
    AND actor_agent_id = requested_actor_id;
  RETURN FOUND;
END
$$;
REVOKE ALL ON FUNCTION consume_authorization_grant(uuid, bytea, uuid) FROM PUBLIC;

-- Each database login is permanently bound to one tenant by an owner-managed mapping.
-- A shared login must never be mapped to multiple tenants.
DO $$
DECLARE
  table_name name;
BEGIN
  FOR table_name IN
    SELECT CAST(c.table_name AS name)
    FROM information_schema.columns c
    WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id'
  LOOP
    EXECUTE 'ALTER TABLE public.' || quote_ident(table_name) || ' ENABLE ROW LEVEL SECURITY';
    EXECUTE 'ALTER TABLE public.' || quote_ident(table_name) || ' FORCE ROW LEVEL SECURITY';
    EXECUTE 'CREATE POLICY tenant_isolation ON public.' || quote_ident(table_name) ||
      ' USING (tenant_id = public.trustdesk_current_tenant_id())' ||
      ' WITH CHECK (tenant_id = public.trustdesk_current_tenant_id())';
  END LOOP;
END
$$;

-- Application and service roles are non-login groups. Infrastructure may create separate
-- tenant-bound logins and grant only the corresponding group role to each service.
DO $$
DECLARE
  role_name text;
BEGIN
  FOREACH role_name IN ARRAY ARRAY[
    'trustdesk_app',
    'trustdesk_evidence_writer',
    'trustdesk_approval_writer',
    'trustdesk_authorizer',
    'trustdesk_audit_writer',
    'trustdesk_credential_writer',
    'trustdesk_agent_admin'
  ] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
      EXECUTE 'CREATE ROLE ' || quote_ident(role_name) || ' NOLOGIN';
    END IF;
  END LOOP;
END
$$;
GRANT USAGE ON SCHEMA public TO trustdesk_app, trustdesk_evidence_writer,
  trustdesk_approval_writer, trustdesk_authorizer, trustdesk_audit_writer,
  trustdesk_credential_writer, trustdesk_agent_admin;
GRANT EXECUTE ON FUNCTION trustdesk_current_tenant_id() TO
  trustdesk_app, trustdesk_evidence_writer, trustdesk_approval_writer,
  trustdesk_authorizer, trustdesk_audit_writer, trustdesk_credential_writer,
  trustdesk_agent_admin;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO trustdesk_app;
GRANT INSERT (tenant_id, integration_id, source_vendor, external_event_id, payload) ON inbound_events
  TO trustdesk_app;
GRANT INSERT (tenant_id, source_vendor, external_ticket_id, assigned_agent_id,
  claimed_identity_id, requested_operation) ON tickets TO trustdesk_app;
GRANT INSERT (tenant_id, external_call_id, ticket_pk, started_at) ON communication_sessions
  TO trustdesk_app;
GRANT INSERT ON media_risk_events TO trustdesk_app;
GRANT INSERT (tenant_id, ticket_pk, identity_id, comm_pk, operation,
  requested_by_agent_id, expires_at) ON verification_sessions TO trustdesk_app;
GRANT INSERT (tenant_id, verification_id, method, challenge_hash, expires_at)
  ON challenges TO trustdesk_app;
GRANT INSERT (tenant_id, verification_id, target_identity_id, operation, request_hash)
  ON operations TO trustdesk_app;
GRANT INSERT (tenant_id, operation_id, grant_id, detail) ON operation_attempts
  TO trustdesk_app;
GRANT UPDATE (status, failure_reason) ON inbound_events TO trustdesk_app;
GRANT UPDATE (assigned_agent_id, claimed_identity_id, requested_operation, status, updated_at)
  ON tickets TO trustdesk_app;
GRANT UPDATE (ended_at) ON communication_sessions TO trustdesk_app;
GRANT UPDATE (consumed_at) ON challenges TO trustdesk_app;
GRANT UPDATE (finished_at, outcome, detail) ON operation_attempts TO trustdesk_app;
-- Status only; verification_status_guard and operation_status_guard enforce the transitions.
GRANT UPDATE (status) ON verification_sessions, operations TO trustdesk_app;

GRANT SELECT ON verification_sessions, challenges, credentials, agents,
  directory_identities TO trustdesk_evidence_writer;
GRANT INSERT ON evidence TO trustdesk_evidence_writer;
GRANT SELECT ON operations, agents TO trustdesk_approval_writer;
GRANT INSERT ON approvals TO trustdesk_approval_writer;
GRANT SELECT ON operations, evidence, approvals, policy_versions,
  verification_sessions, agents, authorization_grants TO trustdesk_authorizer;
GRANT INSERT ON authorization_grants TO trustdesk_authorizer;
GRANT SELECT, INSERT ON grant_approvals TO trustdesk_authorizer;
GRANT SELECT ON audit_events TO trustdesk_audit_writer;
GRANT INSERT ON audit_events TO trustdesk_audit_writer;
GRANT SELECT ON directory_identities, credentials TO trustdesk_credential_writer;
GRANT INSERT ON credentials TO trustdesk_credential_writer;
GRANT SELECT ON tenants, agents TO trustdesk_agent_admin;
GRANT INSERT, UPDATE (role, disabled_at) ON agents TO trustdesk_agent_admin;
GRANT USAGE, SELECT ON SEQUENCE audit_events_seq_seq TO trustdesk_audit_writer;
GRANT EXECUTE ON FUNCTION consume_authorization_grant(uuid, bytea, uuid) TO trustdesk_app;

DO $$
DECLARE
  table_name name;
BEGIN
  FOR table_name IN
    SELECT CAST(c.table_name AS name)
    FROM information_schema.columns c
    WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id'
  LOOP
    EXECUTE 'REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER ON public.' ||
      quote_ident(table_name) || ' FROM trustdesk_app';
  END LOOP;
END
$$;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON tenants, agents, directory_identities,
  credentials, policy_versions, evidence, approvals, authorization_grants, grant_approvals,
  audit_events FROM trustdesk_app;
REVOKE UPDATE, DELETE, TRUNCATE ON evidence, approvals, authorization_grants, grant_approvals,
  audit_events
  FROM trustdesk_app;
REVOKE ALL ON SCHEMA trustdesk_private FROM trustdesk_app;
