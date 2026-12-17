#!/bin/sh
# Prove the seed is idempotent (S1-02 AC02): run it twice and compare row counts.
# Usage: DATABASE_URL=postgresql://user:pass@localhost:5432/trustdesk sh scripts/verify_seed.sh
set -eu
: "${DATABASE_URL:?set DATABASE_URL, for example postgresql://user:pass@localhost:5432/trustdesk}"

counts() {
  psql "$DATABASE_URL" -At -v ON_ERROR_STOP=1 -c \
    "SELECT (SELECT count(*) FROM tenants) || ',' || (SELECT count(*) FROM agents) || ',' || (SELECT count(*) FROM directory_identities) || ',' || (SELECT count(*) FROM policy_versions)"
}

psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -o /dev/null -f database/seed/seed.sql
first="$(counts)"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -o /dev/null -f database/seed/seed.sql
second="$(counts)"

if [ "$first" != "$second" ]; then
  echo "seed is NOT idempotent: $first then $second" >&2
  exit 1
fi
echo "seed is idempotent (tenants,agents,identities,policies = $first)"
