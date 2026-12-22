-- Deterministic, idempotent seed. FICTIONAL DATA ONLY (Cedar Harbor Financial is a placeholder name).
-- Safe to run any number of times: every insert uses ON CONFLICT DO NOTHING and fixed identifiers.
-- Tenant 2 reuses tenant 1's employee IDs on purpose, to test cross-tenant ID collisions (S1-05 AC04).
-- S1-16 replaces the name arrays with the full fixed-seed generator; keep the identifiers stable.

BEGIN;

INSERT INTO tenants (tenant_id, name, enforcement_mode, auth_mode) VALUES
  ('00000000-0000-4000-8000-000000000001', 'Cedar Harbor Financial (fictional)', 'enforced', 'native'),
  ('00000000-0000-4000-8000-000000000002', 'Second Test Tenant (fictional)', 'enforced', 'native')
ON CONFLICT DO NOTHING;

-- Development API login is bound to the first fictional tenant. Production tenants require
-- distinct database login identities; the application cannot edit this owner-managed mapping.
INSERT INTO trustdesk_private.tenant_database_roles (database_role, tenant_id) VALUES
  ('trustdesk_login', '00000000-0000-4000-8000-000000000001'),
  ('trustdesk_audit_login', '00000000-0000-4000-8000-000000000001')
ON CONFLICT (database_role) DO NOTHING;

-- Mock ticketing integration for tenant 1 (S1-08). The credential ID is opaque and not secret;
-- the signing secret is read by secret_ref through SecretProvider (secrets/webhook_generic_rest_t1).
INSERT INTO integration_settings (tenant_id, integration_id, kind, vendor, endpoint, secret_ref,
  is_mock, credential_id, adapter)
VALUES ('00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-0000000000a1',
  'ticketing', 'generic_rest', 'mock://generic_rest', 'webhook_generic_rest_t1', true,
  'whc-cedar-generic-rest-dev', 'generic_rest')
ON CONFLICT DO NOTHING;

-- Tenant 1 agents: 6 help desk, 3 security approvers, 2 tenant admins, 1 auditor.
INSERT INTO agents (tenant_id, agent_id, external_ref, role)
SELECT '00000000-0000-4000-8000-000000000001'::uuid,
       md5('t1-agent-' || n)::uuid,
       'agent-' || lpad(n::text, 3, '0'),
       CASE WHEN n <= 6 THEN 'help_desk_agent'
            WHEN n <= 9 THEN 'security_approver'
            WHEN n <= 11 THEN 'tenant_admin'
            ELSE 'auditor' END
FROM generate_series(1, 12) AS n
ON CONFLICT DO NOTHING;

-- Tenant 2 agents: 2 help desk, 1 security approver.
INSERT INTO agents (tenant_id, agent_id, external_ref, role)
SELECT '00000000-0000-4000-8000-000000000002'::uuid,
       md5('t2-agent-' || n)::uuid,
       'agent-' || lpad(n::text, 3, '0'),
       CASE WHEN n <= 2 THEN 'help_desk_agent' ELSE 'security_approver' END
FROM generate_series(1, 3) AS n
ON CONFLICT DO NOTHING;

-- Tenant 1: 200 employees. Names repeat on purpose so ambiguous lookups can be tested (S1-10 AC04).
WITH names AS (
  SELECT ARRAY['Avery','Blake','Casey','Dana','Emery','Finley','Gray','Harper','Indigo','Jules','Kai','Logan'] AS firsts,
         ARRAY['Archer','Bennett','Callahan','Delacroix','Everett','Fontenot','Guidry','Hebert','Ingram','Jessup','Kimbrough','Landry','Moreau','Nguyen','Oakes'] AS lasts
)
INSERT INTO directory_identities (tenant_id, identity_id, directory_object_id, employee_id, display_name, privilege_tier)
SELECT '00000000-0000-4000-8000-000000000001'::uuid,
       md5('t1-emp-' || n)::uuid,
       'dir-' || lpad(n::text, 5, '0'),
       'EMP-' || (1000 + n),
       names.firsts[(n % 12) + 1] || ' ' || names.lasts[((n * 7) % 15) + 1],
       CASE WHEN n % 20 = 0 THEN 'privileged' WHEN n % 5 = 0 THEN 'elevated' ELSE 'standard' END
FROM generate_series(1, 200) AS n, names
ON CONFLICT DO NOTHING;

-- Tenant 2: 5 employees reusing tenant 1's employee IDs and directory IDs.
WITH names AS (
  SELECT ARRAY['Avery','Blake','Casey','Dana','Emery','Finley','Gray','Harper','Indigo','Jules','Kai','Logan'] AS firsts,
         ARRAY['Archer','Bennett','Callahan','Delacroix','Everett','Fontenot','Guidry','Hebert','Ingram','Jessup','Kimbrough','Landry','Moreau','Nguyen','Oakes'] AS lasts
)
INSERT INTO directory_identities (tenant_id, identity_id, directory_object_id, employee_id, display_name, privilege_tier)
SELECT '00000000-0000-4000-8000-000000000002'::uuid,
       md5('t2-emp-' || n)::uuid,
       'dir-' || lpad(n::text, 5, '0'),
       'EMP-' || (1000 + n),
       names.firsts[(n % 12) + 1] || ' ' || names.lasts[((n * 7) % 15) + 1],
       'standard'
FROM generate_series(1, 5) AS n, names
ON CONFLICT DO NOTHING;

-- Policy version 1 for every tenant: deny by default (Sprint 1).
INSERT INTO policy_versions (tenant_id, policy_version, content, activated_at)
SELECT tenant_id, 1, '{"mode": "deny_by_default", "sprint": 1}'::jsonb, now()
FROM tenants
ON CONFLICT DO NOTHING;

COMMIT;

SELECT t.name AS tenant,
       (SELECT count(*) FROM agents a WHERE a.tenant_id = t.tenant_id) AS agents,
       (SELECT count(*) FROM directory_identities d WHERE d.tenant_id = t.tenant_id) AS employees
FROM tenants t
ORDER BY t.tenant_id;
