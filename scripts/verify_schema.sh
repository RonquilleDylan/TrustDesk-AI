#!/bin/sh
# Run the schema checks against a database that already has the migration applied.
# Usage: DATABASE_URL=postgresql://user:pass@localhost:5432/trustdesk sh scripts/verify_schema.sh
set -eu
: "${DATABASE_URL:?set DATABASE_URL, for example postgresql://user:pass@localhost:5432/trustdesk}"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -f database/tests/schema_checks.sql
