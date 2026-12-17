-- Schema checks (S1-04 AC01, AC03, AC04). Run AFTER the migration. Leaves no data behind (ROLLBACK).
-- Any failed check aborts with a message starting with CHECK FAILED and a non-zero exit code.
\set ON_ERROR_STOP on

BEGIN;

DO $$
DECLARE
  t1 uuid := '11111111-1111-4111-8111-111111111111';
  t2 uuid := '22222222-2222-4222-8222-222222222222';
  a1 uuid := 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1';
  a2 uuid := 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2';
  ap1 uuid := 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaab1';
  i1 uuid := 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1';
  i2 uuid := 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb2';
  tp uuid; tp2 uuid; ig1 uuid; ig2 uuid; ch1 uuid; ch2 uuid; vs uuid; vs2 uuid; vs3 uuid; op uuid; g uuid; g2 uuid; n integer; missing text;
BEGIN
  INSERT INTO tenants (tenant_id, name) VALUES (t1, 'check-tenant-1'), (t2, 'check-tenant-2');
  INSERT INTO trustdesk_private.tenant_database_roles (database_role, tenant_id)
  VALUES (session_user::name, t1)
  ON CONFLICT (database_role) DO UPDATE SET tenant_id = EXCLUDED.tenant_id;
  INSERT INTO agents (tenant_id, agent_id, external_ref, role) VALUES
    (t1, a1, 'chk-agent-1', 'help_desk_agent'), (t2, a2, 'chk-agent-2', 'help_desk_agent'),
    (t1, ap1, 'chk-approver-1', 'security_approver');
  INSERT INTO directory_identities (tenant_id, identity_id, directory_object_id, employee_id, display_name) VALUES
    (t1, i1, 'chk-dir-1', 'EMP-1', 'Check One'), (t2, i2, 'chk-dir-2', 'EMP-1', 'Check Two');

  -- AC03: every tenant-owned table has tenant_id.
  SELECT string_agg(c.table_name, ', ') INTO missing
  FROM information_schema.tables c
  WHERE c.table_schema = 'public' AND c.table_type = 'BASE TABLE'
    AND c.table_name NOT IN ('tenants', 'alembic_version')
    AND NOT EXISTS (SELECT 1 FROM information_schema.columns col
                    WHERE col.table_schema = 'public' AND col.table_name = c.table_name
                      AND col.column_name = 'tenant_id');
  IF missing IS NOT NULL THEN
    RAISE EXCEPTION 'CHECK FAILED: tables without tenant_id: %', missing;
  END IF;

  -- AC03: the same employee_id in two tenants is allowed (tenant-scoped uniqueness).
  -- (Inserted above for t1 and t2; reaching here proves it.)

  -- AC03: cross-tenant references are rejected by composite foreign keys.
  BEGIN
    INSERT INTO tickets (tenant_id, source_vendor, external_ticket_id, assigned_agent_id)
    VALUES (t1, 'v', 'T-X', a2);
    RAISE EXCEPTION 'CHECK FAILED: ticket accepted an agent from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO credentials (tenant_id, credential_id, identity_id, public_key, enrolled_via)
    VALUES (t1, '\x01', i2, '\x02', 'test');
    RAISE EXCEPTION 'CHECK FAILED: credential accepted an identity from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;

  -- Same-tenant references work.
  INSERT INTO tickets (tenant_id, source_vendor, external_ticket_id, assigned_agent_id, claimed_identity_id)
  VALUES (t1, 'v', 'T-1', a1, i1) RETURNING ticket_pk INTO tp;

  BEGIN
    INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at)
    VALUES (t2, tp, i2, 'password_reset', a2, now() + interval '15 minutes');
    RAISE EXCEPTION 'CHECK FAILED: verification accepted a ticket from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;

  INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at)
  VALUES (t1, tp, i1, 'password_reset', a1, now() + interval '15 minutes') RETURNING verification_id INTO vs;

  INSERT INTO tickets (tenant_id, source_vendor, external_ticket_id, assigned_agent_id, claimed_identity_id)
  VALUES (t2, 'v', 'T-2', a2, i2) RETURNING ticket_pk INTO tp2;
  INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at)
  VALUES (t2, tp2, i2, 'password_reset', a2, now() + interval '15 minutes') RETURNING verification_id INTO vs2;
  INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at)
  VALUES (t2, tp2, i2, 'password_reset', a2, now() + interval '15 minutes') RETURNING verification_id INTO vs3;

  -- Evidence references must remain within the tenant and the same verification session.
  -- These use result 'invalid': evidence_guard (BEFORE INSERT) rejects any 'valid' row whose
  -- challenge is not consumed before the composite foreign key is checked, so a 'valid' row
  -- would never reach the constraint this block tests.
  INSERT INTO challenges (tenant_id, verification_id, method, challenge_hash, expires_at)
  VALUES (t2, vs2, 'webauthn', '\x01', now() + interval '5 minutes') RETURNING challenge_id INTO ch2;
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, method, result)
    VALUES (t1, vs, ch2, 'webauthn', 'invalid');
    RAISE EXCEPTION 'CHECK FAILED: evidence accepted a challenge from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, method, result)
    VALUES (t2, vs3, ch2, 'webauthn', 'invalid');
    RAISE EXCEPTION 'CHECK FAILED: evidence accepted a challenge from another verification';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  -- The guard itself: valid evidence needs its challenge consumed first.
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, method, result)
    VALUES (t2, vs2, ch2, 'webauthn', 'valid');
    RAISE EXCEPTION 'CHECK FAILED: valid evidence accepted an unconsumed challenge';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'valid evidence requires a challenge consumed before expiry' THEN RAISE; END IF;
  END;
  UPDATE challenges SET consumed_at = now() WHERE tenant_id = t2 AND challenge_id = ch2;
  INSERT INTO credentials (tenant_id, credential_id, identity_id, public_key, enrolled_via)
  VALUES (t2, '\x02', i2, '\x03', 'test');
  INSERT INTO evidence (tenant_id, verification_id, challenge_id, credential_id, method, result)
  VALUES (t2, vs2, ch2, '\x02', 'webauthn', 'valid');
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, credential_id, method, result)
    VALUES (t1, vs, '\x02', 'webauthn', 'invalid');
    RAISE EXCEPTION 'CHECK FAILED: evidence accepted a credential from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;

  -- Webhook idempotency key is unique per tenant and integration (migration 0001 primary key).
  INSERT INTO integration_settings (tenant_id, kind, vendor, endpoint, secret_ref, credential_id, adapter)
  VALUES (t1, 'ticketing', 'v', 'mock://check', 'check_ref_1', 'whc-check-tenant-1', 'v')
  RETURNING integration_id INTO ig1;
  INSERT INTO integration_settings (tenant_id, kind, vendor, endpoint, secret_ref, credential_id, adapter)
  VALUES (t2, 'ticketing', 'v', 'mock://check', 'check_ref_2', 'whc-check-tenant-2', 'v')
  RETURNING integration_id INTO ig2;
  INSERT INTO inbound_events (tenant_id, integration_id, source_vendor, external_event_id, payload)
  VALUES (t1, ig1, 'v', 'e-1', '{}');
  BEGIN
    INSERT INTO inbound_events (tenant_id, integration_id, source_vendor, external_event_id, payload)
    VALUES (t1, ig1, 'v', 'e-1', '{}');
    RAISE EXCEPTION 'CHECK FAILED: duplicate external_event_id was accepted';
  EXCEPTION WHEN unique_violation THEN NULL;
  END;
  INSERT INTO inbound_events (tenant_id, integration_id, source_vendor, external_event_id, payload)
  VALUES (t2, ig2, 'v', 'e-1', '{}');
  BEGIN
    INSERT INTO inbound_events (tenant_id, integration_id, source_vendor, external_event_id, payload)
    VALUES (t1, ig2, 'v', 'e-2', '{}');
    RAISE EXCEPTION 'CHECK FAILED: inbound event accepted another tenant''s integration';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;

  -- Enumerations are constrained.
  -- INSERT reaches the CHECK constraint; an UPDATE is stopped first by verification_status_guard.
  BEGIN
    INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at, status)
    VALUES (t1, tp, i1, 'password_reset', a1, now() + interval '15 minutes', 'approved');
    RAISE EXCEPTION 'CHECK FAILED: invalid verification status was accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE verification_sessions SET status = 'approved' WHERE tenant_id = t1 AND verification_id = vs;
    RAISE EXCEPTION 'CHECK FAILED: invalid verification status transition was accepted';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'verification status cannot change from created to approved' THEN RAISE; END IF;
  END;

  -- Single-use grant: the atomic conditional UPDATE succeeds once, then never again.
  INSERT INTO policy_versions (tenant_id, policy_version, content) VALUES (t1, 1, '{}');
  INSERT INTO policy_versions (tenant_id, policy_version, content) VALUES (t2, 1, '{}');
  INSERT INTO operations (tenant_id, verification_id, target_identity_id, operation, request_hash)
  VALUES (t1, vs, i1, 'password_reset', '\x0a') RETURNING operation_id INTO op;
  BEGIN
    INSERT INTO operations (tenant_id, verification_id, target_identity_id, operation, request_hash)
    VALUES (t1, vs, i1, 'delete_everything', '\x0a');
    RAISE EXCEPTION 'CHECK FAILED: operation accepted an unsupported operation';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO operations (tenant_id, verification_id, target_identity_id, operation, request_hash)
    VALUES (t1, vs, i1, 'general_support', '\x0a');
    RAISE EXCEPTION 'CHECK FAILED: operation differed from its verification operation';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
  VALUES (t1, op, a1, i1, 'password_reset', '\x0a', 1, vs, now() + interval '5 minutes') RETURNING grant_id INTO g;
  INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
  VALUES (t1, op, a1, i1, 'password_reset', '\x0a', 1, vs, now() + interval '5 minutes') RETURNING grant_id INTO g2;
  BEGIN
    INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
    VALUES (t1, op, a2, i1, 'password_reset', '\x0a', 1, vs, now() + interval '5 minutes');
    RAISE EXCEPTION 'CHECK FAILED: grant accepted an agent from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
    VALUES (t1, op, a1, i1, 'account_unlock', '\x0a', 1, vs, now() + interval '5 minutes');
    RAISE EXCEPTION 'CHECK FAILED: grant operation differed from its operation record';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
    VALUES (t1, op, a1, i1, 'password_reset', '\x0a', 1, vs2, now() + interval '5 minutes');
    RAISE EXCEPTION 'CHECK FAILED: grant accepted a verification from another tenant';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
    VALUES (t1, op, a1, i1, 'delete_everything', '\x0a', 1, vs, now() + interval '5 minutes');
    RAISE EXCEPTION 'CHECK FAILED: grant accepted an unsupported operation';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  -- Valid evidence must be a passkey assertion (migration 0004, invariant 1): only webauthn may be
  -- valid, it needs the challenge and the credential, and the challenge must be consumed before
  -- expiry (evidence_guard).
  INSERT INTO challenges (tenant_id, verification_id, method, challenge_hash, expires_at, consumed_at)
  VALUES (t1, vs, 'webauthn', '\x04', now() + interval '5 minutes', now()) RETURNING challenge_id INTO ch1;
  INSERT INTO credentials (tenant_id, credential_id, identity_id, public_key, enrolled_via)
  VALUES (t1, '\x05', i1, '\x06', 'test');
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, credential_id, method, result)
    VALUES (t1, vs, ch1, '\x05', 'voice_match', 'valid');
    RAISE EXCEPTION 'CHECK FAILED: evidence accepted an unknown method';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, credential_id, method, result)
    VALUES (t1, vs, ch1, '\x05', 'federated_oidc', 'valid');
    RAISE EXCEPTION 'CHECK FAILED: non-passkey evidence was accepted as valid';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, challenge_id, method, result)
    VALUES (t1, vs, ch1, 'webauthn', 'valid');
    RAISE EXCEPTION 'CHECK FAILED: valid passkey evidence was accepted without a credential';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  INSERT INTO evidence (tenant_id, verification_id, challenge_id, credential_id, method, result, user_verified)
  VALUES (t1, vs, ch1, '\x05', 'webauthn', 'valid', true);
  -- approvals_guard: only an active security_approver may approve.
  BEGIN
    INSERT INTO approvals (tenant_id, operation_id, approver_agent_id, decision)
    VALUES (t1, op, a1, 'approved');
    RAISE EXCEPTION 'CHECK FAILED: a help desk agent could approve an operation';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'approver must be an active security_approver' THEN RAISE; END IF;
  END;
  INSERT INTO approvals (tenant_id, operation_id, approver_agent_id, decision)
  VALUES (t1, op, ap1, 'approved');

  UPDATE authorization_grants SET consumed_at = now()
   WHERE tenant_id = t1 AND grant_id = g AND consumed_at IS NULL AND expires_at > now()
     AND request_hash = '\x0b' AND actor_agent_id = a1;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'CHECK FAILED: grant consumed with a different request hash'; END IF;

  UPDATE authorization_grants SET consumed_at = now()
   WHERE tenant_id = t1 AND grant_id = g AND consumed_at IS NULL AND expires_at > now()
     AND request_hash = '\x0a' AND actor_agent_id = a1;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'CHECK FAILED: valid grant could not be consumed'; END IF;

  UPDATE authorization_grants SET consumed_at = now()
   WHERE tenant_id = t1 AND grant_id = g AND consumed_at IS NULL AND expires_at > now()
     AND request_hash = '\x0a' AND actor_agent_id = a1;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'CHECK FAILED: grant was consumed twice (replay)'; END IF;

  -- The database computes audit hashes and chains them in tenant sequence.
  INSERT INTO audit_events (tenant_id, event_type, correlation_id, outcome, hash)
  VALUES
    (t1, 'check.event', 'corr-1', 'success', '\x00'),
    (t1, 'check.event.second', 'corr-1', 'success', '\x00');
  IF (SELECT hash FROM audit_events WHERE tenant_id = t1 AND event_type = 'check.event') = '\x00'::bytea THEN
    RAISE EXCEPTION 'CHECK FAILED: audit hash was accepted from the caller';
  END IF;
  IF (SELECT prev_hash FROM audit_events WHERE tenant_id = t1 AND event_type = 'check.event.second')
     IS DISTINCT FROM
     (SELECT hash FROM audit_events WHERE tenant_id = t1 AND event_type = 'check.event') THEN
    RAISE EXCEPTION 'CHECK FAILED: audit hash chain was not linked';
  END IF;
  SET LOCAL ROLE trustdesk_audit_writer;
  INSERT INTO audit_events (tenant_id, event_type, correlation_id, outcome, hash)
  VALUES (t1, 'check.event.third', 'corr-1', 'success', '\x00');
  RESET ROLE;

  BEGIN
    UPDATE audit_events SET outcome = 'tampered' WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: owner could UPDATE audit_events';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'CHECK FAILED%' THEN RAISE; END IF;
  END;
  BEGIN
    DELETE FROM audit_events WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: owner could DELETE audit_events';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'CHECK FAILED%' THEN RAISE; END IF;
  END;
  BEGIN
    TRUNCATE audit_events;
    RAISE EXCEPTION 'CHECK FAILED: owner could TRUNCATE audit_events';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'CHECK FAILED%' THEN RAISE; END IF;
  END;

  SET LOCAL ROLE trustdesk_app;
  PERFORM set_config('trustdesk.tenant_id', t2::text, true);
  SELECT count(*) INTO n FROM tenants WHERE tenant_id = t2;
  IF n <> 0 THEN RAISE EXCEPTION 'CHECK FAILED: application role read another tenant'; END IF;
  IF NOT consume_authorization_grant(g2, '\x0a', a1) THEN
    RAISE EXCEPTION 'CHECK FAILED: valid grant could not be consumed by the application function';
  END IF;
  IF consume_authorization_grant(g2, '\x0a', a1) THEN
    RAISE EXCEPTION 'CHECK FAILED: application function consumed a grant twice';
  END IF;
  BEGIN
    UPDATE audit_events SET outcome = 'tampered' WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: application role could UPDATE audit_events';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    DELETE FROM audit_events WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: application role could DELETE audit_events';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    TRUNCATE audit_events;
    RAISE EXCEPTION 'CHECK FAILED: application role could TRUNCATE audit_events';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    DELETE FROM inbound_events WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: application role could DELETE from inbound_events';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    UPDATE authorization_grants SET consumed_at = NULL WHERE tenant_id = t1 AND grant_id = g;
    RAISE EXCEPTION 'CHECK FAILED: application role could un-consume a grant';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    UPDATE evidence SET result = 'invalid' WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: application role could rewrite evidence';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    UPDATE approvals SET decision = 'rejected' WHERE tenant_id = t1;
    RAISE EXCEPTION 'CHECK FAILED: application role could rewrite approvals';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    UPDATE agents SET role = 'tenant_admin' WHERE tenant_id = t1 AND agent_id = a1;
    RAISE EXCEPTION 'CHECK FAILED: application role could rewrite agent roles';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO audit_events (tenant_id, event_type, correlation_id, outcome, hash)
    VALUES (t1, 'forged.event', 'corr-1', 'success', '\x01');
    RAISE EXCEPTION 'CHECK FAILED: application role could forge audit events';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO authorization_grants (tenant_id, operation_id, actor_agent_id, target_identity_id, operation, request_hash, policy_version, verification_id, expires_at)
    VALUES (t1, op, a1, i1, 'password_reset', '\x0d', 1, vs, now() + interval '5 minutes');
    RAISE EXCEPTION 'CHECK FAILED: application role could forge authorization grants';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO agents (tenant_id, agent_id, external_ref, role)
    VALUES (t1, gen_random_uuid(), 'forged-admin', 'tenant_admin');
    RAISE EXCEPTION 'CHECK FAILED: application role could assign agent roles';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO verification_sessions (tenant_id, ticket_pk, identity_id, operation, requested_by_agent_id, expires_at, status)
    VALUES (t1, tp, i1, 'password_reset', a1, now() + interval '15 minutes', 'verified');
    RAISE EXCEPTION 'CHECK FAILED: application role could forge verified status';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO approvals (tenant_id, operation_id, approver_agent_id, decision)
    VALUES (t1, op, a1, 'approved');
    RAISE EXCEPTION 'CHECK FAILED: application role could forge approvals';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  BEGIN
    INSERT INTO evidence (tenant_id, verification_id, method, result, user_verified)
    VALUES (t1, vs, 'passkey', 'valid', true);
    RAISE EXCEPTION 'CHECK FAILED: application role could forge evidence';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  -- append_audit_event (migrations 0003, 0004): allowlisted events only, in the bound tenant.
  PERFORM append_audit_event('verification.created', 'corr-append', 'check-agent',
    'verification:check', 'success', CAST('{}' AS jsonb));
  BEGIN
    PERFORM append_audit_event('forged.event', 'corr-append', 'check-agent', NULL, 'success', NULL);
    RAISE EXCEPTION 'CHECK FAILED: append_audit_event accepted an unknown event type';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'audit event type is not allowed for this role' THEN RAISE; END IF;
  END;
  BEGIN
    PERFORM append_audit_event('verification.created', 'corr-append', 'check-agent', NULL, 'tampered', NULL);
    RAISE EXCEPTION 'CHECK FAILED: append_audit_event accepted an unknown outcome';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'audit outcome is not allowed for this role' THEN RAISE; END IF;
  END;
  SET LOCAL ROLE trustdesk_evidence_writer;
  BEGIN
    PERFORM append_audit_event('verification.created', 'corr-append', 'check-agent', NULL, 'success', NULL);
    RAISE EXCEPTION 'CHECK FAILED: a role other than the application role could call append_audit_event';
  EXCEPTION WHEN insufficient_privilege THEN NULL;
  END;
  RESET ROLE;

  SELECT count(*) INTO n FROM audit_events WHERE tenant_id = t1;
  IF n <> 4 THEN RAISE EXCEPTION 'CHECK FAILED: expected 4 audit rows, found %', n; END IF;
  IF NOT EXISTS (SELECT 1 FROM audit_events WHERE tenant_id = t1 AND correlation_id = 'corr-append'
                 AND hash IS NOT NULL AND prev_hash IS NOT NULL) THEN
    RAISE EXCEPTION 'CHECK FAILED: appended event is not in the bound tenant chain';
  END IF;
END
$$;

ROLLBACK;
\echo 'schema checks passed'
