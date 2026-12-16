#!/bin/sh
# Postgres image init hook: runs once, on the first start of an empty data directory.
# Creates the least-privilege application login and the audit-writer login. The migration later
# grants privileges to the trustdesk_app and trustdesk_audit_writer group roles; the seed binds
# both logins to the first fictional tenant. DEVELOPMENT ONLY: the password is passed to psql with -v, so it is
# briefly visible in the container's process list.
set -eu

pw_file="${DB_APP_PASSWORD_FILE:-/run/secrets/db_app_password}"
if [ ! -r "$pw_file" ]; then
  echo "10-app-role: cannot read $pw_file" >&2
  exit 1
fi
app_pw="$(cat "$pw_file")"
audit_pw_file="${DB_AUDIT_PASSWORD_FILE:-/run/secrets/db_audit_password}"
if [ ! -r "$audit_pw_file" ]; then
  echo "10-app-role: cannot read $audit_pw_file" >&2
  exit 1
fi
audit_pw="$(cat "$audit_pw_file")"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v app_pw="$app_pw" -v audit_pw="$audit_pw" <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'trustdesk_app') THEN
    CREATE ROLE trustdesk_app NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'trustdesk_audit_writer') THEN
    CREATE ROLE trustdesk_audit_writer NOLOGIN;
  END IF;
END
$$;
CREATE ROLE trustdesk_login LOGIN PASSWORD :'app_pw' IN ROLE trustdesk_app;
CREATE ROLE trustdesk_audit_login LOGIN PASSWORD :'audit_pw' IN ROLE trustdesk_audit_writer;
SQL
