#!/bin/sh
# Postgres image init hook: runs once, on the first start of an empty data directory.
# Creates the least-privilege application login role. The migration later grants privileges to
# the trustdesk_app group role. DEVELOPMENT ONLY: the password is passed to psql with -v, so it is
# briefly visible in the container's process list.
set -eu

pw_file="${DB_APP_PASSWORD_FILE:-/run/secrets/db_app_password}"
if [ ! -r "$pw_file" ]; then
  echo "10-app-role: cannot read $pw_file" >&2
  exit 1
fi
app_pw="$(cat "$pw_file")"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v app_pw="$app_pw" <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'trustdesk_app') THEN
    CREATE ROLE trustdesk_app NOLOGIN;
  END IF;
END
$$;
CREATE ROLE trustdesk_login LOGIN PASSWORD :'app_pw' IN ROLE trustdesk_app;
SQL
