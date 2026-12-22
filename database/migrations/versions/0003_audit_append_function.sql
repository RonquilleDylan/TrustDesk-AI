-- TrustDesk AI: migration 0003 (S1-06).
-- append_audit_event() lets the application role write an audit event in the SAME transaction as
-- the state change it records, so a committed change always has its audit event (invariant 6).
-- The role still cannot INSERT, UPDATE, DELETE or TRUNCATE audit_events directly: the function
-- takes the tenant from the login's binding, and the hash trigger assigns chain_pos, prev_hash and
-- hash. Same restrictions as 0001: no percent signs and no colon followed by a letter in this file.

CREATE FUNCTION append_audit_event(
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
